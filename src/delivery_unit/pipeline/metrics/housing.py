"""Housing supply in England: progress towards 1.5 million homes this Parliament.

Rebuilds MHCLG's published "progress towards 1.5 million homes" estimate from its inputs:

1. Annual net additional dwellings (Live Table 118) for complete financial years. The year in
   which Parliament first met is cut at 9 July 2024 using the weekly profile of new-home EPCs.
2. After the last complete year: quarterly new-home EPC lodgements (table NB1) for complete
   quarters, then weekly lodgements, each reduced by the 5-year average ratio of demolitions to
   new-home EPCs.

The rebuild is checked against MHCLG's own published figure; a gap above 1% fails the run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from delivery_unit.pipeline.discover import govuk_collection, govuk_document
from delivery_unit.pipeline.fetch import Fetcher, RawFile
from delivery_unit.pipeline.metrics.base import (
    MetricData,
    MetricSpec,
    SeriesInfo,
    SourceInfo,
    combine,
    tidy,
)

METRIC_ID = "housing"
PARLIAMENT_START = pd.Timestamp("2024-07-09")
DEMOLITION_YEARS = 5
RECONCILIATION_TOLERANCE = 0.01

NET_SUPPLY_PAGE = "/government/statistical-data-sets/live-tables-on-net-supply-of-housing"
EPC_PAGE = (
    "/government/statistical-data-sets/live-tables-on-energy-performance-of-buildings-certificates"
)
NAD_COLLECTION = "/government/collections/net-supply-of-housing"
NAD_PATTERN = r"housing-supply-net-additional-dwellings-england-\d{4}-to-\d{4}$"
INS_COLLECTION = "/government/collections/house-building-statistics"
INS_PATTERN = r"housing-supply-indicators-of-new-supply-england-"

CUMULATIVE = SeriesInfo(
    id="housing_cumulative_since_parliament",
    label="Homes delivered since July 2024",
    unit="dwellings",
    fmt="thousands",
    period_type="cumulative",
    min_value=0,
    max_value=3_000_000,
    description="Estimated net additional dwellings in England since Parliament first met on "
    "9 July 2024, rebuilt weekly using MHCLG's published method.",
    forecast="cumulative:housing_net_additions_monthly",
)
PUBLISHED = SeriesInfo(
    id="housing_published_estimate",
    label="MHCLG published estimate",
    unit="dwellings",
    fmt="thousands",
    period_type="cumulative",
    min_value=0,
    max_value=3_000_000,
    description="MHCLG's own estimate of net additional dwellings since 9 July 2024, as "
    "published in its housing supply releases.",
)
MONTHLY = SeriesInfo(
    id="housing_net_additions_monthly",
    label="Homes delivered per month",
    unit="dwellings",
    fmt="thousands",
    period_type="month",
    min_value=0,
    max_value=60_000,
    description="Estimated net additional dwellings in each complete month.",
)
ANNUAL = SeriesInfo(
    id="housing_net_additions_annual",
    label="Net additional dwellings per year",
    unit="dwellings",
    fmt="thousands",
    period_type="financial_year",
    min_value=50_000,
    max_value=400_000,
    description="Annual net additional dwellings in England (April to March), the accredited "
    "measure of housing supply.",
)


def fetch(fetcher: Fetcher) -> dict[str, RawFile]:
    """Download Live Table 118, the EPC tables and the latest published estimates."""
    raw: dict[str, RawFile] = {}
    net = govuk_document(fetcher, NET_SUPPLY_PAGE)
    lt118 = net.attachment(r"Live_Table_118")
    raw["lt118"] = fetcher.download(
        lt118.url, METRIC_ID, page_url=net.page_url, release=net.published, title=lt118.text
    )
    epc = govuk_document(fetcher, EPC_PAGE)
    for key, pattern in (("epc_weekly", r"EPC_live_table"), ("epc_quarterly", r"/NB1-")):
        link = epc.attachment(pattern)
        raw[key] = fetcher.download(
            link.url,
            METRIC_ID,
            page_url=epc.page_url,
            release=_file_date(link.url) or epc.published,
            title=link.text,
        )
    for key, collection, pattern in (
        ("nad_release", NAD_COLLECTION, NAD_PATTERN),
        ("ins_release", INS_COLLECTION, INS_PATTERN),
    ):
        doc = govuk_document(fetcher, govuk_collection(fetcher, collection, pattern)[0])
        link = doc.attachment(r"figure")
        raw[key] = fetcher.download(
            link.url, METRIC_ID, page_url=doc.page_url, release=doc.published, title=doc.title
        )
    return raw


def _file_date(url: str) -> str:
    """Read the date from weekly file names such as ``EPC_live_table_231126.ods`` (23/11/26).

    The page's own update date is not changed by the weekly refreshes.
    """
    match = re.search(r"_(\d{2})(\d{2})(\d{2})\.ods$", url)
    return f"20{match.group(3)}-{match.group(2)}-{match.group(1)}" if match else ""


# --- readers ---------------------------------------------------------------------------------


def read_weekly_epcs(path) -> pd.Series:
    """Return weekly new-home EPC lodgements in England, indexed by week-commencing Monday."""
    sheet = pd.read_excel(path, sheet_name="New", header=None)
    first = sheet[0].astype(str).str.strip()
    header = sheet.index[first == "Week Commencing"][0]
    weeks = pd.to_datetime(sheet.iloc[header, 1:], dayfirst=True, errors="coerce")
    england = pd.to_numeric(sheet[first == "England"].iloc[0, 1:], errors="coerce")
    frame = pd.DataFrame({"week": weeks.to_numpy(), "n": england.to_numpy()}).dropna()
    # The week of 30 December 2019 is split across two columns; add the parts together.
    return frame.groupby("week")["n"].sum().sort_index()


def read_quarterly_epcs(path) -> pd.DataFrame:
    """Return quarterly new-home EPC lodgements in England with each quarter's start and end."""
    table = pd.read_excel(path, sheet_name="NB1_England_Only", header=3, usecols=[0, 1, 2])
    table.columns = ["year", "quarter", "n"]
    table = table[table["quarter"].astype(str).str.fullmatch(r"\d{4}/[1-4]")].copy()
    year = table["quarter"].str[:4].astype(int)
    q = table["quarter"].str[-1].astype(int)
    start = pd.to_datetime({"year": year, "month": 3 * q - 2, "day": 1})
    return pd.DataFrame(
        {
            "start": start,
            "end": start + pd.offsets.QuarterEnd(0),
            "n": pd.to_numeric(table["n"], errors="coerce"),
        }
    ).reset_index(drop=True)


