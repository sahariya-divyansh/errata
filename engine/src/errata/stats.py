"""The statistics that stand between a lucky streak and a claim."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

from errata.panel import FloatArray, IntArray


def weekly_t(difference: FloatArray, week: IntArray) -> tuple[float, float]:
    """One-sided test that the mean difference is above zero, with one vote per week.

    Good and bad days come in runs, and treating them as independent makes luck look like
    skill. Weeks are far closer to independent, so each week counts once. Returns ``(t, p)``.
    """
    known = np.isfinite(difference)
    names, member = np.unique(week[known], return_inverse=True)
    n = len(names)
    if n < 5:
        return 0.0, 1.0
    votes = np.bincount(member, weights=difference[known]) / np.bincount(member)
    spread = float(votes.std(ddof=1))
    if spread < 1e-12:
        return 0.0, 1.0
    t = float(votes.mean()) / (spread / np.sqrt(n))
    return t, float(stats.t.sf(t, df=n - 1))


@dataclass(frozen=True)
class Gain:
    """How much lower one contestant's score is than another's, with a 95% range."""

    value: float
    low: float
    high: float

    @property
    def detectable(self) -> float:
        """Smallest true gain this test would notice four times out of five."""
        return 2.8 * (self.high - self.low) / (2 * 1.96)


def relative_gain(
    ours: FloatArray, theirs: FloatArray, *, samples: int, seed: int, block: int = 7
) -> Gain:
    """Gain of ``ours`` over ``theirs`` with a bootstrap that resamples whole weeks.

    Args:
        ours: Scaled daily losses, ``streams x days``. All grids share weather and holidays,
            so a day is one observation however many grids it covers.
        theirs: Same shape.
        samples: Bootstrap resamples.
        seed: Fixed so that a published range can be reproduced exactly.
        block: Days per block.
    """
    both = np.isfinite(ours) & np.isfinite(theirs)
    a = np.where(both, ours, 0.0).sum(axis=0)
    b = np.where(both, theirs, 0.0).sum(axis=0)
    weeks = len(a) // block
    a = a[: weeks * block].reshape(weeks, block).sum(axis=1)
    b = b[: weeks * block].reshape(weeks, block).sum(axis=1)
    pick = np.random.default_rng(seed).integers(0, weeks, size=(samples, weeks))
    draws = 1 - a[pick].sum(axis=1) / b[pick].sum(axis=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return Gain(float(1 - a.sum() / b.sum()), float(low), float(high))
