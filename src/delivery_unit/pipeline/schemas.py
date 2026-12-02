"""Pandera schemas. Every dataset is validated before it is written; bad data fails loudly."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from delivery_unit.pipeline.metrics.base import MetricSpec

PERIOD_TYPES = ["month", "week", "financial_year", "snapshot", "rolling_year", "cumulative"]
DIRECTIONS = ["increase", "decrease"]
ROLES = ["headline", "interim", "context"]


def series_schema(spec: MetricSpec) -> pa.DataFrameSchema:
    """Build the schema for one metric's tidy series.

    On top of the shared column rules it checks that every required series is present,
    each value lies in its series' plausible range, uncertainty bounds bracket the value and
    there is one row per series, period and release.
    """
    ranges = {info.id: (info.min_value, info.max_value) for info in spec.series}
    required = {info.id for info in spec.series if info.required}

    def value_within_series_range(df: pd.DataFrame) -> pd.Series:
        low = df["series_id"].map(lambda s: ranges[s][0])
        high = df["series_id"].map(lambda s: ranges[s][1])
        return (df["value"] >= low) & (df["value"] <= high)

    def bounds_contain_value(df: pd.DataFrame) -> pd.Series:
        lower_ok = df["lower"].isna() | (df["lower"] <= df["value"])
        upper_ok = df["upper"].isna() | (df["upper"] >= df["value"])
        return lower_ok & upper_ok

    def required_series_present(df: pd.DataFrame) -> bool:
        return required.issubset(set(df["series_id"]))

    return pa.DataFrameSchema(
        {
            "metric_id": pa.Column(str, pa.Check.isin([spec.id])),
            "series_id": pa.Column(str, pa.Check.isin(sorted(ranges))),
            "period_end": pa.Column("datetime64[ns]", nullable=False),
            "period_type": pa.Column(str, pa.Check.isin(PERIOD_TYPES)),
            "value": pa.Column(float, nullable=False),
            "lower": pa.Column(float, nullable=True),
            "upper": pa.Column(float, nullable=True),
            "unit": pa.Column(str),
            "provisional": pa.Column(bool),
            "vintage": pa.Column(str, pa.Check.str_length(min_value=4)),
        },
        checks=[
            pa.Check(
                value_within_series_range, error="value outside the plausible range for its series"
            ),
            pa.Check(bounds_contain_value, error="lower/upper bounds do not bracket the value"),
            pa.Check(required_series_present, error="a required series is missing"),
        ],
        unique=["series_id", "period_end", "vintage"],
        strict=True,
        coerce=True,
        name=f"{spec.id}_series",
    )


TARGETS_SCHEMA = pa.DataFrameSchema(
    {
        "id": pa.Column(str, unique=True),
        "metric_id": pa.Column(str),
        "series_id": pa.Column(str),
        "display_series_id": pa.Column(str, nullable=True),
        "role": pa.Column(str, pa.Check.isin(ROLES)),
        "label": pa.Column(str, pa.Check.str_length(min_value=5)),
        "short_label": pa.Column(str),
        "subject": pa.Column(str),
        "value": pa.Column(float, nullable=True),
        "deadline": pa.Column("datetime64[ns]", nullable=True),
        "direction": pa.Column(str, pa.Check.isin(DIRECTIONS)),
        "rated": pa.Column(bool),
        "baseline_value": pa.Column(float, nullable=True),
        "baseline_date": pa.Column("datetime64[ns]", nullable=True),
        "wording": pa.Column(str, pa.Check.str_length(min_value=10)),
        "source_name": pa.Column(str),
        "source_url": pa.Column(str, pa.Check.str_startswith("https://")),
        "notes": pa.Column(str, nullable=True),
    },
    checks=[
        pa.Check(
            lambda df: ~df["rated"] | (df["value"].notna() & df["deadline"].notna()),
            error="a rated target needs a value and a deadline",
        ),
    ],
    strict=True,
    coerce=True,
    name="targets",
)

SOURCES_SCHEMA = pa.DataFrameSchema(
    {
        "metric_id": pa.Column(str),
        "source_id": pa.Column(str),
        "title": pa.Column(str),
        "publisher": pa.Column(str),
        "page_url": pa.Column(str, pa.Check.str_startswith("https://")),
        "file_url": pa.Column(str, pa.Check.str_startswith("https://")),
        "release": pa.Column(str),
        "next_release": pa.Column(str),
        "statistics_status": pa.Column(str),
        "sha256": pa.Column(str),
        "licence": pa.Column(str),
    },
    unique=["metric_id", "source_id"],
    strict=True,
    name="sources",
)