def read_annual(path) -> pd.DataFrame:
    """Return England net additions and demolitions by financial year from Live Table 118."""
    table = pd.read_excel(path, sheet_name="LT118_unrounded", header=None)
    header = table.index[table[0].astype(str).str.startswith("Components of net")][0]
    table.columns = [str(c).strip() for c in table.iloc[header]]
    body = table.iloc[header + 1 :]
    component = body.columns[0]
    out = {}
    for name, label in (("net_additions", "Net additions"), ("demolitions", "Demolitions")):
        rows = body[body[component].astype(str).str.strip() == label]
        out[name] = pd.Series(
            pd.to_numeric(rows["England"], errors="coerce").to_numpy(), index=rows["Year"]
        )
        if name == "net_additions":
            notes = rows["Notes"].astype(str).to_numpy()
            out["provisional"] = pd.Series(["[p]" in n for n in notes], index=rows["Year"])
    frame = pd.DataFrame(out)
    frame.index = frame.index.astype(str).str.strip()
    return frame.dropna(subset=["net_additions"])


@dataclass(frozen=True)
class PublishedEstimate:
    """One published "since the start of Parliament" figure."""

    end: pd.Timestamp
    value: float
    release: str


def read_published_estimate(path, release: str) -> PublishedEstimate:
    """Find MHCLG's "in this parliament" figure for England in a release's figure tables."""
    workbook = pd.ExcelFile(path, engine="odf")
    for name in workbook.sheet_names:
        sheet = pd.read_excel(workbook, sheet_name=name, header=None)
        if sheet.empty or "in this parliament" not in str(sheet.iloc[0, 0]).lower():
            continue
        header = sheet.index[sheet[0].astype(str).str.lower() == "ons code"][0]
        headers = sheet.iloc[header].astype(str)
        column = next(i for i, h in enumerate(headers) if h.startswith("9 July 2024 to"))
        end = pd.to_datetime(headers.iloc[column].split(" to ", 1)[1], dayfirst=True)
        england = sheet[sheet[0].astype(str) == "E92000001"].iloc[0, column]
        return PublishedEstimate(end=end, value=float(england), release=release)
    raise ValueError(f"No 'in this parliament' table found in {path}")


