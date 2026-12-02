"""Read-only access to the processed parquet files, loaded once per process."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache

import pandas as pd

from delivery_unit.analysis.series import current_series
from delivery_unit.config import processed_dir

# How long after a series' latest period the next release should have arrived (days).
# Beyond this the app warns that the data may be out of date.
MAX_AGE_DAYS = {"rtt": 80, "housing": 21, "police": 335, "migration": 345}


@dataclass(frozen=True)
class Data:
    """Everything the app reads."""

    status: pd.DataFrame
    targets: pd.DataFrame
    metrics: pd.DataFrame
    series_info: pd.DataFrame
    forecasts: pd.DataFrame
    backtest: pd.DataFrame
    sources: pd.DataFrame
    observations: dict[str, pd.DataFrame]

    def metric(self, metric_id: str) -> pd.Series:
        """Return the catalogue row for one metric."""
        return self.metrics.set_index("metric_id").loc[metric_id]

    def info(self, series_id: str) -> pd.Series:
        """Return the catalogue row (label, unit, format...) for one series."""
        return self.series_info.set_index("series_id").loc[series_id]

    def series(self, metric_id: str, series_id: str) -> pd.Series:
        """Return the latest estimate of each period for one series."""
        return current_series(self.observations[metric_id], series_id)

    def rows(self, metric_id: str, series_id: str) -> pd.DataFrame:
        """Return all rows (every release) for one series."""
        frame = self.observations[metric_id]
        return frame[frame["series_id"] == series_id]

    def target_status(self, target_id: str) -> pd.Series:
        """Return the status row for one target joined with its definition."""
        status = self.status.set_index("target_id").loc[target_id]
        target = self.targets.set_index("id").loc[target_id]
        return pd.concat([target, status[~status.index.isin(target.index)]])

    def metric_targets(self, metric_id: str) -> list[pd.Series]:
        """Return the metric's targets (headline first, then by deadline)."""
        ids = self.status[self.status["metric_id"] == metric_id]["target_id"]
        rows = [self.target_status(t) for t in ids]
        order = {"headline": 0, "interim": 1, "context": 2}
        return sorted(
            rows,
            key=lambda r: (
                order[r["role"]],
                r["deadline"] if pd.notna(r["deadline"]) else pd.Timestamp.max,
            ),
        )

    def headline_target(self, metric_id: str) -> pd.Series:
        """Return the metric's headline target."""
        return next(r for r in self.metric_targets(metric_id) if r["role"] == "headline")

    @staticmethod
    def display_series_id(target: pd.Series) -> str | None:
        """Return the series shown as a target's headline number, if it differs."""
        value = target.get("display_series_id")
        return value if isinstance(value, str) and value else None

    def metric_sources(self, metric_id: str) -> pd.DataFrame:
        """Return the sources used by one metric."""
        return self.sources[self.sources["metric_id"] == metric_id]

    def is_stale(self, metric_id: str, today: date | None = None) -> bool:
        """Return whether the metric's latest data is older than its release cycle allows."""
        data_to = self.metric_sources(metric_id)["data_to"].dropna()
        if data_to.empty or not data_to.iloc[0]:
            return False
        age = (pd.Timestamp(today or date.today()) - pd.Timestamp(data_to.iloc[0])).days
        return age > MAX_AGE_DAYS.get(metric_id, 400)


@lru_cache(maxsize=1)
def load() -> Data:
    """Load every processed file once."""
    out = processed_dir()
    metrics = pd.read_parquet(out / "metrics.parquet").sort_values("order")
    sources = pd.concat(
        [pd.read_parquet(p) for p in sorted((out / "sources").glob("*.parquet"))],
        ignore_index=True,
    )
    return Data(
        status=pd.read_parquet(out / "status.parquet"),
        targets=pd.read_parquet(out / "targets.parquet"),
        metrics=metrics,
        series_info=pd.read_parquet(out / "series.parquet"),
        forecasts=pd.read_parquet(out / "forecasts.parquet"),
        backtest=pd.read_parquet(out / "backtest.parquet"),
        sources=sources,
        observations={m: pd.read_parquet(out / f"{m}.parquet") for m in metrics["metric_id"]},
    )
