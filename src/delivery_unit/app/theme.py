"""Colours and the Plotly template.

Chart colours follow the Government Analysis Function's accessible palettes
(https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-colours-in-charts/):
dark blue for the series in focus, grey for context, then turquoise, orange and dark pink.
Status colours always come with a text label, never colour alone.
"""

from __future__ import annotations

import plotly.graph_objects as go

DARK_BLUE = "#12436D"
TURQUOISE = "#28A197"
DARK_PINK = "#801650"
ORANGE = "#F46A25"
DARK_GREY = "#3D3D3D"
LIGHT_PURPLE = "#A285D1"
FOCUS_GREY = "#BFBFBF"
TEXT = "#0B0C0C"
MUTED = "#505A5F"
GRID = "#E6E6E6"

BAND_80 = "rgba(18, 67, 109, 0.20)"
BAND_95 = "rgba(18, 67, 109, 0.08)"

# Status pill colours; all meet WCAG AA contrast with their text colour.
STATUS_COLOURS = {
    "green": ("#00703C", "#FFFFFF"),
    "amber": ("#F2A900", TEXT),
    "red": ("#B10E1E", "#FFFFFF"),
    "met": (DARK_BLUE, "#FFFFFF"),
    "not_met": (DARK_PINK, "#FFFFFF"),
    "none": (MUTED, "#FFFFFF"),
}
# Outline badges (used for milestones): text and border colour on white, all at least 4.5:1.
OUTLINE_COLOURS = {
    "green": "#00703C",
    "amber": "#8A5A00",
    "red": "#B10E1E",
    "met": DARK_BLUE,
    "not_met": DARK_PINK,
    "none": MUTED,
}
STATUS_SYMBOLS = {
    "green": "✓",
    "amber": "!",
    "red": "✕",
    "met": "✓",
    "not_met": "✕",
    "none": "\N{EN DASH}",
}

FONT = "Arial, Helvetica, sans-serif"

TEMPLATE = go.layout.Template(
    layout={
        "font": {"family": FONT, "size": 14, "color": TEXT},
        "paper_bgcolor": "white",
        "plot_bgcolor": "white",
        "margin": {"l": 8, "r": 8, "t": 12, "b": 8},
        "showlegend": False,
        "hovermode": "x unified",
        "hoverlabel": {"font": {"family": FONT}},
        "xaxis": {
            "showgrid": False,
            "linecolor": FOCUS_GREY,
            "ticks": "outside",
            "tickcolor": FOCUS_GREY,
            "automargin": True,
        },
        "yaxis": {"gridcolor": GRID, "zeroline": False, "automargin": True},
    }
)


def figure(height: int = 380) -> go.Figure:
    """Return an empty figure using the dashboard template."""
    fig = go.Figure()
    fig.update_layout(template=TEMPLATE, height=height)
    return fig


def axis_format(fmt: str) -> dict:
    """Return y-axis tick settings for a series display format."""
    if fmt == "percent1":
        return {"tickformat": ".0%"}
    return {"tickformat": ",~s" if fmt == "millions2" else ","}
