"""What a theory is allowed to look at.

An atom is one fact that was already known on the morning a forecast is issued: the calendar,
the operator's own forecast for today, and anything that happened up to yesterday midnight.
Every atom is a ``streams x days x hours`` array, and every one that touches real demand is
shifted back by at least a day here, in one place, so that no theory can peek.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import numpy as np

from errata.holidays import is_holiday
from errata.panel import HOURS, FloatArray, Panel
from errata.weather import Weather

MAX_LAG = 28
COMFORT = 18.0
"""Degrees Celsius at which buildings need neither heating nor cooling."""


class Atoms:
    """Lazily computed, cached facts for one panel.

    Magnitudes are divided by each grid's average demand over a fixed reference period, so a
    value of ``0.02`` means two percent of a normal hour whether the grid is Texas or Tampa.
    """

    def __init__(
        self,
        panel: Panel,
        reference_days: int,
        first_hour: int = 1,
        weather: Weather | None = None,
    ) -> None:
        self.panel = panel
        self._reference = reference_days
        self.scale: FloatArray = np.nanmean(panel.demand[:, :reference_days], axis=(1, 2))
        unit = self.scale[:, None, None]
        self._load = panel.demand / unit
        self._forecast = panel.forecast / unit
        self.error: FloatArray = self._load - self._forecast
        """Actual minus official forecast. ``NaN`` where the hour is unusable."""
        self.window = slice(first_hour - 1, HOURS)
        self._cache: dict[tuple[str, tuple[int, ...]], FloatArray] = {}
        self._table: dict[str, tuple[Callable[..., FloatArray], int]] = {
            "err": (self._err, 1),
            "err_day": (self._err_day, 1),
            "err_eve": (self._err_eve, 1),
            "err_avg": (self._err_avg, 1),
            "others": (self._others, 1),
            "load": (self._load_lag, 1),
            "fc": (lambda: self._fill(self._forecast), 0),
            "fc_shape": (self._fc_shape, 0),
            "fc_peak": (lambda: self._per_day(np.fmax.reduce(self._forecast, axis=2)), 0),
            "fc_change": (self._fc_change, 1),
            "hour_sin": (lambda n: self._hour_wave(n, np.sin), 1),
            "hour_cos": (lambda n: self._hour_wave(n, np.cos), 1),
            "season_sin": (lambda: self._season(np.sin), 0),
            "season_cos": (lambda: self._season(np.cos), 0),
            "weekday": (self._weekday, 1),
            "weekend": (lambda: self._calendar(lambda d: d.weekday() >= 5), 0),
            "holiday": (lambda: self._calendar(is_holiday), 0),
            "after_holiday": (lambda: self._calendar(lambda d: is_holiday(d - _DAY)), 0),
            "before_holiday": (lambda: self._calendar(lambda d: is_holiday(d + _DAY)), 0),
        }
        if weather is not None:
            self._add_weather(weather)

    @property
    def names(self) -> dict[str, int]:
        """Every atom with the number of whole-number arguments it takes."""
        return {name: arity for name, (_, arity) in self._table.items()}

    def get(self, name: str, *args: int) -> FloatArray:
        """The atom's values for the predicted hours."""
        key = (name, args)
        if key not in self._cache:
            function, arity = self._table[name]
            if len(args) != arity:
                raise ValueError(f"{name} takes {arity} argument(s), got {len(args)}")
            self._cache[key] = function(*args)[:, :, self.window]
        return self._cache[key]

    # Demand-based atoms. Each goes through `_past`, which refuses a lag below one day.

    def _past(self, values: FloatArray, lag: int) -> FloatArray:
        if not 1 <= lag <= MAX_LAG:
            raise ValueError(f"a lag must be between 1 and {MAX_LAG} days")
        shifted = np.zeros_like(values)
        shifted[:, lag:] = values[:, :-lag]
        return shifted

    def _err(self, lag: int) -> FloatArray:
        return self._past(self._fill(self.error), lag)

    def _err_day(self, lag: int) -> FloatArray:
        return self._per_day(self._past(_mean(self.error, 2), lag))

    def _err_eve(self, lag: int) -> FloatArray:
        return self._per_day(self._past(_mean(self.error[:, :, 18:], 2), lag))

    def _err_avg(self, days: int) -> FloatArray:
        if not 2 <= days <= MAX_LAG:
            raise ValueError(f"an average needs between 2 and {MAX_LAG} days")
        filled, usable = self._fill(self.error), np.isfinite(self.error).astype(np.float64)
        total, count = np.cumsum(filled, axis=1), np.cumsum(usable, axis=1)
        total[:, days:] -= total[:, :-days].copy()
        count[:, days:] -= count[:, :-days].copy()
        return self._past(total / np.maximum(count, 1), 1)

    def _others(self, lag: int) -> FloatArray:
        """How wrong the other grids were on average, in units of their usual error."""
        daily = _mean(self.error, 2)
        daily = daily / (np.nanstd(self.error[:, : self._reference], axis=(1, 2))[:, None] + 1e-9)
        rest = (daily.sum(axis=0, keepdims=True) - daily) / max(len(daily) - 1, 1)
        return self._per_day(self._past(rest, lag))

    def _load_lag(self, lag: int) -> FloatArray:
        return self._past(self._fill(self._load), lag)

    # Forecast-based atoms. Today's official forecast is public before ours is issued.

    def _fc_shape(self) -> FloatArray:
        return self._fill(self._forecast - _mean(self._forecast, 2)[:, :, None])

    def _fc_change(self, lag: int) -> FloatArray:
        now = self._fill(self._forecast)
        change = now - self._past(now, lag)
        change[:, :lag] = 0.0
        return change

    # Weather atoms. Values were forecast a day ahead, so today's may be used today.

    def _add_weather(self, weather: Weather) -> None:
        shape = self.error.shape
        if weather.first_day != self.panel.first_day or any(
            v.shape != shape for v in weather.values.values()
        ):
            raise ValueError("the weather does not cover the same grids and days as the panel")
        temperature = weather.values["temperature"]
        usual = np.where(np.isfinite(temperature), temperature, COMFORT)
        heat, chill = np.maximum(usual - COMFORT, 0) / 10, np.maximum(COMFORT - usual, 0) / 10
        sun = self._fill(weather.values["sunshine"]) / 500
        damp = self._fill(weather.values["dew_point"] - COMFORT) / 10
        self._table |= {
            "heat": (lambda: heat, 0),
            "chill": (lambda: chill, 0),
            "sun": (lambda: sun, 0),
            "humid": (lambda: damp, 0),
            "warming": (lambda n: self._warming(usual, n), 1),
        }

    def _warming(self, temperature: FloatArray, days: int) -> FloatArray:
        change = np.zeros_like(temperature)
        if not 1 <= days <= MAX_LAG:
            raise ValueError(f"a change needs between 1 and {MAX_LAG} days")
        change[:, days:] = temperature[:, days:] - temperature[:, :-days]
        return change / 10

    # Calendar atoms.

    def _hour_wave(self, n: int, wave: Callable[[FloatArray], FloatArray]) -> FloatArray:
        if not 1 <= n <= 6:
            raise ValueError("a daily wave needs between 1 and 6 cycles")
        hours = wave(2 * np.pi * n * np.arange(1, HOURS + 1) / HOURS)
        return np.broadcast_to(hours, self.error.shape)

    def _season(self, wave: Callable[[FloatArray], FloatArray]) -> FloatArray:
        start = self.panel.first_day.timetuple().tm_yday
        phase = wave(2 * np.pi * (start + np.arange(self.panel.days)) / 365.25)
        return np.broadcast_to(phase[None, :, None], self.error.shape)

    def _weekday(self, n: int) -> FloatArray:
        if not 0 <= n <= 6:
            raise ValueError("a weekday is 0 (Monday) to 6 (Sunday)")
        return self._calendar(lambda d: d.weekday() == n)

    def _calendar(self, test: Callable[..., bool]) -> FloatArray:
        flags = np.array([float(test(self.panel.day_at(i))) for i in range(self.panel.days)])
        return np.broadcast_to(flags[None, :, None], self.error.shape)

    @staticmethod
    def _fill(values: FloatArray) -> FloatArray:
        return np.nan_to_num(values, nan=0.0)

    def _per_day(self, daily: FloatArray) -> FloatArray:
        return np.broadcast_to(np.nan_to_num(daily, nan=0.0)[:, :, None], self.error.shape)


_DAY = timedelta(days=1)


def _mean(values: FloatArray, axis: int) -> FloatArray:
    """Mean over usable entries, zero where there are none."""
    usable = np.isfinite(values)
    total = np.where(usable, values, 0.0).sum(axis=axis)
    result: FloatArray = total / np.maximum(usable.sum(axis=axis), 1)
    return result
