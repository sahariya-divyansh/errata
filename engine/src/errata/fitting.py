"""Weekly refit: one weighted ridge regression per grid, all grids at once."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from errata.panel import BoolArray, FloatArray


@dataclass(frozen=True)
class Fit:
    """Coefficients for standardised features. Column 0 is the constant."""

    mean: FloatArray  # streams x features
    spread: FloatArray  # streams x features
    beta: FloatArray  # streams x (1 + features)

    def parts(self, X: FloatArray) -> FloatArray:
        """Each feature's push on the forecast. ``X`` is ``streams x days x hours x features``."""
        z = (X - self.mean[:, None, None]) / self.spread[:, None, None]
        result: FloatArray = np.clip(z, -8, 8) * self.beta[:, None, None, 1:]
        return result

    def base(self) -> FloatArray:
        """The constant correction for each grid."""
        return self.beta[:, 0]

    def predict(self, X: FloatArray) -> FloatArray:
        """Total correction, ``streams x days x hours``."""
        result: FloatArray = self.base()[:, None, None] + self.parts(X).sum(axis=-1)
        return result


def fit(
    X: FloatArray,
    y: FloatArray,
    days: BoolArray,
    ages: FloatArray,
    *,
    ridge: float,
    half_life: float,
) -> Fit:
    """Fit on the chosen days.

    Args:
        X: ``streams x days x hours x features``.
        y: The official forecast's error, ``NaN`` where unusable.
        days: Which days may be used.
        ages: How many days old each day is, for down-weighting the distant past.
        ridge: Shrinkage, in units of equivalent observations.
        half_life: Days after which an observation counts half as much.
    """
    X, y, ages = X[:, days], y[:, days], ages[days]
    streams, count, hours, features = X.shape
    usable = np.isfinite(y)
    weight = usable * np.exp2(-ages / half_life)[None, :, None]
    flat_x = X.reshape(streams, count * hours, features)
    flat_w = weight.reshape(streams, count * hours)
    # Clip each grid's rarest misses so that one bad meter cannot steer a whole year.
    target = np.where(usable, y, 0.0).reshape(streams, count * hours)
    bound = 5 * np.sqrt((flat_w * target**2).sum(1) / np.maximum(flat_w.sum(1), 1e-9))
    target = np.clip(target, -bound[:, None], bound[:, None])

    total = np.maximum(flat_w.sum(axis=1), 1e-9)[:, None]
    mean = (flat_w[:, None] @ flat_x)[:, 0] / total
    centred = flat_x - mean[:, None]
    spread = np.sqrt((flat_w[:, None] @ centred**2)[:, 0] / total)
    spread = np.where(spread < 1e-9, 1.0, spread)
    z = np.concatenate(
        [np.ones((streams, count * hours, 1)), np.clip(centred / spread[:, None], -8, 8)], axis=2
    )
    weighted = z * flat_w[:, :, None]
    gram = weighted.transpose(0, 2, 1) @ z
    gram += np.diag([1e-6] + [ridge] * features)
    moment = weighted.transpose(0, 2, 1) @ target[:, :, None]
    return Fit(mean, spread, np.linalg.solve(gram, moment)[:, :, 0])
