from __future__ import annotations

import pandas as pd
import pytest

from delivery_unit.pipeline.metrics import migration
from delivery_unit.pipeline.run import build_metric
from tests.conftest import raw_fixture

NOV = raw_fixture("migration_nov26.xlsx", "2026-11-26")
MAY = raw_fixture("migration_may26.xlsx", "2026-05-20")


@pytest.fixture(scope="module")
def parsed():
    return build_metric(migration.METRIC, {"a": NOV, "b": MAY})


def latest(parsed, series_id):
    s = parsed.series
    rows = s[(s.series_id == series_id) & (s.vintage == "2026-11-26")]
    return rows.set_index("period_end")


@pytest.mark.parametrize(
    ("label", "end", "provisional"),
    [
        ("YE Jun 26 P", "2026-06-30", True),
        ("YE Dec 25 P R", "2025-12-31", True),
        ("YE Mar 13", "2013-03-31", False),
    ],
)
def test_period_labels(label, end, provisional):
    assert migration.parse_period(label) == (pd.Timestamp(end), provisional)


def test_unrecognised_period_label_is_rejected():
    with pytest.raises(ValueError, match="Unrecognised period"):
        migration.parse_period("2026 Q2")


def test_latest_estimate_and_revision_based_interval(parsed):
    net = latest(parsed, "net_migration").loc[pd.Timestamp("2026-06-30")]
    assert (net.value, net.lower, net.upper) == (77_000, 31_000, 128_000)
    assert bool(net.provisional)


def test_immigration_minus_emigration_equals_net(parsed):
    imm = latest(parsed, "immigration").value
    emi = latest(parsed, "emigration").value
    net = latest(parsed, "net_migration").value
    assert ((imm - emi) - net).abs().max() <= 1_000  # published figures are rounded


def test_previous_release_is_kept_as_a_vintage(parsed):
    s = parsed.series
    old = s[(s.series_id == "net_migration") & (s.vintage == "2026-05-20")]
    assert old.set_index("period_end").value.loc[pd.Timestamp("2025-06-30")] == 219_000
    assert latest(parsed, "net_migration").value.loc[pd.Timestamp("2025-06-30")] == 204_000


def test_older_bounds_layout_is_also_understood():
    data = build_metric(migration.METRIC, {"only": MAY})
    s = data.series
    net = s[s.series_id == "net_migration"].dropna(subset=["lower"])
    assert len(net) > 0
