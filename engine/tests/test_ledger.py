from __future__ import annotations

import json
from pathlib import Path

import pytest

from errata.ledger import Ledger, LedgerError


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    ledger = Ledger(tmp_path)
    ledger.seal("protocol", "Rules", "rules.json", b'{"weeks":26}')
    ledger.seal("forecast", "Monday", "forecasts/1.json", b"[1,2]")
    ledger.seal("outcome", "Monday", "outcomes/1.json", b"[1,3]")
    return ledger


def test_an_honest_record_verifies(ledger: Ledger) -> None:
    assert ledger.verify() == 3


def test_changing_a_forecast_is_caught(ledger: Ledger) -> None:
    (ledger.folder / "forecasts/1.json").write_bytes(b"[1,3]")
    with pytest.raises(LedgerError, match="has since changed"):
        ledger.verify()


def test_rewriting_an_entry_is_caught(ledger: Ledger) -> None:
    lines = ledger.path.read_text().splitlines()
    entry = json.loads(lines[1])
    entry["sealed_at"] = "2020-01-01T00:00:00Z"
    lines[1] = json.dumps(entry)
    ledger.path.write_text("\n".join(lines))
    with pytest.raises(LedgerError, match="edited after it was sealed"):
        ledger.verify()


def test_removing_an_entry_is_caught(ledger: Ledger) -> None:
    lines = ledger.path.read_text().splitlines()
    ledger.path.write_text("\n".join([lines[0], lines[2]]))
    with pytest.raises(LedgerError, match="does not follow"):
        ledger.verify()


def test_a_sealed_file_cannot_be_written_twice(ledger: Ledger) -> None:
    with pytest.raises(LedgerError, match="already sealed"):
        ledger.seal("forecast", "Again", "forecasts/1.json", b"[9]")
    assert ledger.verify() == 3
