"""Does the test itself work? These matter more than any result it produces."""

from __future__ import annotations

import numpy as np
import pytest
from worlds import SMALL, sky, world

from errata.atoms import Atoms
from errata.contestants import Contestant
from errata.exam import Schoolroom
from errata.language import evaluate
from errata.panel import Panel
from errata.replay import Replay, replay, run_contestant
from errata.verdict import judge
from errata.writers.search import SearchWriter, all_ideas


@pytest.fixture(scope="module")
def learnable() -> Replay:
    return replay(world(pattern=0.5), SMALL)


@pytest.fixture(scope="module")
def nothing_to_learn() -> Replay:
    return replay(world(pattern=0.0, seed=3), SMALL)


def test_the_mind_wins_when_there_is_something_to_learn(learnable: Replay) -> None:
    gain = learnable.gain("mind", "twin")
    assert gain.value > 0.10
    assert gain.low > 0.05
    assert judge(learnable).checks[0].status == "pass"


def test_it_finds_the_planted_pattern(learnable: Replay) -> None:
    learned = [m.theory.terms for m in learnable.runs["mind"].alive if m.exam]
    assert any("fc_change(1)" in term for terms in learned for term in terms)


def test_nothing_to_learn_means_no_false_win(nothing_to_learn: Replay) -> None:
    gain = nothing_to_learn.gain("mind", "twin")
    assert abs(gain.value) < 0.01
    assert judge(nothing_to_learn).status == "fail"


def test_identical_twins_never_differ() -> None:
    panel = world(pattern=0.3)
    first, _ = run_contestant("twin", panel, SMALL)
    second, _ = run_contestant("twin", panel, SMALL)
    np.testing.assert_array_equal(first.loss, second.loss)


def test_mind_and_twin_start_equal(learnable: Replay) -> None:
    """Before the first lesson passes, the two must be the same forecaster."""
    mind, twin = learnable.runs["mind"], learnable.runs["twin"]
    first_lesson = min(m.born for m in mind.alive if m.exam) - learnable.start
    np.testing.assert_array_equal(mind.loss[:, :first_lesson], twin.loss[:, :first_lesson])


@pytest.mark.parametrize("day", [250, 400])
def test_no_idea_can_see_the_future(day: int) -> None:
    """Rewriting demand from ``day`` onward must not move any term up to that day."""
    before = world(pattern=0.5)
    demand = before.demand.copy()
    demand[:, day:] *= np.random.default_rng(1).uniform(0.6, 1.4, demand[:, day:].shape)
    after = Panel(before.streams, before.first_day, demand, before.forecast)
    a, b = (Atoms(p, SMALL.reference_days, SMALL.first_hour) for p in (before, after))
    for idea in all_ideas():
        x, y = evaluate(idea.term, a), evaluate(idea.term, b)
        np.testing.assert_array_equal(x[:, : day + 1], y[:, : day + 1], err_msg=idea.term)


def test_a_forecast_is_unchanged_by_what_happens_next() -> None:
    before = world(pattern=0.5)
    start = before.index_of(SMALL.learning_starts)
    demand = before.demand.copy()
    demand[:, start:] *= 1.3
    after = Panel(before.streams, before.first_day, demand, before.forecast)
    issued = []
    for panel in (before, after):
        atoms = Atoms(panel, SMALL.reference_days, SMALL.first_hour)
        mind = Contestant("mind", atoms, SMALL, SearchWriter(atoms, SMALL.seed))
        for day in range(start - 56, start, 7):
            mind.forecast_week(day)
        mind.learn(start, 0)
        mind.forecast_week(start)
        issued.append(mind.correction[:, start])
    np.testing.assert_array_equal(*issued)


def test_the_writer_never_sees_an_exam_week() -> None:
    seen: list[np.ndarray] = []

    class Spy(SearchWriter):
        def propose(self, briefing, count):  # type: ignore[no-untyped-def]
            assert briefing.leftover is not None
            seen.append(np.isfinite(briefing.leftover).any(axis=(0, 2)))
            return []

    panel = world(pattern=0.5)
    atoms = Atoms(panel, SMALL.reference_days, SMALL.first_hour)
    mind = Contestant("mind", atoms, SMALL, Spy(atoms, 0))
    start = panel.index_of(SMALL.learning_starts)
    for week, day in enumerate(range(start, start + 21, 7)):
        mind.learn(day, week)
        mind.forecast_week(day)
    exam_weeks = (np.arange(panel.days) // 7) % SMALL.hidden_week_every == 0
    for days in seen:
        assert days.any()
        assert not (days & exam_weeks).any()


def test_the_exam_never_studies_what_comes_after() -> None:
    """Rewriting the last two months must not change any mark given before them."""
    panel = world(pattern=0.5)
    atoms = Atoms(panel, SMALL.reference_days, SMALL.first_hour)
    mind = Contestant("mind", atoms, SMALL)
    day = panel.index_of(SMALL.learning_starts)
    cut = day - SMALL.train_days // 6
    changed = mind.y.copy()
    changed[:, cut:] *= 5
    X = np.concatenate([m.values for m in mind.alive], axis=-1)
    everything = np.ones(panel.days, dtype=bool)
    marks = []
    for y in (mind.y, changed):
        room = Schoolroom.at(day, y, np.ones(len(y)), SMALL)
        walk = room.walk(X, everything, room.hidden, steps=6)
        marks.append(walk.loss()[walk.days < cut])
    assert len(marks[0]) > 20
    np.testing.assert_array_equal(*marks)


def test_facts_that_only_work_as_a_team_can_pass() -> None:
    """Demand follows warmth that the operator leaves out, except where it already shows."""
    calm = world()
    weather = sky(calm)
    heat = np.maximum(weather.values["temperature"] - 18, 0)
    level = calm.forecast - calm.forecast.mean(axis=(1, 2), keepdims=True)
    panel = Panel(
        calm.streams, calm.first_day, calm.demand + 14 * heat - 0.12 * level, calm.forecast
    )
    atoms = Atoms(panel, SMALL.reference_days, SMALL.first_hour, weather)
    mind = Contestant("mind", atoms, SMALL)
    room = Schoolroom.at(panel.index_of(SMALL.learning_starts), mind.y, np.ones(5), SMALL)
    pool = np.concatenate([m.values for m in mind.alive], axis=-1)
    team = np.stack([evaluate(t, atoms) for t in ("fc", "heat")], axis=-1)
    noise = np.stack([evaluate(t, atoms) for t in ("weekday(4)", "season_sin")], axis=-1)
    good, bad = room.sit(pool, [team, noise])
    assert good.passed
    assert not bad.passed