# --- method ----------------------------------------------------------------------------------


def financial_year(day: pd.Timestamp) -> str:
    """Return the financial-year label (``2025-26``) for a date."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def daily_profile(weekly: pd.Series) -> pd.Series:
    """Spread each week's lodgements evenly over its seven days."""
    days = pd.date_range(weekly.index.min(), weekly.index.max() + pd.Timedelta(days=6))
    per_day = weekly.reindex(days).ffill(limit=6) / 7
    return per_day.dropna()


@dataclass(frozen=True)
class Estimate:
    """Daily estimated net additions plus the inputs that produced them."""

    daily: pd.Series
    demolition_ratio: float
    last_outturn_year: str


def estimate_daily_net_additions(
    weekly: pd.Series, quarterly: pd.DataFrame, annual: pd.DataFrame
) -> Estimate:
    """Estimate net additional dwellings for each day, following MHCLG's published method."""
    profile = daily_profile(weekly)
    profile = profile[profile.index >= pd.Timestamp("2019-04-01")]
    fy = profile.index.map(financial_year)
    outturn_years = [y for y in annual.index if y in set(fy)]
    last_year = outturn_years[-1]
    last_outturn_day = pd.Timestamp(f"{int(last_year[:4]) + 1}-03-31")

    # 5-year ratio of demolitions to quarterly new-home EPCs, over the latest outturn years.
    years = outturn_years[-DEMOLITION_YEARS:]
    q_fy = quarterly.assign(fy=quarterly["start"].map(financial_year)).groupby("fy")["n"].sum()
    ratio = float(annual.loc[years, "demolitions"].sum() / q_fy.reindex(years).sum())

    daily = pd.Series(0.0, index=profile.index)
    # Complete financial years: distribute the outturn across days by the EPC profile.
    for year in outturn_years:
        mask = fy == year
        daily[mask] = profile[mask] * annual.loc[year, "net_additions"] / profile[mask].sum()
    # After the outturn: complete EPC quarters, then weekly lodgements, less demolitions.
    after = profile.index > last_outturn_day
    scaled = profile.copy()
    for q in quarterly[quarterly["start"] > last_outturn_day].itertuples():
        mask = (profile.index >= q.start) & (profile.index <= q.end)
        if mask.any() and profile.index.max() >= q.end:
            scaled[mask] = profile[mask] * q.n / profile[mask].sum()
    daily[after] = scaled[after] * (1 - ratio)
    return Estimate(daily=daily, demolition_ratio=ratio, last_outturn_year=last_year)


def cumulative_since_parliament(daily: pd.Series) -> pd.Series:
    """Return the running total of net additions from 9 July 2024."""
    return daily[daily.index >= PARLIAMENT_START].cumsum()


def weekly_cumulative(daily: pd.Series) -> pd.Series:
    """Sample the cumulative total at the end of each complete week (Sundays)."""
    total = cumulative_since_parliament(daily)
    return total[total.index.day_of_week == 6]


def monthly_totals(daily: pd.Series) -> pd.Series:
    """Sum daily estimates into complete calendar months."""
    months = daily.resample("ME").sum()
    complete = months.index <= daily.index.max()
    return months[complete]


