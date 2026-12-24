"""Forecasts sealed before the hours they describe.

A replay can always be doubted. This cannot: every morning each contestant's forecast for the
rest of the day is written down, fingerprinted and pushed to a public repository, and only then
does the day happen. The next morning reality marks it.

One day in the life of the record:

1. ``resolve`` marks earlier forecasts whose hours are now known.
2. ``learn`` runs once a week, on the first morning of the week.
3. ``issue`` seals today's forecasts for every hour that has not started yet.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from pydantic import BaseModel

from errata.atoms import Atoms
from errata.contestants import NAMES, Contestant, Name
from errata.ledger import Entry, Ledger, canonical_json
from errata.panel import BoolArray, FloatArray, Panel
from errata.protocol import Protocol
from errata.scoring import HOUR_BLOCKS, crps, daily, ranges
from errata.stats import relative_gain
from errata.theory import FOUNDERS, Theory
from errata.weather import STATIONS, Weather
from errata.writers.base import Writer

FOLDER = "live"
HOME = ZoneInfo("America/New_York")
"""The working day starts when the first grid in the east does."""


class Lesson(BaseModel):
    theory: Theory
    born: date
    died: date | None = None


class Sitting(BaseModel):
    """One theory's exam, kept whether or not it passed."""

    day: date
    theory: Theory
    gain: float
    p: float
    passed: bool


class Head(BaseModel):
    """What one contestant currently believes."""

    alive: list[Lesson]
    dead: list[Lesson] = []
    sittings: list[Sitting] = []


class State(BaseModel):
    """Everything that carries over from one morning to the next."""

    protocol: Protocol
    learned_on: date | None = None
    heads: dict[str, Head]

    @classmethod
    def newborn(cls, protocol: Protocol) -> State:
        born = [Lesson(theory=t, born=protocol.learning_starts) for t in FOUNDERS]
        return cls(
            protocol=protocol,
            heads={n: Head(alive=list(born)) for n in ("mind", "twin", "blind")},
        )


