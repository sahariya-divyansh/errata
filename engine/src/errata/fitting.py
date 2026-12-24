"""Weekly refit: one weighted ridge regression per grid, all grids at once."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from errata.panel import BoolArray, FloatArray, IntArray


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
    target = _clipped(np.where(usable, y, 0.0).reshape(streams, count * hours), flat_w)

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


class Bench:
    """Tries many additions to one set of features without refitting that set each time.

    ``Bench(X, ...).miss(extra)`` equals fitting ``X`` and ``extra`` together with :func:`fit` and
    returning what is left on the test days. It is several times faster, because everything that
    does not depend on ``extra`` is worked out once.
    """

    def __init__(
        self,
        X: FloatArray,
        y: FloatArray,
        study: BoolArray,
        test: IntArray,
        ages: FloatArray,
        *,
        ridge: float,
        half_life: float,
    ) -> None:
        self._study, self._test, self._ridge = np.flatnonzero(study), test, ridge
        streams, _, hours, _ = X.shape
        self._streams = streams
        target = y[:, self._study]
        usable = np.isfinite(target)
        weight = usable * np.exp2(-ages[self._study] / half_life)[None, :, None]
        self._weight = weight.reshape(streams, -1)
        self._total = np.maximum(self._weight.sum(axis=1), 1e-9)[:, None]
        self._goal = _clipped(np.where(usable, target, 0.0).reshape(streams, -1), self._weight)
        self._truth = y[:, test].reshape(streams, -1)
        self._shape = (streams, len(test), hours)
        ones = np.ones((streams, self._goal.shape[1], 1))
        inside, outside = self._standardise(X)
        self._inside = np.concatenate([ones, inside], axis=2)
        self._outside = np.concatenate([np.ones((streams, self._truth.shape[1], 1)), outside], 2)
        self._heavy = (self._inside * self._weight[:, :, None]).transpose(0, 2, 1)
        self._gram = self._heavy @ self._inside
        self._moment = self._heavy @ self._goal[:, :, None]

    def _standardise(self, X: FloatArray) -> tuple[FloatArray, FloatArray]:
        features = X.shape[3]
        inside = X[:, self._study].reshape(self._streams, -1, features)
        mean = (self._weight[:, None] @ inside)[:, 0] / self._total
        inside = inside - mean[:, None]
        spread = np.sqrt((self._weight[:, None] @ inside**2)[:, 0] / self._total)
        spread = np.where(spread < 1e-9, 1.0, spread)[:, None]
        outside = X[:, self._test].reshape(self._streams, -1, features) - mean[:, None]
        return np.clip(inside / spread, -8, 8), np.clip(outside / spread, -8, 8)

    def miss(self, extra: FloatArray | None = None) -> FloatArray:
        """What is left on the test days, ``streams x test days x hours``."""
        gram, moment, outside = self._gram, self._moment, self._outside
        if extra is not None:
            new, new_outside = self._standardise(extra)
            heavy = (new * self._weight[:, :, None]).transpose(0, 2, 1)
            cross = self._heavy @ new
            gram = np.block([[gram, cross], [cross.transpose(0, 2, 1), heavy @ new]])
            moment = np.concatenate([moment, heavy @ self._goal[:, :, None]], axis=1)
            outside = np.concatenate([outside, new_outside], axis=2)
        gram = gram + np.diag([1e-6] + [self._ridge] * (gram.shape[1] - 1))
        beta = np.linalg.solve(gram, moment)
        result: FloatArray = (self._truth - (outside @ beta)[:, :, 0]).reshape(self._shape)
        return result


def _clipped(target: FloatArray, weight: FloatArray) -> FloatArray:
    """Limit each grid's rarest misses, so that one bad meter cannot steer a whole year."""
    bound = 5 * np.sqrt((weight * target**2).sum(1) / np.maximum(weight.sum(1), 1e-9))
    result: FloatArray = np.clip(target, -bound[:, None], bound[:, None])
    return result
