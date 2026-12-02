"""A source that cannot be downloaded keeps its last good data; the others still update."""

from __future__ import annotations

import dataclasses

import httpx
import pandas as pd
import pytest

from delivery_unit.pipeline import run
from delivery_unit.pipeline.fetch import Fetcher, FetchError
from delivery_unit.pipeline.metrics import housing, rtt
from tests.conftest import raw_fixture


def blocked(_fetcher):
    raise FetchError("www.england.nhs.uk returned HTTP 202 (an automated-traffic challenge)")


def test_unreachable_source_keeps_last_good_data_and_others_update(data_dir, monkeypatch):
    processed = data_dir / "processed"
    processed.mkdir(parents=True)
    last_good = run.build_metric(rtt.METRIC, {"overview": raw_fixture("rtt_overview_sep26.xlsx")})
    run.write_parquet(last_good.series, processed / "rtt.parquet")
    before = (processed / "rtt.parquet").read_bytes()

    specs = {
        "rtt": dataclasses.replace(rtt.METRIC, fetch=blocked),
        "housing": dataclasses.replace(
            housing.METRIC,
            fetch=lambda _f: {
                "lt118": raw_fixture("housing_lt118.ods", "2026-11-26"),
                "epc_weekly": raw_fixture("housing_epc_weekly.ods", "2026-11-23"),
                "epc_quarterly": raw_fixture("housing_epc_nb1.ods", "2026-10-29"),
                "nad_release": raw_fixture("housing_nad_2025_26_figures.ods", "2026-11-26"),
            },
        ),
    }
    monkeypatch.setattr(run, "registry", lambda: specs)

    summary = run.refresh(fetcher=Fetcher(root=data_dir / "raw"))

    assert "HTTP 202" in summary["rtt"]["unavailable"]
    assert summary["housing"]["rows"] > 0
    assert (processed / "rtt.parquet").read_bytes() == before  # untouched
    status = pd.read_parquet(processed / "status.parquet").set_index("target_id")
    assert status.loc["rtt_70_by_2027", "status"] == "Off track"  # still analysed from it
    assert (processed / "housing.parquet").exists()


def test_when_nothing_can_be_downloaded_the_run_fails(data_dir, monkeypatch):
    monkeypatch.setattr(
        run, "registry", lambda: {"rtt": dataclasses.replace(rtt.METRIC, fetch=blocked)}
    )
    with pytest.raises(FetchError, match="No source could be downloaded"):
        run.refresh(fetcher=Fetcher(root=data_dir / "raw"))


def test_a_202_challenge_is_reported_not_parsed(monkeypatch, tmp_path):
    def challenge(request):
        return httpx.Response(202, text="<html>challenge</html>")

    fetcher = Fetcher(root=tmp_path)
    fetcher._client = httpx.Client(transport=httpx.MockTransport(challenge))
    with pytest.raises(FetchError, match="automated-traffic challenge"):
        fetcher.get_text("https://www.england.nhs.uk/statistics/")
