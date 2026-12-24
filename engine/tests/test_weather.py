from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest
from worlds import SMALL, sky, world

from errata.atoms import Atoms
from errata.eia930 import NAMES
from errata.language import TheoryError, evaluate
from errata.panel import Panel
from errata.replay import replay
from errata.weather import STATIONS, BusyError, Weather, collect, extend, to_grid

NEW_YEAR = date(2026, 1, 1)


def runs(first: date, last: date) -> pd.DataFrame:
    """Four runs a day. The temperature a run predicts is the hour it was issued."""
    rows = []
    issued = datetime(first.year, first.month, first.day, 1) - timedelta(days=1)
    while issued.date() <= last:
        for ahead in range(5, 74, 3):
            rows.append(
                {
                    "runtime": issued,
                    "ftime": issued + timedelta(hours=ahead),
                    "tmp": float(issued.hour),
                    "dpt": 50.0,
                    "sol": 10.0,
                }
            )
        issued += timedelta(hours=6)
    return pd.DataFrame(rows)


def service(calls: list[httpx.Request], busy: int = 0) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) <= busy:
            return httpx.Response(429, text="slow down")
        first, last = (date.fromisoformat(request.url.params[k][:10]) for k in ("sts", "ets"))
        return httpx.Response(200, text=runs(first, last).to_csv(index=False))

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_every_grid_has_a_station() -> None:
    assert set(STATIONS) == set(NAMES)


def test_no_run_from_after_the_morning_is_ever_used() -> None:
    """Runs issued at 13:00 and 19:00 UTC exist, and must be ignored for the same day."""
    grid = to_grid(("NYIS",), NEW_YEAR, NEW_YEAR, {"KLGA": runs(NEW_YEAR, NEW_YEAR)})
    newest_allowed = (7 - 32) * 5 / 9
    np.testing.assert_allclose(grid.values["temperature"], newest_allowed)


def test_it_copes_when_the_run_times_move() -> None:
    """In May 2026 runs moved from 01, 07, 13 and 19 to 00, 06, 12 and 18 UTC."""
    moved = runs(NEW_YEAR, NEW_YEAR)
    moved["runtime"] -= timedelta(hours=1)
    grid = to_grid(("NYIS",), NEW_YEAR, NEW_YEAR, {"KLGA": moved})
    np.testing.assert_allclose(grid.values["temperature"], (7 - 32) * 5 / 9)


def test_hours_follow_each_grids_own_clock() -> None:
    table = runs(NEW_YEAR, NEW_YEAR)
    afternoon = datetime(2026, 1, 1, 21)
    table["tmp"] = np.where(table["ftime"] == afternoon, 100.0, 32.0)
    warmest = {
        stream: int(
            np.nanargmax(to_grid((stream,), NEW_YEAR, NEW_YEAR, {s: table}).values["temperature"])
        )
        for stream, s in (("NYIS", "KLGA"), ("PGE", "KPDX"))
    }
    assert warmest["NYIS"] - warmest["PGE"] == 3


def test_the_download_waits_when_asked_and_carries_on(tmp_path: Path) -> None:
    calls: list[httpx.Request] = []
    waits: list[float] = []
    client = service(calls, busy=2)
    first = collect(("PGE",), NEW_YEAR, NEW_YEAR, tmp_path, client=client, pause=waits.append)
    assert waits[:2] == [6.0, 12.0]
    asked = len(calls)
    collect(("PGE",), NEW_YEAR, NEW_YEAR, tmp_path, client=client, pause=waits.append)
    assert len(calls) == asked
    longer = extend(first, ("PGE",), date(2026, 1, 3), tmp_path, client=client, pause=waits.append)
    assert longer.values["sunshine"].shape == (1, 3, 24)
    with pytest.raises(BusyError):
        extend(
            first,
            ("PGE",),
            date(2026, 1, 4),
            tmp_path,
            client=service([], busy=99),
            pause=waits.append,
        )


def test_weather_words_exist_only_with_weather() -> None:
    panel = world(grids=2)
    with pytest.raises(TheoryError, match="heat"):
        evaluate("heat", Atoms(panel, SMALL.reference_days))
    warm = evaluate("heat", Atoms(panel, SMALL.reference_days, weather=sky(panel)))
    assert warm.min() == 0 and warm.max() > 0


def test_weather_for_other_days_is_refused() -> None:
    panel = world(grids=2)
    wrong = Weather(panel.first_day + timedelta(days=1), sky(panel).values)
    with pytest.raises(ValueError, match="same grids and days"):
        Atoms(panel, SMALL.reference_days, weather=wrong)


def test_the_mind_learns_from_weather_the_twin_ignores() -> None:
    calm = world()
    weather = sky(calm)
    heat = np.maximum(weather.values["temperature"] - 18, 0)
    panel = Panel(calm.streams, calm.first_day, calm.demand + 25 * heat, calm.forecast)
    result = replay(panel, SMALL, ("official", "twin", "mind"), weather)
    assert result.gain("mind", "twin").low > 0.05
    learned = [t for m in result.runs["mind"].alive if m.exam for t in m.theory.terms]
    assert any("heat" in term or "chill" in term for term in learned)