def check_reconciliation(daily: pd.Series, published: PublishedEstimate) -> float:
    """Compare the rebuild with a published figure; return the relative gap.

    Raises:
        ValueError: If the gap exceeds :data:`RECONCILIATION_TOLERANCE`.
    """
    rebuilt = float(cumulative_since_parliament(daily).loc[: published.end].iloc[-1])
    gap = rebuilt / published.value - 1
    if abs(gap) > RECONCILIATION_TOLERANCE:
        raise ValueError(
            f"Housing rebuild ({rebuilt:,.0f}) differs from MHCLG's published estimate "
            f"({published.value:,.0f} to {published.end.date()}) by {gap:+.2%}"
        )
    return gap


# --- parse -----------------------------------------------------------------------------------


def parse(raw: dict[str, RawFile]) -> MetricData:
    """Rebuild the estimate, reconcile it with MHCLG's figure and return tidy series."""
    weekly = read_weekly_epcs(raw["epc_weekly"].path)
    quarterly = read_quarterly_epcs(raw["epc_quarterly"].path)
    annual = read_annual(raw["lt118"].path)
    estimate = estimate_daily_net_additions(weekly, quarterly, annual)

    published = [
        read_published_estimate(raw[key].path, raw[key].release)
        for key in ("ins_release", "nad_release")
        if key in raw
    ]
    published.sort(key=lambda p: p.end)
    gap = check_reconciliation(estimate.daily, published[-1])

    vintage = raw["epc_weekly"].release
    cumulative = weekly_cumulative(estimate.daily)
    monthly = monthly_totals(estimate.daily)
    monthly = monthly[monthly.index >= pd.Timestamp("2019-04-30")]
    year_ends = [pd.Timestamp(f"{int(y[:4]) + 1}-03-31") for y in annual.index]
    frames = [
        tidy(METRIC_ID, CUMULATIVE, cumulative.index, cumulative.values, vintage=vintage),
        tidy(METRIC_ID, MONTHLY, monthly.index, monthly.values, vintage=vintage),
        tidy(
            METRIC_ID,
            ANNUAL,
            year_ends,
            annual["net_additions"].values,
            vintage=raw["lt118"].release,
            provisional=list(annual["provisional"]),
        ),
        *[tidy(METRIC_ID, PUBLISHED, [p.end], [p.value], vintage=p.release) for p in published],
    ]
    series = combine(frames)
    series.attrs["data_to"] = str(cumulative.index.max().date())
    series.attrs["reconciliation_gap"] = gap
    series.attrs["demolition_ratio"] = estimate.demolition_ratio
    return MetricData(series=series, sources=_sources(raw))


def _sources(raw: dict[str, RawFile]) -> list[SourceInfo]:
    def make(key, source_id, title, status, next_release):
        r = raw[key]
        return SourceInfo(
            source_id=source_id,
            title=title,
            publisher="Ministry of Housing, Communities and Local Government",
            page_url=r.page_url,
            file_url=r.url,
            release=r.release,
            next_release=next_release,
            statistics_status=status,
            sha256=r.sha256,
        )

    sources = [
        make(
            "nad_release",
            "nad_release",
            "Housing supply: net additional dwellings, England (progress towards 1.5 million)",
            "Official Statistics (estimate); Accredited Official Statistics (outturn)",
            "November each year",
        ),
        make(
            "lt118",
            "live_table_118",
            "Live Table 118: annual net additional dwellings",
            "Accredited Official Statistics",
            "November each year",
        ),
        make(
            "epc_quarterly",
            "epc_nb1",
            "Energy Performance Certificates: new domestic properties (NB1), quarterly",
            "Official Statistics",
            "Quarterly",
        ),
        make(
            "epc_weekly",
            "epc_weekly",
            "Weekly Energy Performance Certificates for domestic properties",
            "Official Statistics in development",
            "Weekly",
        ),
    ]
    if "ins_release" in raw:
        sources.append(
            make(
                "ins_release",
                "ins_release",
                "Housing supply: indicators of new supply, England",
                "Official Statistics",
                "Quarterly",
            )
        )
    return sources


METRIC = MetricSpec(
    id=METRIC_ID,
    name="Housing supply",
    description="Net additional homes in England since Parliament first met on 9 July 2024.",
    order=2,
    series=(CUMULATIVE, PUBLISHED, MONTHLY, ANNUAL),
    fetch=fetch,
    parse=parse,
)
