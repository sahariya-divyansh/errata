"""The pass and fail lines, applied by code so that nobody can argue with the result."""

from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel

from errata.contestants import Name
from errata.replay import Replay
from errata.stats import Gain

Status = Literal["pass", "fail", "unproven"]
SURVIVAL_DAYS = 30
MIN_LESSONS = 5


class Check(BaseModel):
    question: str
    rule: str
    answer: str
    status: Status
    value: float | None = None
    low: float | None = None
    high: float | None = None


class Verdict(BaseModel):
    status: Status
    headline: str
    checks: list[Check]
    detectable: float
    """Smallest true gain over the Twin this run could reliably have noticed."""


def judge(replay: Replay) -> Verdict:
    """Apply the protocol's rules to a finished run."""
    p = replay.protocol
    twin = replay.gain("mind", "twin")
    if twin.value >= p.min_gain_over_twin and twin.low > 0:
        status: Status = "pass"
    elif twin.high < p.futility_gain:
        status = "fail"
    else:
        status = "unproven"
    checks = [
        _check(
            "Does it beat the copy that cannot learn?",
            f"At least {p.min_gain_over_twin:.0%} better, with the 95% range above zero. "
            f"Fails if the top of the range is under {p.futility_gain:.0%}.",
            twin,
            status,
        ),
        _versus(replay, "rule", "Does it beat a standard method with no theories?"),
        _versus(replay, "blind", "Does it matter that it sees its own mistakes?"),
        _versus(replay, "official", "Does it beat the official forecast?"),
        _growing(replay),
        _survival(replay),
    ]
    if all(c.status == "pass" for c in checks):
        overall: Status = "pass"
    elif any(c.status == "fail" for c in checks):
        overall = "fail"
    else:
        overall = "unproven"
    headline = {
        "pass": "It is learning",
        "fail": "Not learning enough yet",
        "unproven": "Not proven yet",
    }[overall]
    return Verdict(status=overall, headline=headline, checks=checks, detectable=twin.detectable)


def _check(question: str, rule: str, gain: Gain, status: Status) -> Check:
    side = "better" if gain.value >= 0 else "worse"
    return Check(
        question=question,
        rule=rule,
        answer=f"{abs(gain.value):.1%} {side}",
        status=status,
        value=gain.value,
        low=gain.low,
        high=gain.high,
    )


def _versus(replay: Replay, other: Name, question: str) -> Check:
    gain = replay.gain("mind", other)
    status: Status = "pass" if gain.low > 0 else "fail" if gain.value <= 0 else "unproven"
    return _check(question, "Better, with the 95% range above zero.", gain, status)


def _growing(replay: Replay) -> Check:
    half = replay.protocol.weeks // 2
    early = replay.gain("mind", "twin", slice(0, half)).value
    late = replay.gain("mind", "twin", slice(half, 2 * half)).value
    return Check(
        question="Is the lead over the Twin growing?",
        rule="The second half of the run shows a bigger lead than the first.",
        answer=f"{early:+.1%} in the first half, {late:+.1%} in the second",
        status="pass" if late > max(early, 0) else "fail",
        value=late - early,
    )


def _survival(replay: Replay) -> Check:
    run = replay.runs["mind"]
    first = replay.start
    y = replay.panel.demand - replay.panel.forecast
    y = y[:, first:, replay.protocol.first_hour - 1 :]
    scale = np.nanmean(replay.panel.demand[:, : replay.protocol.reference_days], axis=(1, 2))
    y = y / scale[:, None, None]
    helped = judged = 0
    for member in (*run.alive, *run.dead):
        if member.exam is None:
            continue
        begin = member.born - first
        days = slice(begin, begin + SURVIVAL_DAYS)
        push = member.push[:, first:][:, days]
        if push.shape[1] < SURVIVAL_DAYS or np.isnan(push).any():
            continue
        miss = y[:, days] - run.correction[:, days]
        harm = np.nanmean((np.abs(miss) - np.abs(miss + push)) / replay.unit[:, None, None])
        judged += 1
        helped += bool(harm < 0)
    share = helped / judged if judged else 0.0
    enough = judged >= MIN_LESSONS
    status: Status = (
        "unproven" if not enough or 0.5 <= share < 0.6 else "pass" if share >= 0.6 else "fail"
    )
    return Check(
        question="Do lessons keep working after they are learned?",
        rule=f"At least 60% still help over the next {SURVIVAL_DAYS} unseen days, "
        f"judged on {MIN_LESSONS} lessons or more.",
        answer=f"{helped} of {judged} so far" if judged else "No lesson is old enough yet",
        status=status,
        value=share if judged else None,
    )
