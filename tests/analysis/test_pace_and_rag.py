from __future__ import annotations

import pandas as pd
import pytest

from delivery_unit.analysis.pace import Pace, pace, recent_rate
from delivery_unit.analysis.rag import status_from_pace
from delivery_unit.analysis.series import current_series, months_between, value_at


def monthly(values, start="2024-01-31"):
    return pd.Series(
        values, index=pd.date_range(start, periods=len(values), freq="ME"), dtype=float
    )


def test_value_at_interpolates_between_observations_and_refuses_to_extrapolate():
    s = pd.Series([10.0, 20.0], index=pd.to_datetime(["2025-03-31", "2025-09-30"]))
    assert value_at(s, pd.Timestamp("2025-06-30")) == pytest.approx(15.0, abs=0.1)
    with pytest.raises(ValueError):
        value_at(s, pd.Timestamp("2026-01-01"))


def test_current_series_uses_the_newest_release_for_each_period():
    frame = pd.DataFrame(
        {
            "series_id": ["x"] * 3,
            "period_end": pd.to_datetime(["2025-06-30", "2025-06-30", "2025-12-31"]),
            "value": [219_000.0, 204_000.0, 167_000.0],
            "vintage": ["2026-05-20", "2026-11-26", "2026-11-26"],
        }
    )
    assert current_series(frame, "x").to_list() == [204_000.0, 167_000.0]


def test_recent_rate_on_a_steady_climb():
    s = monthly([0.50 + 0.01 * i for i in range(25)])
    rate, _start, months = recent_rate(s, 12)
    assert rate * months == pytest.approx(0.12, abs=1e-9)
    assert months == pytest.approx(12, abs=0.1)


def test_recent_rate_uses_the_whole_series_when_it_is_shorter_than_the_window():
    s = pd.Series([17_175.0, 20_989.0], index=pd.to_datetime(["2025-03-31", "2026-03-31"]))
    rate, start, months = recent_rate(s, 24)
    assert start == pd.Timestamp("2025-03-31")
    assert rate == pytest.approx(3_814 / months)


def test_pace_needed_and_ratio():
    s = monthly([0.60 + 0.005 * i for i in range(13)], start="2025-09-30")  # to Sep 2026
    p = pace(s, 0.70, pd.Timestamp("2027-03-31"))
    assert p.months_remaining == pytest.approx(6, abs=0.05)
    assert p.required_rate == pytest.approx((0.70 - 0.66) / p.months_remaining)
    assert p.ratio == pytest.approx(p.recent_rate / p.required_rate)


def test_projection_at_recent_pace():
    s = monthly([100.0, 110.0, 120.0])
    p = pace(s, 500, pd.Timestamp("2026-12-31"))
    day = s.index[-1] + pd.DateOffset(months=6)
    assert p.value_if_recent_pace_continues(day) == pytest.approx(
        120 + p.recent_rate * months_between(s.index[-1], day)
    )


@pytest.mark.parametrize(
    ("ratio", "label"),
    [
        (1.0, "On track"),
        (1.5, "On track"),
        (0.8, "At risk"),
        (0.99, "At risk"),
        (0.79, "Off track"),
    ],
)
def test_thresholds(ratio, label):
    p = Pace(
        latest_value=10.0,
        latest_date=pd.Timestamp("2026-09-30"),
        target_value=40.0,
        deadline=pd.Timestamp("2029-03-31"),
        months_remaining=30.0,
        required_rate=1.0,
        recent_rate=ratio,
        window_start=pd.Timestamp("2025-09-30"),
        window_months=12.0,
    )
    assert status_from_pace(p, "increase").label == label


def test_moving_the_wrong_way_is_off_track():
    s = monthly([0.66, 0.65])
    p = pace(s, 0.70, pd.Timestamp("2027-03-31"))
    assert status_from_pace(p, "increase").label == "Off track"


def test_target_reached_early_is_met():
    s = pd.Series([17_175.0, 20_989.0], index=pd.to_datetime(["2025-03-31", "2026-03-31"]))
    p = pace(s, 20_175, pd.Timestamp("2026-06-30"))
    assert status_from_pace(p, "increase", s).label == "Met"


def test_passed_deadline_is_judged_on_the_value_at_the_deadline():
    s = monthly([0.640, 0.653, 0.640], start="2026-02-28")  # Feb, Mar, Apr 2026
    met = pace(s, 0.65, pd.Timestamp("2026-03-31"))
    assert status_from_pace(met, "increase", s).label == "Met"  # 65.3% in March
    not_met = pace(s, 0.66, pd.Timestamp("2026-03-31"))
    assert status_from_pace(not_met, "increase", s).label == "Not met"


def test_decreasing_targets_work_the_same_way():
    s = monthly([300.0, 290.0, 280.0])  # falling 10 a month
    p = pace(s, 200.0, s.index[-1] + pd.DateOffset(months=4))  # needs ~20 a month
    assert p.ratio == pytest.approx(0.5, rel=0.05)
    assert status_from_pace(p, "decrease").label == "Off track"
