"""Detail page for one metric: trend and forecast, 'What would it take?' and context."""

from __future__ import annotations

import dash
import pandas as pd
from dash import Input, Output, State, callback, dcc, html

from delivery_unit.analysis.forecast import MODEL_DESCRIPTIONS
from delivery_unit.analysis.formatting import (
    format_day,
    format_month,
    format_value,
    fraction_words,
)
from delivery_unit.analysis.headlines import pace_headline
from delivery_unit.analysis.pace import pace
from delivery_unit.app import charts
from delivery_unit.app.components import chart_block, source_note, stale_warning, status_pill
from delivery_unit.app.data import Data, load

DEADLINE_SPAN_MONTHS = 60


def _forecast_note(data: Data, head: pd.Series):
    if not head["forecast_model"]:
        if head["rated"] and head["status"] not in ("Met", "Not met"):
            return html.P(
                "No statistical forecast: there are too few data points for a reliable one. "
                "The turquoise line shows where the figure would be if the last 12 months' "
                "pace continued.",
                className="note",
            )
        return None
    fmt = data.info(head["series_id"])["fmt"]
    text = (
        f"The forecast {MODEL_DESCRIPTIONS[head['forecast_model']]}. By "
        f"{format_month(head['deadline'])} it reaches "
        f"{format_value(head['forecast_at_deadline'], fmt)} (80% range "
        f"{format_value(head['forecast_lower80'], fmt)} to "
        f"{format_value(head['forecast_upper80'], fmt)}), against a target of "
        f"{format_value(head['target_value'], fmt)}."
    )
    tests = data.backtest[
        (data.backtest["series_id"] == head["series_id"]) & data.backtest["chosen"]
    ]
    twelve = tests[tests["horizon_months"] == 12]
    if not twelve.empty:
        text += (
            f" Tested on the last {int(twelve['origins'].iloc[0])} months, forecasts made this "
            f"way were off by {format_value(twelve['mae'].iloc[0], 'percent1').rstrip('%')} "
            "percentage points on average a year ahead."
            if fmt == "percent1"
            else ""
        )
    return html.P(text, className="note")


def _milestones_table(data: Data, metric_id: str) -> html.Table:
    rows = []
    for t in data.metric_targets(metric_id):
        rows.append(
            html.Tr(
                [
                    html.Td(t["label"]),
                    html.Td(
                        format_day(t["deadline"]) if pd.notna(t["deadline"]) else "\N{EN DASH}"
                    ),
                    html.Td(
                        status_pill(t["status"], t["status_level"], outline=t["role"] != "headline")
                    ),
                    html.Td(
                        [
                            html.Q(t["wording"]),
                            " ",
                            html.A(
                                t["source_name"],
                                href=t["source_url"],
                                target="_blank",
                                rel="noopener",
                            ),
                        ]
                    ),
                ]
            )
        )
    return html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Target"),
                        html.Th("Deadline"),
                        html.Th("Status"),
                        html.Th("Published wording and source"),
                    ]
                )
            ),
            html.Tbody(rows),
        ],
        className="table",
    )


def _what_would_it_take(data: Data, metric_id: str, head: pd.Series) -> html.Section | None:
    """Sliders for target level and deadline; only for metrics with a numeric target."""
    if not head["rated"] or metric_id not in charts.SLIDERS:
        return None
    config = charts.SLIDERS[metric_id]
    info = data.info(head["series_id"])
    base = (head["latest_date"] + pd.offsets.MonthEnd(0)).normalize()
    default_value = head["target_value"]
    default_deadline = head["deadline"]
    default_offset = max(1, round((default_deadline - base).days / (365.25 / 12)))
    marks_v = {
        v: format_value(v, info["fmt"])
        for v in pd.Series([config.min, (config.min + config.max) / 2, config.max]).round(6)
    }
    intro = "Move the sliders to test a different target or deadline."
    return html.Section(
        [
            html.H2("What would it take?"),
            html.P(intro),
            dcc.Store(
                id="wwit-meta",
                data={
                    "metric_id": metric_id,
                    "base": base.isoformat(),
                    "default_offset": default_offset,
                    "default_deadline": pd.Timestamp(default_deadline).isoformat(),
                },
            ),
            html.Label("Level to reach", htmlFor="wwit-target", className="slider-label"),
            dcc.Slider(
                id="wwit-target",
                min=config.min,
                max=config.max,
                step=config.step,
                value=default_value,
                marks=marks_v,
                tooltip={
                    "placement": "bottom",
                    "always_visible": False,
                    "transform": "percent" if info["fmt"] == "percent1" else "thousands",
                },
                updatemode="drag",
                allow_direct_input=False,
            ),
            html.Label("Deadline", htmlFor="wwit-deadline", className="slider-label"),
            dcc.Slider(
                id="wwit-deadline",
                min=1,
                max=DEADLINE_SPAN_MONTHS,
                step=1,
                value=default_offset,
                marks=charts.deadline_marks(base, DEADLINE_SPAN_MONTHS),
                updatemode="drag",
                allow_direct_input=False,
            ),
            html.Div(id="wwit-result", className="wwit-result", **{"aria-live": "polite"}),
            html.Figure(
                [
                    html.H3(id="wwit-title", className="chart-title"),
                    dcc.Graph(id="wwit-graph", config={"displayModeBar": False}),
                ],
                className="chart",
            ),
        ],
        className="panel",
    )


