"""The hidden exam: how a lesson earns its place.

A theory's author never sees the exam weeks. Without this step, picking the best of many
theories on data everyone has seen would reward luck and look exactly like learning.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from errata.fitting import fit
from errata.panel import BoolArray, FloatArray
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
    ages: FloatArray
    protocol: Protocol

    @classmethod
    def at(cls, day: int, y: FloatArray, weight: FloatArray, protocol: Protocol) -> Schoolroom:
        """Split the trailing year before ``day``. A week keeps its role for the whole run."""
        index = np.arange(y.shape[1])
        recent = (index >= day - protocol.train_days) & (index < day)
        exam_week = (index // 7) % protocol.hidden_week_every == 0
        return cls(
            y,
            weight,
            recent & ~exam_week,
            recent & exam_week,
            (day - index).astype(np.float64),
            protocol,
        )

    def _daily_loss(self, X: FloatArray, study: BoolArray, test: BoolArray) -> FloatArray:
        model = fit(
            X,
            self.y,
            study,
            self.ages,
            ridge=self.protocol.ridge,
            half_life=self.protocol.half_life_days,
        )
        miss = np.abs(self.y[:, test] - model.predict(X[:, test])) * self.weight[:, None, None]
        usable = np.isfinite(miss)
        total = np.where(usable, miss, 0.0).sum(axis=(0, 2))
        loss: FloatArray = total / np.maximum(usable.sum(axis=(0, 2)), 1)
        return loss

    def practice(self, pool: FloatArray, candidate: FloatArray) -> float:
        """Gain on the visible weeks, studied on one half and tested on the other."""
        index = np.arange(self.y.shape[1])
        half = (index // 7 // self.protocol.hidden_week_every) % 2 == 0
        both = np.concatenate([pool, candidate], axis=-1)
        before = after = 0.0
        for study, test in (
            (self.visible & half, self.visible & ~half),
            (self.visible & ~half, self.visible & half),
        ):
            before += float(self._daily_loss(pool, study, test).sum())
            after += float(self._daily_loss(both, study, test).sum())
        return 1 - after / before

    def sit(self, pool: FloatArray, candidates: Sequence[FloatArray]) -> list[ExamResult]:
        """Mark each candidate, alone beside the current pool, on the hidden weeks."""
        before = self._daily_loss(pool, self.visible, self.hidden)
        results = []
        for candidate in candidates:
            both = np.concatenate([pool, candidate], axis=-1)
            after = self._daily_loss(both, self.visible, self.hidden)
            t, p = weekly_t(before - after, np.flatnonzero(self.hidden) // 7)
            gain = float(1 - after.sum() / before.sum())
            results.append(ExamResult(gain, t, p, p < self.protocol.alpha_per_exam))
        return results
