"""Weather as it was forecast that morning, not as it turned out.

Most weather archives hold values close to what really happened. Using one here would let a
theory see the afternoon it is supposed to predict. The US National Weather Service issues a
station forecast (the National Blend of Models) four times a day, and the Iowa Environmental
Mesonet keeps every one with the time it was issued. For each day we read only runs issued by
07:00 UTC, which is the middle of the night in America.

The forecasts are public domain. The archive is run by a university, so requests are slow and
polite, and every station-year is cached.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import pandas as pd

from errata.panel import HOURS, FloatArray

URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py"
ISSUED_BY_HOUR = 7
"""Latest run, in UTC hours, that may be used for the same day."""

COLUMNS = {"tmp": "temperature", "dpt": "dew_point", "sol": "sunshine"}
FIELDS = tuple(COLUMNS.values())

_PACIFIC, _MOUNTAIN = "America/Los_Angeles", "America/Denver"
_CENTRAL, _EASTERN = "America/Chicago", "America/New_York"
_ARIZONA = "America/Phoenix"
_EASTERN_FIXED = "Etc/GMT+5"  # Eastern standard time all year.

STATIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "AECI": (_CENTRAL, ("KSGF",)),
    "AVA": (_PACIFIC, ("KGEG",)),
    "AZPS": (_ARIZONA, ("KPHX",)),
    "BANC": (_PACIFIC, ("KSAC",)),
    "BPAT": (_PACIFIC, ("KSEA",)),
    "CISO": (_PACIFIC, ("KONT", "KFAT", "KSJC")),
    "CPLE": (_EASTERN, ("KRDU",)),
    "DUK": (_EASTERN, ("KCLT",)),
    "EPE": (_ARIZONA, ("KELP",)),
    "ERCO": (_CENTRAL, ("KDFW", "KIAH", "KSAT")),
    "FMPP": (_EASTERN, ("KMCO",)),
    "FPL": (_EASTERN, ("KMIA", "KPBI")),
    "IPCO": (_PACIFIC, ("KBOI",)),
    "ISNE": (_EASTERN, ("KBOS", "KBDL")),
    "JEA": (_EASTERN, ("KJAX",)),
    "LDWP": (_PACIFIC, ("KBUR",)),
    "LGEE": (_EASTERN_FIXED, ("KSDF",)),
    "MISO": (_EASTERN_FIXED, ("KMSP", "KDTW", "KIND")),
    "NEVP": (_PACIFIC, ("KLAS",)),
    "NWMT": (_MOUNTAIN, ("KBIL",)),
    "NYIS": (_EASTERN, ("KLGA",)),
    "PACE": (_MOUNTAIN, ("KSLC",)),
    "PACW": (_PACIFIC, ("KSLE",)),
    "PGE": (_PACIFIC, ("KPDX",)),
    "PJM": (_EASTERN, ("KPHL", "KCMH", "KORD")),
    "PNM": (_ARIZONA, ("KABQ",)),
    "PSCO": (_MOUNTAIN, ("KDEN",)),
    "SC": (_EASTERN, ("KMYR",)),
    "SCEG": (_EASTERN, ("KCAE",)),
    "SCL": (_PACIFIC, ("KBFI",)),
    "SOCO": (_CENTRAL, ("KATL", "KBHM")),
    "SRP": (_ARIZONA, ("KPHX",)),
    "SWPP": (_CENTRAL, ("KOKC", "KMCI")),
    "TEC": (_EASTERN, ("KTPA",)),
    "TEPC": (_ARIZONA, ("KTUS",)),
    "TVA": (_CENTRAL, ("KBNA", "KMEM")),
}
"""Each grid's clock and one to three airports near its largest cities, averaged.

Clocks are the ones the grids report in, checked against the UTC column of EIA-930. Six differ
from local time: Idaho reports in Pacific time, for instance, and the Midwest never moves its
clocks forward.
"""


class BusyError(RuntimeError):
    """The archive asked us to slow down and did not relent."""


@dataclass(frozen=True)
class Weather:
    """That morning's weather forecast on the same ``streams x days x 24`` grid as the panel."""

    first_day: date
    values: Mapping[str, FloatArray]

    def save(self, path: Path) -> None:
        np.savez_compressed(
            path,
            first_day=np.array(self.first_day.isoformat()),
            **{k: v.astype(np.float32) for k, v in self.values.items()},  # type: ignore[arg-type]
        )

    @classmethod
    def load(cls, path: Path) -> Weather:
        with np.load(path, allow_pickle=False) as raw:
            return cls(
                date.fromisoformat(str(raw["first_day"])),
                {name: raw[name].astype(np.float64) for name in FIELDS},
            )


def stations(streams: tuple[str, ...]) -> list[str]:
    """Every station needed for these grids, each once."""
    return list(dict.fromkeys(s for stream in streams for s in STATIONS[stream][1]))


