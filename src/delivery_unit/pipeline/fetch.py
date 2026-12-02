"""HTTP downloads with retries, checksums and a manifest of what was retrieved."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from delivery_unit.config import raw_dir

USER_AGENT = "delivery-unit-dashboard/0.1 (open-data pipeline)"


class FetchError(RuntimeError):
    """Raised when a source cannot be downloaded or located."""


@dataclass(frozen=True)
class RawFile:
    """A downloaded source file and where it came from.

    Attributes:
        path: Local path of the downloaded file.
        url: The URL it was downloaded from.
        page_url: The human-readable page that links to the file.
        release: Publication date or label of the release (for example ``2026-11-26``).
        sha256: Checksum of the file contents.
        title: Link text or attachment title, when known.
    """

    path: Path
    url: str
    page_url: str
    release: str
    sha256: str = ""
    title: str = ""


@dataclass
class Fetcher:
    """Downloads files into ``data/raw/<metric>/`` and records each one in a manifest."""

    root: Path = field(default_factory=raw_dir)
    retries: int = 4
    timeout: float = 60.0
    min_interval: float = 1.0
    manifest: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            timeout=self.timeout,
        )
        self._last_request: dict[str, float] = {}

    def _wait_for_host(self, url: str) -> None:
        """Leave at least ``min_interval`` seconds between requests to the same host."""
        host = urlparse(url).netloc
        elapsed = time.monotonic() - self._last_request.get(host, 0.0)
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_request[host] = time.monotonic()

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def _get(self, url: str) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            delay = float(2**attempt)
            try:
                self._wait_for_host(url)
                response = self._client.get(url)
                if response.status_code == 404:
                    raise FetchError(f"Not found (404): {url}")
                if response.status_code == 202:
                    # Some publishers' firewalls answer automated traffic from cloud servers with
                    # an HTTP 202 challenge page instead of the content. Report it plainly; the
                    # pipeline does not try to get round such checks.
                    raise FetchError(
                        f"{urlparse(url).netloc} returned HTTP 202 (an automated-traffic "
                        f"challenge) instead of the page: {url}"
                    )
                if response.status_code in (429, 503):
                    # Rate limited: honour Retry-After (capped) before trying again.
                    retry_after = response.headers.get("Retry-After", "")
                    delay = (
                        min(float(retry_after), 60.0) if retry_after.isdigit() else 10.0 * attempt
                    )
                response.raise_for_status()
                return response
            except FetchError:
                raise
            except httpx.HTTPError as error:
                last_error = error
                if attempt < self.retries:
                    time.sleep(delay)
        raise FetchError(f"Failed to fetch {url} after {self.retries} attempts: {last_error}")

    def get_text(self, url: str) -> str:
        """Return the body of ``url`` as text."""
        return self._get(url).text

    def get_json(self, url: str) -> dict:
        """Return the body of ``url`` parsed as JSON."""
        return self._get(url).json()

    def download(
        self, url: str, metric_id: str, *, page_url: str, release: str, title: str = ""
    ) -> RawFile:
        """Download ``url`` into the metric's raw folder and return its record."""
        response = self._get(url)
        filename = Path(unquote(urlparse(url).path)).name or "download"
        if "file?uri=" in url:  # ONS links put the file name in the query string
            filename = Path(unquote(url.split("uri=", 1)[1])).name
        target = self.root / metric_id / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        digest = hashlib.sha256(response.content).hexdigest()
        raw = RawFile(
            path=target, url=url, page_url=page_url, release=release, sha256=digest, title=title
        )
        self.manifest.append(
            {
                **{k: str(v) for k, v in asdict(raw).items()},
                "metric_id": metric_id,
                "bytes": str(len(response.content)),
                "retrieved_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        )
        return raw

    def write_manifest(self) -> Path:
        """Write the list of files downloaded in this run to ``manifest.json``."""
        path = self.root / "manifest.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.manifest, indent=2), encoding="utf-8")
        return path


def sha256_of(path: Path) -> str:
    """Return the SHA-256 checksum of a local file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()
