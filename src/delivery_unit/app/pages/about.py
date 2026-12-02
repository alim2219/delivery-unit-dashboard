"""Method and sources pages, rendered from the repository's documentation."""

from __future__ import annotations

import dash
from dash import dcc, html

from delivery_unit.config import PROJECT_ROOT


def _markdown_page(filename: str) -> html.Main:
    text = (PROJECT_ROOT / filename).read_text(encoding="utf-8")
    return html.Main(
        [
            dcc.Link("← All targets", href="/", className="back"),
            dcc.Markdown(text, link_target="_blank"),
        ],
        id="main",
        className="prose",
    )


dash.register_page(
    "about",
    path="/about",
    name="How it works",
    title="How the dashboard works | Delivery Unit dashboard",
    layout=lambda **_: _markdown_page("METHODOLOGY.md"),
)
dash.register_page(
    "sources",
    path="/sources",
    name="Sources",
    title="Sources | Delivery Unit dashboard",
    layout=lambda **_: _markdown_page("SOURCES.md"),
)
