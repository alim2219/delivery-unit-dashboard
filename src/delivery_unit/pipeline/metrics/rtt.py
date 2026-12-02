"""NHS England referral to treatment (RTT) waiting times.

Source: NHS England, "RTT Overview Timeseries Including Estimates for Missing Trusts" (monthly).
"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd

from delivery_unit.pipeline.discover import find_links
from delivery_unit.pipeline.fetch import Fetcher, FetchError, RawFile
from delivery_unit.pipeline.metrics.base import (
    MetricData,
    MetricSpec,
    SeriesInfo,
    SourceInfo,
    combine,
    month_end,
    tidy,
)

METRIC_ID = "rtt"
YEAR_PAGE = (
    "https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/rtt-data-{fy}/"
)
LANDING_PAGE = "https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/"
LINK_TEXT = "RTT Overview Timeseries Including Estimates for Missing Trusts"
BLOCK = "Incomplete RTT pathways"

PCT_18W = SeriesInfo(
    id="rtt_pct_within_18w",
    label="Patients waiting under 18 weeks",
    unit="proportion",
    fmt="percent1",
    period_type="month",
    min_value=0.3,
    max_value=1.0,
    description="Share of patients on the waiting list who have waited 18 weeks or less "
    "(England, including NHS England's estimates for trusts that did not report).",
    forecast="level",
)
PCT_18W_REPORTED = SeriesInfo(
    id="rtt_pct_within_18w_reported",
    label="Patients waiting under 18 weeks (reported trusts only)",
    unit="proportion",
    fmt="percent1",
    period_type="month",
    min_value=0.3,
    max_value=1.0,
    description="As above, using only the trusts that reported that month.",
)
WAITING_LIST = SeriesInfo(
    id="rtt_waiting_list",
    label="Waiting list",
    unit="pathways",
    fmt="millions2",
    period_type="month",
    min_value=1_000_000,
    max_value=15_000_000,
    description="Number of incomplete RTT pathways: people waiting to start treatment "
    "(England, including estimates for trusts that did not report).",
)
WAITING_LIST_REPORTED = SeriesInfo(
    id="rtt_waiting_list_reported",
    label="Waiting list (reported trusts only)",
    unit="pathways",
    fmt="millions2",
    period_type="month",
    min_value=1_000_000,
    max_value=15_000_000,
    description="As above, using only the trusts that reported that month.",
)
OVER_52W = SeriesInfo(
    id="rtt_over_52_weeks",
    label="Waiting over a year",
    unit="pathways",
    fmt="thousands",
    period_type="month",
    min_value=0,
    max_value=1_000_000,
    required=False,
    description="Number of patients who have waited more than 52 weeks.",
)

COLUMNS = {
    PCT_18W: "% within 18 weeks with estimates for missing data",
    PCT_18W_REPORTED: "% within 18 weeks",
    WAITING_LIST: "Total waiting (mil) with estimates for missing data",
    WAITING_LIST_REPORTED: "Total waiting (mil)",
    OVER_52W: "No. > 52 weeks with estimates for missing data",
}


def financial_years(today: date) -> list[str]:
    """Return the current and previous financial-year labels, for example ``2026-27``."""
    start = today.year if today.month >= 4 else today.year - 1
    return [f"{y}-{(y + 1) % 100:02d}" for y in (start, start - 1)]


def fetch(fetcher: Fetcher, today: date | None = None) -> dict[str, RawFile]:
    """Find and download the latest overview time series from the NHS England year pages."""
    problems: list[str] = []
    for fy in financial_years(today or date.today()):
        page = YEAR_PAGE.format(fy=fy)
        try:
            html = fetcher.get_text(page)
        except FetchError as error:
            problems.append(f"{fy}: {error}")
            continue
        links = find_links(html, page, LINK_TEXT)
        if links:
            link = links[0]  # year pages list the newest month first
            match = re.search(r"/uploads/sites/\d+/(\d{4})/(\d{2})/", link.url)
            release = f"{match.group(1)}-{match.group(2)}" if match else fy
            raw = fetcher.download(
                link.url, METRIC_ID, page_url=page, release=release, title=link.text
            )
            return {"overview": raw}
        problems.append(f"{fy}: no link starting '{LINK_TEXT}'")
    raise FetchError("Could not get the RTT overview file. " + " | ".join(problems))


def _header_row(sheet: pd.DataFrame) -> int:
    for i in range(min(40, len(sheet))):
        if "Year" in sheet.iloc[i].astype(str).str.strip().tolist():
            return i
    raise ValueError("Could not find the 'Year' header row in the RTT overview file")


def read_overview(path) -> pd.DataFrame:
    """Read the overview workbook into one row per month with named columns."""
    sheet = pd.read_excel(path, sheet_name=0, header=None)
    h = _header_row(sheet)
    top = sheet.iloc[h].ffill().astype(str).str.strip()
    sub = sheet.iloc[h + 1].astype(str).str.strip()
    month_col = top[top == "Month"].index[0]
    body = sheet.iloc[h + 2 :]
    months = pd.to_datetime(body[month_col], errors="coerce")
    out = pd.DataFrame({"month": months})
    for info, label in COLUMNS.items():
        matches = top[(top == BLOCK) & (sub == label)].index
        if len(matches) != 1:
            raise ValueError(f"Expected one '{BLOCK} | {label}' column, found {len(matches)}")
        out[info.id] = pd.to_numeric(body[matches[0]], errors="coerce")
    return out.dropna(subset=["month"]).reset_index(drop=True)


def parse(raw: dict[str, RawFile]) -> MetricData:
    """Turn the downloaded overview file into tidy series."""
    source = raw["overview"]
    table = read_overview(source.path)
    period_end = month_end(table["month"])
    frames = [
        tidy(METRIC_ID, info, period_end, table[info.id], vintage=source.release)
        for info in COLUMNS
    ]
    latest = table.dropna(subset=[PCT_18W.id])["month"].max()
    sources = [
        SourceInfo(
            source_id="rtt_overview",
            title="Consultant-led referral to treatment waiting times: overview time series",
            publisher="NHS England",
            page_url=LANDING_PAGE,
            file_url=source.url,
            release=source.release,
            next_release="Monthly",
            statistics_status="Accredited Official Statistics",
            sha256=source.sha256,
        )
    ]
    series = combine(frames)
    series.attrs["data_to"] = str(month_end(pd.Series([latest])).iloc[0].date())
    return MetricData(series=series, sources=sources)


METRIC = MetricSpec(
    id=METRIC_ID,
    name="NHS waiting times",
    description="Consultant-led elective care in England: how long patients wait to start "
    "treatment, and how many are waiting.",
    order=1,
    series=tuple(COLUMNS),
    fetch=fetch,
    parse=parse,
)
