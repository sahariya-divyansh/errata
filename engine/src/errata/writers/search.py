"""A theory writer with no language model in it.

It combines building blocks into candidate terms and, when it is allowed to look, prefers the
ones that line up with what the current theories get wrong. It is the baseline any language
model has to beat, and it lets the whole experiment run without an API key.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np

from errata.atoms import Atoms
from errata.language import canonical, evaluate
from errata.panel import FloatArray
from errata.theory import Theory
from errata.writers.base import Briefing


@dataclass(frozen=True)
class Idea:
    """A term with the words needed to explain it."""

    term: str
    title: str
    story: str


_SIGNALS: dict[str, str] = {
    "err(1)": "yesterday's miss at this hour",
    "err(2)": "the miss two days ago",
    "err(14)": "the miss two weeks ago",
    "err_eve(1)": "last night's miss",
    "err_day(1)": "yesterday's overall miss",
    "err_day(2)": "the overall miss two days ago",
    "err_avg(3)": "the past three days of misses",
    "err_avg(7)": "the past week of misses",
    "err_avg(28)": "the past month of misses",
    "others(1)": "how wrong other grids were yesterday",
    "fc": "how high today's forecast is",
    "fc_shape": "how peaky today's forecast is",
    "fc_peak": "how high today's peak is forecast to be",
    "fc_change(1)": "the jump from yesterday's forecast",
    "fc_change(7)": "the jump from last week's forecast",
    "load(1)": "how much power was used yesterday",
}
_MOMENTS: dict[str, str] = {
    "weekend": "at weekends",
    "holiday": "on holidays",
    "after_holiday": "the day after a holiday",
    "before_holiday": "the day before a holiday",
    "weekday(0)": "on Mondays",
    "weekday(4)": "on Fridays",
    "weekday(5)": "on Saturdays",
    "hour_sin(1)": "as evening comes on",
    "hour_cos(1)": "around midnight",
    "hour_cos(2)": "in the evening peak",
    "season_sin": "between spring and autumn",
    "season_cos": "between winter and summer",
}


_WEATHER: dict[str, str] = {
    "heat": "how hot it will be",
    "chill": "how cold it will be",
    "sun": "how sunny it will be",
    "humid": "how humid it will be",
    "warming(1)": "how much warmer it is than yesterday",
    "warming(7)": "how much warmer it is than last week",
}


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:]


def all_ideas(*, weather: bool = False) -> list[Idea]:
    """Every term this writer can come up with."""
    ideas = []
    for signal, what in (_SIGNALS | _WEATHER if weather else _SIGNALS).items():
        ideas.append(Idea(signal, _sentence(what), f"Today's miss moves together with {what}."))
        for moment, when in _MOMENTS.items():
            ideas.append(
                Idea(
                    f"{signal} * {moment}",
                    f"{_sentence(what)}, {when}",
                    f"Today's miss depends on {what}, and the link changes {when}.",
                )
            )
        for side, how in (("pos", "only when it is high"), ("neg", "only when it is low")):
            ideas.append(
                Idea(
                    f"{side}({signal})",
                    f"{_sentence(what)}, {how}",
                    f"Today's miss follows {what}, but {how}.",
                )
            )
    for moment, when in _MOMENTS.items():
        ideas.append(Idea(moment, f"Something changes {when}", f"The forecast is off {when}."))
    return ideas


class SearchWriter:
    """Proposes ideas from a fixed vocabulary, with or without looking at past misses."""

    def __init__(self, atoms: Atoms, seed: int) -> None:
        self._atoms = atoms
        self._seed = seed
        self._ideas = all_ideas(weather="heat" in atoms.names)

    @cached_property
    def _values(self) -> FloatArray:
        rows = [evaluate(idea.term, self._atoms).astype(np.float32) for idea in self._ideas]
        return np.stack(rows)

    def propose(self, briefing: Briefing, count: int) -> list[Theory]:
        old = (*briefing.alive, *briefing.dead, *briefing.failed)
        used = {canonical(t) for theory in old for t in theory.terms}
        fresh = [i for i, idea in enumerate(self._ideas) if canonical(idea.term) not in used]
        rng = np.random.default_rng([self._seed, briefing.round])
        if briefing.leftover is None:
            order = [int(i) for i in rng.permutation(fresh)]
        else:
            strength = self._agreement(briefing.leftover, briefing)
            order = sorted(fresh, key=lambda i: -strength[i])
        return [self._write(self._ideas[i]) for i in order[:count]]

    def _agreement(self, leftover: FloatArray, briefing: Briefing) -> FloatArray:
        """How strongly each idea lines up with the leftover error, in both halves of the past.

        Taking the weaker half favours patterns that were there twice over a single fluke.
        """
        days = np.flatnonzero(briefing.visible)
        halves = []
        for part in (days[(days // 21) % 2 == 0], days[(days // 21) % 2 == 1]):
            y = leftover[:, part]
            usable = np.isfinite(y)
            y = np.where(usable, y, 0.0)
            y = y - (y.sum(axis=(1, 2)) / usable.sum(axis=(1, 2)))[:, None, None] * usable
            y /= np.sqrt((y**2).sum(axis=(1, 2)))[:, None, None] + 1e-12
            x = self._values[:, :, part] * usable
            x = x - (x.sum(axis=(2, 3)) / usable.sum(axis=(1, 2)))[:, :, None, None] * usable
            size = np.sqrt((x**2).sum(axis=(2, 3))) + 1e-9
            halves.append(np.einsum("isdh,sdh->is", x, y.astype(np.float32)) / size)
        first, second = halves
        same_way = np.where(first * second > 0, np.minimum(abs(first), abs(second)), 0.0)
        result: FloatArray = (same_way**2).mean(axis=1)
        return result

    @staticmethod
    def _write(idea: Idea) -> Theory:
        return Theory(
            title=idea.title[:80],
            story=idea.story,
            terms=(idea.term,),
            author="search",
            mind_changer="Forecasts made without this theory do better over eight weeks.",
        )
