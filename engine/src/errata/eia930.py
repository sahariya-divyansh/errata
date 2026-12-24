"""Official US grid data (EIA-930), read from the public-domain archive on Zenodo.

Each grid operator reports its hourly demand and the day-ahead forecast it made itself. The
archive is pinned by record and checksum so that everybody replays the same history.
"""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from errata.panel import HOURS, FloatArray, Panel

ARCHIVE = "https://zenodo.org/records/25447382/files"
CHECKSUMS: dict[str, str] = {
    "2024half1": "9601de1cb6c9d2645d63ec8cd54b71f18a781a91fd8fda990198ccbe0370f403",
    "2024half2": "1c883e39e9008f660836c1a63e59ec15a6a2e43fed2c060214537ad6ca6c91b7",
    "2025half1": "505cb070a2c7f9896fce8ba3000b9f05f067f813988fd7c8a7555175db53b5c7",
    "2025half2": "27e36dc8399344a34826b28bb51af27585736491b9b00ea5c1214dd6353d9931",
    "2026half1": "9cf47c88d4a3a9ddfd59f9cf323bf16071202306218e3da3b3380b3c41e984cf",
    "2026half2": "77ab3254270941ec572fe112ca131821ebf06f646d740106115395c1afe683c6",
}
FIRST_DAY = date(2024, 1, 1)
SELECTION_ENDS = date(2025, 1, 1)
"""Streams are chosen on 2024 data only, before either test window begins."""

NAMES: dict[str, str] = {
    "AECI": "Missouri co-ops",
    "AVA": "Spokane",
    "AZPS": "Arizona",
    "BANC": "Sacramento",
    "BPAT": "Pacific Northwest",
    "CISO": "California",
    "CPLE": "Carolinas east",
    "DUK": "Carolinas west",
    "EPE": "El Paso",
    "ERCO": "Texas",
    "FMPP": "Florida cities",
    "FPL": "Florida",
    "IPCO": "Idaho",
    "ISNE": "New England",
    "JEA": "Jacksonville",
    "LDWP": "Los Angeles",
    "LGEE": "Kentucky",
    "MISO": "Midwest",
    "NEVP": "Nevada",
    "NWMT": "Montana",
    "NYIS": "New York",
    "PACE": "Utah and Wyoming",
    "PACW": "Oregon",
    "PGE": "Portland",
    "PJM": "Mid-Atlantic",
    "PNM": "New Mexico",
    "PSCO": "Colorado",
    "SC": "South Carolina coast",
    "SCEG": "Columbia",
    "SCL": "Seattle",
    "SOCO": "Deep South",
    "SRP": "Phoenix",
    "SWPP": "Great Plains",
    "TEC": "Tampa",
    "TEPC": "Tucson",
    "TVA": "Tennessee Valley",
}
"""Plain names for the grids that pass :func:`choose_streams`."""

_COLUMNS = {
    "Balancing Authority": "stream",
    "Data Date": "day",
    "Hour Number": "hour",
    "Demand Forecast (MW)": "forecast",
    "Demand (MW)": "demand",
}


def fetch(directory: Path) -> list[Path]:
    """Download any missing archive files and verify every checksum."""
    directory.mkdir(parents=True, exist_ok=True)

    def one(half: str) -> Path:
        path = directory / f"eia930-{half}.zip"
        if not path.exists():
            url = f"{ARCHIVE}/{path.name}?download=1"
            with httpx.stream("GET", url, follow_redirects=True, timeout=180) as response:
                response.raise_for_status()
                partial = path.with_suffix(".part")
                with partial.open("wb") as out:
                    for block in response.iter_bytes():
                        out.write(block)
                partial.rename(path)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != CHECKSUMS[half]:
            raise ValueError(f"{path.name} does not match its pinned checksum; delete it and retry")
        return path

    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(one, CHECKSUMS))


def read_archives(paths: Iterable[Path]) -> pd.DataFrame:
    """Read the hourly balance table out of each half-year archive."""

    def one(path: Path) -> pd.DataFrame:
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.endswith("balance.csv"))
            with archive.open(member) as handle:
                frame = pd.read_csv(
                    handle, usecols=list(_COLUMNS), thousands=",", encoding="utf-8-sig"
                )
        return frame.rename(columns=_COLUMNS)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return pd.concat(pool.map(one, paths), ignore_index=True)


def to_panel(table: pd.DataFrame, first_day: date = FIRST_DAY) -> Panel:
    """Grid the table and blank every implausible hour.

    The rules follow the published EIA-930 forecast scorecard (Zenodo 22883589): both values
    must be positive and the forecast must lie within a factor of two of demand. The extra
    25th hour on the autumn clock change is dropped.
    """
    table = table[table["hour"].between(1, HOURS)].copy()
    table["d"] = (pd.to_datetime(table["day"], format="%m/%d/%Y") - pd.Timestamp(first_day)).dt.days
    table = table[table["d"] >= 0]
    streams = sorted(table["stream"].unique())
    shape = (len(streams), int(table["d"].max()) + 1, HOURS)
    rows = table["stream"].map({s: i for i, s in enumerate(streams)}).to_numpy()
    cells = (rows, table["d"].to_numpy(), table["hour"].to_numpy() - 1)
    demand, forecast = np.full(shape, np.nan), np.full(shape, np.nan)
    demand[cells] = pd.to_numeric(table["demand"], errors="coerce").to_numpy()
    forecast[cells] = pd.to_numeric(table["forecast"], errors="coerce").to_numpy()
    return Panel(tuple(streams), first_day, *blank_bad_hours(demand, forecast))


def blank_bad_hours(
    demand: FloatArray, forecast: FloatArray, *, keep_waiting: bool = False
) -> tuple[FloatArray, FloatArray]:
    """Blank both values where they cannot describe the same thing.

    With ``keep_waiting``, an hour whose demand is not known yet keeps its forecast.
    """
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = forecast / demand
        good = (demand > 0) & (forecast > 0) & (ratio >= 0.5) & (ratio <= 2.0)
        waiting = keep_waiting & np.isnan(demand) & (forecast > 0)
    return np.where(good, demand, np.nan), np.where(good | waiting, forecast, np.nan)


def choose_streams(panel: Panel, before: date = SELECTION_ENDS) -> list[str]:
    """Pick grids by rules that look only at data from before the test windows.

    A grid qualifies with at least 1 GW of mean demand, 95% usable hours, and a typical
    daily error between 0.5% and 15%. Outside that band the two columns usually describe
    different things, which is a reporting problem rather than a forecast to improve.
    """
    end = panel.index_of(before)
    demand, forecast = panel.demand[:, :end], panel.forecast[:, :end]
    chosen = []
    for row, stream in enumerate(panel.streams):
        usable = np.isfinite(demand[row])
        if usable.mean() < 0.95 or np.nanmean(demand[row]) < 1000:
            continue
        error = np.nansum(np.abs(demand[row] - forecast[row])) / np.nansum(demand[row])
        if 0.005 <= error <= 0.15:
            chosen.append(stream)
    return chosen
