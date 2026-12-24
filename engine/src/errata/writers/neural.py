"""Our own theory writer: a small recurrent network trained from nothing on a laptop CPU.

It reads a summary of what the Mind still gets wrong and spells out new theories. It was never
shown any text. Everything it knows came from practising on past data: write a theory, wait
for the weeks that followed, and see whether it helped (:mod:`errata.training`).

Only NumPy is needed to run it, so the daily job has nothing heavy to install.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from textwrap import shorten

import numpy as np

from errata.atoms import Atoms
from errata.language import TheoryError, canonical, evaluate
from errata.panel import BoolArray, Floats, IntArray
from errata.theory import Theory
from errata.writers.base import Briefing
from errata.writers.grammar import (
    FACTS,
    MAX_TOKENS,
    OPERATIONS,
    START,
    TOKENS,
    WEATHER_FACTS,
    Program,
    describe,
    pad,
    sample,
    spell,
)

BLOCKS = 3
"""Afternoon, evening and night are summarised apart: many misses belong to one of them."""

CONTEXT = len(FACTS) * (BLOCKS + 1)
NETWORKS = Path(__file__).with_name("networks")
"""One file per finished schooling, named after the last day it studied."""


def schooled_before(day: date) -> Path:
    """The newest network that had finished school before ``day``.

    A network must never play a season it has studied. That would look like talent and be memory.
    """
    ready = [p for p in sorted(NETWORKS.glob("*.npz")) if date.fromisoformat(p.stem) < day]
    if not ready:
        raise LookupError(f"no network finished its schooling before {day}")
    return ready[-1]


def facts_in(atoms: Atoms) -> BoolArray:
    """Which tokens can be used in this world."""
    weather = "heat" in atoms.names
    return np.array([t not in WEATHER_FACTS or weather for t in TOKENS])


def fact_values(atoms: Atoms) -> Floats:
    """Every fact as ``facts x streams x days x hours``. Unavailable ones stay zero."""
    usable = facts_in(atoms)[len(OPERATIONS) : len(OPERATIONS) + len(FACTS)]
    shape = atoms.error[:, :, atoms.window].shape
    values = np.zeros((len(FACTS), *shape), dtype=np.float32)
    for row, (fact, known) in enumerate(zip(FACTS, usable, strict=True)):
        if known:
            values[row] = evaluate(fact, atoms).astype(np.float32)
    return values


def signature(facts: Floats, leftover: Floats, days: IntArray) -> Floats:
    """How strongly each fact lines up with the leftover miss, by part of the day.

    The past is cut into two halves and the weaker link counts, so a one-off does not look like
    a pattern. This is all the network ever sees of the data.
    """
    halves = []
    for part in (days[(days // 21) % 2 == 0], days[(days // 21) % 2 == 1]):
        y = leftover[:, part]
        usable = np.isfinite(y).astype(np.float32)
        y = np.where(usable > 0, y, 0.0).astype(np.float32)
        x = facts[:, :, part]
        links = []
        for block in np.array_split(np.arange(y.shape[2]), BLOCKS):
            u: Floats = x[..., block]
            v: Floats = y[..., block]
            w: Floats = usable[..., block]
            n = np.maximum(w.sum(axis=(1, 2)), 1)
            u = (u - ((u * w).sum(axis=(2, 3)) / n)[..., None, None]) * w
            v = (v - (v.sum(axis=(1, 2)) / n)[:, None, None]) * w
            size = np.sqrt((u**2).sum(axis=(2, 3)) * (v**2).sum(axis=(1, 2))) + 1e-9
            links.append(np.einsum("fsdh,sdh->fs", u, v) / size)
        halves.append(np.stack(links))
    first, second = halves
    same_way = np.where(first * second > 0, np.minimum(np.abs(first), np.abs(second)), 0.0)
    result: Floats = 10 * np.sqrt((same_way**2).mean(axis=2)).ravel()
    return result


def mentions(terms: Iterable[str]) -> Floats:
    """Which facts the living theories already use."""
    used = set()
    for term in terms:
        for node in ast.walk(ast.parse(term, mode="eval")):
            if isinstance(node, ast.Call | ast.Name):
                used.add(ast.unparse(node))
    return np.array([float(fact in used) for fact in FACTS])


@dataclass(frozen=True)
class Network:
    """A gated recurrent network, with one head that writes and one that judges."""

    weights: Mapping[str, Floats]

    @classmethod
    def load(cls, path: Path) -> Network:
        with np.load(path, allow_pickle=False) as raw:
            return cls({name: raw[name].astype(np.float32) for name in raw.files})

    def save(self, path: Path) -> None:
        """Half precision is plenty and keeps the file small enough to commit."""
        halves = {k: v.astype(np.float16) for k, v in self.weights.items()}
        np.savez_compressed(path, **halves)  # type: ignore[arg-type]

    @property
    def size(self) -> int:
        return sum(int(w.size) for w in self.weights.values())

    def begin(self, context: Floats) -> tuple[Floats, Floats]:
        """First hidden state and the reminder of the context given at every step."""
        w = self.weights
        note = np.tanh(context @ w["note"] + w["note_b"])
        return np.tanh(note @ w["start"] + w["start_b"]), note

    def step(self, hidden: Floats, note: Floats, token: IntArray) -> Floats:
        w = self.weights
        x = np.concatenate([w["embed"][token], note], axis=1)
        update = _sigmoid(x @ w["xz"] + hidden @ w["hz"] + w["bz"])
        reset = _sigmoid(x @ w["xr"] + hidden @ w["hr"] + w["br"])
        fresh = np.tanh(x @ w["xh"] + (reset * hidden) @ w["hh"] + w["bh"])
        result: Floats = (1 - update) * hidden + update * fresh
        return result

    def write(
        self,
        context: Floats,
        count: int,
        facts: BoolArray,
        rng: np.random.Generator,
        heat: float,
    ) -> list[Program]:
        """Spell ``count`` programs. A higher ``heat`` makes bolder guesses."""
        hidden, note = self.begin(np.tile(context, (count, 1)).astype(np.float32))
        state = {"hidden": hidden}

        def score(tokens: IntArray, step: int) -> Floats:
            last = np.full(count, START) if step == 0 else np.maximum(tokens[:, step - 1], 0)
            state["hidden"] = self.step(state["hidden"], note, last)
            logits: Floats = state["hidden"] @ self.weights["out"] + self.weights["out_b"]
            return logits / heat

        return sample(count, facts, rng, score)

    def judge(self, context: Floats, programs: list[Program]) -> Floats:
        """The network's hunch about how much each program will help, in percent."""
        tokens = pad(programs)
        count = len(programs)
        hidden, note = self.begin(np.tile(context, (count, 1)).astype(np.float32))
        for step in range(MAX_TOKENS + 1):
            last = np.full(count, START) if step == 0 else tokens[:, step - 1]
            live = (last >= 0)[:, None]
            hidden = np.where(live, self.step(hidden, note, np.maximum(last, 0)), hidden)
        w = self.weights
        layer = np.tanh(np.concatenate([hidden, note], axis=1) @ w["judge"] + w["judge_b"])
        result: Floats = (layer @ w["verdict"] + w["verdict_b"])[:, 0]
        return result


