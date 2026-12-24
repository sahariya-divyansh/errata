"""Small made-up worlds where we know the truth, used to test the test itself."""

from __future__ import annotations

from datetime import date

import numpy as np

from errata.panel import Panel
from errata.protocol import Protocol
from errata.weather import Weather

FIRST = date(2024, 1, 1)  # a Monday

SMALL = Protocol(
    name="small",
    learning_starts=date(2025, 1, 27),  # day 392
    weeks=12,
    reference_days=200,
    train_days=300,
    half_life_days=120,
    proposals_per_round=4,
    exams_per_round=2,
    bootstrap_samples=500,
)


def world(*, pattern: float = 0.0, grids: int = 5, seed: int = 0) -> Panel:
    """Demand with a daily shape, a forecast, and noise.

    With ``pattern`` above zero the forecast also reacts too little to jumps from the day
    before. No founding theory mentions that, so only a contestant that writes new theories
    can discover it.
    """
    rng = np.random.default_rng(seed)
    days = 392 + 7 * SMALL.weeks + 3
    hours = np.arange(24)
    shape = 1 + 0.2 * np.sin(2 * np.pi * (hours - 9) / 24)
    level = 1 + 0.06 * rng.standard_normal((grids, days, 1))
    forecast = 5000 * shape * level
    jump = np.diff(forecast, axis=1, prepend=forecast[:, :1])
    noise = 60 * rng.standard_normal((grids, days, 24)) + 50 * rng.standard_normal((grids, days, 1))
    return Panel(
        tuple(f"G{i}" for i in range(grids)), FIRST, forecast + pattern * jump + noise, forecast
    )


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
