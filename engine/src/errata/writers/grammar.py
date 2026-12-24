"""Theories a neural writer can spell, one token at a time.

A theory is one to four terms. Each term is written in prefix order: an operation first, then
its arguments. That makes it easy to guarantee that whatever the network picks is valid. At
every step the only tokens on offer are the ones that can still be finished in time.

Several terms matter because facts often work only as a team. On the practice data, heat and
cold were worth nothing alone, and a lot next to the official forecast.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

from errata.panel import BoolArray, Floats, IntArray

FACTS: dict[str, str] = {
    "err(1)": "yesterday's miss",
    "err(2)": "the miss two days ago",
    "err(3)": "the miss three days ago",
    "err(7)": "last week's miss",
    "err(14)": "the miss two weeks ago",
    "err_eve(1)": "last night's miss",
    "err_day(1)": "yesterday's overall miss",
    "err_day(2)": "the overall miss two days ago",
    "err_avg(3)": "three days of misses",
    "err_avg(7)": "a week of misses",
    "err_avg(14)": "two weeks of misses",
    "err_avg(28)": "a month of misses",
    "others(1)": "other grids' misses",
    "load(1)": "yesterday's demand",
    "load(7)": "last week's demand",
    "fc": "today's forecast",
    "fc_shape": "the shape of the day",
    "fc_peak": "today's peak",
    "fc_change(1)": "the change since yesterday",
    "fc_change(7)": "the change since last week",
    "hour_sin(1)": "time of day",
    "hour_cos(1)": "nearness to midnight",
    "hour_sin(2)": "early or late evening",
    "hour_cos(2)": "evening peak",
    "season_sin": "spring or autumn",
    "season_cos": "winter or summer",
    "weekday(0)": "Mondays",
    "weekday(4)": "Fridays",
    "weekday(5)": "Saturdays",
    "weekday(6)": "Sundays",
    "weekend": "weekends",
    "holiday": "holidays",
    "after_holiday": "the day after a holiday",
    "before_holiday": "the day before a holiday",
    "heat": "heat",
    "chill": "cold",
    "sun": "sunshine",
    "humid": "humidity",
    "warming(1)": "warming since yesterday",
    "warming(7)": "warming since last week",
}
WEATHER_FACTS = frozenset({"heat", "chill", "sun", "humid", "warming(1)", "warming(7)"})
OPERATIONS: dict[str, int] = {"mul": 2, "sub": 2, "pos": 1, "neg": 1, "abs": 1}
END = "end"

TOKENS: tuple[str, ...] = (*OPERATIONS, *FACTS, END)
ARITY = np.array([OPERATIONS.get(t, 0) for t in TOKENS])
STOP = len(TOKENS) - 1
START = len(TOKENS)
"""Fed to the network before the first token."""

MAX_TERMS = 4
MAX_TERM_TOKENS = 4
MAX_TOKENS = 12
"""Including the final ``end``."""

Program = tuple[int, ...]
"""Tokens of a finished theory, without the final ``end``."""

Scorer = Callable[[IntArray, int], Floats]
"""Given the tokens so far and the step, scores every possible next token."""


class Slates:
    """Many half-written theories, and what each may say next."""

    def __init__(self, count: int) -> None:
        self.owed = np.zeros(count, dtype=np.int64)  # arguments the current term still needs
        self.length = np.zeros(count, dtype=np.int64)  # tokens in the current term
        self.terms = np.zeros(count, dtype=np.int64)
        self.used = np.zeros(count, dtype=np.int64)
        self.done = np.zeros(count, dtype=bool)

    def choices(self, usable: BoolArray) -> BoolArray:
        """Tokens that can still lead to a valid theory. ``usable`` marks what exists here."""
        between = self.owed == 0
        still_owed = np.where(between, 1, self.owed)[:, None] - 1 + ARITY[None]
        length = np.where(between, 0, self.length)[:, None] + 1
        room = MAX_TOKENS - 1 - self.used[:, None]
        fits = (length + still_owed <= MAX_TERM_TOKENS) & (1 + still_owed <= room)
        fits &= (~between | (self.terms < MAX_TERMS))[:, None]
        fits &= usable[None]
        fits[:, STOP] = between & (self.terms > 0)
        fits[self.done] = False
        result: BoolArray = fits
        return result

    def put(self, tokens: IntArray) -> None:
        """Write one token on every slate that is not finished."""
        live = ~self.done
        stop = live & (tokens == STOP)
        write = live & ~stop
        between = self.owed == 0
        self.terms[write & between] += 1
        self.length = np.where(write, np.where(between, 0, self.length) + 1, self.length)
        owed = np.where(between, 1, self.owed) - 1 + ARITY[np.maximum(tokens, 0)]
        self.owed = np.where(write, owed, self.owed)
        self.used[write] += 1
        self.done |= stop


def split(program: Program) -> list[Program]:
    """The terms of a theory."""
    terms: list[Program] = []
    begin, owed = 0, 0
    for place, token in enumerate(program):
        owed = (1 if owed == 0 else owed) - 1 + int(ARITY[token])
        if owed == 0:
            terms.append(program[begin : place + 1])
            begin = place + 1
    if owed:
        raise ValueError("the theory stops in the middle of a term")
    return terms


def spell(program: Program) -> tuple[str, ...]:
    """The theory in the theory language, one string per term."""
    return tuple(_spell(list(term))[0] for term in split(program))


def _spell(tokens: list[int]) -> tuple[str, list[int]]:
    name, rest = TOKENS[tokens[0]], tokens[1:]
    if name not in OPERATIONS:
        return name, rest
    first, rest = _spell(rest)
    if OPERATIONS[name] == 1:
        return f"{name}({first})", rest
    second, rest = _spell(rest)
    return f"({first} {'*' if name == 'mul' else '-'} {second})", rest


def describe(program: Program) -> str:
    """The same theory in words."""
    parts = list(dict.fromkeys(_describe(list(term))[0] for term in split(program)))
    if len(parts) == 1:
        return parts[0]
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _describe(tokens: list[int]) -> tuple[str, list[int]]:
    name, rest = TOKENS[tokens[0]], tokens[1:]
    if name in FACTS:
        return FACTS[name], rest
    first, rest = _describe(rest)
    if name in ("pos", "neg", "abs"):
        how = {"pos": "a high", "neg": "a low", "abs": "an unusual"}[name]
        return f"{how} {first}", rest
    second, rest = _describe(rest)
    return f"{first} {'on' if name == 'mul' else 'minus'} {second}", rest


def random_programs(count: int, usable: BoolArray, rng: np.random.Generator) -> list[Program]:
    """Valid theories from a coin-flipping writer that has never learned anything."""
    flat = np.where(ARITY > 0, 0.6, 0.0)
    flat[STOP] = 3.2  # About as likely to stop as to go on.
    scores = np.tile(flat, (count, 1))
    return sample(count, usable, rng, lambda tokens, step: scores)


def sample(count: int, usable: BoolArray, rng: np.random.Generator, score: Scorer) -> list[Program]:
    """Draw theories token by token from any function that scores the next token."""
    tokens = np.full((count, MAX_TOKENS), -1, dtype=np.int64)
    slates = Slates(count)
    for step in range(MAX_TOKENS):
        if slates.done.all():
            break
        choices = slates.choices(usable)
        logits = np.where(choices, score(tokens, step), -np.inf)
        pick = np.argmax(logits + rng.gumbel(size=logits.shape), axis=1)
        pick = np.where(slates.done, -1, pick)
        tokens[:, step] = pick
        slates.put(pick)
    return [tuple(int(t) for t in row if t >= 0 and t != STOP) for row in tokens]


def pad(programs: Sequence[Program]) -> IntArray:
    """Theories as one rectangular array: tokens, then ``end``, then ``-1``."""
    out = np.full((len(programs), MAX_TOKENS), -1, dtype=np.int64)
    for row, program in enumerate(programs):
        out[row, : len(program)] = program
        out[row, len(program)] = STOP
    return out
