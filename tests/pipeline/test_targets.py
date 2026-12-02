from __future__ import annotations

import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from delivery_unit.pipeline.metrics import registry
from delivery_unit.pipeline.targets import load_targets


@pytest.fixture(scope="module")
def targets():
    return load_targets()


def test_targets_file_is_valid(targets):
    assert len(targets) >= 5
    assert targets.id.is_unique


def test_every_target_points_at_a_known_metric_and_series(targets):
    specs = registry()
    for row in targets.itertuples():
        assert row.metric_id in specs, row.id
        assert row.series_id in {s.id for s in specs[row.metric_id].series}, row.id


def test_each_metric_has_exactly_one_headline(targets):
    counts = targets[targets.role == "headline"].groupby("metric_id").size()
    assert (counts == 1).all()
    assert set(counts.index) == set(registry())


@pytest.mark.parametrize(
    ("target_id", "increment"),
    [("police_nhp_13000", 13_000), ("police_nhp_2027", 4_750), ("police_nhp_2026", 3_000)],
)
def test_plus_n_targets_equal_baseline_plus_increment(targets, target_id, increment):
    row = targets.set_index("id").loc[target_id]
    assert row.value == row.baseline_value + increment


def test_end_of_parliament_deadline_is_the_day_before_automatic_dissolution(targets):
    by_id = targets.set_index("id")
    assert by_id.loc["housing_1_5m", "deadline"] == pd.Timestamp("2029-07-08")
    assert by_id.loc["police_nhp_13000", "deadline"] == pd.Timestamp("2029-07-08")


def test_unrated_targets_have_no_number(targets):
    unrated = targets[~targets.rated]
    assert unrated.value.isna().all()
    assert set(unrated.id) >= {"net_migration", "rtt_waiting_list"}


def test_a_rated_target_without_a_deadline_is_rejected(tmp_path):
    bad = tmp_path / "targets.yaml"
    bad.write_text(
        """targets:
  - id: x
    metric_id: rtt
    series_id: rtt_pct_within_18w
    role: headline
    label: "Something by sometime"
    short_label: "x"
    subject: "x"
    value: 0.9
    direction: increase
    rated: true
    wording: "A long enough quotation"
    source_name: "x"
    source_url: "https://example.org"
""",
        encoding="utf-8",
    )
    with pytest.raises(SchemaErrors, match="needs a value and a deadline"):
        load_targets(bad)