@dataclass
class Season:
    """The live season stored in one record folder."""

    ledger: Ledger
    state: State

    @classmethod
    def open(cls, ledger: Ledger, protocol: Protocol) -> Season:
        path = ledger.folder / FOLDER / "state.json"
        if path.exists():
            return cls(ledger, State.model_validate_json(path.read_text(encoding="utf-8")))
        return cls(ledger, State.newborn(protocol))

    def save(self) -> None:
        path = self.ledger.folder / FOLDER / "state.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.state.model_dump_json(indent=1) + "\n", encoding="utf-8")

    # Forecasting.

    def _contestants(
        self, panel: Panel, weather: Weather | None, writer: Writer | None = None
    ) -> dict[Name, Contestant]:
        """Rebuild every contestant and walk it through the past eight weeks.

        Its recent misses set how wide its ranges are, exactly as in a replay.
        """
        p = self.state.protocol
        atoms = Atoms(panel, p.reference_days, p.first_hour, weather)
        monday = panel.days - 1 - panel.last_day.weekday()
        result: dict[Name, Contestant] = {}
        for name in NAMES:
            head = self.state.heads.get(name)
            pool = [(x.theory, _index(panel, x.born)) for x in head.alive] if head else None
            failed = [
                (s.theory, _index(panel, s.day))
                for s in (head.sittings if head else [])
                if not s.passed
            ]
            contestant = Contestant(
                name, atoms, p, writer if name in ("mind", "blind") else None, pool, failed
            )
            for start in range(monday - 7 * p.burn_in_weeks, monday + 1, 7):
                contestant.forecast_week(start)
            result[name] = contestant
        return result

    def learn(self, panel: Panel, weather: Weather | None, writer: Writer) -> list[Entry]:
        """The weekly lesson for the two contestants that write. Seals whatever changed."""
        today = panel.last_day
        monday = today - timedelta(days=today.weekday())
        p = self.state.protocol
        if monday < p.learning_starts or self.state.learned_on == monday:
            return []
        number = (monday - p.learning_starts).days // 7
        contestants = self._contestants(panel, weather, writer)
        sealed = []
        for name in ("mind", "blind"):
            contestant, head = contestants[name], self.state.heads[name]
            before = {x.theory.id for x in head.alive}
            contestant.learn(_index(panel, monday), number)
            alive = {m.theory.id for m in contestant.alive}
            fresh = [m.theory for m in contestant.alive if m.theory.id not in before]
            gone = [x for x in head.alive if x.theory.id not in alive]
            head.alive = [x for x in head.alive if x.theory.id in alive]
            head.alive += [Lesson(theory=t, born=monday) for t in fresh]
            head.dead += [x.model_copy(update={"died": monday}) for x in gone]
            sittings = [
                Sitting(
                    day=monday,
                    theory=a.theory,
                    gain=a.result.gain,
                    p=a.result.p,
                    passed=a.result.passed,
                )
                for a in contestant.attempts
            ]
            head.sittings += sittings
            content = {
                "contestant": name,
                "week": number,
                "exams": [s.model_dump(mode="json") for s in sittings],
                "learned": [t.model_dump(mode="json") for t in fresh],
                "dropped": [x.theory.id for x in gone],
            }
            sealed.append(
                self.ledger.seal(
                    "lesson",
                    f"Week {number + 1} lessons, {name}",
                    f"{FOLDER}/lessons/{monday}-{name}.json",
                    canonical_json(content),
                )
            )
        self.state.learned_on = monday
        self.save()
        return sealed

    def issue(self, panel: Panel, weather: Weather | None, now: datetime) -> Entry | None:
        """Seal today's forecasts, leaving out every hour that has already begun."""
        today, p = panel.last_day, self.state.protocol
        file = f"{FOLDER}/forecasts/{today}.json"
        if (self.ledger.folder / file).exists():
            return None
        official = panel.forecast[:, -1, p.first_hour - 1 :]
        ahead = _still_ahead(panel.streams, today, p.first_hour, now) & np.isfinite(official)
        if not ahead.any():
            return None
        contestants = self._contestants(panel, weather)
        normal = next(iter(contestants.values())).atoms.scale
        forecasts: dict[str, Any] = {}
        for name, contestant in contestants.items():
            misses = contestant.y - contestant.correction
            last = panel.days - 1
            spread = ranges(misses, last, last + 1, p.calibration_days)
            step = spread.shape[1] // HOUR_BLOCKS
            middle = official + contestant.correction[:, -1] * normal[:, None]
            forecasts[name] = {
                "mw": _tidy(np.where(ahead, middle, np.nan), 0),
                "range_mw": _tidy(spread[:, ::step] * normal[:, None, None], 1),
            }
        content = {
            "day": today.isoformat(),
            "issued_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rules": p.digest(),
            "first_hour": p.first_hour,
            "grids": list(panel.streams),
            "normal_mw": _tidy(normal, 1),
            "forecasts": forecasts,
        }
        return self.ledger.seal(
            "forecast", f"Forecasts for {today}", file, canonical_json(content), now
        )

    # Marking.

    def resolve(self, panel: Panel, now: datetime) -> list[Entry]:
        """Mark every sealed forecast whose day is over and whose readings have arrived."""
        sealed = []
        for path in sorted((self.ledger.folder / FOLDER / "forecasts").glob("*.json")):
            day = date.fromisoformat(path.stem)
            file = f"{FOLDER}/outcomes/{day}.json"
            if (self.ledger.folder / file).exists() or day >= now.astimezone(HOME).date():
                continue
            marks = mark(json.loads(path.read_text(encoding="utf-8")), panel)
            if marks is None:
                continue
            sealed.append(
                self.ledger.seal("outcome", f"Marks for {day}", file, canonical_json(marks), now)
            )
        return sealed

    def summary(self) -> dict[str, Any]:
        """What the website shows. Derived from sealed files and never sealed itself."""
        folder = self.ledger.folder / FOLDER
        p = self.state.protocol
        days = []
        for path in sorted((folder / "forecasts").glob("*.json")):
            forecast = json.loads(path.read_text(encoding="utf-8"))
            outcome = folder / "outcomes" / path.name
            days.append(
                {
                    "day": path.stem,
                    "issued_at": forecast["issued_at"],
                    "hours": sum(
                        v is not None for row in forecast["forecasts"]["mind"]["mw"] for v in row
                    ),
                    "marks": json.loads(outcome.read_text(encoding="utf-8"))["marks"]
                    if outcome.exists()
                    else None,
                }
            )
        mind = self.state.heads["mind"]
        return {
            "rules": p.digest(),
            "starts": p.learning_starts.isoformat(),
            "ends": (p.learning_starts + timedelta(days=7 * p.weeks - 1)).isoformat(),
            "weeks": p.weeks,
            "needed": p.min_gain_over_twin,
            "days": days,
            "lead": self._lead(p, [d["day"] for d in days if d["marks"]]),
            "alive": [x.model_dump(mode="json") for x in mind.alive],
            "dead": [x.model_dump(mode="json") for x in mind.dead],
            "exams": len(mind.sittings),
            "failed": [
                {"day": s.day.isoformat(), "title": s.theory.title, "terms": s.theory.terms}
                for s in mind.sittings
                if not s.passed
            ],
        }

    def _lead(self, p: Protocol, days: Sequence[str]) -> dict[str, Any] | None:
        """The Mind's lead over each rival, once there are two full weeks to judge."""
        counted = [d for d in days if date.fromisoformat(d) >= p.learning_starts]
        if len(counted) < 14:
            return None
        folder = self.ledger.folder / FOLDER / "outcomes"
        loss = {n: [] for n in NAMES}  # type: dict[str, list[list[float]]]
        for day in counted:
            content = json.loads((folder / f"{day}.json").read_text(encoding="utf-8"))
            for name in NAMES:
                loss[name].append([np.nan if v is None else v for v in content["loss"][name]])
        arrays = {n: np.array(v).T for n, v in loss.items()}
        result = {}
        for rival in ("twin", "rule", "blind", "official"):
            gain = relative_gain(
                arrays["mind"], arrays[rival], samples=p.bootstrap_samples, seed=p.seed
            )
            result[rival] = [round(gain.value, 5), round(gain.low, 5), round(gain.high, 5)]
        return {"days": len(counted), **result}


