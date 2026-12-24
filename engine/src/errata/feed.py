"""The last few days of demand and forecasts, straight from the public EIA grid monitor.

The bulk files arrive a day after the fact. The monitor's own data service is current to the
hour and needs no key, so it fills the gap between the archive and this morning.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np

from errata.eia930 import blank_bad_hours
from errata.panel import HOURS, FloatArray, Panel
from errata.weather import STATIONS

URL = "https://www.eia.gov/electricity/930-api/region_data/series_data"
_CHUNK_DAYS = 5
"""Keeps each reply under the service's limit of 10,000 readings."""


def extend(
    panel: Panel,
    until: date,
    *,
    client: httpx.Client | None = None,
    pause: Callable[[float], None] = time.sleep,
) -> Panel:
    """``panel`` with every day after its end up to and including ``until``."""
    extra = (until - panel.last_day).days
    if extra <= 0:
        return panel
    first = panel.last_day + timedelta(days=1)
    shape = (len(panel.streams), extra, HOURS)
    demand, forecast = np.full(shape, np.nan), np.full(shape, np.nan)
    rows = {stream: row for row, stream in enumerate(panel.streams)}
    clocks = {stream: ZoneInfo(STATIONS[stream][0]) for stream in panel.streams}
    http = client or httpx.Client(timeout=90, follow_redirects=True)

    start = first
    while start <= until:
        stop = min(start + timedelta(days=_CHUNK_DAYS - 1), until)
        for series in _ask(http, panel.streams, start, stop):
            stream = series["RESPONDENT_ID"]
            target = demand if series["TYPE_ID"] == "D" else forecast
            for stamp, value in zip(
                series["VALUES"]["DATES"], series["VALUES"]["DATA"], strict=True
            ):
                if value is not None:
                    _place(target[rows[stream]], stamp, float(value), clocks[stream], first)
        start = stop + timedelta(days=1)
        if start <= until:
            pause(1.0)
    demand, forecast = blank_bad_hours(demand, forecast, keep_waiting=True)
    return Panel(
        panel.streams,
        panel.first_day,
        np.concatenate([panel.demand, demand], axis=1),
        np.concatenate([panel.forecast, forecast], axis=1),
    )


def _place(grid: FloatArray, stamp: str, value: float, clock: ZoneInfo, first: date) -> None:
    """Stamps mark the end of an hour in UTC. The grid is in local clock hours."""
    ends = datetime.strptime(stamp, "%m/%d/%Y %H:%M:%S").replace(tzinfo=UTC)
    began = (ends - timedelta(hours=1)).astimezone(clock)
    day = (began.date() - first).days
    if 0 <= day < len(grid):
        grid[day, began.hour] = value


def _ask(
    http: httpx.Client, streams: tuple[str, ...], start: date, stop: date
) -> list[dict[str, Any]]:
    # Local days reach into the next UTC day.
    query: list[tuple[str, str | int | float | bool | None]] = [
        ("type[0]", "D"),
        ("type[1]", "DF"),
        ("start", start.strftime("%m%d%Y 00:00:00")),
        ("end", (stop + timedelta(days=1)).strftime("%m%d%Y 09:00:00")),
        ("frequency", "hourly"),
        ("timezone", "UTC"),
        ("limit", 10_000),
        ("offset", 0),
    ]
    query += [(f"respondent[{i}]", stream) for i, stream in enumerate(streams)]
    for attempt in range(6):
        try:
            response = http.get(URL, params=query)
            response.raise_for_status()
            break
        except httpx.HTTPError:
            if attempt == 5:
                raise
            time.sleep(5.0 * (attempt + 1))
    reply = response.json()[0]
    if reply["totalCount"] > reply["recordCount"]:
        raise RuntimeError("the grid monitor cut its reply short; ask for fewer days at a time")
    series: list[dict[str, Any]] = reply["data"]
    return series