class NeuralWriter:
    """Asks the network for many theories and passes on the ones it believes in most."""

    def __init__(self, atoms: Atoms, seed: int, network: Network) -> None:
        self._atoms = atoms
        self._seed = seed
        self._usable = facts_in(atoms)
        self.network = network

    @cached_property
    def _facts(self) -> Floats:
        return fact_values(self._atoms)

    def propose(self, briefing: Briefing, count: int) -> list[Theory]:
        context = np.zeros(CONTEXT)
        if briefing.leftover is not None:
            context[: len(FACTS) * BLOCKS] = signature(
                self._facts, briefing.leftover, np.flatnonzero(briefing.visible)
            )
        context[len(FACTS) * BLOCKS :] = mentions(t for a in briefing.alive for t in a.terms)
        rng = np.random.default_rng([self._seed, briefing.round])
        drafts = [
            program
            for heat in (0.8, 1.0, 1.4)
            for program in self.network.write(context, 256, self._usable, rng, heat)
        ]
        programs = list(dict.fromkeys(drafts))
        hunch = self.network.judge(context, programs)
        spent = {canonical(t) for a in (*briefing.alive, *briefing.dead) for t in a.terms}
        seen = {frozenset(canonical(t) for t in a.terms) for a in briefing.failed}
        theories: list[Theory] = []
        for index in np.argsort(-hunch):
            terms = tuple(dict.fromkeys(canonical(t) for t in spell(programs[index])))
            if spent.issuperset(terms) or frozenset(terms) in seen:
                continue
            if not all(self._says_something(t) for t in terms):
                continue
            seen.add(frozenset(terms))
            theories.append(_theory(programs[index], terms, float(hunch[index])))
            if len(theories) == count:
                break
        return theories

    def _says_something(self, term: str) -> bool:
        """False for terms that never change, such as ``pos(neg(fc))``."""
        try:
            return float(np.std(evaluate(term, self._atoms))) > 1e-6
        except TheoryError:
            return False


def _theory(program: Program, terms: tuple[str, ...], hunch: float) -> Theory:
    words = describe(program)
    return Theory(
        title=shorten(words[0].upper() + words[1:], 80, placeholder=" and more"),
        story=f"Today's miss depends on {words}. My network expected a gain of {hunch:.1f}%."[:400],
        terms=terms,
        author="network",
        mind_changer="Forecasts made without this theory do better over eight weeks.",
    )


def _sigmoid(x: Floats) -> Floats:
    result: Floats = 1 / (1 + np.exp(-np.clip(x, -30, 30)))
    return result
