"""The rules of the test, in one frozen object.

Every number that could change a verdict lives here and nowhere else. The protocol is hashed
into each result file, so a result can always be traced to the exact rules that produced it.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class Protocol(BaseModel):
    """Settings shared by every contestant, plus the pass and fail lines."""

    model_config = ConfigDict(frozen=True)

    name: str
    learning_starts: date
    weeks: int = 26
    burn_in_weeks: int = 8
    """All contestants run with identical theories here, only to calibrate their ranges."""

    first_hour: int = 13
    """First local hour predicted. Forecasts are issued in the morning, for noon to midnight."""

    # Fitting. Identical for the Mind and its Twin.
    reference_days: int = 366
    """First days of the panel, used only to put big and small grids on one scale."""

    train_days: int = 365
    half_life_days: float = 180.0
    ridge: float = 30.0
    calibration_days: int = 56

    # Learning. Only the Mind and the Blind writer use these.
    proposals_per_round: int = 24
    exams_per_round: int = 6
    lessons_per_round: int = 3
    pass_mark: float = 0.05
    """A lesson passes if luck alone would do as well less often than this.

    An earlier version split a tiny budget over the whole season and let almost nothing in.
    That guards against ever being wrong, which is not the aim: a useless lesson costs little,
    because the weekly fit shrinks it and eight poor weeks remove it. What must never be fooled
    is the verdict, and the verdict does not depend on this number.
    """

    hidden_week_every: int = 2
    """One week in this many is hidden from the writer and used only as the exam."""

    retry_after_days: int = 84
    """How long a failed idea is left alone before it may be asked again."""

    retire_after_days: int = 56
    retire_t: float = 2.0
    max_theories: int = 24

    # The verdict, written down before the test is run.
    min_gain_over_twin: float = 0.05
    futility_gain: float = 0.03
    bootstrap_samples: int = 10_000
    seed: int = 20261224

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.learning_starts.weekday() != 0:
            raise ValueError("learning_starts must be a Monday, because refits are weekly")
        if self.exams_per_round > self.proposals_per_round:
            raise ValueError("a round cannot sit more exams than it has proposals")
        return self

    def digest(self) -> str:
        """Short fingerprint of the rules."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]


DEVELOPMENT = Protocol(name="practice-2025", learning_starts=date(2025, 6, 9))
"""Used to choose settings. Its results are never reported as evidence."""

PRACTICE = {
    "2025": DEVELOPMENT,
    "2026": Protocol(name="practice-2026", learning_starts=date(2026, 6, 15)),
}
"""Two windows, so that settings are not chosen for one lucky period. Season 1 used the second
one as its test, so it cannot serve as evidence again."""

LIVE = Protocol(name="live-2027", learning_starts=date(2026, 12, 28))
"""Season 2. Every forecast is sealed before the hour it describes.

Season 1 was a replay under older rules. Its rules and result are in the record, and the code
that produced it is at commit 90ab11b.
"""
