from __future__ import annotations

import numpy as np

from errata.scoring import LEVELS, crps
from errata.stats import relative_gain, weekly_t


def test_false_alarms_stay_near_the_promised_rate() -> None:
    """Noise that comes in runs, with no real effect, should rarely look significant."""
    rng = np.random.default_rng(0)
    exam_weeks = np.arange(0, 51, 3)  # the exam uses one week in three
    days = (exam_weeks[:, None] * 7 + np.arange(7)).ravel()
    for level, ceiling in ((0.05, 0.07), (0.01, 0.017)):
        hits = 0
        for _ in range(3000):
            noise = np.convolve(rng.standard_normal(370), np.ones(5) / 5, mode="valid")
            hits += weekly_t(noise[days], days // 7)[1] < level
        assert hits / 3000 < ceiling


def test_a_real_effect_is_found() -> None:
    days = np.arange(120)
    assert weekly_t(np.random.default_rng(0).normal(0.5, 1, 120), days // 7)[1] < 0.001


def test_gain_and_range() -> None:
    rng = np.random.default_rng(0)
    theirs = rng.uniform(0.8, 1.2, (4, 182))
    gain = relative_gain(theirs * 0.9, theirs, samples=500, seed=1)
    assert np.isclose(gain.value, 0.1)
    assert np.isclose(gain.low, 0.1) and np.isclose(gain.high, 0.1)
    assert relative_gain(theirs, theirs, samples=500, seed=1).value == 0


def test_crps_rewards_an_honest_range() -> None:
    truth = np.random.default_rng(0).standard_normal((1, 4000, 1))
    right = np.quantile(truth, LEVELS)[None, None]
    honest = crps(truth, right).mean()
    assert honest < crps(truth, right * 0.2).mean()
    assert honest < crps(truth, right * 5).mean()
