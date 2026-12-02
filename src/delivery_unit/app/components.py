"""Reusable layout pieces: status badges, chart frames, source notes and overview cards."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from dash import dcc, html

from delivery_unit.analysis.formatting import UNIT_NOUNS, format_day, format_month, format_value
from delivery_unit.app import charts
from delivery_unit.app.data import Data
from delivery_unit.app.theme import OUTLINE_COLOURS, STATUS_COLOURS, STATUS_SYMBOLS

GRAPH_CONFIG = {"displayModeBar": False, "responsive": True}


def status_pill(label: str, level: str, outline: bool = False) -> html.Span:
    """A status label with a symbol, so colour is never the only cue.

    Filled badges mark a metric's main target; outline badges mark milestones.
    """
    if outline:
        colour = OUTLINE_COLOURS.get(level, OUTLINE_COLOURS["none"])
        style = {"color": colour, "borderColor": colour}
        class_name = "pill pill-outline"
    else:
        background, colour = STATUS_COLOURS.get(level, STATUS_COLOURS["none"])
        style = {"backgroundColor": background, "color": colour, "borderColor": background}
        class_name = "pill"
    return html.Span(
        [html.Span(STATUS_SYMBOLS.get(level, ""), **{"aria-hidden": "true"}), f" {label}"],
        className=class_name,
        style=style,
    )


def release_text(release: str) -> str:
    """Turn ``2026-11-26`` into ``26 November 2026`` and ``2026-11`` into ``November 2026``."""
    if not release:
        return "date not stated"
    if len(release) == 7:
        return format_month(pd.Timestamp(f"{release}-01"))
    return format_day(pd.Timestamp(release))


def source_note(data: Data, metric_id: str, source_ids: list[str] | None = None) -> html.P:
    """'Source: publisher: title (release date). Latest data: ...' with links."""
    sources = data.metric_sources(metric_id)
    if source_ids:
        sources = sources[sources["source_id"].isin(source_ids)]
    parts: list = ["Source: "]
    for i, (publisher, group) in enumerate(sources.groupby("publisher", sort=False)):
        if i:
            parts.append(". ")
        parts.append(f"{publisher}: ")
        for j, row in enumerate(group.itertuples()):
            if j:
                parts.append("; ")
            parts += [
                html.A(row.title, href=row.page_url, target="_blank", rel="noopener"),
                f" ({release_text(row.release)})",
            ]
    data_to = sources["data_to"].iloc[0] if len(sources) else ""
    if data_to:
        parts.append(f". Latest data: {format_day(pd.Timestamp(data_to))}.")
    return html.P(parts, className="source-note")


def chart_block(
    title: str,
    figure,
    subtitle: str = "",
    note=None,
    graph_id: str | None = None,
    extra=None,
) -> html.Figure:
    """A chart with its finding as the title, then subtitle, chart and source note."""
    graph_props = {"figure": figure, "config": GRAPH_CONFIG}
    if graph_id:
        graph_props["id"] = graph_id
    return html.Figure(
        [
            html.H3(title, className="chart-title"),
            html.P(subtitle, className="chart-subtitle") if subtitle else None,
            dcc.Graph(**graph_props),
            extra,
            html.Figcaption(note) if note is not None else None,
        ],
        className="chart",
    )


def stale_warning(data: Data, metric_id: str):
    """A warning shown when a source is overdue for its next release."""
    if not data.is_stale(metric_id):
        return None
    return html.P(
        "This data may be out of date: a newer release was expected by now.",
        className="warning",
        role="status",
    )


def milestone_list(data: Data, metric_id: str) -> html.Ul | None:
    """Secondary targets with their status, as outline badges."""
    items = [
        html.Li([t["short_label"], " ", status_pill(t["status"], t["status_level"], outline=True)])
        for t in data.metric_targets(metric_id)
        if t["role"] == "interim"
    ]
    return html.Ul(items, className="milestones") if items else None


# --- progress against target -----------------------------------------------------------------


def compact(value: float) -> str:
    """Short form for target levels: 1,500,000 → ``1.5m``; 13,000 → ``13,000``."""
    if abs(value) >= 1e6:
        return f"{value / 1e6:.2f}".rstrip("0").rstrip(".") + "m"
    return f"{value:,.0f}"


def percent(value: float) -> str:
    """0.92 → ``92%``; 0.658 → ``65.8%``."""
    pct = value * 100
    return f"{pct:.0f}%" if abs(pct - round(pct)) < 0.05 else f"{pct:.1f}%"


@dataclass(frozen=True)
class Progress:
    """How far a target has got, for the overview card headline."""

    main: str
    detail: str
    secondary: str
    fill: float | None = None  # share of the bar to fill (0 to 1)
    tick: float | None = None  # where to mark the target on the bar (0 to 1)
    description: str = ""  # text alternative for the bar


def progress_summary(data: Data, head: pd.Series) -> Progress:
    """Express the latest figure as progress against the target.

    * "+N" targets (baseline above zero): "+3,814 of +13,000".
    * Running totals: "478,500 of 1.5m (32%)".
    * Percentages: "65.8% (target 92%)".
    * No numeric target: just the latest figure, with no bar.
    """
    info = data.info(head["series_id"])
    fmt, unit = info["fmt"], info["unit"]
    display_id = data.display_series_id(head) or head["series_id"]
    display_info = data.info(display_id)
    value, day = float(head["display_value"]), head["display_date"]
    target, base = head["target_value"], head["baseline_value"]

    if not head["rated"] or pd.isna(target):
        when = format_day(day)
        if info["period_type"] == "rolling_year":
            when = f"year to {format_month(day)}"
        return Progress(format_value(value, fmt), "", f"{display_info['label']}, {when}")

    if pd.notna(base) and base > 0:
        done, needed = float(head["latest_value"]) - base, target - base
        share = done / needed
        return Progress(
            f"+{format_value(done, fmt)}",
            f"of +{format_value(needed, fmt)}",
            f"{format_value(head['latest_value'], fmt)} {UNIT_NOUNS.get(unit, unit)} in total, "
            f"{format_day(head['latest_date'])}",
            fill=max(0.0, min(share, 1.0)),
            description=f"{share:.0%} of the increase needed",
        )

    if info["period_type"] == "cumulative":
        share = value / target
        since = (
            f"{format_day(head['baseline_date'])} to " if pd.notna(head["baseline_date"]) else ""
        )
        return Progress(
            format_value(value, display_info["fmt"]),
            f"of {compact(target)} ({share:.0%})",
            f"{display_info['label']}, {since}{format_day(day)}",
            fill=max(0.0, min(share, 1.0)),
            description=f"{share:.0%} of the target",
        )

    if unit == "proportion":
        return Progress(
            format_value(value, fmt),
            f"(target {percent(target)})",
            f"{info['label']}, {format_day(day)}",
            fill=max(0.0, min(value, 1.0)),
            tick=float(target),
            description=f"{percent(value)} against a target of {percent(target)}",
        )

    share = value / target
    return Progress(
        format_value(value, fmt),
        f"(target {format_value(target, fmt)})",
        f"{info['label']}, {format_day(day)}",
        fill=max(0.0, min(share, 1.0)),
        description=f"{share:.0%} of the target",
    )


def progress_bar(progress: Progress):
    """A thin bar showing progress, with an optional tick at the target level."""
    if progress.fill is None:
        return None
    children = [html.Div(className="progress-fill", style={"width": f"{progress.fill:.1%}"})]
    if progress.tick is not None:
        children.append(
            html.Div(className="progress-target", style={"left": f"{progress.tick:.1%}"})
        )
    return html.Div(
        children,
        className="progress",
        role="progressbar",
        **{
            "aria-valuemin": "0",
            "aria-valuemax": "100",
            "aria-valuenow": f"{progress.fill * 100:.0f}",
            "aria-label": progress.description,
        },
    )


# --- overview card ---------------------------------------------------------------------------

LEGEND_ITEMS = {
    "actual": ("swatch-actual", "Actual"),
    "actual_dots": ("swatch-dot", "Actual"),
    "forecast": ("swatch-forecast", "Forecast (80% range shaded)"),
    "gap": ("swatch-gap", "Shortfall"),
    "path": ("swatch-path", "Path needed"),
    "target": ("swatch-target", "Target"),
}


def spark_legend(keys: list[str]) -> html.Ul:
    """A small legend for the sparkline, listing only what the chart shows."""
    return html.Ul(
        [
            html.Li([html.Span(className=f"swatch {css}"), label])
            for key, (css, label) in LEGEND_ITEMS.items()
            if key in keys
        ],
        className="spark-legend",
    )


def detail_link_text(data: Data, metric_id: str, head: pd.Series) -> str:
    """Describe what the detail page offers for this metric."""
    name = data.metric(metric_id)["name"]
    if not head["rated"]:
        return f"Detail: {name} →"
    if head["forecast_model"]:
        return f"Detail, forecast and what it would take: {name} →"
    return f"Detail and what it would take: {name} →"


def target_card(data: Data, metric_id: str) -> html.Article:
    """Overview card: status, progress against target, finding and trajectory."""
    metric = data.metric(metric_id)
    head = data.headline_target(metric_id)
    progress = progress_summary(data, head)
    spark = charts.sparkline(data, metric_id)
    return html.Article(
        [
            html.Div(
                [
                    html.P(metric["name"], className="card-kicker"),
                    status_pill(head["status"], head["status_level"]),
                ],
                className="card-top",
            ),
            html.H2(head["label"], className="card-target"),
            html.P(
                [
                    html.Span(progress.main, className="big-number"),
                    html.Span(f" {progress.detail}", className="big-detail")
                    if progress.detail
                    else None,
                ],
                className="card-value",
            ),
            html.P(progress.secondary, className="card-secondary"),
            progress_bar(progress),
            html.P(head["headline"], className="card-finding"),
            html.Div(
                dcc.Graph(
                    figure=spark.figure,
                    config={"displayModeBar": False, "staticPlot": True, "responsive": True},
                    style={"height": "100%", "width": "100%"},
                ),
                className="spark-wrap",
            ),
            spark_legend(spark.legend),
            milestone_list(data, metric_id),
            stale_warning(data, metric_id),
            dcc.Link(
                detail_link_text(data, metric_id, head),
                href=f"/metric/{metric_id}",
                className="card-link",
            ),
        ],
        className=f"card card-{head['status_level']}",
    )