@callback(
    Output("wwit-result", "children"),
    Output("wwit-title", "children"),
    Output("wwit-graph", "figure"),
    Input("wwit-target", "value"),
    Input("wwit-deadline", "value"),
    State("wwit-meta", "data"),
)
def update_what_would_it_take(target: float, offset: int, meta: dict):
    """Recalculate the pace needed for the chosen level and deadline."""
    data = load()
    metric_id = meta["metric_id"]
    head = data.headline_target(metric_id)
    config = charts.SLIDERS[metric_id]
    info = data.info(head["series_id"])
    series = data.series(metric_id, head["series_id"])
    if offset == meta["default_offset"]:
        deadline = pd.Timestamp(meta["default_deadline"])
    else:
        deadline = (
            pd.Timestamp(meta["base"]) + pd.DateOffset(months=offset) + pd.offsets.MonthEnd(0)
        )
    p = pace(series, target, deadline)
    title = pace_headline(p.required_rate, p.recent_rate, head["direction"])
    level = format_value(target, info["fmt"])
    when = f"by {format_month(deadline)}"
    if info["period_type"] == "rolling_year":
        when = f"in the year to {format_month(deadline)}"
    needed = charts.rate_text(p.required_rate, info["unit"], config.per)
    recent = charts.rate_text(p.recent_rate, info["unit"], config.per)
    if abs(p.required_rate) < 1e-12:
        sentence = [f"The figure is already at {level}."]
    else:
        sentence = [
            f"To reach {level} {when}, the figure needs to {charts.change_verb(p.required_rate)} "
            "by ",
            html.Strong(needed),
            f" from {format_value(p.latest_value, info['fmt'])} now. Over the last 12 months it "
            f"{charts.change_verb(p.recent_rate, past=True)} by ",
            html.Strong(recent),
            ".",
        ]
    ratio = p.ratio
    if ratio is not None and 0 < ratio < 0.8:
        sentence.append(f" That is {fraction_words(ratio)} the pace needed.")
    figure = charts.pace_figure(p.required_rate, p.recent_rate, info["unit"], config.per)
    return html.P(sentence), title, figure


def layout(metric_id: str | None = None, **_kwargs) -> html.Main:
    """Build the detail page for ``metric_id``."""
    data = load()
    if metric_id not in data.observations:
        return html.Main(
            [html.H1("Page not found"), dcc.Link("Back to all targets", href="/")], id="main"
        )
    metric = data.metric(metric_id)
    head = data.headline_target(metric_id)
    info = data.info(head["series_id"])
    main_title = head["headline"]
    return html.Main(
        [
            dcc.Link("← All targets", href="/", className="back"),
            html.H1(metric["name"]),
            html.P(metric["description"], className="lead"),
            html.Div(
                [
                    status_pill(head["status"], head["status_level"]),
                    html.Span(f" {head['label']}", className="status-label"),
                ],
                className="status-row",
            ),
            stale_warning(data, metric_id),
            chart_block(
                main_title,
                charts.main_chart(data, metric_id),
                subtitle=info["description"],
                note=source_note(data, metric_id),
                extra=_forecast_note(data, head),
            ),
            html.Section(
                [html.H2("Targets and milestones"), _milestones_table(data, metric_id)],
                className="panel",
            ),
            _what_would_it_take(data, metric_id, head),
            html.Section(
                [
                    html.H2("Context"),
                    *[
                        chart_block(
                            c.title,
                            c.figure,
                            subtitle=c.subtitle,
                            note=source_note(data, metric_id, c.source_ids),
                        )
                        for c in charts.context_charts(data, metric_id)
                    ],
                ]
            ),
        ],
        id="main",
    )


def _title(metric_id: str | None = None, **_kwargs) -> str:
    names = {m: n for m, n in load().metrics[["metric_id", "name"]].itertuples(index=False)}
    return f"{names.get(metric_id, 'Not found')} | Delivery Unit dashboard"


dash.register_page(
    __name__,
    path_template="/metric/<metric_id>",
    name="Metric detail",
    title=_title,
    layout=layout,
)