def download(
    station: str,
    first: date,
    last: date,
    *,
    client: httpx.Client,
    pause: Callable[[float], None] = time.sleep,
) -> pd.DataFrame:
    """Every usable run issued for one station from the evening before ``first`` to ``last``."""
    query = {
        "station": station,
        "model": "NBS",
        "sts": f"{first - timedelta(days=1)}T18:00Z",
        "ets": f"{last}T08:00Z",
        "format": "csv",
    }
    for attempt in range(8):
        try:
            response = client.get(URL, params=query)
        except httpx.TransportError:
            pause(6.0 * (attempt + 1))
            continue
        if response.status_code not in (429, 502, 503):
            break
        pause(6.0 * (attempt + 1))
    else:
        raise BusyError(f"the weather archive did not answer for {station}")
    response.raise_for_status()
    table = pd.read_csv(
        StringIO(response.text),
        usecols=["runtime", "ftime", *COLUMNS],
        parse_dates=["runtime", "ftime"],
    )
    hour = table["runtime"].dt.hour
    usable: pd.DataFrame = table[(hour <= ISSUED_BY_HOUR) | (hour >= 18)]
    return usable.reset_index(drop=True)


def collect(
    streams: tuple[str, ...],
    first: date,
    last: date,
    folder: Path,
    *,
    client: httpx.Client | None = None,
    pause: Callable[[float], None] = time.sleep,
) -> Weather:
    """Download what is missing, one station-year at a time, and grid it."""
    folder.mkdir(parents=True, exist_ok=True)
    http = client or httpx.Client(timeout=120, follow_redirects=True)
    tables: dict[str, pd.DataFrame] = {}
    for station in stations(streams):
        parts = []
        for year in range(first.year, last.year + 1):
            begin, end = max(first, date(year, 1, 1)), min(last, date(year, 12, 31))
            parts.append(_cached(station, begin, end, folder, http, pause))
        tables[station] = pd.concat(parts, ignore_index=True)
    return to_grid(streams, first, last, tables)


def _cached(
    station: str,
    first: date,
    last: date,
    folder: Path,
    client: httpx.Client,
    pause: Callable[[float], None],
) -> pd.DataFrame:
    """One station's runs, from disk when we already have them."""
    path = folder / f"{station}_{first}_{last}.csv.gz"
    if not path.exists():
        partial = path.with_suffix(".part")
        download(station, first, last, client=client, pause=pause).to_csv(
            partial, index=False, compression="gzip"
        )
        partial.rename(path)
        pause(5.0)
    return pd.read_csv(path, compression="gzip", parse_dates=["runtime", "ftime"])


def to_grid(
    streams: tuple[str, ...], first: date, last: date, tables: Mapping[str, pd.DataFrame]
) -> Weather:
    """Line the forecasts up with each grid's own clock."""
    days = (last - first).days + 1
    values = {name: np.full((len(streams), days, HOURS), np.nan) for name in FIELDS}
    for row, stream in enumerate(streams):
        clock, names = STATIONS[stream]
        found = [_station_days(tables[name], clock, first, days) for name in names]
        with np.errstate(invalid="ignore"):
            for column, field in enumerate(FIELDS):
                stack = np.stack([f[..., column] for f in found])
                known = np.isfinite(stack)
                total = np.where(known, stack, 0.0).sum(axis=0)
                values[field][row] = np.where(
                    known.any(axis=0), total / np.maximum(known.sum(axis=0), 1), np.nan
                )
    for name in ("temperature", "dew_point"):
        values[name] = (values[name] - 32) * 5 / 9
    values["sunshine"] *= 10  # Published in tens of watts per square metre.
    return Weather(first, values)


def _station_days(table: pd.DataFrame, clock: str, first: date, days: int) -> FloatArray:
    """``days x 24 x fields`` for one station, using the newest run allowed for each day."""
    out = np.full((days, HOURS, len(COLUMNS)), np.nan)
    runs = dict(iter(table.groupby("runtime", sort=True)))
    times = np.array(list(runs), dtype="datetime64[s]")
    zone = ZoneInfo(clock)
    for index in range(days):
        day = first + timedelta(days=index)
        cutoff = datetime(day.year, day.month, day.day, ISSUED_BY_HOUR)
        # Run times have moved before (07:00 became 06:00 in May 2026), so ask for the newest.
        newest = int(np.searchsorted(times, np.datetime64(cutoff, "s"), side="right")) - 1
        if newest < 0 or np.datetime64(cutoff, "s") - times[newest] > np.timedelta64(14, "h"):
            continue
        run = runs[pd.Timestamp(times[newest])]
        issued = run["ftime"].to_numpy(dtype="datetime64[s]").astype(np.int64)
        midnight = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(UTC)
        # The middle of each clock hour.
        wanted = midnight.timestamp() + 1800 + 3600 * np.arange(HOURS)
        for column, name in enumerate(COLUMNS):
            series = run[name].to_numpy(dtype=np.float64)
            known = np.isfinite(series)
            if known.sum() >= 2:
                out[index, :, column] = np.interp(wanted, issued[known], series[known])
    return out


def extend(
    weather: Weather,
    streams: tuple[str, ...],
    until: date,
    folder: Path,
    *,
    client: httpx.Client | None = None,
    pause: Callable[[float], None] = time.sleep,
) -> Weather:
    """``weather`` with every day after its end up to and including ``until``."""
    have = next(iter(weather.values.values())).shape[1]
    first = weather.first_day + timedelta(days=have)
    if first > until:
        return weather
    http = client or httpx.Client(timeout=120, follow_redirects=True)
    folder.mkdir(parents=True, exist_ok=True)
    tables = {s: _cached(s, first, until, folder, http, pause) for s in stations(streams)}
    recent = to_grid(streams, first, until, tables)
    return Weather(
        weather.first_day,
        {k: np.concatenate([v, recent.values[k]], axis=1) for k, v in weather.values.items()},
    )
