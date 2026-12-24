"""Turning corrections into forecasts with honest ranges, and scoring them."""

from __future__ import annotations

import numpy as np

from errata.panel import FloatArray

LEVELS: FloatArray = np.linspace(0.05, 0.95, 19)
HOUR_BLOCKS = 3


def ranges(misses: FloatArray, start: int, stop: int, calibration_days: int) -> FloatArray:
    """Forecast quantiles for days ``start..stop`` relative to the point forecast.

    Each grid's range comes from the contestant's own recent out-of-sample misses at the same
    part of the day. Every contestant gets the same treatment, so nobody can win by having a
    cleverer way of drawing error bars.

    Args:
        misses: ``streams x days x hours``; only days before ``start`` are read.

    Returns:
        ``streams x hours x levels`` offsets, shared by all days in the slice.
    """
    past = misses[:, max(start - calibration_days, 0) : start]
    streams, _, hours = past.shape
    offsets = np.empty((streams, hours, len(LEVELS)))
    for block in np.array_split(np.arange(hours), HOUR_BLOCKS):
        sample = past[:, :, block].reshape(streams, -1)
        sample = np.where(np.isfinite(sample).any(axis=1, keepdims=True), sample, 0.0)
        offsets[:, block] = np.nanquantile(sample, LEVELS, axis=1).T[:, None]
    return offsets


def crps(misses: FloatArray, offsets: FloatArray) -> FloatArray:
    """Approximate CRPS per hour from the quantile offsets. Lower is better.

    CRPS scores a whole range, not only its middle: it rewards being close and also being
    honest about how close.
    """
    gap = misses[..., None] - offsets[:, None]
    pinball = np.maximum(LEVELS * gap, (LEVELS - 1) * gap)
    result: FloatArray = 2 * pinball.mean(axis=-1)
    return result


def daily(hourly: FloatArray) -> FloatArray:
    """Mean over the usable hours of each day; ``NaN`` when there are none."""
    usable = np.isfinite(hourly)
    count = usable.sum(axis=-1)
    total = np.where(usable, hourly, 0.0).sum(axis=-1)
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)
