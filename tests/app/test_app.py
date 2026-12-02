"""Smoke tests: every page and callback builds from processed data made from the fixtures."""

from __future__ import annotations

import json
import re
from pathlib import Path

import plotly.graph_objects as go
import pytest
from dash import html

from delivery_unit.app import data as app_data
from delivery_unit.pipeline.metrics import registry
from delivery_unit.pipeline.run import build_metric, write_outputs
from tests.pipeline.test_outputs import RAW


@pytest.fixture(scope="module")
def app_with_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DELIVERY_UNIT_DATA_DIR", str(folder))
        specs = registry()
        built = {m: build_metric(specs[m], raw) for m, raw in RAW.items()}
        write_outputs(built, list(specs.values()))
        app_data.load.cache_clear()
        from delivery_unit.app.main import app

        yield app
        app_data.load.cache_clear()


def text_of(component) -> str:
    """Flatten a Dash component tree to its visible text."""
    return json.dumps(component.to_plotly_json(), default=str)


def test_overview_has_a_card_per_metric_with_a_status(app_with_data):
    from delivery_unit.app.pages import overview

    page = text_of(overview.layout())
    for name in ("NHS waiting times", "Housing supply", "Neighbourhood policing", "Net migration"):
        assert name in page
    assert "Off track" in page and "On track" in page and "Not rated" in page
    assert "478,500" in page  # housing card shows MHCLG's own published figure


@pytest.mark.parametrize("metric_id", ["rtt", "housing", "police"])
def test_rated_detail_pages_have_the_what_would_it_take_panel(app_with_data, metric_id):
    from delivery_unit.app.pages import metric

    page = metric.layout(metric_id=metric_id)
    assert isinstance(page, html.Main)
    text = text_of(page)
    assert "What would it take?" in text
    assert "Source:" in text


def test_net_migration_has_no_forecast_or_what_would_it_take(app_with_data):
    from delivery_unit.app.pages import metric, overview

    text = text_of(metric.layout(metric_id="migration")).lower()
    assert "what would it take" not in text
    assert "forecast" not in text
    assert "Detail: Net migration" in text_of(overview.layout())


def test_unknown_metric_shows_not_found(app_with_data):
    from delivery_unit.app.pages import metric

    assert "Page not found" in text_of(metric.layout(metric_id="nope"))


def test_what_would_it_take_callback(app_with_data):
    from delivery_unit.app.pages import metric

    meta = {
        "metric_id": "rtt",
        "base": "2026-09-30T00:00:00",
        "default_offset": 6,
        "default_deadline": "2027-03-31T00:00:00",
    }
    fn = getattr(metric.update_what_would_it_take, "__wrapped__", metric.update_what_would_it_take)
    sentence, title, figure = fn(0.70, 6, meta)
    assert "rise by" in text_of(sentence)
    assert "0.69 percentage points a month" in text_of(sentence)
    assert title == "Reaching the target needs about twice the recent pace"
    assert isinstance(figure, go.Figure)


def test_card_headlines_show_progress_against_target(app_with_data):
    from delivery_unit.app.components import progress_summary
    from delivery_unit.app.data import load

    data = load()
    police = progress_summary(data, data.headline_target("police"))
    assert (police.main, police.detail) == ("+3,814", "of +13,000")
    assert police.secondary == "20,989 FTE in total, 31 March 2026"
    housing = progress_summary(data, data.headline_target("housing"))
    assert f"{housing.main} {housing.detail}" == "478,500 of 1.5m (32%)"
    nhs = progress_summary(data, data.headline_target("rtt"))
    assert f"{nhs.main} {nhs.detail}" == "65.8% (target 92%)"
    assert nhs.tick == pytest.approx(0.92)
    migration = progress_summary(data, data.headline_target("migration"))
    assert migration.fill is None  # no target, so no progress bar


def test_sparkline_shows_forecast_path_and_gap_for_off_track_targets(app_with_data):
    from delivery_unit.app import charts
    from delivery_unit.app.data import load

    spark = charts.sparkline(load(), "rtt")
    assert {"forecast", "path", "target", "gap"} <= set(spark.legend)
    assert any(trace.fill == "tonexty" for trace in spark.figure.data)  # the shaded shortfall
    labels = [a.text for a in spark.figure.layout.annotations]
    assert "<b>Gap 23 pts</b>" in labels
    assert any("Sep 2026" in text for text in labels)  # end value carries its date


def test_short_series_are_drawn_as_labelled_dots(app_with_data):
    from delivery_unit.app import charts
    from delivery_unit.app.data import load

    spark = charts.sparkline(load(), "police")
    actual = spark.figure.data[-1]
    assert actual.mode == "markers"
    assert "actual_dots" in spark.legend and "forecast" not in spark.legend
    assert len(spark.figure.layout.annotations) == 3  # one label per dot


def test_migration_sparkline_labels_the_peak(app_with_data):
    from delivery_unit.app import charts
    from delivery_unit.app.data import load

    spark = charts.sparkline(load(), "migration")
    assert spark.legend == ["actual"]
    assert "Peak 944,000 (2023)" in [a.text for a in spark.figure.layout.annotations]


def test_server_responds(app_with_data):
    client = app_with_data.server.test_client()
    for url in ("/", "/metric/rtt", "/about", "/sources"):
        assert client.get(url).status_code == 200


# --- impartiality ----------------------------------------------------------------------------

ROOT = Path(__file__).parents[2]
POLITICAL = re.compile(
    r"\b(labour|conservatives?|tor(y|ies)|lib ?dems?|reform uk|starmer|sunak|johnson|mahmood|"
    r"reeves|cooper|rayner|streeting|badenoch|previous government)\b",
    re.IGNORECASE,
)
EMOTIVE = re.compile(
    r"\b(fail\w*|missed|broken|crisis|disaster|dramatic\w*|plummet\w*|soar\w*|slump\w*|"
    r"alarming|worrying|shock\w*|scandal|chaos|wrong direction)\b",
    re.IGNORECASE,
)


def test_every_page_is_neutral_and_carries_the_disclaimer(app_with_data):
    from delivery_unit.app.main import DISCLAIMER, app
    from delivery_unit.app.pages import metric, overview

    pages = [overview.layout()] + [
        metric.layout(metric_id=m) for m in ("rtt", "housing", "police", "migration")
    ]
    for page in pages:
        text = text_of(page)
        assert not POLITICAL.search(text), POLITICAL.search(text)
        assert not EMOTIVE.search(text), EMOTIVE.search(text)
    assert DISCLAIMER in text_of(app.layout)
    assert DISCLAIMER == (
        "Personal portfolio project using official statistics. "
        "Not affiliated with or endorsed by UK government."
    )


def test_docs_name_no_parties_or_politicians():
    for name in ("README.md", "METHODOLOGY.md", "SOURCES.md", "PLAN.md", "config/targets.yaml"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not POLITICAL.search(text), (name, POLITICAL.search(text))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Not affiliated with or endorsed by UK government." in readme
