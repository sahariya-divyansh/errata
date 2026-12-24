from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from errata.eia930 import choose_streams, to_panel
from errata.holidays import is_holiday
from errata.panel import Panel


def test_holidays_include_observed_days() -> None:
    assert is_holiday(date(2026, 7, 3))  # 4 July 2026 is a Saturday
    assert is_holiday(date(2026, 7, 4))
    assert is_holiday(date(2026, 11, 26))  # fourth Thursday
    assert is_holiday(date(2026, 5, 25))  # last Monday in May
    assert not is_holiday(date(2026, 11, 27))


def test_a_bad_hour_is_blanked_on_both_sides() -> None:
    table = pd.DataFrame(
        {
            "stream": "A",
            "day": "01/01/2024",
            "hour": [1, 2, 3, 4, 25],
            "demand": [100, 100, -5, None, 100],
            "forecast": [101, 900, 100, 100, 100],
        }
    )
    panel = to_panel(table)
    assert panel.demand.shape == (1, 1, 24)
    np.testing.assert_array_equal(np.isfinite(panel.demand[0, 0, :4]), [True, False, False, False])
    np.testing.assert_array_equal(np.isfinite(panel.demand), np.isfinite(panel.forecast))


def test_streams_are_chosen_without_looking_at_the_test_years() -> None:
    days = 800
    rng = np.random.default_rng(0)
    forecast = np.full((3, days, 24), 2000.0)
    demand = forecast * (1 + 0.03 * rng.standard_normal(forecast.shape))
    demand[1] = forecast[1] * 1.4  # a reporting mismatch, not a forecast
    demand[2, :, :12] = np.nan  # half the hours missing
    panel = Panel(("GOOD", "ODD", "GAPS"), date(2024, 1, 1), demand, forecast)
    assert choose_streams(panel) == ["GOOD"]
    panel.demand[:, 400:] = np.nan
    assert choose_streams(panel) == ["GOOD"]


def test_a_panel_survives_a_round_trip(tmp_path: Path) -> None:
    panel = Panel(("A",), date(2024, 1, 1), np.ones((1, 3, 24)), np.full((1, 3, 24), np.nan))
    panel.save(tmp_path / "p.npz")
    again = Panel.load(tmp_path / "p.npz")
    assert again.streams == ("A",)
    assert again.last_day == date(2024, 1, 3)
    np.testing.assert_array_equal(again.forecast, panel.forecast)
