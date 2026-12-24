"""US federal holidays, observed dates included. Small enough not to need a dependency."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

_MONDAY, _THURSDAY, _SATURDAY, _SUNDAY = 0, 3, 5, 6


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_monday_of_may(year: int) -> date:
    last = date(year, 5, 31)
    return last - timedelta(days=(last.weekday() - _MONDAY) % 7)


@lru_cache(maxsize=64)
def us_holidays(year: int) -> frozenset[date]:
    """Dates in ``year`` on which a federal holiday falls or is observed."""
    fixed = [date(year, 1, 1), date(year, 6, 19), date(year, 7, 4), date(year, 11, 11)]
    fixed.append(date(year, 12, 25))
    days = set(fixed)
    for day in fixed:
        if day.weekday() == _SATURDAY:
            days.add(day - timedelta(days=1))
        elif day.weekday() == _SUNDAY:
            days.add(day + timedelta(days=1))
    days |= {
        _nth_weekday(year, 1, _MONDAY, 3),
        _nth_weekday(year, 2, _MONDAY, 3),
        _last_monday_of_may(year),
        _nth_weekday(year, 9, _MONDAY, 1),
        _nth_weekday(year, 10, _MONDAY, 2),
        _nth_weekday(year, 11, _THURSDAY, 4),
    }
    return frozenset(d for d in days if d.year == year)


def is_holiday(day: date) -> bool:
    """True on a federal holiday or its observed weekday."""
    return day in us_holidays(day.year)
