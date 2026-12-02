"""End to end from the saved source files: parse, validate, analyse and write parquet."""

from __future__ import annotations

import hashlib

import pandas as pd
import pytest

from delivery_unit.pipeline.metrics import registry
from delivery_unit.pipeline.run import build_metric, write_outputs
from tests.conftest import raw_fixture
from tests.pipeline.test_housing import RAW as HOUSING_RAW
from tests.pipeline.test_police import RAW as POLICE_RAW

RAW = {
    "rtt": {"overview": raw_fixture("rtt_overview_sep26.xlsx")},
    "housing": HOUSING_RAW,
    "police": POLICE_RAW,
    "migration": {
        "a": raw_fixture("migration_nov26.xlsx", "2026-11-26"),
        "b": raw_fixture("migration_may26.xlsx", "2026-05-20"),
    },
}


@pytest.fixture(scope="module")
def built():
    specs = registry()
    return {metric_id: build_metric(specs[metric_id], raw) for metric_id, raw in RAW.items()}


def digests(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*.parquet"))
    }


def test_outputs_are_written_and_status_is_sensible(built, data_dir):
    summary = write_outputs(built, list(registry().values()))
    assert summary["rtt"]["data_to"] == "2026-09-30"
    out = data_dir / "processed"
    status = pd.read_parquet(out / "status.parquet").set_index("target_id")
    assert status.loc["rtt_70_by_2027", "status"] == "Off track"
    assert status.loc["rtt_65_by_2026", "status"] == "Met"
    assert status.loc["housing_1_5m", "status"] == "Off track"
    assert status.loc["housing_1_5m", "display_value"] == 478_500  # MHCLG's own figure
    assert status.loc["police_nhp_13000", "status"] == "On track"
    assert status.loc["net_migration", "status"] == "Not rated"
    assert status["headline"].str.len().between(20, 140).all()


def test_short_series_get_no_statistical_forecast(built, data_dir):
    write_outputs(built, list(registry().values()))
    forecasts = pd.read_parquet(data_dir / "processed" / "forecasts.parquet")
    assert set(forecasts["series_id"]) == {
        "rtt_pct_within_18w",
        "housing_cumulative_since_parliament",
    }  # police has 3 points, below the minimum of 8


def test_writing_the_same_data_twice_gives_identical_files(built, data_dir):
    write_outputs(built, list(registry().values()))
    first = digests(data_dir / "processed")
    write_outputs(built, list(registry().values()))
    assert digests(data_dir / "processed") == first


def test_analysis_outputs_ignore_machine_level_float_noise():
    from delivery_unit.pipeline.analyse import round_significant

    a = pd.DataFrame({"x": [976027.035261, 0.690287312, 0.038652041, float("nan"), 0.0]})
    b = a.copy()
    b["x"] = b["x"] * (1 + 7e-9)  # the size of difference seen between Windows and Linux
    pd.testing.assert_frame_equal(round_significant(a), round_significant(b))
    assert round_significant(a)["x"].iloc[0] == 976027.0
