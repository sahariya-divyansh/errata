"""Walk through history one week at a time and see who forecasts it best."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Literal

import numpy as np

from errata.atoms import Atoms
from errata.contestants import NAMES, Attempt, Contestant, Member, Name
from errata.panel import FloatArray, Panel
from errata.protocol import Protocol
from errata.scoring import crps, daily, ranges
from errata.stats import Gain, relative_gain
from errata.weather import Weather
from errata.writers import SearchWriter, Writer


@dataclass(frozen=True)
class Run:
    """One contestant's complete record over the scored days."""

    name: Name
    correction: FloatArray  # streams x scored days x hours, as a share of a normal hour
    offsets: FloatArray  # streams x scored days x hours x levels
    loss: FloatArray  # CRPS, streams x scored days
    miss: FloatArray  # mean absolute error, streams x scored days
    alive: list[Member]
    dead: list[Member]
    attempts: list[Attempt]


@dataclass(frozen=True)
class Replay:
    protocol: Protocol
    panel: Panel
    start: int
    runs: dict[Name, Run]
    unit: FloatArray  # each grid's official loss during burn-in, the common yardstick

    def scaled(self, name: Name) -> FloatArray:
        """Daily losses where 1.0 is the official forecast's usual loss on that grid."""
        return self.runs[name].loss / self.unit[:, None]

    def gain(self, ours: Name, theirs: Name, weeks: slice | None = None) -> Gain:
        """How much better ``ours`` scored, optionally over some of the weeks."""
        days = slice(None) if weeks is None else slice(weeks.start * 7, weeks.stop * 7)
        return relative_gain(
            self.scaled(ours)[:, days],
            self.scaled(theirs)[:, days],
            samples=self.protocol.bootstrap_samples,
            seed=self.protocol.seed,
        )


WriterChoice = Literal["search", "network", "model"]


def make_writer(
    choice: WriterChoice, atoms: Atoms, protocol: Protocol, budget: float = 0.0
) -> Writer:
    """``search`` combines building blocks, ``network`` is our own, ``model`` is Claude."""
    if choice == "network":
        from errata.writers.neural import Network, NeuralWriter, schooled_before

        network = Network.load(schooled_before(protocol.learning_starts))
        return NeuralWriter(atoms, protocol.seed, network)
    if choice == "model":
        from errata.writers.model import Budget, ModelWriter  # Needs the `llm` extra.

        return ModelWriter(Budget(budget))
    return SearchWriter(atoms, protocol.seed)


def run_contestant(
    name: Name,
    panel: Panel,
    protocol: Protocol,
    writer: Writer | None = None,
    weather: Weather | None = None,
    choice: WriterChoice = "search",
    budget: float = 0.0,
) -> tuple[Run, FloatArray]:
    """Run one contestant from burn-in to the end. Also returns its burn-in losses."""
    atoms = Atoms(panel, protocol.reference_days, protocol.first_hour, weather)
    learns = name in ("mind", "blind")
    if learns and writer is None:
        writer = make_writer(choice, atoms, protocol, budget)
    contestant = Contestant(name, atoms, protocol, writer if learns else None)

    start = panel.index_of(protocol.learning_starts)
    stop = start + 7 * protocol.weeks
    warm = start - 7 * protocol.burn_in_weeks
    if stop > panel.days:
        raise ValueError(f"the panel ends {panel.last_day}, before this protocol does")

    offsets = np.full((*contestant.y.shape, 19), np.nan)
    for week, day in enumerate(range(warm, stop, 7), start=-protocol.burn_in_weeks):
        if week >= 0:
            contestant.learn(day, week)
        contestant.forecast_week(day)
        misses = contestant.y - contestant.correction
        if day > warm:
            offsets[:, day : day + 7] = ranges(misses, day, day + 7, protocol.calibration_days)[
                :, None
            ]
    misses = contestant.y - contestant.correction
    scored, burn = slice(start, stop), slice(warm + 28, start)
    hourly = _score(misses, offsets, scored)
    run = Run(
        name=name,
        correction=contestant.correction[:, scored],
        offsets=offsets[:, scored],
        loss=daily(hourly),
        miss=daily(np.abs(misses[:, scored])),
        alive=contestant.alive,
        dead=contestant.dead,
        attempts=contestant.attempts,
    )
    return run, daily(_score(misses, offsets, burn))


def _score(misses: FloatArray, offsets: FloatArray, days: slice) -> FloatArray:
    weeks = [crps(misses[:, d : d + 7], offsets[:, d]) for d in range(days.start, days.stop, 7)]
    return np.concatenate(weeks, axis=1)


def replay(
    panel: Panel,
    protocol: Protocol,
    names: tuple[Name, ...] = NAMES,
    weather: Weather | None = None,
    choice: WriterChoice = "search",
    budget: float = 0.0,
) -> Replay:
    """Run every contestant over the same history, in parallel.

    A ``budget`` in dollars only matters for the ``model`` writer. The two contestants that
    write theories share it equally.
    """
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = {
            n: pool.submit(run_contestant, n, panel, protocol, None, weather, choice, budget / 2)
            for n in names
        }
        done = {n: job.result() for n, job in jobs.items()}
    unit = np.nanmean(done["official"][1], axis=1)
    return Replay(
        protocol,
        panel,
        panel.index_of(protocol.learning_starts),
        {n: r for n, (r, _) in done.items()},
        unit,
    )
