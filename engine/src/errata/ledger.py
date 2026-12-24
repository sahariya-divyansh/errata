"""An append-only record that shows if anybody changed the past.

Each entry carries the fingerprint of the entry before it and of the file it seals. Changing
one old forecast changes its fingerprint, which breaks every entry after it. The ledger is
committed to a public Git repository, whose timestamps the team does not control.

The format is deliberately simple enough to re-check in a browser: the fingerprint of an entry
is the SHA-256 of its own fields as compact JSON with sorted keys, without the ``hash`` field.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

GENESIS = "0" * 64
Kind = Literal["protocol", "replay", "lesson", "forecast", "outcome"]


class LedgerError(ValueError):
    """The record does not add up."""


class Entry(BaseModel):
    model_config = ConfigDict(frozen=True)

    seq: int
    kind: Kind
    title: str
    sealed_at: str
    file: str
    sha256: str
    prev: str
    hash: str


def canonical_json(value: Any) -> bytes:
    """The one byte string a value is allowed to have when it is fingerprinted."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def _fingerprint(fields: dict[str, Any]) -> str:
    return hashlib.sha256(
        canonical_json({k: v for k, v in fields.items() if k != "hash"})
    ).hexdigest()


class Ledger:
    """A folder holding ``ledger.jsonl`` and the files it seals."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.path = folder / "ledger.jsonl"

    def entries(self) -> list[Entry]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [Entry.model_validate_json(line) for line in lines if line]

    def seal(
        self, kind: Kind, title: str, file: str, content: bytes, now: datetime | None = None
    ) -> Entry:
        """Write ``content`` to ``file`` and add it to the record.

        A sealed file is never written twice; a correction is a new entry.
        """
        target = self.folder / file
        if target.exists():
            raise LedgerError(f"{file} is already sealed")
        past = self.entries()
        fields: dict[str, Any] = {
            "seq": len(past),
            "kind": kind,
            "title": title,
            "sealed_at": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "file": file,
            "sha256": hashlib.sha256(content).hexdigest(),
            "prev": past[-1].hash if past else GENESIS,
        }
        entry = Entry(**fields, hash=_fingerprint(fields))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        with self.path.open("a", encoding="utf-8", newline="\n") as out:
            out.write(canonical_json(entry.model_dump()).decode() + "\n")
        return entry

    def verify(self) -> int:
        """Re-check every link and every file. Returns how many entries were checked."""
        prev = GENESIS
        entries = self.entries()
        for position, entry in enumerate(entries):
            where = f"entry {position} ({entry.title})"
            if entry.seq != position or entry.prev != prev:
                raise LedgerError(f"{where} does not follow the entry before it")
            if entry.hash != _fingerprint(entry.model_dump()):
                raise LedgerError(f"{where} was edited after it was sealed")
            target = self.folder / entry.file
            if not target.exists():
                raise LedgerError(f"{where} has lost its file")
            if hashlib.sha256(target.read_bytes()).hexdigest() != entry.sha256:
                raise LedgerError(f"{where} seals a file that has since changed")
            prev = entry.hash
        return len(entries)
