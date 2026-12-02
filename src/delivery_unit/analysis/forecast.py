"""Simple, explainable forecasts with uncertainty bands, and a backtest to choose between them.

* ``linear``: continue the straight-line trend of the last two years.
* ``ets``: exponential smoothing with a trend that gradually levels off (damped trend).
* ``seasonal_ets``: for monthly flows that add up to a cumulative total (homes built), project
  each month from recent levels and the usual seasonal pattern, then add the months up.

Bands are 80% and 95% prediction intervals. No statistical forecast is made from fewer than
:data:`MIN_OBSERVATIONS` points.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.exponential_smoothing.ets import ETSModel

MIN_OBSERVATIONS = 8
LINEAR_WINDOW = 24
ETS_WINDOW = 36
SEASONAL_WINDOW = 60
SIMULATIONS = 2000
SEED = 20241205

MODEL_DESCRIPTIONS = {
    "linear": "continues the straight-line trend of the last two years",
    "ets": "uses exponential smoothing on the last three years, with a trend that levels off",
    "seasonal_ets": "projects monthly completions from the last five years' level and seasonal "
    "pattern, then adds them up",
}

FORECAST_COLUMNS = ["period_end", "value", "lower80", "upper80", "lower95", "upper95"]


@dataclass(frozen=True)
class Forecast:
    """A forecast path and the model that produced it."""

    model: str
    frame: pd.DataFrame

    @property
    def description(self) -> str:
        """Plain-English description of the model."""
        return MODEL_DESCRIPTIONS[self.model]

    def at(self, day: pd.Timestamp) -> dict[str, float] | None:
        """Return the forecast (and bands) on ``day``, interpolating between points."""
        frame = self.frame.set_index("period_end")
        day = pd.Timestamp(day)
        if day < frame.index.min() or day > frame.index.max():
            return None
        if day in frame.index:
            return frame.loc[day].to_dict()
        combined = frame.reindex(frame.index.union([day])).interpolate(method="time")
        return combined.loc[day].to_dict()


def _future_month_ends(last: pd.Timestamp, horizon: int) -> pd.DatetimeIndex:
    return pd.date_range(last + pd.offsets.MonthEnd(1), periods=horizon, freq="ME")


def _frame(dates, mean, lo80, hi80, lo95, hi95, clip=None) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "period_end": dates,
            "value": np.asarray(mean, dtype=float),
            "lower80": np.asarray(lo80, dtype=float),
            "upper80": np.asarray(hi80, dtype=float),
            "lower95": np.asarray(lo95, dtype=float),
            "upper95": np.asarray(hi95, dtype=float),
        }
    )
    if clip is not None:
        frame[FORECAST_COLUMNS[1:]] = frame[FORECAST_COLUMNS[1:]].clip(*clip)
    return frame


def linear_forecast(
    series: pd.Series, horizon: int, window: int = LINEAR_WINDOW, clip=None
) -> pd.DataFrame:
    """Fit a straight line to the last ``window`` monthly points and extend it."""
    y = series.dropna().iloc[-window:]
    t = np.arange(len(y), dtype=float)
    fit = sm.OLS(y.to_numpy(dtype=float), sm.add_constant(t)).fit()
    t_new = sm.add_constant(np.arange(len(y), len(y) + horizon, dtype=float), has_constant="add")
    p80 = fit.get_prediction(t_new).summary_frame(alpha=0.2)
    p95 = fit.get_prediction(t_new).summary_frame(alpha=0.05)
    return _frame(
        _future_month_ends(y.index[-1], horizon),
        p80["mean"],
        p80["obs_ci_lower"],
        p80["obs_ci_upper"],
        p95["obs_ci_lower"],
        p95["obs_ci_upper"],
        clip,
    )


def ets_forecast(
    series: pd.Series, horizon: int, window: int = ETS_WINDOW, clip=None
) -> pd.DataFrame:
    """Damped-trend exponential smoothing on the last ``window`` monthly points."""
    y = pd.Series(series.dropna().iloc[-window:].to_numpy(dtype=float))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ETSModel(y, error="add", trend="add", damped_trend=True).fit(disp=False)
        prediction = fit.get_prediction(start=len(y), end=len(y) + horizon - 1)
        f80 = prediction.summary_frame(alpha=0.2)
        f95 = prediction.summary_frame(alpha=0.05)
    return _frame(
        _future_month_ends(series.dropna().index[-1], horizon),
        f80["mean"],
        f80["pi_lower"],
        f80["pi_upper"],
        f95["pi_lower"],
        f95["pi_upper"],
        clip,
    )


LEVEL_MODELS: dict[str, Callable[..., pd.DataFrame]] = {
    "linear": linear_forecast,
    "ets": ets_forecast,
}


def seasonal_cumulative_forecast(
    flows: pd.Series,
    start_level: float,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    window: int = SEASONAL_WINDOW,
) -> pd.DataFrame:
    """Project a cumulative total by forecasting its monthly flows.

    Args:
        flows: Complete months of flows (for example homes delivered each month).
        start_level: The cumulative total at ``start_date``.
        start_date: Date of the latest cumulative observation.
        end_date: Date to forecast to (included as the final point).
        window: Number of recent months used to fit the seasonal model.
    """
    y = pd.Series(flows.dropna().iloc[-window:].to_numpy(dtype=float))
    first_month = flows.dropna().index[-1] + pd.offsets.MonthEnd(1)
    months = pd.date_range(first_month, end_date + pd.offsets.MonthEnd(0), freq="ME")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ETSModel(y, error="add", trend=None, seasonal="add", seasonal_periods=12).fit(
            disp=False
        )
        mean = fit.forecast(len(months)).to_numpy()
        sims = fit.simulate(
            nsimulations=len(months),
            anchor="end",
            repetitions=SIMULATIONS,
            rng=np.random.default_rng(SEED),
        ).to_numpy()
    # Share of each month still to come: none of the months already counted in start_level,
    # part of the month containing start_date, and part of the month containing end_date.
    weights = []
    for month_end in months:
        month_start = month_end - pd.offsets.MonthBegin(1)
        days = month_end.day
        lo = max(start_date + pd.Timedelta(days=1), month_start)
        hi = min(end_date, month_end)
        weights.append(max((hi - lo).days + 1, 0) / days)
    w = np.asarray(weights)
    central = start_level + np.cumsum(mean * w)
    paths = start_level + np.cumsum(sims * w[:, None], axis=0)
    dates = [*months[:-1], pd.Timestamp(end_date)]
    frame = _frame(
        dates,
        central,
        np.percentile(paths, 10, axis=1),
        np.percentile(paths, 90, axis=1),
        np.percentile(paths, 2.5, axis=1),
        np.percentile(paths, 97.5, axis=1),
    )
    return frame[frame["period_end"] > start_date].reset_index(drop=True)


def backtest(
    series: pd.Series,
    model: str,
    horizons: tuple[int, ...] = (6, 12),
    origins: int = 24,
    clip=None,
) -> pd.DataFrame:
    """Rolling-origin backtest: how far off would this model have been in the past?

    For each of the last ``origins`` months that leave room for the longest horizon, fit the
    model on data up to that month and compare its forecast with what actually happened.

    Returns:
        One row per horizon with the mean absolute error and the number of origins used.
    """
    forecaster = LEVEL_MODELS[model]
    series = series.dropna()
    longest = max(horizons)
    errors: dict[int, list[float]] = {h: [] for h in horizons}
    last_cut = len(series) - longest
    for cut in range(max(last_cut - origins + 1, LINEAR_WINDOW), last_cut + 1):
        train = series.iloc[:cut]
        forecast = forecaster(train, longest, clip=clip)
        for h in horizons:
            errors[h].append(abs(forecast["value"].iloc[h - 1] - series.iloc[cut + h - 1]))
    return pd.DataFrame(
        {
            "model": model,
            "horizon_months": list(horizons),
            "mae": [float(np.mean(errors[h])) if errors[h] else np.nan for h in horizons],
            "origins": [len(errors[h]) for h in horizons],
        }
    )


def choose_level_model(backtests: pd.DataFrame, horizon: int = 12, margin: float = 0.1) -> str:
    """Prefer the simpler linear model unless ETS is clearly (``margin``) more accurate."""
    at_h = backtests[backtests["horizon_months"] == horizon].set_index("model")["mae"]
    if "ets" in at_h and "linear" in at_h and at_h["ets"] < at_h["linear"] * (1 - margin):
        return "ets"
    return "linear"
