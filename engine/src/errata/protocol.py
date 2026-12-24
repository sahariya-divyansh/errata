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
    proposals_per_round: int = 8
    exams_per_round: int = 2
    alpha_total: float = 0.10
    """False-lesson budget for the whole run, split evenly over every exam that could be sat."""

    hidden_week_every: int = 3
    """One week in this many is hidden from the writer and used only as the exam."""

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

    @property
    def alpha_per_exam(self) -> float:
        """Significance level each candidate lesson must beat."""
        return self.alpha_total / (self.weeks * self.exams_per_round)

    def digest(self) -> str:
        """Short fingerprint of the rules."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]


DEVELOPMENT = Protocol(name="development-2025", learning_starts=date(2025, 6, 9))
"""Used to choose settings. Its results are never reported as evidence."""

CONFIRMATION = Protocol(name="confirmation-2026", learning_starts=date(2026, 6, 15))
"""The real test. Run once, after the rules above were committed."""

LIVE = Protocol(
    name="live-2027",
    learning_starts=date(2026, 12, 28),
    proposals_per_round=24,
    exams_per_round=3,
)
"""Season 2. Every forecast is sealed before the hour it describes."""

PROTOCOLS = {"development": DEVELOPMENT, "confirmation": CONFIRMATION, "live": LIVE}
