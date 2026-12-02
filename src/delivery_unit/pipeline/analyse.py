"""Analysis step: status, pace, forecasts and backtests for every target.

Runs after the metrics are validated, reading their parquet files, so the app only has to read
the results.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from delivery_unit.analysis.forecast import (
    LEVEL_MODELS,
    MIN_OBSERVATIONS,
    Forecast,
    backtest,
    choose_level_model,
    seasonal_cumulative_forecast,
)
from delivery_unit.analysis.headlines import target_headline, unrated_headline
from delivery_unit.analysis.pace import pace
from delivery_unit.analysis.rag import NOT_RATED, status_from_pace
from delivery_unit.analysis.series import current_series, months_between, value_at
from delivery_unit.config import processed_dir
from delivery_unit.pipeline.metrics.base import MetricSpec, SeriesInfo

log = logging.getLogger(__name__)

SIGNIFICANT_DIGITS = 6


def _value_a_year_before(series: pd.Series) -> float | None:
    day = series.index[-1] - pd.DateOffset(years=1)
    try:
        return value_at(series, day)
    except ValueError:
        return None


def build_forecast(
    info: SeriesInfo, frame: pd.DataFrame, horizon_end: pd.Timestamp
) -> tuple[Forecast | None, pd.DataFrame]:
    """Forecast one series up to ``horizon_end`` and backtest the candidate models."""
    series = current_series(frame, info.id)
    if not info.forecast or len(series) < MIN_OBSERVATIONS:
        return None, pd.DataFrame()
    if info.forecast.startswith("cumulative:"):
        flows = current_series(frame, info.forecast.split(":", 1)[1])
        path = seasonal_cumulative_forecast(
            flows, float(series.iloc[-1]), series.index[-1], horizon_end
        )
        return Forecast("seasonal_ets", path), pd.DataFrame()
    clip = (0.0, 1.0) if info.unit == "proportion" else None
    horizon = max(1, round(months_between(series.index[-1], horizon_end)) + 1)
    tests = pd.concat([backtest(series, m, clip=clip) for m in LEVEL_MODELS], ignore_index=True)
    model = choose_level_model(tests)
    tests["series_id"] = info.id
    tests["chosen"] = tests["model"] == model
    path = LEVEL_MODELS[model](series, horizon, clip=clip)
    return Forecast(model, path), tests


def analyse(out: Path, targets: pd.DataFrame, specs: list[MetricSpec]) -> dict[str, pd.DataFrame]:
    """Compute status, forecasts and backtests for every target whose data is available."""
    data = {
        spec.id: pd.read_parquet(out / f"{spec.id}.parquet")
        for spec in specs
        if (out / f"{spec.id}.parquet").exists()
    }
    infos = {info.id: info for spec in specs for info in spec.series}

    # One forecast per series, long enough to reach its furthest rated deadline.
    forecasts: dict[str, Forecast] = {}
    backtests = []
    rated = targets[targets["rated"] & targets["metric_id"].isin(data)]
    for series_id, group in rated.groupby("series_id"):
        info = infos[series_id]
        frame = data[group["metric_id"].iloc[0]]
        forecast, tests = build_forecast(info, frame, group["deadline"].max())
        if forecast is not None:
            forecasts[series_id] = forecast
        if not tests.empty:
            backtests.append(tests)

    rows = []
    for t in targets[targets["metric_id"].isin(data)].itertuples():
        frame = data[t.metric_id]
        info = infos[t.series_id]
        series = current_series(frame, t.series_id)
        if series.empty:
            continue
        display_id = t.display_series_id if isinstance(t.display_series_id, str) else t.series_id
        display = current_series(frame, display_id)
        previous = _value_a_year_before(series)
        row = {
            "target_id": t.id,
            "metric_id": t.metric_id,
            "series_id": t.series_id,
            "role": t.role,
            "latest_value": float(series.iloc[-1]),
            "latest_date": series.index[-1],
            "display_value": float(display.iloc[-1]),
            "display_date": display.index[-1],
            "value_year_earlier": previous,
            "target_value": t.value,
            "deadline": t.deadline,
            "required_rate": None,
            "recent_rate": None,
            "window_start": pd.NaT,
            "window_months": None,
            "months_remaining": None,
            "pace_ratio": None,
            "forecast_model": "",
            "forecast_at_deadline": None,
            "forecast_lower80": None,
            "forecast_upper80": None,
        }
        if t.rated:
            p = pace(series, t.value, t.deadline)
            status = status_from_pace(p, t.direction, series)
            row.update(
                required_rate=p.required_rate,
                recent_rate=p.recent_rate,
                window_start=p.window_start,
                window_months=p.window_months,
                months_remaining=p.months_remaining,
                pace_ratio=p.ratio,
            )
            forecast = forecasts.get(t.series_id)
            if forecast is not None and t.deadline > p.latest_date:
                at = forecast.at(t.deadline)
                if at:
                    row.update(
                        forecast_model=forecast.model,
                        forecast_at_deadline=at["value"],
                        forecast_lower80=at["lower80"],
                        forecast_upper80=at["upper80"],
                    )
            kind = "cumulative" if info.period_type == "cumulative" else "level"
            headline = target_headline(
                t.subject, t.short_label, status.label, p.ratio, p.recent_rate, t.direction, kind
            )
        else:
            status = NOT_RATED
            headline = unrated_headline(
                t.subject,
                float(series.iloc[-1]),
                previous,
                series.index[-1],
                info.period_type,
                info.fmt,
            )
        row.update(status=status.label, status_level=status.level, headline=headline)
        rows.append(row)

    status_frame = pd.DataFrame(rows)
    for column in ("window_start", "latest_date", "display_date", "deadline"):
        status_frame[column] = pd.to_datetime(status_frame[column]).astype("datetime64[ns]")
    forecast_frame = (
        pd.concat(
            [f.frame.assign(series_id=sid, model=f.model) for sid, f in forecasts.items()],
            ignore_index=True,
        )
        if forecasts
        else pd.DataFrame()
    )
    backtest_frame = pd.concat(backtests, ignore_index=True) if backtests else pd.DataFrame()
    outputs = {"status": status_frame, "forecasts": forecast_frame, "backtest": backtest_frame}
    return {name: round_significant(frame) for name, frame in outputs.items()}


def round_significant(frame: pd.DataFrame, digits: int = SIGNIFICANT_DIGITS) -> pd.DataFrame:
    """Round every float column to ``digits`` significant figures.

    Model fitting gives answers that differ in the eighth or ninth significant figure between
    machines (Windows and Linux runners, for example). Rounding keeps the saved files identical,
    so the weekly job only commits when the data really changes. Six figures is far finer than
    anything displayed (whole homes, or 0.0001 of a percentage point).
    """
    out = frame.copy()
    for column in out.select_dtypes(include="float").columns:
        values = out[column].to_numpy(dtype=float)
        finite = np.isfinite(values) & (values != 0)
        magnitude = np.zeros_like(values)
        magnitude[finite] = np.floor(np.log10(np.abs(values[finite])))
        factor = 10.0 ** (digits - 1 - magnitude)
        out[column] = np.where(finite, np.round(values * factor) / factor, values)
    return out


def reanalyse() -> None:
    """Re-run the analysis on the processed data already on disk."""
    from delivery_unit.pipeline.metrics import registry
    from delivery_unit.pipeline.run import write_parquet
    from delivery_unit.pipeline.targets import load_targets

    out = processed_dir()
    targets = load_targets()
    write_parquet(targets, out / "targets.parquet")
    for name, frame in analyse(out, targets, list(registry().values())).items():
        write_parquet(frame, out / f"{name}.parquet")
