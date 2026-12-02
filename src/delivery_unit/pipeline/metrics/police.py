"""Police workforce in England and Wales: the Neighbourhood Policing Guarantee.

Neighbourhood policing FTE comes from the neighbourhood policing tables published with each
"Police workforce, England and Wales" release (from 30 September 2025). Total officer numbers,
shown for context, come from table H5 of the latest release's main tables.
"""

from __future__ import annotations

import re

import pandas as pd

from delivery_unit.pipeline.discover import govuk_collection, govuk_document
from delivery_unit.pipeline.fetch import Fetcher, FetchError, RawFile
from delivery_unit.pipeline.metrics.base import (
    MetricData,
    MetricSpec,
    SeriesInfo,
    SourceInfo,
    combine,
    tidy,
)

METRIC_ID = "police"
COLLECTION = "/government/collections/police-workforce-england-and-wales"
RELEASE_PATTERN = r"/police-workforce-england-and-wales-\d{1,2}-[a-z]+-\d{4}$"
NHP_ATTACHMENT = r"neighbourhood-policing-tables"
MAIN_ATTACHMENT = r"police-workforce-[a-z]{3}\d{2}-tables-\d+\.ods$"
EW_CODE = "K04000001"
MAX_RELEASES = 8
DATE = r"(\d{1,2} [A-Z][a-z]+ \d{4})"

NHP_TOTAL = SeriesInfo(
    id="police_nhp_fte",
    label="Neighbourhood officers and PCSOs",
    unit="fte",
    fmt="int",
    period_type="snapshot",
    min_value=5_000,
    max_value=60_000,
    description="Full-time equivalent police officers and PCSOs in neighbourhood policing "
    "roles in England and Wales, including those in training for those roles.",
    forecast="level",
)
NHP_OFFICERS = SeriesInfo(
    id="police_nhp_officers_fte",
    label="Neighbourhood police officers",
    unit="fte",
    fmt="int",
    period_type="snapshot",
    min_value=2_000,
    max_value=50_000,
    description="Full-time equivalent police officers in neighbourhood roles.",
)
NHP_PCSOS = SeriesInfo(
    id="police_nhp_pcsos_fte",
    label="Neighbourhood PCSOs",
    unit="fte",
    fmt="int",
    period_type="snapshot",
    min_value=1_000,
    max_value=30_000,
    description="Full-time equivalent police community support officers in neighbourhood roles.",
)
OFFICERS = SeriesInfo(
    id="police_officers_fte",
    label="All police officers",
    unit="fte",
    fmt="int",
    period_type="snapshot",
    min_value=100_000,
    max_value=200_000,
    description="Full-time equivalent police officers in the 43 territorial forces of England "
    "and Wales (the former headcount target's measure, now context only).",
)


def fetch(fetcher: Fetcher) -> dict[str, RawFile]:
    """Download each release's neighbourhood tables, plus the latest main tables."""
    raw: dict[str, RawFile] = {}
    releases = govuk_collection(fetcher, COLLECTION, RELEASE_PATTERN)[:MAX_RELEASES]
    for i, path in enumerate(releases):
        doc = govuk_document(fetcher, path)
        if i == 0:
            main = doc.attachment(MAIN_ATTACHMENT)
            raw["main"] = fetcher.download(
                main.url, METRIC_ID, page_url=doc.page_url, release=doc.published, title=doc.title
            )
        try:
            nhp = doc.attachment(NHP_ATTACHMENT)
        except FetchError:
            break  # releases before September 2025 have no neighbourhood tables
        raw[f"nhp_{doc.published}"] = fetcher.download(
            nhp.url, METRIC_ID, page_url=doc.page_url, release=doc.published, title=doc.title
        )
    if not any(key.startswith("nhp_") for key in raw):
        raise FetchError("No police workforce release with neighbourhood policing tables found")
    return raw


def _header_row(sheet: pd.DataFrame) -> int:
    first = sheet[0].astype(str).str.strip()
    return int(sheet.index[first.str.startswith("PFA code")][0])


def _ew_row(sheet: pd.DataFrame) -> pd.Series:
    rows = sheet[sheet[0].astype(str).str.strip() == EW_CODE]
    if len(rows) != 1:
        raise ValueError(f"Expected one England and Wales ({EW_CODE}) row")
    return rows.iloc[0]


def _column(headers: pd.Series, *patterns: str) -> int:
    for pattern in patterns:
        for i, h in headers.items():
            if re.fullmatch(pattern, h, flags=re.IGNORECASE):
                return int(i)
    raise ValueError(f"No column matching {patterns}")


