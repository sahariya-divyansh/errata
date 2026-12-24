"""The promise of the live season: seal first, mark later, change nothing."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from worlds import SMALL, world

from errata.atoms import Atoms
from errata.ledger import Ledger, LedgerError
from errata.live import Season
from errata.panel import Panel
from errata.writers.search import SearchWriter

CODES = ("NYIS", "CISO", "ERCO", "MISO", "PGE")
MONDAY = SMALL.learning_starts


def until(day: date, *, seen: bool = False) -> Panel:
    """What is known on the morning of ``day``: today's forecast, and demand up to last night."""
    whole = world(pattern=0.5)
    days = (day - whole.first_day).days + 1
    demand = whole.demand[:, :days].copy()
    if not seen:
        demand[:, -1] = np.nan
    return Panel(CODES, whole.first_day, demand, whole.forecast[:, :days])


def morning(day: date, hour_utc: int = 15) -> datetime:
    return datetime(day.year, day.month, day.day, hour_utc, tzinfo=UTC)


@pytest.fixture
def season(tmp_path: Path) -> Season:
    return Season.open(Ledger(tmp_path), SMALL)


def read(season: Season, name: str) -> dict:  # type: ignore[type-arg]
    return json.loads((season.ledger.folder / "live" / name).read_text())


def test_a_forecast_never_covers_an_hour_that_has_started(season: Season) -> None:
    """At 19:30 UTC it is 14:30 in New York and 11:30 in California."""
    now = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 19, 30, tzinfo=UTC)
    assert season.issue(until(MONDAY), None, now)
    mw = read(season, f"forecasts/{MONDAY}.json")["forecasts"]["mind"]["mw"]
    # Position 0 is the hour from noon to one o'clock.
    assert [v is None for v in mw[0][:4]] == [True, True, True, False]
    assert all(v is not None for v in mw[1])


def test_nothing_is_sealed_once_the_day_is_over(season: Season) -> None:
    late = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 12, tzinfo=UTC) + timedelta(days=1)
    assert season.issue(until(MONDAY), None, late) is None


def test_a_sealed_day_is_final(season: Season) -> None:
    assert season.issue(until(MONDAY), None, morning(MONDAY))
    assert season.issue(until(MONDAY), None, morning(MONDAY, 16)) is None
    assert season.ledger.verify() == 1


def test_todays_demand_cannot_leak_into_todays_forecast(tmp_path: Path) -> None:
    sealed = []
    for number, seen in enumerate((False, True)):
        season = Season.open(Ledger(tmp_path / str(number)), SMALL)
        season.issue(until(MONDAY, seen=seen), None, morning(MONDAY))
        sealed.append(read(season, f"forecasts/{MONDAY}.json")["forecasts"])
    assert sealed[0] == sealed[1]


def test_reality_marks_it_the_next_morning(season: Season) -> None:
    season.issue(until(MONDAY), None, morning(MONDAY))
    assert season.resolve(until(MONDAY), morning(MONDAY, 20)) == []
    tuesday = MONDAY + timedelta(days=1)
    assert len(season.resolve(until(tuesday), morning(tuesday))) == 1
    marks = read(season, f"outcomes/{MONDAY}.json")
    issued = read(season, f"forecasts/{MONDAY}.json")
    actual = np.array(marks["actual_mw"], dtype=float)
    middle = np.array(issued["forecasts"]["mind"]["mw"], dtype=float)
    normal = np.array(issued["normal_mw"])[:, None]
    expected = np.nanmean(np.nanmean(np.abs(actual - middle) / normal, axis=1))
    assert marks["marks"]["mind"] == pytest.approx(expected, rel=1e-3)
    assert season.resolve(until(tuesday), morning(tuesday)) == []


def test_mind_and_twin_are_born_equal_and_part_only_through_lessons(season: Season) -> None:
    season.issue(until(MONDAY), None, morning(MONDAY))
    first = read(season, f"forecasts/{MONDAY}.json")["forecasts"]
    assert first["mind"] == first["twin"]

    day = MONDAY
    for _ in range(3):
        panel = until(day)
        season.learn(panel, None, SearchWriter(Atoms(panel, SMALL.reference_days, 13), 1))
        day += timedelta(days=7)
    assert any(s.passed for s in season.state.heads["mind"].sittings)
    assert season.state.heads["twin"].sittings == []

    last = day - timedelta(days=7)
    season.issue(until(last), None, morning(last))
    later = read(season, f"forecasts/{last}.json")["forecasts"]
    assert later["mind"] != later["twin"]


def test_a_week_is_studied_once_and_memory_survives_a_restart(season: Season) -> None:
    panel = until(MONDAY)
    writer = SearchWriter(Atoms(panel, SMALL.reference_days, 13), 1)
    assert len(season.learn(panel, None, writer)) == 2
    assert season.learn(panel, None, writer) == []
    again = Season.open(season.ledger, SMALL)
    assert again.state == season.state
    assert again.learn(panel, None, writer) == []


def test_tampering_with_a_live_forecast_is_caught(season: Season) -> None:
    season.issue(until(MONDAY), None, morning(MONDAY))
    path = season.ledger.folder / "live" / "forecasts" / f"{MONDAY}.json"
    path.write_text(path.read_text().replace('"first_hour":13', '"first_hour":14'))
    with pytest.raises(LedgerError, match="has since changed"):
        season.ledger.verify()
