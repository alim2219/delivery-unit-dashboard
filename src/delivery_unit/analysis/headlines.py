"""Turn numbers into chart titles that state the finding, readable in five seconds."""

from __future__ import annotations

import pandas as pd

from delivery_unit.analysis.formatting import (
    format_day,
    format_value,
    fraction_words,
    period_phrase,
)

LITTLE_CHANGE = 0.01  # changes smaller than 1% are described as "little changed"


def target_headline(
    subject: str,
    short_label: str,
    status: str,
    ratio: float | None,
    recent_rate: float,
    direction: str,
    kind: str,
) -> str:
    """Headline for a rated target.

    Args:
        subject: What is moving, for example "The share of patients waiting under 18 weeks".
        short_label: The target, for example "70% by March 2027".
        status: The RAG status label.
        ratio: Recent pace as a share of the pace needed.
        recent_rate: Recent change per month (sign shows direction of travel).
        direction: Direction of improvement (``increase`` or ``decrease``).
        kind: ``cumulative`` for running totals, otherwise ``level``.
    """
    if status == "Met":
        return f"The {short_label} milestone has been met"
    if status == "Not met":
        return f"The {short_label} milestone was not met"
    improving = recent_rate > 0 if direction == "increase" else recent_rate < 0
    if not improving:
        return f"{subject} is moving away from {short_label}"
    if status == "On track":
        return f"{subject} is on course for {short_label}, moving faster than the pace needed"
    if status == "At risk":
        return f"{subject} is slightly behind the pace needed for {short_label}"
    words = fraction_words(ratio or 0.0)
    if kind == "cumulative":
        return f"{subject} is running at {words} the pace needed for {short_label}"
    verb = "rising" if recent_rate > 0 else "falling"
    return f"{subject} is {verb}, but at {words} the pace needed for {short_label}"


def change_words(latest: float, previous: float) -> str:
    """Return ``up``, ``down`` or ``little changed`` for a change between two values."""
    if previous == 0 or abs(latest / previous - 1) < LITTLE_CHANGE:
        return "little changed"
    return "up" if latest > previous else "down"


def unrated_headline(
    subject: str,
    latest: float,
    previous: float | None,
    latest_date: pd.Timestamp,
    period_type: str,
    fmt: str,
) -> str:
    """Headline for a series with no numeric target: the latest value and change on a year ago.

    Example: "Net migration fell to 77,000 in the year to June 2026, down from 204,000 a year
    earlier".
    """
    when = period_phrase(latest_date, period_type)
    value = format_value(latest, fmt)
    if previous is None:
        return f"{subject} was {value} in {when}"
    change = change_words(latest, previous)
    if change == "little changed":
        return f"{subject} was {value} in {when}, little changed from a year earlier"
    verb = "rose" if change == "up" else "fell"
    return (
        f"{subject} {verb} to {value} in {when}, {change} from "
        f"{format_value(previous, fmt)} a year earlier"
    )


def times_words(multiple: float) -> str:
    """Describe a multiple in words: 2.04 → ``about twice``, 1.3 → ``1.3 times``."""
    if multiple < 1.15:
        return "slightly more than"
    for value, words in ((2, "about twice"), (3, "about three times"), (4, "about four times")):
        if abs(multiple - value) <= 0.15:
            return words
    return f"{multiple:.1f} times"


def pace_headline(required: float, recent: float, direction: str) -> str:
    """Title for the 'what would it take' comparison of needed and recent pace."""
    sign = 1 if direction == "increase" else -1
    required, recent = sign * required, sign * recent
    if required <= 0:
        return "The target has already been reached"
    if recent <= 0:
        return "Recent change has been away from the target"
    multiple = required / recent
    if multiple <= 1:
        return "The recent pace is enough to reach the target on time"
    return f"Reaching the target needs {times_words(multiple)} the recent pace"


def consecutive_change(series: pd.Series) -> tuple[str, int]:
    """Return the direction (``fallen``/``risen``) and length of the latest run of changes.

    A change smaller than 1% ends the run, so "broadly similar" years are not counted.
    """
    pct = series.dropna().pct_change().dropna()
    if pct.empty:
        return "", 0
    direction = "fallen" if pct.iloc[-1] < 0 else "risen"
    run = 0
    for change in reversed(pct.to_list()):
        if abs(change) >= LITTLE_CHANGE and (change < 0) == (direction == "fallen"):
            run += 1
        else:
            break
    return direction, run


def percent_change_words(latest: float, previous: float) -> str:
    """Describe a change as ``rose 3%``, ``fell 17%`` or ``was little changed``."""
    if previous == 0 or abs(latest / previous - 1) < LITTLE_CHANGE:
        return "was little changed"
    pct = abs(latest / previous - 1) * 100
    return f"{'rose' if latest > previous else 'fell'} {pct:.0f}%"


def snapshot_headline(noun: str, latest: float, previous: float | None, day, fmt: str) -> str:
    """Title such as "There were 145,886 FTE police officers on 31 March 2026, little changed"."""
    text = f"There were {format_value(latest, fmt)} {noun} on {format_day(day)}"
    if previous is None:
        return text
    if previous == 0 or abs(latest / previous - 1) < LITTLE_CHANGE:
        return f"{text}, little changed from a year earlier"
    pct = abs(latest / previous - 1) * 100
    more = "more" if latest > previous else "fewer"
    return f"{text}, {pct:.1f}% {more} than a year earlier"


def run_headline(label: str, series: pd.Series, fmt: str, period: str) -> str:
    """Title such as "Annual housing supply has fallen for 3 years in a row, to 203,700"."""
    direction, run = consecutive_change(series)
    latest = format_value(float(series.dropna().iloc[-1]), fmt)
    if run >= 2:
        return f"{label} has {direction} for {run} {period}s in a row, to {latest}"
    return f"{label} has {direction} to {latest}"


def revision_headline(subject: str, newest: pd.Series, older: pd.Series, fmt: str) -> str | None:
    """Describe the largest revision between two releases for periods both cover."""
    common = newest.index.intersection(older.index)
    if common.empty:
        return None
    diffs = (newest.loc[common] - older.loc[common]).abs()
    period = diffs.idxmax()
    if diffs.loc[period] == 0:
        return f"The latest release left earlier estimates of {subject.lower()} unchanged"
    direction = "up" if newest.loc[period] > older.loc[period] else "down"
    return (
        f"The latest release revised {period_phrase(period, 'rolling_year')} {direction} "
        f"from {format_value(older.loc[period], fmt)} to {format_value(newest.loc[period], fmt)}"
    )
