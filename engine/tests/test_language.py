from __future__ import annotations

import contextlib

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from worlds import SMALL, world

from errata.atoms import Atoms
from errata.language import TheoryError, canonical, evaluate
from errata.theory import FOUNDERS, Theory
from errata.writers.search import all_ideas

ATOMS = Atoms(world(grids=2), SMALL.reference_days, SMALL.first_hour)


@pytest.mark.parametrize(
    "source",
    [
        "__import__('os').system('id')",
        "err(1).__class__",
        "(lambda: 1)()",
        "[x for x in (1, 2)]",
        "err(1) ** 9999",
        "err(1) / 0",
        "err(0)",
        "err(-1)",
        "err(29)",
        "err(1.5)",
        "err(True)",
        "err(n=1)",
        "err",
        "holiday(1)",
        "demand",
        "'text'",
        "1 < fc < 2",
        "1e999",
        "+".join(["fc"] * 200),
        "",
    ],
)
def test_anything_outside_the_language_is_refused(source: str) -> None:
    with pytest.raises(TheoryError):
        evaluate(source, ATOMS)


@given(st.text(max_size=60))
def test_garbage_never_escapes_as_another_error(source: str) -> None:
    with contextlib.suppress(TheoryError):
        assert np.isfinite(evaluate(source, ATOMS)).all()


def test_it_computes_what_it_says() -> None:
    value = evaluate("where(weekend, 2, 0) + pos(neg(fc) + 1)", ATOMS)
    weekend = evaluate("weekend", ATOMS)
    np.testing.assert_allclose(value, 2 * weekend + 1)


def test_spelling_does_not_make_a_theory_new() -> None:
    def make(term: str, title: str) -> Theory:
        return Theory(title=title, story="", terms=(term,), author="search", mind_changer="")

    assert canonical("err( 1 )*weekend") == canonical("(err(1) * weekend)")
    assert make("err(1)*weekend", "One").id == make("err( 1 ) * weekend", "Two").id


def test_every_builtin_term_is_valid() -> None:
    for term in [*(i.term for i in all_ideas()), *(t for f in FOUNDERS for t in f.terms)]:
        evaluate(term, ATOMS)
