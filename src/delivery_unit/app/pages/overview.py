"""Overview: one card per headline target."""

from __future__ import annotations

from collections import Counter

import dash
from dash import dcc, html

from delivery_unit.app.components import status_pill, target_card
from delivery_unit.app.data import load

ORDER = ["Off track", "At risk", "On track", "Met", "Not met", "Not rated"]

KEY = [
    ("On track", "green", "at least the pace needed"),
    ("At risk", "amber", "80% to 99% of it"),
    ("Off track", "red", "under 80% of it"),
    ("Not rated", "none", "no numeric target"),
]


def status_bar(heads) -> html.Div:
    """Status counts with the key that explains them, side by side at the top of the page."""
    counts = Counter(h["status"] for h in heads)
    levels = {h["status"]: h["status_level"] for h in heads}
    summary = html.Ul(
        [
            html.Li([status_pill(label, levels[label]), html.Span(f" {counts[label]}")])
            for label in ORDER
            if counts[label]
        ],
        className="summary",
        **{"aria-label": "Number of targets in each status"},
    )
    key = html.Div(
        [
            html.P(
                [
                    html.Strong("Key: "),
                    "the last 12 months' pace compared with the pace needed. ",
                    dcc.Link("How it works", href="/about"),
                ],
                className="key-intro",
            ),
            html.Ul(
                [
                    html.Li([html.Strong(label), f": {meaning}"], className=f"key-{level}")
                    for label, level, meaning in KEY
                ],
                className="key-inline",
            ),
        ],
        className="key",
    )
    return html.Div([summary, key], className="status-bar")


def layout(**_kwargs) -> html.Main:
    """Build the overview page."""
    data = load()
    metric_ids = list(data.metrics["metric_id"])
    heads = [data.headline_target(m) for m in metric_ids]
    return html.Main(
        [
            html.H1("Is the government on course to hit its headline targets?"),
            html.P(
                "Progress on four headline targets, using the latest official statistics.",
                className="lead",
            ),
            status_bar(heads),
            html.Div([target_card(data, m) for m in metric_ids], className="cards"),
            html.P(
                [
                    "Every figure comes from a published official source: see ",
                    dcc.Link("sources", href="/sources"),
                    " and ",
                    dcc.Link("how the dashboard works", href="/about"),
                    ".",
                ],
                className="explainer",
            ),
        ],
        id="main",
    )


dash.register_page(
    __name__,
    path="/",
    name="Overview",
    title="Delivery Unit dashboard: headline targets",
    layout=layout,
)
