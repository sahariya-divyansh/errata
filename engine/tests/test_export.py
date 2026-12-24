from __future__ import annotations

import json

import numpy as np
import pytest
from worlds import SMALL, world

from errata.export import DOT_FIELDS, DOT_UNIT, dots, season
from errata.panel import Panel
from errata.replay import Replay, replay


@pytest.fixture(scope="module")
def result() -> Replay:
    panel = world(pattern=0.5)
    demand = panel.demand.copy()
    demand[0, -10] = np.nan  # one day with no readings
    return replay(Panel(panel.streams, panel.first_day, demand, panel.forecast), SMALL)


def test_the_season_file_is_plain_json(result: Replay) -> None:
    summary = json.loads(json.dumps(season(result, title="T", writer="search"), allow_nan=False))
    assert summary["days"] == 7 * SMALL.weeks
    assert {c["id"] for c in summary["contestants"]} == set(result.runs)
    assert (
        len(summary["failed"]) + sum(t["exam"] is not None for t in summary["theories"])
        <= (summary["exams"])
    )
    learned = [t for t in summary["theories"] if t["exam"]]
    assert learned and all(len(t["saved_by_week"]) == SMALL.weeks for t in learned)


def test_dots_hold_every_forecast(result: Replay) -> None:
    raw = np.frombuffer(dots(result), dtype="<i2")
    grid = raw.reshape(len(result.panel.streams), 7 * SMALL.weeks, -1, len(DOT_FIELDS))
    missing = (grid == -32768).all(axis=-1)
    assert missing.sum() == grid.shape[2]  # exactly the one blank day

    usable = np.where(missing[..., None], 0, grid) * DOT_UNIT
    for column, name in enumerate(DOT_FIELDS):
        shown = np.abs(usable[..., column]).sum() / (~missing).sum()
        scored = np.nanmean(result.runs[name].miss)
        assert shown == pytest.approx(scored, rel=0.02)
