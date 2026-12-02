from __future__ import annotations

import pytest

from delivery_unit.pipeline.discover import (
    GOVUK_API,
    ONS,
    find_links,
    govuk_collection,
    govuk_document,
    ons_editions,
)
from delivery_unit.pipeline.fetch import FetchError
from tests.conftest import FakeFetcher


def test_find_links_matches_visible_text_and_resolves_relative_urls():
    html = """<p><a href="/a.xlsx">  Overview
        Sep26 </a> <a href="https://x.org/b.xlsx">Other file</a></p>"""
    links = find_links(html, "https://www.england.nhs.uk/page/", "overview")
    assert [(link.url, link.text) for link in links] == [
        ("https://www.england.nhs.uk/a.xlsx", "Overview Sep26")
    ]


def test_govuk_document_reads_attachments_and_date():
    fetcher = FakeFetcher(
        json={
            GOVUK_API + "/government/statistics/x": {
                "base_path": "/government/statistics/x",
                "title": "Police workforce",
                "public_updated_at": "2026-07-22T09:30:00+01:00",
                "details": {
                    "attachments": [
                        {"title": "Main tables", "url": "https://assets.example/main.ods"},
                        {"title": "Neighbourhood", "url": "https://assets.example/nhp-tables.ods"},
                    ]
                },
            }
        }
    )
    doc = govuk_document(fetcher, "/government/statistics/x")
    assert doc.published == "2026-07-22"
    assert doc.attachment("nhp").url == "https://assets.example/nhp-tables.ods"
    with pytest.raises(FetchError, match="No attachment"):
        doc.attachment("missing")


def test_govuk_collection_filters_and_sorts_newest_first():
    fetcher = FakeFetcher(
        json={
            GOVUK_API + "/c": {
                "links": {
                    "documents": [
                        {"base_path": "/s/workforce-2025", "public_updated_at": "2025-07-01"},
                        {"base_path": "/s/other", "public_updated_at": "2026-08-01"},
                        {"base_path": "/s/workforce-2026", "public_updated_at": "2026-07-22"},
                    ]
                }
            }
        }
    )
    assert govuk_collection(fetcher, "/c", "workforce") == [
        "/s/workforce-2026",
        "/s/workforce-2025",
    ]


def test_ons_editions_lists_newest_editions_with_files():
    ds = "/peoplepopulationandcommunity/x/datasets/ltim"
    fetcher = FakeFetcher(
        json={
            f"{ONS}{ds}/data": {"datasets": [{"uri": f"{ds}/jun26"}, {"uri": f"{ds}/dec25"}]},
            f"{ONS}{ds}/jun26/data": {
                "description": {"releaseDate": "2026-11-26T00:00:00.000Z", "edition": "YE Jun 26"},
                "downloads": [{"file": "nov2026.xlsx"}],
            },
        }
    )
    (edition,) = ons_editions(fetcher, ds, limit=1)
    assert edition.release_date == "2026-11-26"
    assert edition.file_url("nov2026.xlsx") == f"{ONS}/file?uri={ds}/jun26/nov2026.xlsx"
