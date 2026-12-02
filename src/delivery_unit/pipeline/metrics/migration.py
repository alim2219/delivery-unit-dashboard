"""Long-term international migration to and from the UK (ONS, provisional).

Every period is a 12-month total ending in a quarter. The ONS revises earlier estimates in
each release, so net migration is kept for each recent edition (a "vintage"); other series and
the uncertainty bounds come from the newest edition only.
"""

from __future__ import annotations

import logging
import re

import pandas as pd

from delivery_unit.pipeline.discover import ons_editions
from delivery_unit.pipeline.fetch import Fetcher, RawFile
from delivery_unit.pipeline.metrics.base import (
    MetricData,
    MetricSpec,
    SeriesInfo,
    SourceInfo,
    combine,
    tidy,
)

log = logging.getLogger(__name__)

METRIC_ID = "migration"
DATASET = (
    "/peoplepopulationandcommunity/populationandmigration/internationalmigration/datasets/"
    "longterminternationalimmigrationemigrationandnetmigrationflowsprovisional"
)
EDITIONS = 2  # newest plus the previous release, to show revisions
MONTHS = {
    m: i
    for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1
    )
}


def _info(series_id: str, label: str, low: float, high: float, description: str, required=True):
    return SeriesInfo(
        id=series_id,
        label=label,
        unit="people",
        fmt="thousands",
        period_type="rolling_year",
        min_value=low,
        max_value=high,
        required=required,
        description=description,
    )


NET = _info(
    "net_migration",
    "Net migration",
    -500_000,
    1_500_000,
    "Long-term immigration minus long-term emigration over the previous 12 months (UK).",
)
IMMIGRATION = _info(
    "immigration",
    "Immigration",
    0,
    2_500_000,
    "People arriving to live in the UK for at least 12 months, over the previous 12 months.",
)
EMIGRATION = _info(
    "emigration",
    "Emigration",
    0,
    2_000_000,
    "People leaving the UK to live abroad for at least 12 months, over the previous 12 months.",
)
NET_BRITISH = _info(
    "net_migration_british",
    "British nationals",
    -1_000_000,
    1_000_000,
    "Net migration of British nationals.",
    required=False,
)
NET_EU = _info(
    "net_migration_eu",
    "EU+ nationals",
    -1_000_000,
    1_000_000,
    "Net migration of EU+ nationals (EU countries plus Iceland, Liechtenstein, Norway and "
    "Switzerland).",
    required=False,
)
NET_NON_EU = _info(
    "net_migration_non_eu",
    "Non-EU+ nationals",
    -1_000_000,
    1_500_000,
    "Net migration of nationals of all other countries.",
    required=False,
)

FLOWS = {"Net migration": NET, "Immigration": IMMIGRATION, "Emigration": EMIGRATION}
NATIONALITY_COLUMNS = {
    NET_BRITISH: "British",
    NET_EU: "EU+",
    NET_NON_EU: "Non-EU+",
}


def fetch(fetcher: Fetcher) -> dict[str, RawFile]:
    """Download the spreadsheet from each of the newest editions."""
    raw = {}
    for edition in ons_editions(fetcher, DATASET, limit=EDITIONS):
        if not edition.files:
            continue
        name = edition.files[0]
        raw[f"edition_{edition.release_date}"] = fetcher.download(
            edition.file_url(name),
            METRIC_ID,
            page_url=f"https://www.ons.gov.uk{DATASET}",
            release=edition.release_date,
            title=edition.edition,
        )
    return raw


def parse_period(label: str) -> tuple[pd.Timestamp, bool]:
    """Turn ``'YE Jun 26 P R'`` into (30 June 2026, provisional=True)."""
    match = re.match(r"YE (\w{3}) (\d{2})\b(.*)", str(label).strip())
    if not match:
        raise ValueError(f"Unrecognised period label {label!r}")
    month = MONTHS[match.group(1)]
    year = 2000 + int(match.group(2))
    end = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
    return end, "P" in match.group(3).split()


def _clean_headers(columns) -> list[str]:
    return [re.sub(r"\s*\[.*?\]", "", str(c)).replace("\n", " ").strip() for c in columns]


def read_table(path, sheet: str) -> pd.DataFrame:
    """Read one of the edition's long-format tables (Flow, Period, values...)."""
    raw = pd.read_excel(path, sheet_name=sheet, header=None)
    header = raw.index[raw[0].astype(str).str.startswith("Flow")][0]
    table = raw.iloc[header + 1 :].copy()
    table.columns = _clean_headers(raw.iloc[header])
    table = table[table["Flow"].isin(FLOWS)].copy()
    parsed = table["Period"].map(parse_period)
    table["period_end"] = [p[0] for p in parsed]
    table["provisional"] = [p[1] for p in parsed]
    return table.reset_index(drop=True)


def parse(raw: dict[str, RawFile]) -> MetricData:
    """Build tidy series from the newest edition plus net-migration vintages from older ones."""
    editions = sorted(raw.values(), key=lambda r: r.release, reverse=True)
    newest = editions[0]
    table = read_table(newest.path, "1")
    bounds = read_table(newest.path, "2")
    lower_col = "All Lower bound" if "All Lower bound" in bounds else "Lower bound"
    upper_col = "All Upper bound" if "All Upper bound" in bounds else "Upper bound"
    total_col = "All Nationalities"

    frames = []
    for flow, info in FLOWS.items():
        rows = table[table["Flow"] == flow]
        b = bounds[bounds["Flow"] == flow].set_index("period_end")
        frames.append(
            tidy(
                METRIC_ID,
                info,
                rows["period_end"],
                rows[total_col],
                vintage=newest.release,
                lower=rows["period_end"].map(b[lower_col]),
                upper=rows["period_end"].map(b[upper_col]),
                provisional=rows["provisional"],
            )
        )
    net_rows = table[table["Flow"] == "Net migration"]
    for info, column in NATIONALITY_COLUMNS.items():
        frames.append(
            tidy(
                METRIC_ID,
                info,
                net_rows["period_end"],
                net_rows[column],
                vintage=newest.release,
                provisional=net_rows["provisional"],
            )
        )
    for older in editions[1:]:
        try:
            old = read_table(older.path, "1")
        except (ValueError, KeyError, IndexError) as error:
            log.warning("Skipping migration edition %s: %s", older.release, error)
            continue
        rows = old[old["Flow"] == "Net migration"]
        frames.append(
            tidy(
                METRIC_ID,
                NET,
                rows["period_end"],
                rows[total_col],
                vintage=older.release,
                provisional=rows["provisional"],
            )
        )
    series = combine(frames)
    series.attrs["data_to"] = str(table["period_end"].max().date())
    sources = [
        SourceInfo(
            source_id="ltim_provisional",
            title="Long-term international immigration, emigration and net migration flows, "
            "provisional",
            publisher="Office for National Statistics",
            page_url=newest.page_url,
            file_url=newest.url,
            release=newest.release,
            next_release="Twice a year (May and November)",
            statistics_status="Official Statistics (provisional estimates)",
            sha256=newest.sha256,
        )
    ]
    return MetricData(series=series, sources=sources)


METRIC = MetricSpec(
    id=METRIC_ID,
    name="Net migration",
    description="Long-term international migration to and from the UK, over rolling 12-month "
    "periods.",
    order=4,
    series=(NET, IMMIGRATION, EMIGRATION, NET_BRITISH, NET_EU, NET_NON_EU),
    fetch=fetch,
    parse=parse,
)