def read_neighbourhood(path) -> list[dict]:
    """Return the baseline and latest neighbourhood counts found in one tables file."""
    workbook = pd.ExcelFile(path, engine="odf")
    found = []
    for name in workbook.sheet_names:
        if not name.upper().startswith("NHP"):
            continue
        sheet = pd.read_excel(workbook, sheet_name=name, header=None)
        title = str(sheet.iloc[0, 0])
        is_baseline = title.lower().startswith(f"table {name.lower()}: baseline")
        is_count = re.search(r": Number of police officers and PCSOs in neighbourhood", title)
        date = re.search(rf"as at {DATE}", title)
        # Single-date tables only; multi-date summary tables repeat the same figures.
        if not (is_baseline or is_count) or not date:
            continue
        h = _header_row(sheet)
        headers = (
            sheet.iloc[h]
            .astype(str)
            .str.replace(r"\[.*?\]", "", regex=True)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
        row = _ew_row(sheet.iloc[h + 1 :])
        # Header wording differs between releases, for example "Total", "Total (FTE)" and
        # "Total (including those in training)".
        suffix = r"(?: \(fte\))?(?: \(including those in training\))?"
        total = _column(headers, rf"total{suffix}")
        officers = _column(headers, rf"(?:total |of which: )?police officers{suffix}")
        pcsos = _column(headers, rf"(?:total |of which: )?pcsos{suffix}")
        found.append(
            {
                "date": pd.to_datetime(date.group(1), dayfirst=True),
                "baseline": bool(is_baseline),
                NHP_TOTAL.id: float(row.iloc[total]),
                NHP_OFFICERS.id: float(row.iloc[officers]),
                NHP_PCSOS.id: float(row.iloc[pcsos]),
            }
        )
    if not found:
        raise ValueError(f"No neighbourhood policing count tables found in {path}")
    return found


def read_officers(path) -> pd.Series:
    """Return total FTE officers in England and Wales at each date in table H5."""
    sheet = pd.read_excel(path, sheet_name="Table_H5", header=None)
    h = _header_row(sheet)
    headers = sheet.iloc[h].astype(str)
    row = _ew_row(sheet.iloc[h + 1 :])
    values = {}
    for i, header in headers.items():
        date = re.search(DATE, header)
        if date and "change" not in header.lower():
            values[pd.to_datetime(date.group(1), dayfirst=True)] = float(row.iloc[i])
    if not values:
        raise ValueError("Table H5 has no dated officer columns")
    return pd.Series(values).sort_index()


def parse(raw: dict[str, RawFile]) -> MetricData:
    """Combine neighbourhood counts across releases (newest release wins for any date)."""
    records = []
    for key, source in raw.items():
        if key.startswith("nhp_"):
            for record in read_neighbourhood(source.path):
                records.append({**record, "vintage": source.release})
    table = (
        pd.DataFrame(records)
        .sort_values(["date", "vintage"])
        .drop_duplicates("date", keep="last")
        .reset_index(drop=True)
    )
    frames = []
    for info in (NHP_TOTAL, NHP_OFFICERS, NHP_PCSOS):
        for vintage, group in table.groupby("vintage"):
            frames.append(tidy(METRIC_ID, info, group["date"], group[info.id], vintage=vintage))
    officers = read_officers(raw["main"].path)
    frames.append(
        tidy(METRIC_ID, OFFICERS, officers.index, officers.values, vintage=raw["main"].release)
    )
    series = combine(frames)
    series.attrs["data_to"] = str(table["date"].max().date())

    newest = max((v for k, v in raw.items() if k.startswith("nhp_")), key=lambda r: r.release)
    sources = [
        SourceInfo(
            source_id="police_workforce_nhp",
            title="Police workforce, England and Wales: neighbourhood policing tables",
            publisher="Home Office",
            page_url=newest.page_url,
            file_url=newest.url,
            release=newest.release,
            next_release="Twice a year (January and July)",
            statistics_status="Official Statistics",
            sha256=newest.sha256,
        ),
        SourceInfo(
            source_id="police_workforce_main",
            title="Police workforce, England and Wales: main tables (table H5)",
            publisher="Home Office",
            page_url=raw["main"].page_url,
            file_url=raw["main"].url,
            release=raw["main"].release,
            next_release="Twice a year (January and July)",
            statistics_status="Accredited Official Statistics",
            sha256=raw["main"].sha256,
        ),
    ]
    return MetricData(series=series, sources=sources)


METRIC = MetricSpec(
    id=METRIC_ID,
    name="Neighbourhood policing",
    description="Police officers and PCSOs in neighbourhood roles in England and Wales.",
    order=3,
    series=(NHP_TOTAL, NHP_OFFICERS, NHP_PCSOS, OFFICERS),
    fetch=fetch,
    parse=parse,
)
