from __future__ import annotations

import numpy as np

from errata.fitting import Bench, fit


def test_the_shortcut_gives_the_same_answer_as_a_full_fit() -> None:
    rng = np.random.default_rng(0)
    X = rng.standard_normal((4, 120, 12, 5))
    X[..., 2] *= 40
    extra = rng.standard_normal((4, 120, 12, 3)) + 0.3 * X[..., :3]
    y = 0.4 * X[..., 0] - 0.2 * extra[..., 1] + rng.standard_normal((4, 120, 12))
    y[rng.random(y.shape) < 0.05] = np.nan
    y[1, 7] = 90.0  # one broken meter
    study = np.arange(120) < 80
    test = np.arange(85, 110)
    ages = 80.0 - np.arange(120)
    options = {"ridge": 30.0, "half_life": 60.0}

    bench = Bench(X, y, study, test, ages, **options)
    for added in (None, extra):
        both = X if added is None else np.concatenate([X, added], axis=-1)
        slow = y[:, test] - fit(both, y, study, ages, **options).predict(both[:, test])
        np.testing.assert_allclose(bench.miss(added), slow, atol=1e-9)


def test_weights_and_a_known_answer() -> None:
    """With almost no shrinkage the fit recovers the slope it was given."""
    x = np.random.default_rng(1).standard_normal((2, 200, 12, 1))
    y = 3 + 2 * x[..., 0]
    days = np.ones(200, dtype=bool)
    model = fit(x, y, days, np.zeros(200), ridge=1e-6, half_life=100)
    np.testing.assert_allclose(model.predict(x), y, atol=1e-5)
