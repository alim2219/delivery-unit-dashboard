from __future__ import annotations

import pandas as pd
import pytest

from delivery_unit.analysis.formatting import (
    format_day,
    format_month,
    format_rate,
    format_value,
    fraction_words,
)
from delivery_unit.analysis.headlines import (
    consecutive_change,
    pace_headline,
    percent_change_words,
    revision_headline,
    run_headline,
    snapshot_headline,
    target_headline,
    times_words,
    unrated_headline,
)


@pytest.mark.parametrize(
    ("value", "fmt", "expected"),
    [
        (0.658485, "percent1", "65.8%"),
        (7_375_866, "millions2", "7.38 million"),
        (478_749, "thousands", "478,700"),
        (1_500_000, "thousands", "1.5 million"),
        (77_000, "thousands", "77,000"),
        (20_988.77, "int", "20,989"),
        (float("nan"), "int", "\N{EN DASH}"),
    ],
)
def test_format_value(value, fmt, expected):
    assert format_value(value, fmt) == expected


def test_format_rate():
    assert format_rate(0.006943, "proportion") == "0.69 points a month"
    assert format_rate(32_494, "dwellings") == "32,500 homes a month"
    assert format_rate(234, "fte") == "234 FTE a month"


def test_dates_are_british():
    assert format_month(pd.Timestamp("2027-03-31")) == "March 2027"
    assert format_day(pd.Timestamp("2026-11-22")) == "22 November 2026"


@pytest.mark.parametrize(
    ("ratio", "words"),
    [(0.49, "about half"), (0.39, "about two-fifths of"), (0.1, "a small fraction of")],
)
def test_fraction_words(ratio, words):
    assert fraction_words(ratio) == words


SUBJECT = "The share of patients waiting under 18 weeks"


def test_off_track_level_headline_states_the_finding():
    text = target_headline(
        SUBJECT, "70% by March 2027", "Off track", 0.49, 0.0034, "increase", "level"
    )
    assert text == (
        "The share of patients waiting under 18 weeks is rising, but at about half the pace "
        "needed for 70% by March 2027"
    )


def test_cumulative_on_track_and_met_headlines():
    assert (
        target_headline(
            "Homebuilding",
            "1.5 million by July 2029",
            "Off track",
            0.5,
            16_000,
            "increase",
            "cumulative",
        )
        == "Homebuilding is running at about half the pace needed for 1.5 million by July 2029"
    )
    assert "on course for +13,000" in target_headline(
        "Neighbourhood policing", "+13,000 by July 2029", "On track", 1.36, 318, "increase", "level"
    )
    assert target_headline("x", "65% by March 2026", "Met", None, 0, "increase", "level") == (
        "The 65% by March 2026 milestone has been met"
    )


def test_moving_away_from_target_headline():
    assert "moving away from" in target_headline(
        SUBJECT, "70% by March 2027", "Off track", -0.3, -0.001, "increase", "level"
    )


def test_unrated_headlines():
    assert (
        unrated_headline(
            "Net migration",
            77_000,
            204_000,
            pd.Timestamp("2026-06-30"),
            "rolling_year",
            "thousands",
        )
        == "Net migration fell to 77,000 in the year to June 2026, down from 204,000 a year earlier"
    )
    assert (
        unrated_headline(
            "The waiting list",
            7_375_866,
            7_388_149,
            pd.Timestamp("2026-09-30"),
            "month",
            "millions2",
        )
        == "The waiting list was 7.38 million in September 2026, little changed from a year earlier"
    )


def test_pace_headline():
    assert (
        pace_headline(0.0069, 0.0034, "increase")
        == "Reaching the target needs about twice the recent pace"
    )
    assert (
        pace_headline(234, 318, "increase")
        == "The recent pace is enough to reach the target on time"
    )
    assert pace_headline(0.01, -0.001, "increase") == "Recent change has been away from the target"
    assert times_words(2.6) == "2.6 times"
    assert times_words(1.05) == "slightly more than"


def test_runs_of_annual_change():
    # 2022-23 was broadly similar to 2021-22 (-0.1%), so the run of falls is three years.
    annual = pd.Series([234_460, 234_290, 221_409, 208_824, 203_688])
    assert consecutive_change(annual) == ("fallen", 3)
    assert run_headline("Annual housing supply", annual, "thousands", "year") == (
        "Annual housing supply has fallen for 3 years in a row, to 203,700"
    )


def test_percent_change_and_snapshot_headlines():
    assert percent_change_words(738_000, 893_000) == "fell 17%"
    assert percent_change_words(100, 100.5) == "was little changed"
    assert snapshot_headline(
        "FTE police officers", 145_886, 146_452, pd.Timestamp("2026-03-31"), "int"
    ) == (
        "There were 145,886 FTE police officers on 31 March 2026, "
        "little changed from a year earlier"
    )


def test_revision_headline_finds_the_largest_revision():
    idx = pd.to_datetime(["2025-03-31", "2025-06-30"])
    newest = pd.Series([247_000.0, 204_000.0], index=idx)
    older = pd.Series([260_000.0, 219_000.0], index=idx)
    assert revision_headline("Net migration", newest, older, "thousands") == (
        "The latest release revised the year to June 2025 down from 219,000 to 204,000"
    )
