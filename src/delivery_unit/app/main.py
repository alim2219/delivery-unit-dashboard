"""Dash application. ``server`` is the WSGI entry point for gunicorn."""

from __future__ import annotations

from pathlib import Path

import dash
from dash import Dash, Input, Output, callback, dcc, html

HERE = Path(__file__).parent

app = Dash(
    __name__,
    use_pages=True,
    pages_folder="",  # pages are registered explicitly below
    assets_folder=str(HERE / "assets"),
    title="Delivery Unit dashboard",
    suppress_callback_exceptions=True,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server

from delivery_unit.app.pages import about, metric, overview  # noqa: E402, F401  (registers pages)

DISCLAIMER = (
    "Personal portfolio project using official statistics. "
    "Not affiliated with or endorsed by UK government."
)

NAV = [
    ("overview", "Overview", "/"),
    ("about", "How it works", "/about"),
    ("sources", "Sources", "/sources"),
]

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        html.A("Skip to main content", href="#main", className="skip-link"),
        html.Header(
            html.Div(
                [
                    dcc.Link("Delivery Unit dashboard", href="/", className="brand"),
                    html.Nav(
                        [dcc.Link(label, href=href, id=f"nav-{key}") for key, label, href in NAV],
                        **{"aria-label": "Main"},
                    ),
                ],
                className="header-inner",
            ),
            className="header",
        ),
        html.Div(
            DISCLAIMER,
            className="banner",
            role="note",
        ),
        html.Div(dash.page_container, className="container"),
        html.Footer(
            html.Div(
                [
                    html.P(DISCLAIMER, className="footer-disclaimer"),
                    html.P(
                        "Contains public sector information licensed under the Open Government "
                        "Licence v3.0."
                    ),
                    html.P("Data is refreshed weekly from the publishers' websites."),
                ],
                className="footer-inner",
            ),
            className="footer",
        ),
    ]
)


@callback(
    [Output(f"nav-{key}", "className") for key, _, _ in NAV],
    Input("url", "pathname"),
)
def highlight_nav(pathname: str | None) -> list[str]:
    """Mark the nav item for the current page (bold and underlined in the stylesheet)."""
    path = pathname or "/"
    return ["active" if path == href else "" for _, _, href in NAV]
