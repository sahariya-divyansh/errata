"""Teaches the theory writer by letting it practise on the past.

One exercise: stand at a random day with a random set of grids and a random set of living
theories. Look at what is still unexplained. Write theories. Then turn the page and measure how
much each one helped in the eight weeks that followed and in weeks that were kept hidden. The
network learns to write what helped and to predict how much it would.

The first theories are random. From then on the network practises on its own attempts, so it
teaches itself. No text, no other model and no labels are involved.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from errata.atoms import Atoms
from errata.fitting import fit
from errata.panel import BoolArray, Floats, IntArray
from errata.protocol import Protocol
from errata.theory import FOUNDERS
from errata.writers.grammar import (
    FACTS,
    MAX_TOKENS,
    OPERATIONS,
    START,
    TOKENS,
    Program,
    Slates,
    pad,
    random_programs,
    spell,
    split,
)
from errata.writers.neural import (
    BLOCKS,
    CONTEXT,
    Network,
    fact_values,
    facts_in,
    mentions,
    signature,
)

HIDDEN, NOTE, EMBED = 160, 96, 48
SEEN = len(FACTS) * BLOCKS
"""The part of the context that shows mistakes. The rest lists the living theories."""

AHEAD_DAYS = 56
PER_EXERCISE = 48
_FOUNDING = [p for f in FOUNDERS for p in f.terms]


@dataclass(frozen=True)
class Exercises:
    """What was asked, what was written, and how much it helped (percent)."""

    context: Floats  # exercises x context
    owner: IntArray  # which exercise each program answered
    programs: IntArray  # programs x tokens
    gain: Floats


@dataclass(frozen=True)
class Report:
    """How one round of practice went. Round 0 is random writing."""

    round: int
    theories: int
    helped: float
    average_gain: float
    seconds: float


@dataclass(frozen=True)
class Situation:
    """One moment in history, with what the living theories could not explain."""

    context: Floats
    grids: IntArray
    days: IntArray  # study days first, then hidden ones, then the weeks that followed
    left: Floats
    study: int
    hidden: int
    ages: Floats


def blindfold(context: Floats) -> Floats:
    """The same context without any view of the mistakes."""
    covered = context.copy()
    covered[:SEEN] = 0
    return covered


class PracticeGround:
    """History up to ``until``, ready for quick experiments. Nothing later is ever read."""

    def __init__(self, atoms: Atoms, protocol: Protocol, until: int) -> None:
        self.protocol = protocol
        self.until = until
        self.usable = facts_in(atoms)
        self.facts = fact_values(atoms)[:, :, :until].copy()
        self.y = atoms.error[:, :until, atoms.window].copy()
        usual = np.nanmean(np.abs(self.y[:, : protocol.reference_days]), axis=(1, 2))
        self.weight = 1 / usual
        self.founding = [_column(FACTS_INDEX, t) for t in _FOUNDING if t in FACTS_INDEX]

    def values(self, program: Program, grids: IntArray, days: IntArray) -> Floats:
        """Run a theory on some grids and days. One column per term."""
        columns = [self._run(list(term), grids, days)[0] for term in split(program)]
        return np.stack(columns, axis=-1)

    def _run(self, tokens: list[int], grids: IntArray, days: IntArray) -> tuple[Floats, list[int]]:
        name, rest = TOKENS[tokens[0]], tokens[1:]
        if name not in OPERATIONS:
            return self.facts[tokens[0] - len(OPERATIONS)][grids[:, None], days[None]], rest
        first, rest = self._run(rest, grids, days)
        if name == "pos":
            return np.maximum(first, 0), rest
        if name == "neg":
            return np.minimum(first, 0), rest
        if name == "abs":
            return np.abs(first), rest
        second, rest = self._run(rest, grids, days)
        return (first * second if name == "mul" else first - second), rest

    def situation(
        self, rng: np.random.Generator, network: Network | None, start: int = 230
    ) -> Situation:
        """Stand at a random day with random grids and random living theories."""
        p = self.protocol
        today = int(rng.integers(start, self.until - AHEAD_DAYS + 1))
        most = len(self.y)
        some = int(rng.integers(max(most // 3, 1), most + 1))
        grids = np.sort(rng.choice(most, size=some, replace=False))
        index = np.arange(self.until)
        past = (index >= today - p.train_days) & (index < today)
        exam = (index // 7 + int(rng.integers(p.hidden_week_every))) % p.hidden_week_every == 0
        study, hidden = np.flatnonzero(past & ~exam), np.flatnonzero(past & exam)
        later = np.flatnonzero((index >= today) & (index < today + AHEAD_DAYS))

        kept = [(c,) for c in self.founding if rng.random() < 0.85]
        extra = random_programs(int(rng.integers(0, 7)), self.usable, rng)
        if network is not None and extra and rng.random() < 0.6:
            extra = network.write(np.zeros(CONTEXT), len(extra), self.usable, rng, 1.0)
        pool = [*kept, *extra] or [(len(OPERATIONS),)]

        days = np.concatenate([study, hidden, later])
        X = np.concatenate([self.values(m, grids, days) for m in pool], axis=-1)
        X = X.astype(np.float64)
        y = self.y[grids][:, days]
        learn = np.zeros(len(days), dtype=bool)
        learn[: len(study)] = True
        ages = np.maximum(today - days, 0).astype(np.float64)
        model = fit(X, y, learn, ages, ridge=p.ridge, half_life=p.half_life_days)
        left = y - model.predict(X)

        whole = np.full((len(grids), self.until, y.shape[2]), np.nan, dtype=np.float32)
        whole[:, study] = left[:, learn]
        context = np.zeros(CONTEXT)
        context[:SEEN] = signature(self.facts[:, grids], whole, study)
        context[SEEN:] = mentions(term for m in pool for term in spell(m))
        return Situation(context, grids, days, left, len(study), len(hidden), ages)

    def exercise(
        self, rng: np.random.Generator, network: Network | None, start: int = 230
    ) -> tuple[Floats, list[Program], Floats]:
        """Set one exercise, let the writer answer it, and mark the answers."""
        now = self.situation(rng, network, start)
        context = now.context
        if rng.random() < 0.12:  # Sometimes practise blind, so that the blind writer is fair.
            context = blindfold(context)
        answers = self._answers(rng, network, context)
        return context, answers, self.mark(now, answers)

    def _answers(
        self, rng: np.random.Generator, network: Network | None, context: Floats
    ) -> list[Program]:
        if network is None:
            return list(dict.fromkeys(random_programs(PER_EXERCISE, self.usable, rng)))
        own = network.write(context, PER_EXERCISE * 2 // 3, self.usable, rng, 1.1)
        wild = random_programs(PER_EXERCISE - len(own), self.usable, rng)
        return list(dict.fromkeys([*own, *wild]))

    def mark(self, now: Situation, answers: list[Program], *, ahead: bool = True) -> Floats:
        """Fit each answer to the leftovers it was shown, then score it on the weeks after.

        With ``ahead=False`` it is scored on the days it studied instead, which flatters it.
        Weeks that were hidden but lie in the past are left out: a pattern can be seasonal, and
        what counts is whether studying the past predicts the future.
        """
        grids = len(now.grids)
        studied = now.days[: now.study]
        tested = now.days[now.study + now.hidden :] if ahead else studied
        goal = now.left[:, : now.study].reshape(grids, -1).astype(np.float32)
        known = np.isfinite(goal)
        goal = np.where(known, goal, 0)
        age = np.exp2(-now.ages[: now.study] / self.protocol.half_life_days)
        w = known * np.repeat(age, now.left.shape[2]).astype(np.float32)
        total = w.sum(axis=1, keepdims=True) + 1e-9
        truth = (
            now.left[:, now.study + now.hidden :] if ahead else now.left[:, : now.study]
        ).reshape(grids, -1)
        scored = np.isfinite(truth)
        truth = np.where(scored, truth, 0).astype(np.float32)
        weight = (scored * self.weight[now.grids][:, None]).astype(np.float32)
        before = float((np.abs(truth) * weight).sum())

        gains = np.zeros(len(answers))
        for i, program in enumerate(answers):
            x = self.values(program, now.grids, studied)
            terms = x.shape[-1]
            x = x.reshape(grids, -1, terms)
            mean = (w[:, None] @ x)[:, 0] / total
            x = x - mean[:, None]
            spread = np.maximum(np.sqrt((w[:, None] @ x**2)[:, 0] / total), 1e-6)
            x = np.clip(x / spread[:, None], -8, 8)
            heavy = (x * w[..., None]).transpose(0, 2, 1)
            gram = heavy @ x + self.protocol.ridge * np.eye(terms, dtype=np.float32)
            slope = np.linalg.solve(gram, heavy @ goal[..., None])
            new = self.values(program, now.grids, tested).reshape(grids, -1, terms)
            new = np.clip((new - mean[:, None]) / spread[:, None], -8, 8)
            after = float((np.abs(truth - (new @ slope)[..., 0]) * weight).sum())
            gains[i] = 100 * (1 - after / before)
        return gains


FACTS_INDEX = {fact: len(OPERATIONS) + i for i, fact in enumerate(FACTS)}


def _column(index: dict[str, int], term: str) -> int:
    return index[term]


# Practising uses every core. Workers are forked, so they share one copy of history.

_ground: PracticeGround | None = None
_network: Network | None = None


def _work(job: tuple[int, int, int]) -> list[tuple[Floats, list[Program], Floats]]:
    seed, count, start = job
    if _ground is None:
        raise RuntimeError("workers must be forked after the practice ground is ready")
    rng = np.random.default_rng(seed)
    return [_ground.exercise(rng, _network, start) for _ in range(count)]


def practise(
    ground: PracticeGround,
    network: Network | None,
    count: int,
    seed: int,
    *,
    start: int = 230,
    workers: int = 4,
) -> Exercises:
    """Do ``count`` exercises in parallel and collect the results."""
    global _ground, _network
    _ground, _network = ground, network
    size = 20
    jobs = [(seed * 100_003 + i, size, start) for i in range(max(count // size, 1))]
    with mp.get_context("fork").Pool(workers) as pool:
        done = [item for batch in pool.imap_unordered(_work, jobs) for item in batch]
    return Exercises(
        context=np.stack([c for c, _, _ in done]),
        owner=np.concatenate([np.full(len(a), i) for i, (_, a, _) in enumerate(done)]),
        programs=np.concatenate([pad(a) for _, a, _ in done]),
        gain=np.concatenate([g for _, _, g in done]),
    )


def fresh_weights(seed: int) -> dict[str, Floats]:
    """A network that knows nothing."""
    rng = np.random.default_rng(seed)
    tokens = len(TOKENS)

    def matrix(rows: int, columns: int) -> Floats:
        values: Floats = (rng.standard_normal((rows, columns)) / np.sqrt(rows)).astype(np.float32)
        return values

    weights = {
        "embed": matrix(tokens + 1, EMBED) * np.sqrt(tokens + 1).astype(np.float32) * 0.3,
        "note": matrix(CONTEXT, NOTE),
        "start": matrix(NOTE, HIDDEN),
        "out": matrix(HIDDEN, tokens) * 0.1,
        "judge": matrix(HIDDEN + NOTE, 64),
        "verdict": matrix(64, 1) * 0.1,
    }
    for gate in "zrh":
        weights[f"x{gate}"] = matrix(EMBED + NOTE, HIDDEN)
        weights[f"h{gate}"] = matrix(HIDDEN, HIDDEN)
        weights[f"b{gate}"] = np.zeros(HIDDEN, dtype=np.float32)
    for name, size in (
        ("note", NOTE),
        ("start", HIDDEN),
        ("out", tokens),
        ("judge", 64),
        ("verdict", 1),
    ):
        weights[f"{name}_b"] = np.zeros(size, dtype=np.float32)
    return weights


def learn(
    weights: dict[str, Floats],
    exercises: list[Exercises],
    usable: BoolArray,
    *,
    epochs: int,
    seed: int,
    rate: float = 2e-3,
) -> dict[str, Floats]:
    """Improve the network on finished exercises.

    Runs in a process of its own: JAX starts threads, and the practice workers are forked,
    and those two do not mix.
    """
    with ProcessPoolExecutor(1, mp_context=mp.get_context("spawn")) as apart:
        done = apart.submit(_learn, weights, exercises, usable, epochs, seed, rate)
        return done.result()


def _learn(
    weights: dict[str, Floats],
    exercises: list[Exercises],
    usable: BoolArray,
    epochs: int,
    seed: int,
    rate: float,
) -> dict[str, Floats]:
    import jax
    import jax.numpy as jnp
    import optax

    offsets = np.cumsum([0, *[len(e.context) for e in exercises[:-1]]])
    context = np.concatenate([e.context for e in exercises]).astype(np.float32)
    owner = np.concatenate([e.owner + o for e, o in zip(exercises, offsets, strict=True)])
    programs = np.concatenate([e.programs for e in exercises])
    gain = np.concatenate([e.gain for e in exercises]).astype(np.float32)
    masks = _token_masks(programs, usable)
    credit = _credit(owner, gain, len(context))
    target = np.clip(gain, -2.0, 5.0).astype(np.float32)

    def run(w: dict[str, Any], c: Any, tokens: Any) -> tuple[Any, Any]:
        note = jnp.tanh(c @ w["note"] + w["note_b"])
        hidden = jnp.tanh(note @ w["start"] + w["start_b"])
        before = jnp.concatenate([jnp.full((len(c), 1), START), tokens], axis=1)

        def step(hidden: Any, last: Any) -> tuple[Any, Any]:
            x = jnp.concatenate([w["embed"][jnp.maximum(last, 0)], note], axis=1)
            update = jax.nn.sigmoid(x @ w["xz"] + hidden @ w["hz"] + w["bz"])
            reset = jax.nn.sigmoid(x @ w["xr"] + hidden @ w["hr"] + w["br"])
            new = jnp.tanh(x @ w["xh"] + (reset * hidden) @ w["hh"] + w["bh"])
            new = (1 - update) * hidden + update * new
            new = jnp.where((last >= 0)[:, None], new, hidden)
            return new, new @ w["out"] + w["out_b"]

        hidden, logits = jax.lax.scan(step, hidden, before.T)
        layer = jnp.tanh(jnp.concatenate([hidden, note], axis=1) @ w["judge"] + w["judge_b"])
        return logits[:MAX_TOKENS].transpose(1, 0, 2), (layer @ w["verdict"] + w["verdict_b"])[:, 0]

    def loss(w: dict[str, Any], c: Any, tokens: Any, mask: Any, praise: Any, goal: Any) -> Any:
        logits, hunch = run(w, c, tokens)
        log_p = jax.nn.log_softmax(jnp.where(mask, logits, -1e9), axis=-1)
        written = tokens >= 0
        picked = jnp.take_along_axis(log_p, jnp.maximum(tokens, 0)[..., None], axis=-1)[..., 0]
        said = jnp.where(written, picked, 0.0).sum(axis=1)
        return -(praise * said).mean() + 0.5 * ((hunch - goal) ** 2).mean()

    batch = 1024
    steps = max(epochs * (len(programs) // batch), 1)
    plan = optax.warmup_cosine_decay_schedule(rate / 10, rate, steps // 10 + 1, steps, rate / 30)
    optimiser = optax.chain(optax.clip_by_global_norm(1.0), optax.adamw(plan, weight_decay=1e-3))
    w = {k: jnp.asarray(v) for k, v in weights.items()}
    state = optimiser.init(w)

    @jax.jit
    def update(w: Any, state: Any, *data: Any) -> tuple[Any, Any, Any]:
        value, slope = jax.value_and_grad(loss)(w, *data)
        change, state = optimiser.update(slope, state, w)
        return optax.apply_updates(w, change), state, value

    rng = np.random.default_rng(seed)
    for _ in range(steps):
        pick = rng.integers(0, len(programs), batch)
        w, state, _ = update(
            w, state, context[owner[pick]], programs[pick], masks[pick], credit[pick], target[pick]
        )
    return {k: np.asarray(v) for k, v in w.items()}


def _token_masks(programs: IntArray, usable: BoolArray) -> BoolArray:
    """What was on offer at every step, so that the network is only taught real choices."""
    masks = np.zeros((*programs.shape, len(TOKENS)), dtype=bool)
    slates = Slates(len(programs))
    for step in range(programs.shape[1]):
        masks[:, step] = slates.choices(usable)
        slates.put(programs[:, step])
    return masks


def _credit(owner: IntArray, gain: Floats, exercises: int) -> Floats:
    """Praise in proportion to how far a theory beat its rivals in the same exercise."""
    count = np.bincount(owner, minlength=exercises)
    mean = np.bincount(owner, gain, minlength=exercises) / np.maximum(count, 1)
    spread = np.sqrt(
        np.bincount(owner, (gain - mean[owner]) ** 2, minlength=exercises) / np.maximum(count, 1)
    )
    ahead = (gain - mean[owner]) / (spread[owner] + 0.05)
    praise: Floats = np.where(gain > 0, np.exp(np.clip(ahead, -4, 3) / 0.8), 0.0)
    return (praise / praise.mean()).astype(np.float32)


def _write_down(
    diary: Path, weights: dict[str, Floats], batch: Exercises, reports: list[Report]
) -> None:
    number = reports[-1].round
    np.savez_compressed(diary / f"exercises-{number}.npz", **asdict(batch))
    np.savez_compressed(diary / "weights.npz", **weights)  # type: ignore[arg-type]
    # Written last: a round counts as finished only once this names it.
    (diary / "reports.json").write_text(json.dumps([asdict(r) for r in reports]))


def _reopen(
    diary: Path, fresh: dict[str, Floats]
) -> tuple[dict[str, Floats], list[Exercises], list[Report]]:
    page = diary / "reports.json"
    if not page.exists():
        return fresh, [], []
    reports = [Report(**r) for r in json.loads(page.read_text())]
    with np.load(diary / "weights.npz") as raw:
        weights = {name: raw[name] for name in raw.files}
    memory = []
    for report in reports[-4:]:
        with np.load(diary / f"exercises-{report.round}.npz") as raw:
            memory.append(Exercises(**{name: raw[name] for name in raw.files}))
    return weights, memory, reports


def train(
    ground: PracticeGround,
    *,
    rounds: int = 5,
    exercises: int = 1600,
    epochs: int = 6,
    seed: int = 0,
    diary: Path | None = None,
    log: Callable[[str], None] = print,
) -> tuple[Network, list[Report]]:
    """The whole schooling, from random scribbles to a finished writer.

    With a ``diary`` folder every finished round is saved, and an interrupted schooling carries
    on from the last one.
    """
    weights = fresh_weights(seed)
    network: Network | None = None
    memory: list[Exercises] = []
    reports: list[Report] = []
    if diary is not None:
        diary.mkdir(parents=True, exist_ok=True)
        weights, memory, reports = _reopen(diary, weights)
        network = Network(weights) if reports else None
        if reports:
            log(f"carrying on after round {reports[-1].round}")
    for number in range(len(reports), rounds):
        begun = time.time()
        batch = practise(ground, network, exercises, seed * 1000 + number)
        helped = float((batch.gain > 0).mean())
        log(
            f"round {number}: {len(batch.gain):,} theories in {time.time() - begun:.0f}s, "
            f"{helped:.0%} helped, average {batch.gain.mean():+.3f}%"
        )
        memory = [*memory[-3:], batch]
        weights = learn(weights, memory, ground.usable, epochs=epochs, seed=seed + number)
        gain = float(batch.gain.mean())
        reports.append(Report(number, len(batch.gain), helped, gain, round(time.time() - begun)))
        network = Network(weights)
        if diary is not None:
            _write_down(diary, weights, batch, reports)
    if network is None:
        raise ValueError("training needs at least one round")
    return network, reports


def _compare_one(job: tuple[int, int]) -> dict[str, float]:
    seed, start = job
    if _ground is None or _network is None:
        raise RuntimeError("workers must be forked after the network is ready")
    rng = np.random.default_rng(seed)
    now = _ground.situation(rng, _network, start)
    dark = blindfold(now.context)
    usable, many, few = _ground.usable, 400, 8

    def best(programs: list[Program], order: Floats) -> float:
        chosen = [programs[i] for i in np.argsort(-order)[:few]]
        return float(_ground.mark(now, chosen).mean()) if _ground else 0.0

    wild = list(dict.fromkeys(random_programs(many, usable, rng)))
    own = list(dict.fromkeys(_network.write(now.context, many, usable, rng, 1.0)))
    blind = list(dict.fromkeys(_network.write(dark, many, usable, rng, 1.0)))
    hunch = _network.judge(now.context, own)
    liked = [own[i] for i in np.argsort(-hunch)[: 4 * few]]
    return {
        "chance": best(wild, rng.random(len(wild))),
        "search": best(wild, _ground.mark(now, wild, ahead=False)),
        "network, blindfolded": best(blind, _network.judge(dark, blind)),
        "network": best(liked, _ground.mark(now, liked, ahead=False)),
    }


def compare(
    ground: PracticeGround, network: Network, *, start: int, count: int = 200, workers: int = 4
) -> dict[str, tuple[float, float]]:
    """How much the eight best ideas of each kind of writer help on days nobody has seen.

    ``start`` should be the day schooling ended, so that every situation is new to the network.
    Returns the mean gain in percent and its standard error.
    """
    global _ground, _network
    _ground, _network = ground, network
    with mp.get_context("fork").Pool(workers) as pool:
        rows = pool.map(_compare_one, [(i, start) for i in range(count)])
    result = {}
    for name in rows[0]:
        gains = np.array([row[name] for row in rows])
        result[name] = (float(gains.mean()), float(gains.std(ddof=1) / np.sqrt(count)))
    return result
