"""The contract every metric module fulfils, plus helpers for building tidy series."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from delivery_unit.pipeline.fetch import Fetcher, RawFile

OGL = "Open Government Licence v3.0"


@dataclass(frozen=True)
class SeriesInfo:
    """Describes one series a metric produces.

    Attributes:
        id: Unique series identifier, for example ``rtt_pct_within_18w``.
        label: Short human-readable name used in charts.
        unit: Unit of ``value`` (``proportion``, ``pathways``, ``dwellings``, ``fte``, ``people``).
        fmt: Display format understood by :func:`delivery_unit.analysis.formatting.format_value`.
        period_type: How each period is defined (``month``, ``week``, ``snapshot`` ...).
        min_value: Smallest plausible value; anything lower fails validation.
        max_value: Largest plausible value; anything higher fails validation.
        required: Whether the series must be present for the metric to pass validation.
        description: One sentence explaining the series in plain English.
        forecast: How to forecast it: ``""`` (never), ``"level"`` (model the series itself) or
            ``"cumulative:<flow series id>"`` (forecast the monthly flows and add them up).
    """

    id: str
    label: str
    unit: str
    fmt: str
    period_type: str
    min_value: float
    max_value: float
    required: bool = True
    description: str = ""
    forecast: str = ""


@dataclass(frozen=True)
class SourceInfo:
    """Where a metric's data came from, used for source notes in the app."""

    source_id: str
    title: str
    publisher: str
    page_url: str
    file_url: str
    release: str
    next_release: str
    statistics_status: str
    sha256: str
    licence: str = OGL


@dataclass
class MetricData:
    """The output of a metric's parser: tidy series rows and their sources."""

    series: pd.DataFrame
    sources: list[SourceInfo] = field(default_factory=list)


@dataclass(frozen=True)
class MetricSpec:
    """Everything the pipeline needs to know about one metric.

    Attributes:
        id: Metric identifier used in file names and URLs.
        name: Display name.
        description: One sentence on what the metric measures.
        order: Position on the overview page.
        series: The series the metric produces.
        fetch: Downloads the raw files; returns them keyed by role.
        parse: Turns the raw files into tidy series rows and source records.
    """

    id: str
    name: str
    description: str
    order: int
    series: tuple[SeriesInfo, ...]
    fetch: Callable[[Fetcher], dict[str, RawFile]]
    parse: Callable[[dict[str, RawFile]], MetricData]

    def series_info(self, series_id: str) -> SeriesInfo:
        """Return the description of one of this metric's series."""
        for info in self.series:
            if info.id == series_id:
                return info
        raise KeyError(series_id)


SERIES_COLUMNS = [
    "metric_id",
    "series_id",
    "period_end",
    "period_type",
    "value",
    "lower",
    "upper",
    "unit",
    "provisional",
    "vintage",
]


def tidy(
    metric_id: str,
    info: SeriesInfo,
    period_end: pd.Series | list,
    value: pd.Series | list,
    *,
    vintage: str,
    lower: pd.Series | list | None = None,
    upper: pd.Series | list | None = None,
    provisional: pd.Series | list | bool = False,
) -> pd.DataFrame:
    """Build rows in the shared tidy format for one series.

    Args:
        metric_id: The owning metric.
        info: The series being built.
        period_end: Last day of each period.
        value: The observed values.
        vintage: Release the values come from.
        lower: Optional lower uncertainty bound for each value.
        upper: Optional upper uncertainty bound for each value.
        provisional: Whether each value is provisional.

    Returns:
        A data frame with :data:`SERIES_COLUMNS`.
    """
    n = len(value)
    frame = pd.DataFrame(
        {
            "metric_id": metric_id,
            "series_id": info.id,
            "period_end": pd.to_datetime(pd.Series(list(period_end))).dt.normalize(),
            "period_type": info.period_type,
            "value": pd.to_numeric(pd.Series(list(value)), errors="coerce").astype("float64"),
            "lower": _optional_float(lower, n),
            "upper": _optional_float(upper, n),
            "unit": info.unit,
            "provisional": _bools(provisional, n),
            "vintage": vintage,
        }
    )
    return frame.dropna(subset=["value"]).reset_index(drop=True)


def _optional_float(values: pd.Series | list | None, n: int) -> pd.Series:
    if values is None:
        return pd.Series([float("nan")] * n, dtype="float64")
    return pd.to_numeric(pd.Series(list(values)), errors="coerce").astype("float64")


def _bools(values: pd.Series | list | bool, n: int) -> pd.Series:
    if isinstance(values, bool):
        return pd.Series([values] * n, dtype="bool")
    return pd.Series(list(values), dtype="bool")


def combine(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate tidy frames and sort them into a stable order."""
    frame = pd.concat(frames, ignore_index=True)[SERIES_COLUMNS]
    return frame.sort_values(["series_id", "vintage", "period_end"]).reset_index(drop=True)


def month_end(values: pd.Series) -> pd.Series:
    """Return the last day of the month for each date."""
    return pd.to_datetime(values) + pd.offsets.MonthEnd(0)
