from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import pytest
from worlds import SMALL, world

from errata.atoms import Atoms
from errata.eia930 import NAMES
from errata.language import TheoryError, evaluate
from errata.panel import Panel
from errata.replay import replay
from errata.weather import CITIES, FIELDS, LimitError, Weather, fetch


def sky(panel: Panel, seed: int = 5) -> Weather:
    """Temperatures that swing with the season and wander from day to day."""
    rng = np.random.default_rng(seed)
    grids, days, hours = panel.demand.shape
    season = 18 - 12 * np.cos(2 * np.pi * np.arange(days) / 365)
    temperature = season[None, :, None] + 5 * rng.standard_normal((grids, days, 1))
    temperature = np.broadcast_to(temperature, (grids, days, hours)).copy()
    return Weather(
        panel.first_day,
        {
            "temperature": temperature,
            "dew_point": temperature - 6,
            "sunshine": np.full_like(temperature, 200.0),
        },
    )


def service(calls: list[httpx.Request], limit: int = 99) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        if len(calls) >= limit:
            return httpx.Response(429, json={"error": True, "reason": "Daily limit exceeded."})
        calls.append(request)
        first, last = (
            date.fromisoformat(request.url.params[k]) for k in ("start_date", "end_date")
        )
        hours = ((last - first).days + 1) * 24
        hourly = {"time": list(range(hours))} | {f: list(range(hours)) for f in FIELDS.values()}
        return httpx.Response(200, json={"hourly": hourly})

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_every_grid_has_a_city() -> None:
    assert set(CITIES) == set(NAMES)


def test_only_day_old_forecasts_are_requested(tmp_path: Path) -> None:
    calls: list[httpx.Request] = []
    first = date(2024, 1, 1)
    result = fetch(
        ("PGE",),
        first,
        first + timedelta(days=1),
        tmp_path,
        pause=lambda _: None,
        client=service(calls),
    )
    assert calls[0].url.host == "previous-runs-api.open-meteo.com"
    assert all(f.endswith("_previous_day1") for f in calls[0].url.params["hourly"].split(","))
    np.testing.assert_allclose(result.values["temperature"][0, 0, :3], [0.5, 1.5, 2.5])


def test_an_interrupted_download_carries_on(tmp_path: Path) -> None:
    calls: list[httpx.Request] = []
    first = date(2024, 1, 1)
    with pytest.raises(LimitError, match="Daily limit"):
        fetch(
            ("PGE", "SCL"), first, first, tmp_path, pause=lambda _: None, client=service(calls, 1)
        )
    fetch(("PGE", "SCL"), first, first, tmp_path, pause=lambda _: None, client=service(calls))
    assert len(calls) == 2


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
