"""Programs a neural writer can spell, one token at a time.

A program is written in prefix order: an operation first, then its arguments. That makes it
easy to guarantee that whatever the network picks is a valid theory. At every step the only
tokens on offer are the ones that can still be finished within the length limit.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

from errata.panel import BoolArray, FloatArray, IntArray

FACTS: dict[str, str] = {
    "err(1)": "yesterday's miss at this hour",
    "err(2)": "the miss two days ago",
    "err(3)": "the miss three days ago",
    "err(7)": "last week's miss",
    "err(14)": "the miss two weeks ago",
    "err_eve(1)": "last night's miss",
    "err_day(1)": "yesterday's overall miss",
    "err_day(2)": "the overall miss two days ago",
    "err_avg(3)": "the past three days of misses",
    "err_avg(7)": "the past week of misses",
    "err_avg(14)": "the past two weeks of misses",
    "err_avg(28)": "the past month of misses",
    "others(1)": "how wrong other grids were yesterday",
    "load(1)": "how much power was used yesterday",
    "load(7)": "how much power was used last week",
    "fc": "how high today's forecast is",
    "fc_shape": "how peaky today's forecast is",
    "fc_peak": "how high today's peak is forecast to be",
    "fc_change(1)": "the jump from yesterday's forecast",
    "fc_change(7)": "the jump from last week's forecast",
    "hour_sin(1)": "how late in the day it is",
    "hour_cos(1)": "how close to midnight it is",
    "hour_sin(2)": "early or late evening",
    "hour_cos(2)": "the evening peak",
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
    "heat": "how hot it will be",
    "chill": "how cold it will be",
    "sun": "how sunny it will be",
    "humid": "how humid it will be",
    "warming(1)": "how much warmer it is than yesterday",
    "warming(7)": "how much warmer it is than last week",
}
WEATHER_FACTS = frozenset({"heat", "chill", "sun", "humid", "warming(1)", "warming(7)"})
OPERATIONS: dict[str, int] = {"mul": 2, "sub": 2, "pos": 1, "neg": 1, "abs": 1}

TOKENS: tuple[str, ...] = (*OPERATIONS, *FACTS)
ARITY = np.array([OPERATIONS.get(t, 0) for t in TOKENS])
START = len(TOKENS)
"""Fed to the network before the first token."""

MAX_TOKENS = 6


def allowed(open_slots: FloatArray, used: int, facts: BoolArray) -> BoolArray:
    """Which tokens each unfinished program may use next.

    Args:
        open_slots: How many arguments each program still owes.
        used: Tokens written so far.
        facts: Which tokens exist in this world, for example whether there is weather.
    """
    finished = open_slots[:, None] == 0
    needs = open_slots[:, None] - 1 + ARITY[None]
    fits = needs <= MAX_TOKENS - used - 1
    # A program that is only one bare operation deep must still end in a fact.
    result: BoolArray = np.where(finished, False, fits & facts[None])
    return result


def spell(tokens: Sequence[int]) -> str:
    """Turn a finished program into the theory language."""
    text, rest = _spell(list(tokens))
    if rest:
        raise ValueError("the program has tokens left over")
    return text


def _spell(tokens: list[int]) -> tuple[str, list[int]]:
    name, rest = TOKENS[tokens[0]], tokens[1:]
    if name not in OPERATIONS:
        return name, rest
    first, rest = _spell(rest)
    if OPERATIONS[name] == 1:
        return f"{name}({first})", rest
    second, rest = _spell(rest)
    return f"({first} {'*' if name == 'mul' else '-'} {second})", rest


def describe(tokens: Sequence[int]) -> str:
    """The same program in words."""
    return _describe(list(tokens))[0]


def _describe(tokens: list[int]) -> tuple[str, list[int]]:
    name, rest = TOKENS[tokens[0]], tokens[1:]
    if name in FACTS:
        return FACTS[name], rest
    first, rest = _describe(rest)
    if name == "pos":
        return f"{first}, when high", rest
    if name == "neg":
        return f"{first}, when low", rest
    if name == "abs":
        return f"the size of {first}", rest
    second, rest = _describe(rest)
    return (f"{first} with {second}" if name == "mul" else f"{first} against {second}"), rest


Program = tuple[int, ...]
Scorer = Callable[[IntArray, int], FloatArray]
"""Given the tokens so far and the step, scores every possible next token."""


def random_programs(count: int, facts: BoolArray, rng: np.random.Generator) -> list[Program]:
    """Valid programs from a coin-flipping writer that has never learned anything."""
    flat = np.tile(np.where(ARITY > 0, 0.9, 0.0), (count, 1))
    return sample(count, facts, rng, lambda tokens, step: flat)


def sample(count: int, facts: BoolArray, rng: np.random.Generator, score: Scorer) -> list[Program]:
    """Draw programs token by token from any function that scores the next token."""
    tokens = np.full((count, MAX_TOKENS), -1, dtype=np.int64)
    owed = np.ones(count)
    for step in range(MAX_TOKENS):
        live = owed > 0
        if not live.any():
            break
        logits = np.where(allowed(owed, step, facts), score(tokens, step), -np.inf)
        pick = np.argmax(logits + rng.gumbel(size=logits.shape), axis=1)
        tokens[live, step] = pick[live]
        owed[live] += ARITY[pick[live]] - 1
    return [tuple(int(t) for t in row if t >= 0) for row in tokens]


def pad(programs: Sequence[Program]) -> IntArray:
    """Programs as one rectangular array, ``-1`` after each ends."""
    out = np.full((len(programs), MAX_TOKENS), -1, dtype=np.int64)
    for row, program in enumerate(programs):
        out[row, : len(program)] = program
    return out
