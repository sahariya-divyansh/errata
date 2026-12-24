"""What a theory writer receives, and what it must return."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol as Interface

from errata.atoms import Atoms
from errata.panel import BoolArray, FloatArray
from errata.theory import Theory


@dataclass(frozen=True)
class Briefing:
    """Everything a writer may know when a round begins.

    ``leftover`` is what the current theories still fail to explain, with every hidden day
    blanked out. A writer that is not allowed to learn from its mistakes gets ``None``.
    """

    round: int
    atoms: Atoms
    visible: BoolArray
    leftover: FloatArray | None
    alive: Sequence[Theory]
    dead: Sequence[Theory]
    failed: Sequence[Theory] = ()
    """Ideas that failed the exam lately. Asking the same question again is a wasted exam."""


class Writer(Interface):
    """Writes candidate theories. It has no say in whether they are kept."""

    def propose(self, briefing: Briefing, count: int) -> list[Theory]:
        """Return up to ``count`` new theories, best guess first."""
        ...
