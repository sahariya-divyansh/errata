from __future__ import annotations

import json
from typing import Any

import anthropic
import httpx2
import numpy as np
import pytest
from worlds import SMALL, world

from errata.atoms import Atoms
from errata.theory import FOUNDERS
from errata.writers.base import Briefing
from errata.writers.model import Budget, BudgetError, ModelWriter, brief

GOOD = {
    "title": "Jumps are underestimated",
    "story": "Forecasts lean on yesterday.",
    "terms": ["fc_change(1)"],
    "mind_changer": "Misses stop following jumps.",
}
EVIL = {**GOOD, "title": "Sneaky", "terms": ["__import__('os')"]}


def briefing(*, seeing: bool = True) -> Briefing:
    panel = world(grids=3)
    atoms = Atoms(panel, SMALL.reference_days, SMALL.first_hour)
    visible = np.zeros(panel.days, dtype=bool)
    visible[100:300] = True
    leftover = np.where(visible[None, :, None], atoms.error[:, :, atoms.window], np.nan)
    return Briefing(0, atoms, visible, leftover if seeing else None, list(FOUNDERS), [])


def writer(
    theories: list[dict[str, Any]], sent: list[dict[str, Any]], limit: float = 5
) -> ModelWriter:
    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        body = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-6",
            "content": [{"type": "text", "text": json.dumps({"theories": theories})}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 2000, "output_tokens": 1000},
        }
        return httpx2.Response(200, json=body)

    client = anthropic.Anthropic(
        api_key="test",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(answer)),
    )
    return ModelWriter(Budget(limit), client)


def test_it_returns_valid_theories_and_drops_the_rest() -> None:
    sent: list[dict[str, Any]] = []
    model = writer([GOOD, EVIL], sent)
    theories = model.propose(briefing(), 8)
    assert [t.title for t in theories] == ["Jumps are underestimated"]
    assert theories[0].author == "model"
    assert model.budget.spent_usd == pytest.approx(2000 * 4e-6 + 1000 * 20e-6)


def test_the_budget_stops_the_call_before_it_is_made() -> None:
    sent: list[dict[str, Any]] = []
    with pytest.raises(BudgetError):
        writer([GOOD], sent, limit=0.10).propose(briefing(), 8)
    assert sent == []


def test_the_briefing_is_masked() -> None:
    text = brief(briefing())
    assert "2024" not in text and "2025" not in text
    assert "G0" not in text and "grid 00" in text


def test_a_blind_writer_is_told_nothing_about_its_mistakes() -> None:
    assert "still_get_wrong" in brief(briefing())
    assert "still_get_wrong" not in brief(briefing(seeing=False))
