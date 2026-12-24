from __future__ import annotations

import ast
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from worlds import SMALL, sky, world

from errata.atoms import Atoms
from errata.language import evaluate
from errata.protocol import LIVE, PRACTICE, Protocol
from errata.theory import FOUNDERS
from errata.writers.base import Briefing
from errata.writers.grammar import MAX_TERMS, MAX_TOKENS, TOKENS, describe, random_programs, spell
from errata.writers.neural import (
    CONTEXT,
    Network,
    NeuralWriter,
    facts_in,
    mentions,
    schooled_before,
)

PANEL = world(pattern=0.5, grids=3)
NETWORK = Network.load(schooled_before(date(2025, 6, 9)))
PLAIN = Atoms(PANEL, SMALL.reference_days, SMALL.first_hour)
WITH_SKY = Atoms(PANEL, SMALL.reference_days, SMALL.first_hour, sky(PANEL))


def briefing(atoms: Atoms, *, seeing: bool = True) -> Briefing:
    visible = np.zeros(PANEL.days, dtype=bool)
    visible[100:392] = True
    leftover = np.where(visible[None, :, None], atoms.error[:, :, atoms.window], np.nan)
    return Briefing(0, atoms, visible, leftover if seeing else None, list(FOUNDERS), [])


@given(st.integers(0, 10_000))
def test_everything_it_can_spell_is_a_valid_theory(seed: int) -> None:
    for program in random_programs(20, facts_in(WITH_SKY), np.random.default_rng(seed)):
        assert len(program) < MAX_TOKENS
        terms = spell(program)
        assert 1 <= len(terms) <= MAX_TERMS
        for term in terms:
            ast.parse(term, mode="eval")
            assert np.isfinite(evaluate(term, WITH_SKY)).all()
        assert describe(program)


def test_it_never_mentions_weather_it_does_not_have() -> None:
    writer = NeuralWriter(PLAIN, 1, NETWORK)
    for theory in writer.propose(briefing(PLAIN), 30):
        for term in theory.terms:
            evaluate(term, PLAIN)


def test_the_same_seed_writes_the_same_theories() -> None:
    first, second = (
        NeuralWriter(WITH_SKY, 1, NETWORK).propose(briefing(WITH_SKY), 10) for _ in range(2)
    )
    assert first == second
    assert len({t.id for t in first}) == 10


def test_what_it_sees_changes_what_it_writes() -> None:
    writer = NeuralWriter(WITH_SKY, 1, NETWORK)
    seeing = writer.propose(briefing(WITH_SKY), 10)
    blind = writer.propose(briefing(WITH_SKY, seeing=False), 10)
    assert {t.id for t in seeing} != {t.id for t in blind}


def test_it_knows_which_facts_are_already_used() -> None:
    used = mentions(["err(1) * weekend", "fc_shape"])
    assert used.sum() == 3


def test_school_teaches_a_planted_pattern_and_survives_a_restart(tmp_path: Path) -> None:
    """A tiny schooling on a made-up world. Needs the `train` extra."""
    pytest.importorskip("jax")
    from errata.training import PracticeGround, train

    ground = PracticeGround(PLAIN, SMALL, 470)
    said: list[str] = []
    for rounds in (1, 2):  # The second call stands for a computer that was switched off.
        network, reports = train(
            ground, rounds=rounds, exercises=120, epochs=12, diary=tmp_path, log=said.append
        )
    assert "carrying on after round 0" in said
    assert [r.round for r in reports] == [0, 1]
    assert reports[-1].average_gain > reports[0].average_gain
    rng = np.random.default_rng(0)
    written = network.write(np.zeros(CONTEXT), 400, facts_in(PLAIN), rng, 1.0)
    jumps = TOKENS.index("fc_change(1)")
    share = np.mean([jumps in program for program in written])
    chance = np.mean([jumps in p for p in random_programs(400, facts_in(PLAIN), rng)])
    assert share > 1.5 * chance


@pytest.mark.parametrize("season", [*PRACTICE.values(), LIVE])
def test_no_season_is_played_by_a_network_that_studied_it(season: Protocol) -> None:
    path = schooled_before(season.learning_starts)
    report = json.loads(path.with_suffix(".json").read_text())
    assert date.fromisoformat(report["studied_until"]) < season.learning_starts
    assert report["studied_until"] == path.stem
    assert Network.load(path).size == report["numbers"]


def test_a_season_before_any_schooling_has_no_writer() -> None:
    with pytest.raises(LookupError):
        schooled_before(date(2024, 1, 1))
