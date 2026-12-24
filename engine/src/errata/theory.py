"""Theories, and the ones every contestant is born with."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from errata.language import canonical

Author = Literal["founder", "search", "network", "model"]


class Theory(BaseModel):
    """A claim about where the official forecast goes wrong, written as runnable code."""

    model_config = ConfigDict(frozen=True)

    title: str = Field(min_length=3, max_length=80)
    story: str = Field(max_length=400)
    """Why this might be true, in plain words."""

    terms: tuple[str, ...] = Field(min_length=1, max_length=6)
    author: Author
    mind_changer: str = Field(max_length=240)
    """What would show the theory is wrong."""

    @property
    def id(self) -> str:
        """Derived from the code alone, so a reworded copy is still the same theory."""
        code = "\n".join(sorted(canonical(t) for t in self.terms))
        return hashlib.sha256(code.encode()).hexdigest()[:10]


FOUNDERS: tuple[Theory, ...] = (
    Theory(
        title="Yesterday's miss carries over",
        story="An operator that guessed too low yesterday often guesses too low again today.",
        terms=("err(1)", "err_day(1)"),
        author="founder",
        mind_changer="Misses on neighbouring days stop pointing the same way.",
    ),
    Theory(
        title="The same weekday repeats itself",
        story="Whatever caused a miss last Tuesday is likely to be there again this Tuesday.",
        terms=("err(7)",),
        author="founder",
        mind_changer="Last week's miss says nothing about this week's.",
    ),
    Theory(
        title="Some hours are always misjudged",
        story="Each grid has parts of the day its forecast handles badly.",
        terms=("hour_sin(1)", "hour_cos(1)", "hour_sin(2)", "hour_cos(2)"),
        author="founder",
        mind_changer="The average miss becomes the same at every hour.",
    ),
    Theory(
        title="Weekends are different",
        story="Offices close and homes fill up, and forecasts adjust too much or too little.",
        terms=("weekend",),
        author="founder",
        mind_changer="Weekend misses look just like weekday misses.",
    ),
)
