"""Everything the website shows, taken straight from a finished run."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any

import numpy as np

from errata.contestants import NAMES, Member, Name
from errata.eia930 import NAMES as GRID_NAMES
from errata.panel import FloatArray
from errata.replay import Replay
from errata.verdict import judge

_LABELS: dict[Name, tuple[str, str]] = {
    "mind": ("The Mind", "Writes new theories from its own mistakes."),
    "twin": (
        "The Twin",
        "The same creature, frozen on day one. Refits weekly, learns nothing new.",
    ),
    "blind": ("Blind writer", "Writes as many theories as the Mind without seeing its mistakes."),
    "rule": ("Standard method", "A normal regression on recent misses. No theories."),
    "official": ("Official forecast", "What each grid operator published itself."),
}
DOT_FIELDS = ("official", "twin", "mind")
DOT_UNIT = 0.0005
"""Misses are stored as whole multiples of this share of a normal hour."""


def season(replay: Replay, *, title: str, writer: str) -> dict[str, Any]:
    """The run as JSON."""
    protocol, panel, start = replay.protocol, replay.panel, replay.start
    days = 7 * protocol.weeks
    verdict = judge(replay)
    mind = replay.runs["mind"]

    def day(index: int) -> str:
        return panel.day_at(index).isoformat()

    return {
        "title": title,
        "writer": writer,
        "protocol": {"digest": protocol.digest(), **protocol.model_dump(mode="json")},
        "first_day": day(start),
        "last_day": day(start + days - 1),
        "days": days,
        "first_hour": protocol.first_hour,
        "hours": 25 - protocol.first_hour,
        "forecasts": int(np.isfinite(mind.correction).sum()),
        "verdict": verdict.model_dump(),
        "contestants": [
            {
                "id": name,
                "label": _LABELS[name][0],
                "about": _LABELS[name][1],
                "score": _round(float(np.nanmean(replay.scaled(name)))),
                "typical_miss": _round(float(np.nanmean(replay.runs[name].miss)), 5),
                "theories": len(replay.runs[name].alive),
            }
            for name in ("mind", "twin", "blind", "rule", "official")
        ],
        "race": _race(replay),
        "grids": [
            {
                "id": code,
                "name": GRID_NAMES.get(code, code),
                "normal_mw": round(float(np.nanmean(panel.demand[row, : protocol.reference_days]))),
                "official": _round(float(np.nanmean(replay.runs["official"].miss[row])), 5),
                "twin": _round(float(np.nanmean(replay.runs["twin"].miss[row])), 5),
                "mind": _round(float(np.nanmean(mind.miss[row])), 5),
            }
            for row, code in enumerate(panel.streams)
        ],
        "theories": [_theory(m, replay) for m in (*mind.alive, *mind.dead)],
        "failed": [
            {
                "day": a.day - start,
                "title": a.theory.title,
                "terms": a.theory.terms,
                "gain": _round(a.result.gain, 5),
                "p": _round(a.result.p, 4),
            }
            for a in mind.attempts
            if not a.result.passed
        ],
        "exams": len(mind.attempts),
    }


def _theory(member: Member, replay: Replay) -> dict[str, Any]:
    """One theory's life, with how much each week it really helped."""
    start, days = replay.start, 7 * replay.protocol.weeks
    run = replay.runs["mind"]
    push = member.push[:, start : start + days]
    scale = np.nanmean(replay.panel.demand[:, : replay.protocol.reference_days], axis=(1, 2))
    y = (replay.panel.demand - replay.panel.forecast)[
        :, start : start + days, replay.protocol.first_hour - 1 :
    ] / scale[:, None, None]
    miss = y - run.correction
    saved = np.abs(miss + push) - np.abs(miss)
    usable = np.isfinite(saved)
    weekly = np.where(usable, saved, 0.0).reshape(len(saved), -1, 7, saved.shape[2])
    counts = usable.reshape(weekly.shape).sum(axis=(0, 2, 3))
    by_week = [
        None if n == 0 else _round(float(v / n), 6)
        for v, n in zip(weekly.sum(axis=(0, 2, 3)), counts, strict=True)
    ]
    by_grid = np.where(usable, saved, 0.0).sum(axis=(1, 2)) / np.maximum(usable.sum(axis=(1, 2)), 1)
    order = np.argsort(-by_grid)
    return {
        "id": member.theory.id,
        **member.theory.model_dump(exclude={"terms"}),
        "terms": member.theory.terms,
        "born": max(member.born - start, 0) if member.exam else None,
        "died": None if member.died is None else member.died - start,
        "exam": None
        if member.exam is None
        else {"gain": _round(member.exam.gain, 5), "p": _round(member.exam.p, 6)},
        "saved_by_week": by_week,
        "helps_most": [replay.panel.streams[i] for i in order[:3] if by_grid[i] > 0],
        "hurts_most": [replay.panel.streams[i] for i in order[::-1][:2] if by_grid[i] < 0],
    }


def _race(replay: Replay) -> list[dict[str, Any]]:
    """The Mind's lead over each rival using all weeks so far, week by week."""
    rows = []
    for week in range(4, replay.protocol.weeks + 1):
        row: dict[str, Any] = {
            "week": week,
            "day": (replay.panel.day_at(replay.start) + timedelta(days=7 * week - 1)).isoformat(),
        }
        for rival in ("twin", "rule", "blind"):
            gain = replay.gain("mind", rival, slice(0, week))
            row[rival] = [_round(gain.value, 5), _round(gain.low, 5), _round(gain.high, 5)]
        rows.append(row)
    return rows


def dots(replay: Replay) -> bytes:
    """Every single forecast as three signed 16-bit misses: official, Twin, Mind.

    Order is grid, then day, then hour. ``-32768`` marks an hour with no usable reading.
    """
    protocol = replay.protocol
    days = slice(replay.start, replay.start + 7 * protocol.weeks)
    panel = replay.panel
    scale = np.nanmean(panel.demand[:, : protocol.reference_days], axis=(1, 2))[:, None, None]
    y = ((panel.demand - panel.forecast) / scale)[:, days, protocol.first_hour - 1 :]
    misses: list[FloatArray] = [y - replay.runs[_dot_name(f)].correction for f in DOT_FIELDS]
    stacked = np.stack(misses, axis=-1) / DOT_UNIT
    usable = np.isfinite(stacked)
    whole = np.clip(np.rint(np.where(usable, stacked, 0.0)), -32767, 32767)
    return np.where(usable, whole, -32768).astype("<i2").tobytes()


def describe_dots(file: str, points: bytes) -> dict[str, Any]:
    """What a reader needs to unpack the dots and to check them."""
    return {
        "file": file,
        "sha256": hashlib.sha256(points).hexdigest(),
        "unit": DOT_UNIT,
        "fields": DOT_FIELDS,
    }


def _dot_name(field: str) -> Name:
    return next(n for n in NAMES if n == field)


def _round(value: float, places: int = 4) -> float:
    return round(value, places)
