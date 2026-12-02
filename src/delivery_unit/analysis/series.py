"""Helpers for working with the tidy series format."""

from __future__ import annotations

import pandas as pd

AVERAGE_MONTH_DAYS = 365.25 / 12


def current_series(frame: pd.DataFrame, series_id: str) -> pd.Series:
    """Return one series as values indexed by period end, using the newest release per period.

    Older releases are kept in the data for revision analysis; this picks the latest estimate
    for each period.
    """
    rows = frame[frame["series_id"] == series_id]
    rows = rows.sort_values(["period_end", "vintage"]).drop_duplicates("period_end", keep="last")
    return rows.set_index("period_end")["value"].astype(float)


def months_between(start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Return the number of average-length months from ``start`` to ``end``."""
    return (pd.Timestamp(end) - pd.Timestamp(start)).days / AVERAGE_MONTH_DAYS


def value_at(series: pd.Series, day: pd.Timestamp) -> float:
    """Return the series value on ``day``, interpolating linearly between observations.

    Raises:
        ValueError: If ``day`` falls outside the observed range.
    """
    day = pd.Timestamp(day)
    if day < series.index.min() or day > series.index.max():
        raise ValueError(f"{day.date()} is outside the observed range")
    if day in series.index:
        return float(series.loc[day])
    before = series[series.index < day]
    after = series[series.index > day]
    t0, v0 = before.index[-1], before.iloc[-1]
    t1, v1 = after.index[0], after.iloc[0]
    weight = (day - t0).days / (t1 - t0).days
    return float(v0 + weight * (v1 - v0))
