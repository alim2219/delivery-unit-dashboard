"""RAG status: one rule for every rated target.

* Deadline passed, or target already reached: **Met** or **Not met**.
* Otherwise compare recent pace with the pace needed (the *pace ratio*):
  **On track** (green) at 1.0 or above, **At risk** (amber) from 0.8, **Off track** (red) below.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from delivery_unit.analysis.pace import Pace
from delivery_unit.analysis.series import value_at

GREEN_THRESHOLD = 1.0
AMBER_THRESHOLD = 0.8


@dataclass(frozen=True)
class Status:
    """A status label and the colour level used to draw it."""

    label: str
    level: str  # green, amber, red, met, not_met, none


ON_TRACK = Status("On track", "green")
AT_RISK = Status("At risk", "amber")
OFF_TRACK = Status("Off track", "red")
MET = Status("Met", "met")
NOT_MET = Status("Not met", "not_met")
NOT_RATED = Status("Not rated", "none")


def reached(value: float, target: float, direction: str) -> bool:
    """Return whether ``value`` meets ``target`` given the direction of improvement."""
    return value >= target if direction == "increase" else value <= target


def status_from_pace(
    p: Pace,
    direction: str,
    series: pd.Series | None = None,
    green: float = GREEN_THRESHOLD,
    amber: float = AMBER_THRESHOLD,
) -> Status:
    """Rate a target from its pace, handling deadlines that have passed.

    Args:
        p: The pace comparison for the target.
        direction: ``increase`` or ``decrease``.
        series: The observed series, used to read the value at a deadline that has passed.
        green: Pace ratio at or above which the target is on track.
        amber: Pace ratio at or above which the target is at risk.
    """
    if p.deadline <= p.latest_date:
        at_deadline = p.latest_value
        if series is not None and p.deadline >= series.index.min():
            at_deadline = value_at(series, p.deadline)
        return MET if reached(at_deadline, p.target_value, direction) else NOT_MET
    if reached(p.latest_value, p.target_value, direction):
        return MET
    ratio = p.ratio
    if ratio is None or ratio < amber:
        return OFF_TRACK
    return ON_TRACK if ratio >= green else AT_RISK
