"""A theory writer that is a language model.

The model gets a masked briefing: grids have code names, dates become day numbers, and exam
weeks are missing. It returns theories as data. It never runs anything, never sees an exam
score, and cannot spend more than the budget it is given.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import anthropic
import numpy as np
from pydantic import BaseModel, Field, ValidationError

from errata.atoms import Atoms
from errata.language import MAX_LENGTH, TheoryError, evaluate
from errata.panel import FloatArray
from errata.theory import Theory
from errata.writers.base import Briefing

MODEL = "claude-opus-5-6"
MAX_TOKENS = 12_000
_PRICE_IN, _PRICE_OUT = 4.00 / 1e6, 20.00 / 1e6  # USD per token, December 2026
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class BudgetError(RuntimeError):
    """The next call could cost more than what is left."""


@dataclass
class Budget:
    """A spending cap enforced before each call, in code, where a model cannot argue with it."""

    limit_usd: float
    spent_usd: float = 0.0

    def reserve(self, prompt_characters: int) -> None:
        """Refuse a call whose worst case does not fit. Two characters a token is pessimistic."""
        worst = prompt_characters / 2 * _PRICE_IN + MAX_TOKENS * _PRICE_OUT
        if self.spent_usd + worst > self.limit_usd:
            raise BudgetError(
                f"${self.spent_usd:.2f} of ${self.limit_usd:.2f} spent; "
                f"the next call could cost ${worst:.2f}"
            )

    def record(self, input_tokens: int, output_tokens: int) -> None:
        self.spent_usd += input_tokens * _PRICE_IN + output_tokens * _PRICE_OUT


class _Draft(BaseModel):
    title: str = Field(description="At most 80 characters, plain words, no jargon")
    story: str = Field(description="Why this could be true, in one or two plain sentences")
    terms: list[str] = Field(description="One to three expressions in the theory language")
    mind_changer: str = Field(description="What you would see if this theory were wrong")


class _Drafts(BaseModel):
    theories: list[_Draft]


def _instructions(names: dict[str, int]) -> str:
    weather = (
        """
- heat, chill: tens of degrees Celsius above or below 18. warming(n): tens of degrees warmer
  than n days ago. sun: sunshine, 1 is bright. humid: dew point, 0 is muggy. All of these are
  yesterday's forecasts for this hour."""
        if "heat" in names
        else ""
    )
    atoms = ", ".join(f"{n}(n)" if arity else n for n, arity in sorted(names.items()))
    return f"""\
You study why official day-ahead electricity demand forecasts are wrong. Each morning you
know the operator's forecast for today and everything up to yesterday midnight. You write
small theories that predict today's miss (actual minus forecast) from noon to midnight.

A theory is one to three terms. Each term is one expression, at most {MAX_LENGTH} characters,
built from these atoms: {atoms}.
- err(n): the miss at this hour n days ago. err_day(n): that whole day's average miss.
  err_eve(n): that evening's average miss. err_avg(n): average miss at this hour over n days.
- others(n): how wrong the other grids were n days ago. load(n): demand n days ago.
- fc: today's official forecast. fc_shape: its distance from the daily average.
  fc_peak: today's highest forecast hour. fc_change(n): today's forecast minus n days ago.
- hour_sin(n), hour_cos(n): n waves per day. season_sin, season_cos: one wave per year.
- weekday(n): 1 on that weekday, Monday is 0. weekend, holiday, before_holiday,
  after_holiday: 1 or 0.{weather}
Combine them with + - * > >= < <= and abs, pos, neg, tanh, min(a, b), max(a, b),
where(test, a, b). n is a whole number, up to 28 for lags. Nothing else is allowed.

A regression sets the size and sign of every term for each grid separately every week, so do
not write coefficients. A theory is kept only if it lowers the error on hidden weeks when
added to the theories already alive. Most fail. Prefer patterns with a physical or human
cause that would hold next month, and say something the living theories do not already say."""


@dataclass
class ModelWriter:
    """Asks Claude for theories."""

    budget: Budget
    client: anthropic.Anthropic = field(default_factory=anthropic.Anthropic)

    def propose(self, briefing: Briefing, count: int) -> list[Theory]:
        system = _instructions(briefing.atoms.names)
        prompt = f"{brief(briefing)}\n\nWrite {count} new theories, your best first."
        self.budget.reserve(len(system) + len(prompt))
        try:
            response = self.client.beta.messages.parse(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=_Drafts,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (ValidationError, json.JSONDecodeError):
            # Cut off or malformed. Usage is unknown, so charge the worst case.
            self.budget.record(len(system) + len(prompt), MAX_TOKENS)
            return []
        self.budget.record(response.usage.input_tokens, response.usage.output_tokens)
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            return []
        return [
            t for d in response.parsed_output.theories[:count] if (t := _accept(d, briefing.atoms))
        ]


def _accept(draft: _Draft, atoms: Atoms) -> Theory | None:
    """Turn a draft into a theory, or drop it if it is not one."""
    try:
        for term in draft.terms:
            evaluate(term, atoms)
        return Theory(
            title=draft.title[:80],
            story=draft.story[:400],
            terms=tuple(draft.terms),
            author="model",
            mind_changer=draft.mind_changer[:240],
        )
    except (TheoryError, ValidationError):
        return None


def brief(briefing: Briefing) -> str:
    """The masked briefing as JSON."""
    facts: dict[str, object] = {
        "round": briefing.round,
        "alive": [{"title": t.title, "terms": t.terms} for t in briefing.alive],
        "stopped_working": [{"title": t.title, "terms": t.terms} for t in briefing.dead],
    }
    if briefing.leftover is not None:
        facts["what_you_still_get_wrong"] = _leftovers(briefing, briefing.leftover)
    return json.dumps(facts, ensure_ascii=False)


def _leftovers(briefing: Briefing, leftover: FloatArray) -> dict[str, object]:
    """Average unexplained miss, in thousandths of a normal hour, over visible days only."""
    days = np.flatnonzero(briefing.visible)
    panel = briefing.atoms.panel
    weekday = np.array([panel.day_at(int(d)).weekday() for d in days])
    y = leftover[:, days] * 1000
    first_hour = briefing.atoms.window.start + 1

    def mean(values: FloatArray, axis: tuple[int, ...]) -> list[float]:
        usable = np.isfinite(values)
        total = np.where(usable, values, 0.0).sum(axis=axis)
        return [
            round(float(v), 1) for v in np.atleast_1d(total / np.maximum(usable.sum(axis=axis), 1))
        ]

    size = np.nan_to_num(np.nanmean(np.abs(y), axis=(1, 2)))
    worst = np.argsort(-size)[:8]
    fourths = np.array_split(np.arange(len(days)), 4)
    return {
        "unit": "thousandths of a normal hour's demand, positive means demand beat the forecast",
        "by_hour": dict(zip(range(first_hour, 25), mean(y, (0, 1)), strict=True)),
        "by_weekday": {
            name: mean(y[:, weekday == i], (0, 1, 2))[0]
            for i, name in enumerate(_WEEKDAYS)
            if (weekday == i).any()
        },
        "hardest_grids": {
            f"grid {int(row):02d}": {
                "typical_miss": round(float(size[row]), 1),
                "by_hour": mean(y[row], (0,)),
                "oldest_to_newest": [mean(y[row][part], (0, 1)) for part in fourths],
            }
            for row in worst
        },
    }
