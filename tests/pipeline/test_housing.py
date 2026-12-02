from __future__ import annotations

import pandas as pd
import pytest

from delivery_unit.pipeline.metrics import housing
from delivery_unit.pipeline.run import build_metric
from tests.conftest import raw_fixture

RAW = {
    "lt118": raw_fixture("housing_lt118.ods", "2026-11-26"),
    "epc_weekly": raw_fixture("housing_epc_weekly.ods", "2026-12-01"),
    "epc_quarterly": raw_fixture("housing_epc_nb1.ods", "2026-10-29"),
    "nad_release": raw_fixture("housing_nad_2025_26_figures.ods", "2026-11-26"),
    "ins_release": raw_fixture("housing_ins_2026_q2_figures.ods", "2026-09-24"),
}


@pytest.fixture(scope="module")
def parsed():
    return build_metric(housing.METRIC, RAW)


def series(parsed, series_id):
    return parsed.series[parsed.series.series_id == series_id].set_index("period_end")["value"]


def test_rebuild_matches_mhclgs_published_estimate_within_a_tenth_of_a_percent(parsed):
    # MHCLG: 478,500 net additional homes between 9 July 2024 and 22 November 2026.
    assert abs(parsed.series.attrs["reconciliation_gap"]) < 0.001
    assert series(parsed, "housing_cumulative_since_parliament").loc["2026-11-22"] == pytest.approx(
        478_500, rel=0.001
    )


def test_both_published_estimates_are_read_with_their_end_dates(parsed):
    published = series(parsed, "housing_published_estimate")
    assert published.to_dict() == {
        pd.Timestamp("2026-09-20"): 437_900.0,
        pd.Timestamp("2026-11-22"): 478_500.0,
    }


def test_annual_outturn_and_provisional_flag(parsed):
    annual = parsed.series[parsed.series.series_id == "housing_net_additions_annual"]
    latest = annual.set_index("period_end").loc[pd.Timestamp("2026-03-31")]
    assert latest.value == 203_688  # published rounded as 203,690
    assert bool(latest.provisional)
    assert not bool(annual.set_index("period_end").loc[pd.Timestamp("2025-03-31")].provisional)


def test_cumulative_series_starts_after_parliament_met_and_only_grows(parsed):
    cumulative = series(parsed, "housing_cumulative_since_parliament")
    assert cumulative.index.min() == pd.Timestamp("2024-07-14")  # first Sunday after 9 July
    assert cumulative.is_monotonic_increasing
    assert (cumulative.index.day_of_week == 6).all()


def test_monthly_flows_cover_complete_months_only(parsed):
    monthly = series(parsed, "housing_net_additions_monthly")
    assert monthly.index.max() == pd.Timestamp("2026-10-31")  # weekly data runs to 29 November
    assert monthly.loc["2025-04-30":"2026-03-31"].sum() == pytest.approx(203_688, rel=1e-6)


def test_split_week_at_new_year_2020_is_added_together():
    weekly = housing.read_weekly_epcs(RAW["epc_weekly"].path)
    assert weekly.index.is_unique
    assert pd.Timestamp("2019-12-30") in weekly.index


def test_demolition_ratio_is_small_and_positive(parsed):
    assert 0.01 < parsed.series.attrs["demolition_ratio"] < 0.05


def test_a_large_gap_from_the_published_figure_fails_loudly():
    weekly = housing.read_weekly_epcs(RAW["epc_weekly"].path)
    quarterly = housing.read_quarterly_epcs(RAW["epc_quarterly"].path)
    annual = housing.read_annual(RAW["lt118"].path)
    estimate = housing.estimate_daily_net_additions(weekly, quarterly, annual)
    wrong = housing.PublishedEstimate(pd.Timestamp("2026-11-22"), 450_000, "test")
    with pytest.raises(ValueError, match="differs from MHCLG"):
        housing.check_reconciliation(estimate.daily, wrong)


@pytest.mark.parametrize(
    ("day", "label"),
    [("2026-03-31", "2025-26"), ("2026-04-01", "2026-27"), ("2024-07-09", "2024-25")],
)
def test_financial_year_labels(day, label):
    assert housing.financial_year(pd.Timestamp(day)) == label
