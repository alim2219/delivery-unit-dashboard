"""'What would it take?': the pace needed to hit a target against the pace actually achieved."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from delivery_unit.analysis.series import months_between, value_at

DEFAULT_WINDOW_MONTHS = 12


@dataclass(frozen=True)
class Pace:
    """Pace needed and pace achieved, both in units per month.

    Attributes:
        latest_value: Most recent observed value.
        latest_date: Date of the most recent observation.
        target_value: Level the target requires.
        deadline: Date by which it must be reached.
        months_remaining: Months from the latest observation to the deadline.
        required_rate: Change per month needed from now to hit the target on time.
        recent_rate: Average change per month over the recent window.
        window_start: Start of the window used for ``recent_rate``.
        window_months: Length of that window in months.
    """

    latest_value: float
    latest_date: pd.Timestamp
    target_value: float
    deadline: pd.Timestamp
    months_remaining: float
    required_rate: float
    recent_rate: float
    window_start: pd.Timestamp
    window_months: float

    @property
    def ratio(self) -> float | None:
        """Recent pace as a share of the pace needed (None when no further change is needed)."""
        if self.required_rate == 0:
            return None
        return self.recent_rate / self.required_rate

    def value_if_recent_pace_continues(self, day: pd.Timestamp) -> float:
        """Project the latest value forward at the recent pace."""
        return self.latest_value + self.recent_rate * months_between(self.latest_date, day)


def recent_rate(
    series: pd.Series, window_months: float = DEFAULT_WINDOW_MONTHS
) -> tuple[float, pd.Timestamp, float]:
    """Return the average change per month over the last ``window_months``.

    When the series is shorter than the window, the whole series is used and the shorter
    window length is returned.

    Returns:
        (rate per month, window start date, window length in months)
    """
    series = series.dropna().sort_index()
    if len(series) < 2:
        raise ValueError("At least two observations are needed to measure a rate")
    end = series.index[-1]
    start = end - pd.DateOffset(months=int(window_months))
    start = max(start, series.index[0])
    months = months_between(start, end)
    rate = (series.iloc[-1] - value_at(series, start)) / months
    return float(rate), pd.Timestamp(start), float(months)


def pace(
    series: pd.Series,
    target_value: float,
    deadline: pd.Timestamp,
    window_months: float = DEFAULT_WINDOW_MONTHS,
) -> Pace:
    """Compare the pace needed to reach ``target_value`` by ``deadline`` with recent progress."""
    series = series.dropna().sort_index()
    latest_date = series.index[-1]
    latest_value = float(series.iloc[-1])
    rate, start, months = recent_rate(series, window_months)
    remaining = months_between(latest_date, deadline)
    required = (target_value - latest_value) / remaining if remaining > 0 else 0.0
    return Pace(
        latest_value=latest_value,
        latest_date=latest_date,
        target_value=float(target_value),
        deadline=pd.Timestamp(deadline),
        months_remaining=remaining,
        required_rate=required,
        recent_rate=rate,
        window_start=start,
        window_months=months,
    )
