"""The contestants.

The Twin and the blind writer each differ from the Mind in exactly one way, so a gap to either
has exactly one cause. The other two show what simpler tools achieve.

=========  ==========================================================================
official   The operator's own forecast, with a range drawn from its past misses.
rule       A standard regression on recent misses. No theories, nothing is ever added.
twin       Born with the founding theories. Refits every week. Never writes a new one.
mind       The same, and it writes new theories from its mistakes.
blind      Writes just as many theories as the Mind, without being shown its mistakes.
=========  ==========================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from errata.atoms import Atoms
from errata.exam import ExamResult, Schoolroom
from errata.fitting import fit
from errata.language import TheoryError, evaluate
from errata.panel import FloatArray
from errata.protocol import Protocol
from errata.stats import weekly_t
from errata.theory import FOUNDERS, Theory
from errata.writers.base import Briefing, Writer

Name = Literal["official", "rule", "twin", "mind", "blind"]
NAMES: tuple[Name, ...] = ("official", "rule", "twin", "mind", "blind")

RULE_TERMS: tuple[str, ...] = (
    "err(1)",
    "err(2)",
    "err(7)",
    "err_avg(7)",
    "err_avg(28)",
    "err_day(1)",
    "err_eve(1)",
    "fc",
    "fc_shape",
    "fc_change(1)",
    "hour_sin(1)",
    "hour_cos(1)",
    "hour_sin(2)",
    "hour_cos(2)",
)
"""What a careful analyst would put in a standard error-correction model on day one."""

RULE_WEATHER_TERMS: tuple[str, ...] = ("heat", "chill", "sun", "warming(1)")
"""Added when there is weather, so that the Mind gets no head start on common knowledge."""


@dataclass
class Member:
    """A theory inside one contestant's head, with its life story."""

    theory: Theory
    born: int
    exam: ExamResult | None = None
    died: int | None = None
    values: FloatArray = field(repr=False, default_factory=lambda: np.empty(0))
    push: FloatArray = field(repr=False, default_factory=lambda: np.empty(0))
    """What it added to each forecast. ``NaN`` on days it was not alive."""


@dataclass(frozen=True)
class Attempt:
    """One exam sitting, passed or not. Failures are part of the public record."""

    day: int
    theory: Theory
    result: ExamResult


