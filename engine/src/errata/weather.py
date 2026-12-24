"""Weather as it was forecast the day before, not as it turned out.

Most weather archives hold values close to what really happened. Using one here would let a
theory see the afternoon it is supposed to predict. Open-Meteo's Previous Runs API keeps the
value that was forecast 24 hours ahead of each hour, so everything a theory reads was public
before the morning it is used.

The free service is for non-commercial use and limited per minute, hence the pause.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from errata.panel import HOURS, FloatArray

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
FIELDS = {
    "temperature": "temperature_2m_previous_day1",
    "dew_point": "dew_point_2m_previous_day1",
    "sunshine": "shortwave_radiation_previous_day1",
}
_PAUSE_SECONDS = 9.0

_PACIFIC, _MOUNTAIN = "America/Los_Angeles", "America/Denver"
_CENTRAL, _EASTERN = "America/Chicago", "America/New_York"
_ARIZONA = "America/Phoenix"


class LimitError(RuntimeError):
    """The free service has no requests left for this address today."""


City = tuple[float, float, str]
CITIES: dict[str, tuple[City, ...]] = {
    "AECI": ((37.21, -93.29, _CENTRAL),),
    "AVA": ((47.66, -117.43, _PACIFIC),),
    "AZPS": ((33.45, -112.07, _ARIZONA),),
    "BANC": ((38.58, -121.49, _PACIFIC),),
    "BPAT": ((47.25, -122.44, _PACIFIC),),
    "CISO": ((33.95, -117.40, _PACIFIC), (36.74, -119.79, _PACIFIC), (37.34, -121.89, _PACIFIC)),
    "CPLE": ((35.78, -78.64, _EASTERN),),
    "DUK": ((35.23, -80.84, _EASTERN),),
    "EPE": ((31.76, -106.49, _MOUNTAIN),),
    "ERCO": ((32.78, -96.80, _CENTRAL), (29.76, -95.37, _CENTRAL), (29.42, -98.49, _CENTRAL)),
    "FMPP": ((28.54, -81.38, _EASTERN),),
    "FPL": ((25.76, -80.19, _EASTERN), (26.71, -80.05, _EASTERN)),
    "IPCO": ((43.62, -116.21, _MOUNTAIN),),
    "ISNE": ((42.36, -71.06, _EASTERN), (41.76, -72.67, _EASTERN)),
    "JEA": ((30.33, -81.66, _EASTERN),),
    "LDWP": ((34.05, -118.24, _PACIFIC),),
    "LGEE": ((38.25, -85.76, _EASTERN),),
    "MISO": ((44.98, -93.27, _CENTRAL), (42.33, -83.05, _EASTERN), (39.77, -86.16, _EASTERN)),
    "NEVP": ((36.17, -115.14, _PACIFIC),),
    "NWMT": ((45.78, -108.50, _MOUNTAIN),),
    "NYIS": ((40.71, -74.01, _EASTERN),),
    "PACE": ((40.76, -111.89, _MOUNTAIN),),
    "PACW": ((44.94, -123.04, _PACIFIC),),
    "PGE": ((45.52, -122.68, _PACIFIC),),
    "PJM": ((39.95, -75.17, _EASTERN), (39.96, -83.00, _EASTERN), (41.88, -87.63, _CENTRAL)),
    "PNM": ((35.08, -106.65, _MOUNTAIN),),
    "PSCO": ((39.74, -104.99, _MOUNTAIN),),
    "SC": ((33.69, -78.89, _EASTERN),),
    "SCEG": ((34.00, -81.03, _EASTERN),),
    "SCL": ((47.61, -122.33, _PACIFIC),),
    "SOCO": ((33.75, -84.39, _EASTERN), (33.52, -86.80, _CENTRAL)),
    "SRP": ((33.42, -111.83, _ARIZONA),),
    "SWPP": ((35.47, -97.52, _CENTRAL), (39.10, -94.58, _CENTRAL)),
    "TEC": ((27.95, -82.46, _EASTERN),),
    "TEPC": ((32.22, -110.97, _ARIZONA),),
    "TVA": ((36.16, -86.78, _CENTRAL), (35.15, -90.05, _CENTRAL)),
}
"""One to three large cities per grid. Values are averaged across them."""


@dataclass(frozen=True)
class Weather:
    """Day-ahead weather on the same ``streams x days x 24`` grid as the demand panel."""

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


def fetch(
    streams: tuple[str, ...],
    first: date,
    last: date,
    folder: Path,
    *,
    pause: Callable[[float], None] = time.sleep,
    client: httpx.Client | None = None,
) -> Weather:
    """Download what is missing and line it up with local clock hours.

    Each city is cached on its own, so an interrupted download carries on where it stopped.
    """
    folder.mkdir(parents=True, exist_ok=True)
    http = client or httpx.Client(timeout=90)
    days = (last - first).days + 1
    values = {name: np.full((len(streams), days, HOURS), np.nan) for name in FIELDS}
    for row, stream in enumerate(streams):
        found = []
        for city in CITIES[stream]:
            path = folder / f"{city[0]}_{city[1]}_{first}_{last}.json"
            if not path.exists():
                path.write_text(json.dumps(_download(http, city, first, last)))
                pause(_PAUSE_SECONDS)
            found.append(json.loads(path.read_text()))
        for name in FIELDS:
            cities = [_by_clock_hour(hourly[name], days) for hourly in found]
            values[name][row] = np.mean(cities, axis=0)
    return Weather(first, values)


def _download(http: httpx.Client, city: City, first: date, last: date) -> dict[str, Any]:
    latitude, longitude, timezone = city
    response = http.get(
        URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
            "start_date": first.isoformat(),
            "end_date": last.isoformat(),
            "hourly": ",".join(FIELDS.values()),
        },
    )
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise LimitError(response.json().get("reason", "The weather service is busy."))
    response.raise_for_status()
    hourly = response.json()["hourly"]
    return {"time": hourly["time"], **{name: hourly[field] for name, field in FIELDS.items()}}


def _by_clock_hour(series: list[float | None], days: int) -> FloatArray:
    """Instant values at 00:00, 01:00 and so on become averages over each clock hour."""
    instants = np.array([np.nan if v is None else v for v in series], dtype=np.float64)
    if len(instants) != days * HOURS:
        raise ValueError(f"expected {days * HOURS} hours of weather, got {len(instants)}")
    ends = np.append(instants[1:], instants[-1])
    return ((instants + ends) / 2).reshape(days, HOURS)