def mark(forecast: dict[str, Any], panel: Panel) -> dict[str, Any] | None:
    """Score one sealed forecast against what happened. ``None`` if too little is known yet."""
    day = _index(panel, date.fromisoformat(forecast["day"]))
    if day >= panel.days:
        return None
    rows = [panel.streams.index(s) for s in forecast["grids"]]
    actual = panel.demand[rows, day, forecast["first_hour"] - 1 :]
    issued = _array(forecast["forecasts"]["official"]["mw"])
    promised = np.isfinite(issued)
    known = promised & np.isfinite(actual)
    if known.sum() < 0.8 * promised.sum():
        return None
    normal = _array(forecast["normal_mw"])[:, None]
    hours = actual.shape[1]
    loss: dict[str, FloatArray] = {}
    miss: dict[str, FloatArray] = {}
    for name, content in forecast["forecasts"].items():
        gap = np.where(known, actual - _array(content["mw"]), np.nan) / normal
        spread = np.repeat(_array(content["range_mw"]), hours // HOUR_BLOCKS, axis=1)
        loss[name] = daily(crps(gap[:, None], spread / normal[:, None]))[:, 0]
        miss[name] = daily(np.abs(gap))
    return {
        "day": forecast["day"],
        "hours": int(known.sum()),
        "actual_mw": _tidy(np.where(known, actual, np.nan), 0),
        "loss": {n: _tidy(v, 6) for n, v in loss.items()},
        "miss": {n: _tidy(v, 6) for n, v in miss.items()},
        "marks": {n: round(float(np.nanmean(v)), 6) for n, v in miss.items()},
    }


def today_in_america(now: datetime) -> date:
    return now.astimezone(HOME).date()


def _still_ahead(streams: tuple[str, ...], day: date, first_hour: int, now: datetime) -> BoolArray:
    """True for predicted hours that have not started, on each grid's own clock."""
    out = np.zeros((len(streams), 25 - first_hour), dtype=bool)
    for row, stream in enumerate(streams):
        clock = ZoneInfo(STATIONS[stream][0])
        for column in range(out.shape[1]):
            hour = first_hour - 1 + column
            begins = datetime(day.year, day.month, day.day, hour, tzinfo=clock)
            out[row, column] = begins > now
    return out


def _index(panel: Panel, day: date) -> int:
    return (day - panel.first_day).days


def _array(values: Any) -> FloatArray:
    return np.array(values, dtype=np.float64)  # JSON null becomes NaN.


def _tidy(values: FloatArray, places: int) -> Any:
    """Rounded nested lists, with ``None`` for anything that is not a number."""
    if values.ndim > 1:
        return [_tidy(row, places) for row in values]
    return [
        None if not np.isfinite(v) else (round(v) if places == 0 else round(float(v), places))
        for v in values
    ]
