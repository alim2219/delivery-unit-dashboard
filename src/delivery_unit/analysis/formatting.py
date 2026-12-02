"""Number, rate and date formatting in plain British English."""

from __future__ import annotations

import math

import pandas as pd

UNIT_NOUNS = {
    "proportion": "percentage points",
    "dwellings": "homes",
    "fte": "FTE",
    "people": "people",
    "pathways": "patients",
}


def _round_to(value: float, step: float) -> float:
    return round(value / step) * step


def format_value(value: float | None, fmt: str) -> str:
    """Format a value for display.

    Args:
        value: The number to format.
        fmt: One of ``percent1``, ``millions2``, ``thousands`` or ``int``.

    Returns:
        A display string, or an en dash for a missing value.
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "\N{EN DASH}"
    if fmt == "percent1":
        return f"{value * 100:.1f}%"
    if fmt == "millions2":
        return f"{value / 1e6:.2f} million"
    if fmt == "thousands":
        if abs(value) >= 1e6:
            return f"{value / 1e6:.2f}".rstrip("0").rstrip(".") + " million"
        return f"{_round_to(value, 100):,.0f}"
    if fmt == "int":
        return f"{round(value):,}"
    raise ValueError(f"Unknown format {fmt!r}")


def format_rate(rate: float, unit: str) -> str:
    """Format a change per month, for example ``0.69 points a month`` or ``234 FTE a month``."""
    if unit == "proportion":
        return f"{rate * 100:.2f} points a month"
    noun = UNIT_NOUNS.get(unit, unit)
    step = 100 if abs(rate) >= 1_000 else 1
    return f"{_round_to(rate, step):,.0f} {noun} a month"


def format_month(day: pd.Timestamp) -> str:
    """Return ``March 2027`` for any date in March 2027."""
    return pd.Timestamp(day).strftime("%B %Y")


def format_day(day: pd.Timestamp) -> str:
    """Return ``22 November 2026``."""
    ts = pd.Timestamp(day)
    return f"{ts.day} {ts.strftime('%B %Y')}"


def period_phrase(day: pd.Timestamp, period_type: str) -> str:
    """Describe the period a value covers, for example ``the year to June 2026``."""
    if period_type == "rolling_year":
        return f"the year to {format_month(day)}"
    if period_type == "month":
        return format_month(day)
    return format_day(day)


FRACTIONS = [
    (1 / 5, "about a fifth of"),
    (1 / 4, "about a quarter of"),
    (1 / 3, "about a third of"),
    (2 / 5, "about two-fifths of"),
    (1 / 2, "about half"),
    (3 / 5, "about three-fifths of"),
    (2 / 3, "about two-thirds of"),
    (3 / 4, "about three-quarters of"),
]


def fraction_words(ratio: float) -> str:
    """Describe a ratio between 0 and 0.8 in words, for example 0.49 → ``about half``."""
    if ratio < 0.15:
        return "a small fraction of"
    return min(FRACTIONS, key=lambda f: abs(f[0] - ratio))[1]
