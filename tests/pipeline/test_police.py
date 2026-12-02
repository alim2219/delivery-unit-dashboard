from __future__ import annotations

import pandas as pd
import pytest

from delivery_unit.pipeline.discover import GOVUK_API
from delivery_unit.pipeline.metrics import police
from delivery_unit.pipeline.run import build_metric
from tests.conftest import FakeFetcher, raw_fixture

RAW = {
    "main": raw_fixture("police_main_mar26.ods", "2026-07-22"),
    "nhp_2026-07-22": raw_fixture("police_nhp_mar26.ods", "2026-07-22"),
    "nhp_2026-01-28": raw_fixture("police_nhp_sep25.ods", "2026-01-28"),
}


@pytest.fixture(scope="module")
def parsed():
    return build_metric(police.METRIC, RAW)


def by_date(parsed, series_id):
    s = parsed.series[parsed.series.series_id == series_id]
    return s.set_index("period_end")[["value", "vintage"]]


def test_neighbourhood_series_has_baseline_and_both_releases(parsed):
    nhp = by_date(parsed, "police_nhp_fte")
    assert nhp.value.round().to_dict() == {
        pd.Timestamp("2025-03-31"): 17_175,  # published baseline
        pd.Timestamp("2025-09-30"): 19_558,
        pd.Timestamp("2026-03-31"): 20_989,  # published: 20,989 FTE
    }


def test_newest_release_wins_for_a_repeated_date(parsed):
    # Both files contain the March 2025 baseline; the July 2026 release's (revised) one is kept.
    assert by_date(parsed, "police_nhp_fte").loc[pd.Timestamp("2025-03-31"), "vintage"] == (
        "2026-07-22"
    )


def test_officers_and_pcsos_add_up_to_the_total(parsed):
    total = by_date(parsed, "police_nhp_fte").value
    parts = (
        by_date(parsed, "police_nhp_officers_fte").value
        + by_date(parsed, "police_nhp_pcsos_fte").value
    )
    assert (total - parts).abs().max() < 1


def test_total_officers_context_series(parsed):
    officers = by_date(parsed, "police_officers_fte").value
    assert round(officers.loc[pd.Timestamp("2026-03-31")]) == 145_886  # published: 145,886 FTE


def test_fetch_stops_at_the_first_release_without_neighbourhood_tables():
    def doc(path, files, published):
        return {
            "base_path": path,
            "public_updated_at": published,
            "details": {"attachments": [{"title": f, "url": f"https://a/{f}"} for f in files]},
        }

    base = "/government/statistics/police-workforce-england-and-wales-"
    fetcher = FakeFetcher(
        json={
            GOVUK_API + police.COLLECTION: {
                "links": {
                    "documents": [
                        {"base_path": base + "31-march-2026", "public_updated_at": "2026-07"},
                        {"base_path": base + "30-september-2025", "public_updated_at": "2026-01"},
                        {"base_path": base + "31-march-2025", "public_updated_at": "2025-07"},
                    ]
                }
            },
            GOVUK_API + base + "31-march-2026": doc(
                base + "31-march-2026",
                ["police-workforce-mar26-tables-1.ods", "x-neighbourhood-policing-tables-1.ods"],
                "2026-07-22T09:30:00Z",
            ),
            GOVUK_API + base + "30-september-2025": doc(
                base + "30-september-2025",
                ["y-neighbourhood-policing-tables-2.ods"],
                "2026-01-28T09:30:00Z",
            ),
            GOVUK_API + base + "31-march-2025": doc(
                base + "31-march-2025", ["older.ods"], "2025-07-17T09:30:00Z"
            ),
        }
    )
    raw = police.fetch(fetcher)
    assert sorted(raw) == ["main", "nhp_2026-01-28", "nhp_2026-07-22"]
    assert len(fetcher.downloaded) == 3  # the March 2025 release is never downloaded
