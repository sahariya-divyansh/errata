"""The hidden exam: how a lesson earns its place.

A theory's author never sees the exam weeks. Without this step, picking the best of many
theories on data everyone has seen would reward luck and look exactly like learning.

The exam works the way a theory will be used. It walks through the past year in steps. At each
step the models are fitted on what came before, and marked on what came after. An earlier
version studied the whole year at once, and seasonal theories failed it: one about cold evenings
was judged on last winter by a model that had mostly studied this summer.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from errata.fitting import fit
from errata.panel import BoolArray, FloatArray, IntArray
from errata.protocol import Protocol
from errata.stats import weekly_t


@dataclass(frozen=True)
class ExamResult:
    gain: float
    """Relative drop in error on the hidden weeks."""

    t: float
    p: float
    passed: bool


@dataclass(frozen=True)
class Schoolroom:
    """One round's data, already split into what may be studied and what is the exam."""

    y: FloatArray
    weight: FloatArray  # per stream, turns losses on different grids into the same unit
    visible: BoolArray
    hidden: BoolArray
    day: int
    protocol: Protocol

    @classmethod
    def at(cls, day: int, y: FloatArray, weight: FloatArray, protocol: Protocol) -> Schoolroom:
        """Split the trailing year before ``day``. A week keeps its role for the whole run."""
        index = np.arange(y.shape[1])
        recent = (index >= day - protocol.train_days) & (index < day)
        exam_week = (index // 7) % protocol.hidden_week_every == 0
        return cls(y, weight, recent & ~exam_week, recent & exam_week, day, protocol)

    @property
    def ages(self) -> FloatArray:
        return (self.day - np.arange(self.y.shape[1])).astype(np.float64)

    def practice(self, pool: FloatArray, candidates: Sequence[FloatArray]) -> list[float]:
        """Gain of each candidate on the visible weeks, studying visible weeks only."""
        index = np.arange(self.y.shape[1])
        open_weeks = (index // 7) % self.protocol.hidden_week_every != 0
        before, _ = self._walk(pool, open_weeks, self.visible, steps=3)
        gains = []
        for candidate in candidates:
            both = np.concatenate([pool, candidate], axis=-1)
            after, _ = self._walk(both, open_weeks, self.visible, steps=3)
            gains.append(float(1 - after.sum() / before.sum()))
        return gains

    def sit(self, pool: FloatArray, candidates: Sequence[FloatArray]) -> list[ExamResult]:
        """Mark each candidate, alone beside the current pool, on the hidden weeks.

        Fitting may use earlier hidden weeks too. Nothing leaks: the author only ever learns
        whether the theory passed.
        """
        everything = np.ones(self.y.shape[1], dtype=bool)
        before, days = self._walk(pool, everything, self.hidden, steps=6)
        results = []
        for candidate in candidates:
            both = np.concatenate([pool, candidate], axis=-1)
            after, _ = self._walk(both, everything, self.hidden, steps=6)
            t, p = weekly_t(before - after, days // 7)
            gain = float(1 - after.sum() / before.sum())
            results.append(ExamResult(gain, t, p, p < self.protocol.alpha_per_exam))
        return results

    def _walk(
        self, X: FloatArray, study: BoolArray, test: BoolArray, steps: int
    ) -> tuple[FloatArray, IntArray]:
        """Daily loss on the test days, each forecast from a fit on earlier days only."""
        p = self.protocol
        index = np.arange(self.y.shape[1])
        edges = np.linspace(self.day - p.train_days, self.day, steps + 1).astype(int)
        losses, days = [], []
        for start, stop in pairwise(edges):
            ahead = np.flatnonzero(test[max(start, 0) : stop]) + max(start, 0)
            before = study & (index < start) & (index >= start - p.train_days)
            if len(ahead) == 0 or before.sum() < p.train_days // 5:
                continue
            model = fit(
                X,
                self.y,
                before,
                (start - index).astype(np.float64),
                ridge=p.ridge,
                half_life=p.half_life_days,
            )
            miss = np.abs(self.y[:, ahead] - model.predict(X[:, ahead]))
            miss = miss * self.weight[:, None, None]
            usable = np.isfinite(miss)
            total = np.where(usable, miss, 0.0).sum(axis=(0, 2))
            losses.append(total / np.maximum(usable.sum(axis=(0, 2)), 1))
            days.append(ahead)
        return np.concatenate(losses), np.concatenate(days)
