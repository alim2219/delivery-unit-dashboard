from __future__ import annotations

import shutil
from datetime import date

import pandas as pd
import pytest
from openpyxl import load_workbook
from pandera.errors import SchemaErrors

from delivery_unit.pipeline.metrics import rtt
from delivery_unit.pipeline.run import build_metric
from tests.conftest import FIXTURES, FakeFetcher, raw_fixture


@pytest.fixture(scope="module")
def parsed():
    return build_metric(rtt.METRIC, {"overview": raw_fixture("rtt_overview_sep26.xlsx")})


def value_at(series: pd.DataFrame, series_id: str, period: str) -> float:
    rows = series[(series.series_id == series_id) & (series.period_end == pd.Timestamp(period))]
    assert len(rows) == 1, f"expected one row for {series_id} at {period}"
    return float(rows.value.iloc[0])


def test_latest_values_match_the_published_september_2026_figures(parsed):
    s = parsed.series
    assert value_at(s, "rtt_pct_within_18w", "2026-09-30") == pytest.approx(0.658485, abs=1e-6)
    assert value_at(s, "rtt_pct_within_18w_reported", "2026-09-30") == pytest.approx(0.658988, 1e-6)
    assert value_at(s, "rtt_waiting_list", "2026-09-30") == 7_375_866
    assert value_at(s, "rtt_waiting_list_reported", "2026-09-30") == 7_074_324


def test_march_2026_shows_the_65_percent_milestone_was_met(parsed):
    assert value_at(parsed.series, "rtt_pct_within_18w", "2026-03-31") > 0.65


def test_placeholder_future_months_and_footnotes_are_dropped(parsed):
    s = parsed.series
    assert s.period_end.max() == pd.Timestamp("2026-09-30")
    assert parsed.series.attrs["data_to"] == "2026-09-30"


def test_periods_are_month_ends_with_one_row_each(parsed):
    s = parsed.series
    assert s.period_end.dt.is_month_end.all()
    assert not s.duplicated(["series_id", "period_end", "vintage"]).any()


def test_source_record_carries_release_and_licence(parsed):
    (source,) = parsed.sources
    assert source.publisher == "NHS England"
    assert source.release == "2026-11"
    assert source.licence == "Open Government Licence v3.0"


def test_an_impossible_percentage_fails_validation(tmp_path):
    broken = tmp_path / "broken.xlsx"
    shutil.copy(FIXTURES / "rtt_overview_sep26.xlsx", broken)
    wb = load_workbook(broken)
    ws = wb.active
    header = next(r for r in range(1, 40) if ws.cell(r, 2).value == "Year")
    pct_col = next(c for c in range(1, 60) if ws.cell(header + 1, c).value == "% within 18 weeks")
    ws.cell(header + 30, pct_col).value = 1.7  # 170% within 18 weeks
    wb.save(broken)
    raw = raw_fixture("rtt_overview_sep26.xlsx")
    raw = type(raw)(broken, raw.url, raw.page_url, raw.release, raw.sha256, raw.title)
    with pytest.raises(SchemaErrors, match="plausible range"):
        build_metric(rtt.METRIC, {"overview": raw})


def test_a_renamed_column_is_reported_clearly(tmp_path):
    broken = tmp_path / "renamed.xlsx"
    shutil.copy(FIXTURES / "rtt_overview_sep26.xlsx", broken)
    wb = load_workbook(broken)
    ws = wb.active
    for row in ws.iter_rows():
        for cell in row:
            if cell.value == "Total waiting (mil) with estimates for missing data":
                cell.value = "Waiting list total"
    wb.save(broken)
    with pytest.raises(ValueError, match="Total waiting"):
        rtt.read_overview(broken)


def test_financial_years_roll_over_in_april():
    assert rtt.financial_years(date(2026, 12, 2)) == ["2026-27", "2025-26"]
    assert rtt.financial_years(date(2027, 3, 31)) == ["2026-27", "2025-26"]
    assert rtt.financial_years(date(2027, 4, 1)) == ["2027-28", "2026-27"]


def test_fetch_falls_back_to_last_years_page_when_the_new_one_is_missing():
    old_page = rtt.YEAR_PAGE.format(fy="2026-27")
    file_url = (
        "https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/2027/03/"
        "RTT-Overview-Timeseries-Including-Estimates-for-Missing-Trusts-Jan27-XLS-140K-abc.xlsx"
    )
    html = f"""<ul>
      <li><a href="{file_url}">RTT Overview Timeseries Including Estimates for Missing Trusts
          Jan27 (XLS, 140K)</a></li>
      <li><a href="/older.xlsx">RTT Overview Timeseries Including Estimates for Missing Trusts
          Dec26 (XLS, 140K)</a></li></ul>"""
    fetcher = FakeFetcher(texts={old_page: html}, files={file_url: "rtt_overview_sep26.xlsx"})
    raw = rtt.fetch(fetcher, today=date(2027, 4, 20))
    assert fetcher.downloaded == [file_url]
    assert raw["overview"].release == "2027-03"
