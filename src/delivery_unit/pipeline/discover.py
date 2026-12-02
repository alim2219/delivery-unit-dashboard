"""Find the latest data files on publisher websites without hard-coding file names.

* GOV.UK pages expose their attachments through the Content API.
* ONS dataset pages list their editions when ``/data`` is appended to the URL.
* NHS England pages have no API, so links are matched by their visible text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin

from delivery_unit.pipeline.fetch import Fetcher, FetchError

GOVUK = "https://www.gov.uk"
GOVUK_API = "https://www.gov.uk/api/content"
ONS = "https://www.ons.gov.uk"


@dataclass(frozen=True)
class Link:
    """A hyperlink: its absolute URL and visible text."""

    url: str
    text: str


@dataclass(frozen=True)
class GovukDocument:
    """A GOV.UK page with its attachments and publication date."""

    base_path: str
    title: str
    published: str
    attachments: tuple[Link, ...]

    @property
    def page_url(self) -> str:
        """Return the public URL of the page."""
        return GOVUK + self.base_path

    def attachment(self, pattern: str) -> Link:
        """Return the first attachment whose URL or title matches ``pattern``."""
        regex = re.compile(pattern, re.IGNORECASE)
        for link in self.attachments:
            if regex.search(link.url) or regex.search(link.text):
                return link
        raise FetchError(f"No attachment matching {pattern!r} on {self.page_url}")


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            text = re.sub(r"\s+", " ", "".join(self._text)).strip()
            self.links.append((self._href, text))
            self._href = None


def find_links(html: str, base_url: str, text_prefix: str) -> list[Link]:
    """Return links in ``html`` whose visible text starts with ``text_prefix``, in page order."""
    parser = _LinkParser()
    parser.feed(html)
    prefix = text_prefix.lower()
    return [
        Link(url=urljoin(base_url, href), text=text)
        for href, text in parser.links
        if text.lower().startswith(prefix)
    ]


def govuk_document(fetcher: Fetcher, base_path: str) -> GovukDocument:
    """Fetch a GOV.UK page's metadata and attachments from the Content API."""
    data = fetcher.get_json(GOVUK_API + base_path)
    attachments = tuple(
        Link(url=urljoin(GOVUK, a.get("url", "")), text=a.get("title", ""))
        for a in data.get("details", {}).get("attachments", [])
    )
    published = data.get("public_updated_at") or data.get("first_published_at") or ""
    return GovukDocument(
        base_path=data.get("base_path", base_path),
        title=data.get("title", ""),
        published=published[:10],
        attachments=attachments,
    )


def govuk_collection(fetcher: Fetcher, base_path: str, pattern: str) -> list[str]:
    """Return base paths of documents in a GOV.UK collection matching ``pattern``, newest first."""
    data = fetcher.get_json(GOVUK_API + base_path)
    documents = data.get("links", {}).get("documents", [])
    regex = re.compile(pattern)
    matching = [d for d in documents if regex.search(d.get("base_path", ""))]
    matching.sort(key=lambda d: d.get("public_updated_at", ""), reverse=True)
    return [d["base_path"] for d in matching]


@dataclass(frozen=True)
class OnsEdition:
    """One edition of an ONS dataset."""

    uri: str
    edition: str
    release_date: str
    files: tuple[str, ...]

    def file_url(self, name: str) -> str:
        """Return the download URL of one of this edition's files."""
        return f"{ONS}/file?uri={self.uri}/{name}"


def ons_editions(fetcher: Fetcher, dataset_path: str, limit: int = 2) -> list[OnsEdition]:
    """Return the newest ``limit`` editions of an ONS dataset, newest first."""
    listing = fetcher.get_json(f"{ONS}{dataset_path}/data")
    editions = []
    for entry in listing.get("datasets", [])[:limit]:
        detail = fetcher.get_json(f"{ONS}{entry['uri']}/data")
        description = detail.get("description", {})
        editions.append(
            OnsEdition(
                uri=entry["uri"],
                edition=description.get("edition", ""),
                release_date=(description.get("releaseDate") or "")[:10],
                files=tuple(d["file"] for d in detail.get("downloads", []) if "file" in d),
            )
        )
    if not editions:
        raise FetchError(f"No editions listed for ONS dataset {dataset_path}")
    return editions
