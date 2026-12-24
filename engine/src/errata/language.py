"""The small language theories are written in.

A theory is code, and some of that code is written by a language model. Running arbitrary
Python from a model would be unsafe, so a term is a single expression that is parsed, checked
node by node against an allow-list, and evaluated by walking the tree. There is no ``eval``,
no attribute access, no names beyond the atoms, and no loops.

>>> parse("where(holiday, err(7), 0) * hour_sin(1)")  # doctest: +ELLIPSIS
<ast...>
"""

from __future__ import annotations

import ast
from collections.abc import Callable

import numpy as np

from errata.atoms import Atoms
from errata.panel import FloatArray

MAX_NODES = 60
MAX_LENGTH = 240
_LIMIT = 1e3


class TheoryError(ValueError):
    """The expression is not a valid term. The message is safe to show to its author."""


_BINARY: dict[type[ast.operator], Callable[..., FloatArray]] = {
    ast.Add: np.add,
    ast.Sub: np.subtract,
    ast.Mult: np.multiply,
}
_COMPARE: dict[type[ast.cmpop], Callable[..., FloatArray]] = {
    ast.Gt: np.greater,
    ast.GtE: np.greater_equal,
    ast.Lt: np.less,
    ast.LtE: np.less_equal,
}


def _where(test: FloatArray, a: FloatArray, b: FloatArray) -> FloatArray:
    chosen: FloatArray = np.where(test > 0, a, b)
    return chosen


_FUNCTIONS: dict[str, tuple[int, Callable[..., FloatArray]]] = {
    "abs": (1, np.abs),
    "pos": (1, lambda x: np.maximum(x, 0.0)),
    "neg": (1, lambda x: np.minimum(x, 0.0)),
    "tanh": (1, np.tanh),
    "min": (2, np.minimum),
    "max": (2, np.maximum),
    "where": (3, _where),
}


def parse(source: str) -> ast.expr:
    """Parse one term and check its size. Names are checked during evaluation."""
    if len(source) > MAX_LENGTH:
        raise TheoryError(f"a term may be at most {MAX_LENGTH} characters")
    try:
        tree = ast.parse(source, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise TheoryError(f"not a valid expression: {source!r}") from error
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise TheoryError("the term is too complicated; split it into two")
    return tree


def canonical(source: str) -> str:
    """One spelling per expression, used to spot duplicates."""
    return ast.unparse(parse(source))


def evaluate(source: str, atoms: Atoms) -> FloatArray:
    """Compute a term for every grid, day and predicted hour."""
    value = _walk(parse(source), atoms)
    shape = atoms.error[:, :, atoms.window].shape
    result = np.broadcast_to(np.asarray(value, dtype=np.float64), shape)
    if not np.isfinite(result).all():
        raise TheoryError("the term produces values that are not numbers")
    return np.clip(result, -_LIMIT, _LIMIT)


def _walk(node: ast.expr, atoms: Atoms) -> FloatArray:
    match node:
        case ast.Constant(value=bool() | int() | float() as number) if abs(number) <= _LIMIT:
            return np.asarray(float(number))
        case ast.Name(id=name) if atoms.names.get(name) == 0:
            return atoms.get(name)
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_walk(operand, atoms)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINARY:
            return _BINARY[type(op)](_walk(left, atoms), _walk(right, atoms))
        case ast.Compare(left=left, ops=[op], comparators=[right]) if type(op) in _COMPARE:
            test = _COMPARE[type(op)](_walk(left, atoms), _walk(right, atoms))
            return np.asarray(test, dtype=np.float64)
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            return _call(name, args, atoms)
    raise TheoryError(f"not allowed in a theory: {ast.unparse(node)!r}")


def _call(name: str, args: list[ast.expr], atoms: Atoms) -> FloatArray:
    if name in _FUNCTIONS:
        arity, function = _FUNCTIONS[name]
        if len(args) != arity:
            raise TheoryError(f"{name} takes {arity} argument(s), got {len(args)}")
        return function(*(_walk(a, atoms) for a in args))
    if name in atoms.names:
        numbers = []
        for arg in args:
            if not (isinstance(arg, ast.Constant) and type(arg.value) is int):
                raise TheoryError(f"{name} takes plain whole numbers")
            numbers.append(arg.value)
        try:
            return atoms.get(name, *numbers)
        except ValueError as error:
            raise TheoryError(str(error)) from error
    raise TheoryError(f"unknown name: {name}")
