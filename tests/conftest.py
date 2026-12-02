from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from delivery_unit.pipeline.fetch import FetchError, RawFile

FIXTURES = Path(__file__).parent / "fixtures"


def raw_fixture(name: str, release: str = "2026-11", url: str = "") -> RawFile:
    """Wrap a fixture file as if it had just been downloaded."""
    return RawFile(
        path=FIXTURES / name,
        url=url or f"https://example.org/{name}",
        page_url="https://example.org/page",
        release=release,
        sha256="0" * 64,
        title=name,
    )


@dataclass
class FakeFetcher:
    """Stands in for :class:`Fetcher`: serves canned responses and records downloads."""

    texts: dict[str, str] = field(default_factory=dict)
    json: dict[str, dict] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # url -> fixture file name
    downloaded: list[str] = field(default_factory=list)

    def get_text(self, url: str) -> str:
        if url not in self.texts:
            raise FetchError(f"Not found (404): {url}")
        return self.texts[url]

    def get_json(self, url: str) -> dict:
        if url not in self.json:
            raise FetchError(f"Not found (404): {url}")
        return self.json[url]

    def download(self, url, metric_id, *, page_url, release, title=""):
        self.downloaded.append(url)
        name = self.files.get(url, "")
        return RawFile(FIXTURES / name, url, page_url, release, "0" * 64, title)

    def write_manifest(self):
        return None

    def close(self):
        return None


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    """Point the pipeline and app at an empty temporary data folder."""
    monkeypatch.setenv("DELIVERY_UNIT_DATA_DIR", str(tmp_path))
    return tmp_path
