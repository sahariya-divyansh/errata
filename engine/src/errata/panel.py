"""The world the contestants live in: hourly demand beside each operator's own forecast."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
Floats = NDArray[np.floating[Any]]
"""Either precision. The neural network works in 32 bits."""
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]

HOURS = 24


@dataclass(frozen=True)
class Panel:
    """Demand and official forecast on a ``streams x days x 24`` local-time grid, in MW.

    Hours that failed a quality rule are ``NaN`` in both arrays, so no code downstream can
    use one half of a bad pair by accident.
    """

    streams: tuple[str, ...]
    first_day: date
    demand: FloatArray
    forecast: FloatArray

    def __post_init__(self) -> None:
        shape = (len(self.streams), self.demand.shape[1], HOURS)
        if self.demand.shape != shape or self.forecast.shape != shape:
            raise ValueError(f"expected arrays of shape {shape}")

    @property
    def days(self) -> int:
        return int(self.demand.shape[1])

    @property
    def last_day(self) -> date:
        return self.first_day + timedelta(days=self.days - 1)

    def index_of(self, day: date) -> int:
        """Column of ``day``; raises if the panel does not cover it."""
        index = (day - self.first_day).days
        if not 0 <= index < self.days:
            raise KeyError(f"{day} is outside {self.first_day}..{self.last_day}")
        return index

    def day_at(self, index: int) -> date:
        return self.first_day + timedelta(days=index)

    def select(self, streams: list[str]) -> Panel:
        rows = [self.streams.index(s) for s in streams]
        return Panel(tuple(streams), self.first_day, self.demand[rows], self.forecast[rows])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            streams=np.array(self.streams),
            first_day=np.array(self.first_day.isoformat()),
            demand=self.demand.astype(np.float32),
            forecast=self.forecast.astype(np.float32),
        )

    @classmethod
    def load(cls, path: Path) -> Panel:
        with np.load(path, allow_pickle=False) as raw:
            return cls(
                streams=tuple(str(s) for s in raw["streams"]),
                first_day=date.fromisoformat(str(raw["first_day"])),
                demand=raw["demand"].astype(np.float64),
                forecast=raw["forecast"].astype(np.float64),
            )
