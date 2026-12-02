"""Run the pipeline: fetch → parse → validate → analyse → write parquet.

Nothing is written unless every requested metric passes validation, so the app always serves
the last complete, valid set of data.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from delivery_unit.config import processed_dir
from delivery_unit.pipeline.fetch import Fetcher, RawFile
from delivery_unit.pipeline.metrics import registry
from delivery_unit.pipeline.metrics.base import MetricData, MetricSpec
from delivery_unit.pipeline.schemas import SOURCES_SCHEMA, series_schema
from delivery_unit.pipeline.targets import load_targets

log = logging.getLogger(__name__)


def build_metric(spec: MetricSpec, raw: dict[str, RawFile]) -> MetricData:
    """Parse and validate one metric from already-downloaded files.

    Raises:
        pandera.errors.SchemaErrors: If the parsed data breaks any rule.
    """
    data = spec.parse(raw)
    data_to = data.series.attrs.get("data_to", "")
    data.series = series_schema(spec).validate(data.series, lazy=True)
    data.series.attrs["data_to"] = data_to
    return data


def series_catalogue(specs: list[MetricSpec]) -> pd.DataFrame:
    """Describe every series (label, unit, display format) for the app."""
    rows = [
        {"metric_id": spec.id, **{k: v for k, v in asdict(info).items()}}
        for spec in specs
        for info in spec.series
    ]
    return pd.DataFrame(rows).rename(columns={"id": "series_id"})


def metric_catalogue(specs: list[MetricSpec]) -> pd.DataFrame:
    """Describe every metric (name, description, order) for the app."""
    return pd.DataFrame(
        [
            {"metric_id": s.id, "name": s.name, "description": s.description, "order": s.order}
            for s in specs
        ]
    )


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    """Write a data frame to parquet deterministically (same data gives identical bytes)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = frame.reset_index(drop=True)
    frame.attrs = {}
    tmp = path.with_suffix(".parquet.tmp")
    frame.to_parquet(tmp, index=False, engine="pyarrow", compression="zstd")
    tmp.replace(path)


def refresh(metric_ids: list[str] | None = None, fetcher: Fetcher | None = None) -> dict:
    """Download, validate, analyse and write the requested metrics (all by default).

    Returns:
        A summary keyed by metric id with the latest period and row count.
    """
    specs = registry()
    chosen = [specs[m] for m in (metric_ids or list(specs))]
    own_fetcher = fetcher is None
    fetcher = fetcher or Fetcher()
    try:
        built: dict[str, MetricData] = {}
        for spec in chosen:
            log.info("Fetching %s", spec.id)
            raw = spec.fetch(fetcher)
            built[spec.id] = build_metric(spec, raw)
            log.info("Validated %s: %d rows", spec.id, len(built[spec.id].series))
        fetcher.write_manifest()
    finally:
        if own_fetcher:
            fetcher.close()
    return write_outputs(built, list(specs.values()))


def write_outputs(built: dict[str, MetricData], all_specs: list[MetricSpec]) -> dict:
    """Write validated metric data plus targets, catalogues and analysis to ``data/processed``."""
    from delivery_unit.pipeline.analyse import analyse

    out = processed_dir()
    targets = load_targets()
    summary = {}
    for metric_id, data in built.items():
        write_parquet(data.series, out / f"{metric_id}.parquet")
        sources = pd.DataFrame([asdict(s) for s in data.sources])
        sources.insert(0, "metric_id", metric_id)
        sources["data_to"] = data.series.attrs.get("data_to", "")
        SOURCES_SCHEMA.validate(sources.drop(columns="data_to"), lazy=True)
        write_parquet(sources, out / "sources" / f"{metric_id}.parquet")
        summary[metric_id] = {
            "rows": len(data.series),
            "data_to": data.series.attrs.get("data_to", ""),
        }
    write_parquet(targets, out / "targets.parquet")
    write_parquet(metric_catalogue(all_specs), out / "metrics.parquet")
    write_parquet(series_catalogue(all_specs), out / "series.parquet")
    analysis = analyse(out, targets, all_specs)
    for name, frame in analysis.items():
        write_parquet(frame, out / f"{name}.parquet")
    return summary
