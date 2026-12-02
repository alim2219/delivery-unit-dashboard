from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from delivery_unit.analysis.forecast import (
    Forecast,
    backtest,
    choose_level_model,
    ets_forecast,
    linear_forecast,
    seasonal_cumulative_forecast,
)


def monthly(values, start="2020-01-31"):
    return pd.Series(
        values, index=pd.date_range(start, periods=len(values), freq="ME"), dtype=float
    )


@pytest.fixture
def noisy_trend():
    rng = np.random.default_rng(1)
    return monthly(0.55 + 0.003 * np.arange(60) + rng.normal(0, 0.004, 60))


def bands_are_ordered(frame):
    cols = ["lower95", "lower80", "value", "upper80", "upper95"]
    return (frame[cols].diff(axis=1).iloc[:, 1:] >= -1e-9).all().all()


def test_linear_forecast_extends_a_perfect_line_exactly():
    s = monthly(np.arange(30, dtype=float))
    f = linear_forecast(s, 6)
    assert f["value"].to_list() == pytest.approx([30, 31, 32, 33, 34, 35])
    assert f["period_end"].iloc[0] == s.index[-1] + pd.offsets.MonthEnd(1)


@pytest.mark.parametrize("model", [linear_forecast, ets_forecast])
def test_bands_are_ordered_and_widen_with_horizon(model, noisy_trend):
    f = model(noisy_trend, 24)
    assert bands_are_ordered(f)
    width = f["upper80"] - f["lower80"]
    assert width.iloc[-1] > width.iloc[0]


def test_proportions_are_clipped_to_one(noisy_trend):
    f = linear_forecast(noisy_trend, 200, clip=(0.0, 1.0))
    assert f[["value", "upper95"]].max().max() <= 1.0


def test_forecast_lookup_interpolates_between_months(noisy_trend):
    forecast = Forecast("linear", linear_forecast(noisy_trend, 12))
    a, b = forecast.frame["value"].iloc[0], forecast.frame["value"].iloc[1]
    mid = forecast.frame["period_end"].iloc[0] + pd.Timedelta(days=14)
    assert min(a, b) <= forecast.at(mid)["value"] <= max(a, b)
    assert forecast.at(pd.Timestamp("2100-01-01")) is None


def seasonal_flows():
    rng = np.random.default_rng(2)
    months = np.arange(72)
    return monthly(16_000 + 3_000 * np.sin(2 * np.pi * months / 12) + rng.normal(0, 400, 72))


def test_seasonal_cumulative_forecast_counts_partial_months_and_ends_on_the_deadline():
    flows = seasonal_flows()  # complete months to Dec 2025
    start = pd.Timestamp("2026-01-15")
    end = pd.Timestamp("2026-07-08")
    f = seasonal_cumulative_forecast(flows, 100_000, start, end)
    assert f["period_end"].iloc[-1] == end
    assert f["value"].is_monotonic_increasing
    assert bands_are_ordered(f)
    # January counts only 16 of its 31 days; the total grows by roughly 5.75 months of flows.
    growth = f["value"].iloc[-1] - 100_000
    assert 4.5 * 16_000 < growth < 7 * 16_000


def test_seasonal_forecast_is_reproducible():
    flows = seasonal_flows()
    args = (flows, 0.0, pd.Timestamp("2025-12-31"), pd.Timestamp("2027-12-31"))
    pd.testing.assert_frame_equal(
        seasonal_cumulative_forecast(*args), seasonal_cumulative_forecast(*args)
    )


def test_backtest_reports_errors_by_horizon(noisy_trend):
    result = backtest(noisy_trend, "linear", horizons=(6, 12), origins=10)
    assert result["horizon_months"].to_list() == [6, 12]
    assert (result["origins"] == 10).all()
    assert (result["mae"] > 0).all()


def test_linear_is_kept_unless_ets_is_clearly_better():
    tests = pd.DataFrame(
        {"model": ["linear", "ets"], "horizon_months": [12, 12], "mae": [0.040, 0.038]}
    )
    assert choose_level_model(tests) == "linear"
    tests.loc[1, "mae"] = 0.030
    assert choose_level_model(tests) == "ets"