class Contestant:
    """Forecasts a week at a time using only what was known when the week began."""

    def __init__(
        self,
        name: Name,
        atoms: Atoms,
        protocol: Protocol,
        writer: Writer | None = None,
        pool: list[tuple[Theory, int]] | None = None,
        failed: list[tuple[Theory, int]] | None = None,
    ) -> None:
        self.name = name
        self.protocol = protocol
        self.writer = writer
        self.atoms = atoms
        self.y = atoms.error[:, :, atoms.window]
        self.correction: FloatArray = np.full(self.y.shape, np.nan)
        self.alive: list[Member] = []
        self.dead: list[Member] = []
        self.attempts: list[Attempt] = []
        self._failed = list(failed or [])
        self.rejected: list[str] = []
        usual = np.nanmean(np.abs(self.y[:, : protocol.reference_days]), axis=(1, 2))
        self._weight = 1 / usual
        if name in ("twin", "mind", "blind"):
            for theory, born in pool or [(theory, 0) for theory in FOUNDERS]:
                self.alive.append(self._member(theory, born))
        elif name == "rule":
            terms = RULE_TERMS + (RULE_WEATHER_TERMS if "heat" in atoms.names else ())
            self._rule = np.stack([evaluate(t, atoms) for t in terms], axis=-1)

    # The weekly cycle.

    def forecast_week(self, start: int) -> None:
        """Refit on everything before ``start``, then commit to the next seven days."""
        week = slice(start, min(start + 7, self.y.shape[1]))
        if self.name == "official":
            self.correction[:, week] = 0.0
            return
        X = self._rule if self.name == "rule" else self._pool()
        index = np.arange(self.y.shape[1])
        model = fit(
            X,
            self.y,
            (index >= start - self.protocol.train_days) & (index < start),
            (start - index).astype(np.float64),
            ridge=self.protocol.ridge,
            half_life=self.protocol.half_life_days,
        )
        self.correction[:, week] = model.predict(X[:, week])
        if self.alive:
            parts, column = model.parts(X[:, week]), 0
            for member in self.alive:
                width = member.values.shape[-1]
                member.push[:, week] = parts[..., column : column + width].sum(axis=-1)
                column += width

    def learn(self, start: int, round_number: int) -> None:
        """Drop theories that have stopped helping, then try to earn new ones."""
        if self.writer is None:
            return
        self._retire(start)
        room = Schoolroom.at(start, self.y, self._weight, self.protocol)
        pool = self._pool()
        leftover = None
        if self.name == "mind":
            model = fit(
                pool,
                self.y,
                room.visible,
                room.ages,
                ridge=self.protocol.ridge,
                half_life=self.protocol.half_life_days,
            )
            leftover = np.where(room.visible[None, :, None], self.y - model.predict(pool), np.nan)
        briefing = Briefing(
            round=round_number,
            atoms=self.atoms,
            visible=room.visible,
            leftover=leftover,
            alive=[m.theory for m in self.alive],
            dead=[m.theory for m in self.dead],
            failed=self._recent_failures(start),
        )
        candidates = self._admissible(
            self.writer.propose(briefing, self.protocol.proposals_per_round), start
        )
        if self.name == "mind":
            gains = room.practice(pool, [m.values for m in candidates])
            order = sorted(range(len(candidates)), key=lambda i: -gains[i])
            candidates = [candidates[i] for i in order]
        candidates = candidates[: self.protocol.exams_per_round]
        first = True
        for _ in range(self.protocol.lessons_per_round):
            if not candidates or len(self.alive) >= self.protocol.max_theories:
                break
            results = room.sit(self._pool(), [m.values for m in candidates])
            if first:
                self.attempts += [
                    Attempt(start, m.theory, r) for m, r in zip(candidates, results, strict=True)
                ]
                self._failed += [
                    (m.theory, start)
                    for m, r in zip(candidates, results, strict=True)
                    if not r.passed
                ]
                first = False
            passed = [(r, m) for r, m in zip(results, candidates, strict=True) if r.passed]
            if not passed:
                break
            # Take the best, then ask the others again: two passes may be one lesson twice.
            result, best = max(passed, key=lambda pair: pair[0].t)
            best.exam = result
            self.alive.append(best)
            candidates = [m for _, m in passed if m is not best]

    def _recent_failures(self, day: int) -> list[Theory]:
        """Failed ideas are left alone for a while. The world may change its mind later."""
        since = day - self.protocol.retry_after_days
        return [theory for theory, when in self._failed if when > since]

    def _retire(self, start: int) -> None:
        window = slice(start - self.protocol.retire_after_days, start)
        scale = self._weight[:, None, None]
        for member in list(self.alive):
            push = member.push[:, window]
            if start - member.born < self.protocol.retire_after_days or np.isnan(push).any():
                continue
            miss = self.y[:, window] - self.correction[:, window]
            harm = (np.abs(miss) - np.abs(miss + push)) * scale
            t, _ = weekly_t(np.nanmean(harm, axis=(0, 2)), np.arange(window.start, start) // 7)
            if t > self.protocol.retire_t and len(self.alive) > 1:
                member.died = start
                self.alive.remove(member)
                self.dead.append(member)

    def _admissible(self, theories: list[Theory], day: int) -> list[Member]:
        known = {m.theory.id for m in (*self.alive, *self.dead)}
        members = []
        for theory in theories:
            if theory.id in known:
                continue
            known.add(theory.id)
            try:
                members.append(self._member(theory, born=day))
            except TheoryError as error:
                self.rejected.append(f"{theory.title}: {error}")
        return members

    def _member(self, theory: Theory, born: int) -> Member:
        values = np.stack([evaluate(t, self.atoms) for t in theory.terms], axis=-1)
        return Member(theory, born, values=values, push=np.full(self.y.shape, np.nan))

    def _pool(self) -> FloatArray:
        return np.concatenate([m.values for m in self.alive], axis=-1)
