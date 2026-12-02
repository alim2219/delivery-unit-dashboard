"""Plotly figures for the overview and detail pages.

Every figure is built from processed data only. Lines are labelled directly instead of with
legends, so each chart can be read at a glance.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go

from delivery_unit.analysis.formatting import format_day, format_month, format_value, period_phrase
from delivery_unit.analysis.headlines import (
    percent_change_words,
    revision_headline,
    run_headline,
    snapshot_headline,
)
from delivery_unit.analysis.series import value_at
from delivery_unit.app.data import Data
from delivery_unit.app.theme import (
    BAND_80,
    BAND_95,
    DARK_BLUE,
    DARK_PINK,
    FOCUS_GREY,
    MUTED,
    ORANGE,
    TURQUOISE,
    axis_format,
    figure,
)

HISTORY_START = {"rtt": "2015-01-01"}


@dataclass(frozen=True)
class SliderConfig:
    """Range of the 'What would it take?' target slider for one metric."""

    min: float
    max: float
    step: float
    per: str = "month"


# Only metrics with a numeric target get the panel; net migration has none, so it has no slider.
SLIDERS = {
    "rtt": SliderConfig(0.60, 1.0, 0.005),
    "housing": SliderConfig(500_000, 2_500_000, 25_000),
    "police": SliderConfig(21_000, 40_000, 250),
}


def _hover(fmt: str) -> str:
    if fmt == "percent1":
        return "%{y:.1%}"
    return "%{y:,.0f}"


def _label(fig: go.Figure, x, y, text: str, colour: str, yshift: int = 0) -> None:
    fig.add_annotation(
        x=x,
        y=y,
        text=text,
        showarrow=False,
        xanchor="left",
        xshift=6,
        yshift=yshift,
        font={"color": colour, "size": 13},
    )


def _bounds_band(fig: go.Figure, rows: pd.DataFrame) -> None:
    rows = rows.dropna(subset=["lower", "upper"]).sort_values("period_end")
    if rows.empty:
        return
    fig.add_scatter(
        x=list(rows["period_end"]) + list(rows["period_end"])[::-1],
        y=list(rows["upper"]) + list(rows["lower"])[::-1],
        fill="toself",
        fillcolor=BAND_80,
        line={"width": 0},
        hoverinfo="skip",
        name="Uncertainty range",
    )
    last = rows.iloc[-1]
    _label(fig, last["period_end"], last["upper"], "ONS 90% range", DARK_BLUE, yshift=8)


def _forecast(fig: go.Figure, fc: pd.DataFrame, start_x, start_y) -> None:
    x = [start_x, *fc["period_end"]]
    for lo, hi, colour in (("lower95", "upper95", BAND_95), ("lower80", "upper80", BAND_80)):
        fig.add_scatter(
            x=x + x[::-1],
            y=[start_y, *fc[hi], *reversed([start_y, *fc[lo]])],
            fill="toself",
            fillcolor=colour,
            line={"width": 0},
            hoverinfo="skip",
        )
    fig.add_scatter(
        x=x,
        y=[start_y, *fc["value"]],
        mode="lines",
        line={"color": DARK_BLUE, "width": 2, "dash": "dash"},
        name="Forecast",
    )


def main_chart(data: Data, metric_id: str) -> go.Figure:
    """Trend, forecast with bands, targets and the path needed for the headline target."""
    head = data.headline_target(metric_id)
    series_id = head["series_id"]
    info = data.info(series_id)
    s = data.series(metric_id, series_id)
    if metric_id in HISTORY_START:
        s = s[s.index >= HISTORY_START[metric_id]]
    fig = figure(440)
    latest_x, latest_y = s.index[-1], float(s.iloc[-1])

    rows = data.rows(metric_id, series_id)
    _bounds_band(fig, rows[rows["vintage"] == rows["vintage"].max()])

    fc = data.forecasts[data.forecasts["series_id"] == series_id]
    if not fc.empty:
        _forecast(fig, fc, latest_x, latest_y)
        end = fc.iloc[-1]
        _label(fig, end["period_end"], end["value"], "Forecast", DARK_BLUE, yshift=-12)

    fig.add_scatter(
        x=s.index,
        y=s.values,
        mode="lines+markers" if len(s) < 20 else "lines",
        line={"color": DARK_BLUE, "width": 3},
        marker={"size": 9},
        name=info["label"],
        hovertemplate=_hover(info["fmt"]) + "<extra></extra>",
    )

    display_id = data.display_series_id(head)
    if display_id:
        published = data.series(metric_id, display_id)
        fig.add_scatter(
            x=published.index,
            y=published.values,
            mode="markers",
            marker={"color": ORANGE, "size": 11, "line": {"color": "white", "width": 1}},
            name=data.info(display_id)["label"],
            hovertemplate=data.info(display_id)["label"] + ": %{y:,.0f}<extra></extra>",
        )
        _label(fig, published.index[-1], published.iloc[-1], "MHCLG estimate", ORANGE, -14)

    x_end = latest_x
    if head["rated"] and pd.notna(head["target_value"]):
        deadline, target = head["deadline"], head["target_value"]
        x_end = max(x_end, deadline)
        if deadline > latest_x and head["status"] != "Met":
            fig.add_scatter(
                x=[latest_x, deadline],
                y=[latest_y, target],
                mode="lines",
                line={"color": MUTED, "width": 2, "dash": "dot"},
                name="Path needed",
                hoverinfo="skip",
            )
            fig.add_annotation(
                x=latest_x + (deadline - latest_x) / 2,
                y=latest_y + (target - latest_y) / 2,
                text="Path needed",
                showarrow=False,
                xanchor="right",
                xshift=-6,
                yshift=10,
                font={"color": MUTED, "size": 13},
            )
            if fc.empty and pd.notna(head["recent_rate"]):
                months = (deadline - latest_x).days / (365.25 / 12)
                fig.add_scatter(
                    x=[latest_x, deadline],
                    y=[latest_y, latest_y + head["recent_rate"] * months],
                    mode="lines",
                    line={"color": TURQUOISE, "width": 2, "dash": "dash"},
                    name="If the last 12 months' pace continues",
                    hoverinfo="skip",
                )
                _label(
                    fig,
                    deadline,
                    latest_y + head["recent_rate"] * months,
                    "If recent pace continues",
                    TURQUOISE,
                )
    for t in data.metric_targets(metric_id):
        if not t["rated"] or pd.isna(t["target_value"]):
            continue
        met = t["status"] == "Met"
        fig.add_scatter(
            x=[t["deadline"]],
            y=[t["target_value"]],
            mode="markers",
            marker={
                "symbol": "diamond",
                "size": 13,
                "color": "white" if met else DARK_PINK,
                "line": {"color": DARK_PINK, "width": 2},
            },
            name=t["short_label"],
            hovertemplate=f"Target: {t['short_label']}<extra></extra>",
        )
        if not met:  # met milestones keep a hollow marker but no label, to reduce clutter
            _label(fig, t["deadline"], t["target_value"], t["short_label"], DARK_PINK, 12)
        x_end = max(x_end, t["deadline"])

    fig.add_annotation(
        x=latest_x,
        y=latest_y,
        text=f"<b>{format_value(latest_y, info['fmt'])}</b>",
        showarrow=False,
        xanchor="right",
        xshift=-8,
        yshift=14,
        font={"color": DARK_BLUE, "size": 14},
    )
    span = x_end - s.index[0]
    fig.update_xaxes(
        range=[s.index[0] - span * 0.02, x_end + max(span * 0.22, pd.Timedelta(days=200))]
    )
    fig.update_yaxes(**axis_format(info["fmt"]))
    if info["period_type"] == "cumulative":
        fig.update_yaxes(rangemode="tozero")
    return fig


SPARK_POINTS = 36  # recent history shown on overview cards
FEW_POINTS = 6  # below this, observations are drawn as labelled dots rather than a line
GAP_FILL = "rgba(177, 14, 30, 0.16)"
GAP_TEXT = "#B10E1E"
LABEL_BG = "rgba(255, 255, 255, 0.85)"


@dataclass
class Sparkline:
    """An overview-card chart and the legend entries it needs."""

    figure: go.Figure
    legend: list[str]


def _short_date(day) -> str:
    return pd.Timestamp(day).strftime("%b %Y")


def _note(fig: go.Figure, x, y, text: str, colour: str = DARK_BLUE, **position) -> None:
    fig.add_annotation(
        x=x,
        y=y,
        text=text,
        showarrow=False,
        font={"color": colour, "size": 11},
        bgcolor=LABEL_BG,
        borderpad=1,
        **position,
    )


def _gap_text(gap: float, fmt: str) -> str:
    if fmt == "percent1":
        return f"Gap {gap * 100:.0f} pts"
    return f"Gap {format_value(gap, fmt)}"


def sparkline(data: Data, metric_id: str) -> Sparkline:
    """Overview trajectory: recent actuals, then the forecast and the path needed side by side.

    * Actual values: a solid line, or labelled dots when there are fewer than six.
    * Forecast (where a model exists): blue dashed line with its 80% band.
    * Path needed: grey dotted line from the latest value to the target marker.
    * When the forecast falls short of the path, the gap between them is shaded red.
    * Start and end values are labelled with dates, and a clear peak is labelled too.
    """
    head = data.headline_target(metric_id)
    series_id = head["series_id"]
    fmt = data.info(series_id)["fmt"]
    s = data.series(metric_id, series_id).iloc[-SPARK_POINTS:]
    starts_earlier = (
        pd.notna(head["baseline_date"])
        and pd.notna(head["baseline_value"])
        and head["baseline_date"] < s.index[0]
    )
    if starts_earlier:  # start a running total at its zero point (9 July 2024 for housing)
        s = pd.concat([pd.Series([head["baseline_value"]], index=[head["baseline_date"]]), s])
    latest_x, latest_y = s.index[-1], float(s.iloc[-1])

    fig = figure()
    fig.update_layout(
        height=None, autosize=True, hovermode=False, margin={"l": 4, "r": 4, "t": 4, "b": 4}
    )
    few = len(s) < FEW_POINTS
    legend = ["actual_dots" if few else "actual"]
    ys = list(s.values)
    x_end = latest_x

    live = (
        head["rated"]
        and pd.notna(head["target_value"])
        and head["status"] not in ("Met", "Not met")
        and head["deadline"] > latest_x
    )
    if live:
        deadline, target = head["deadline"], float(head["target_value"])
        x_end = deadline
        fc = data.forecasts[data.forecasts["series_id"] == series_id]
        fc = fc[fc["period_end"] <= deadline]
        if not fc.empty:
            fx = [latest_x, *fc["period_end"]]
            fig.add_scatter(
                x=fx + fx[::-1],
                y=[latest_y, *fc["upper80"], *reversed([latest_y, *fc["lower80"]])],
                fill="toself",
                fillcolor=BAND_80,
                line={"width": 0},
            )
            ys += list(fc["upper80"]) + list(fc["lower80"])
            if head["status_level"] in ("red", "amber"):
                span = (deadline - latest_x).total_seconds()
                path_y = [
                    latest_y + (target - latest_y) * (x - latest_x).total_seconds() / span
                    for x in fx
                ]
                fig.add_scatter(x=fx, y=path_y, mode="lines", line={"width": 0})
                fig.add_scatter(
                    x=fx,
                    y=[latest_y, *fc["value"]],
                    mode="lines",
                    line={"width": 0},
                    fill="tonexty",
                    fillcolor=GAP_FILL,
                )
                legend.append("gap")
                if pd.notna(head["forecast_at_deadline"]):
                    gap = target - head["forecast_at_deadline"]
                    _note(
                        fig,
                        deadline,
                        (target + head["forecast_at_deadline"]) / 2,
                        f"<b>{_gap_text(gap, fmt)}</b>",
                        GAP_TEXT,
                        xanchor="right",
                        xshift=-6,
                    )
            fig.add_scatter(
                x=fx,
                y=[latest_y, *fc["value"]],
                mode="lines",
                line={"color": DARK_BLUE, "width": 2, "dash": "dash"},
            )
            legend.append("forecast")
        fig.add_scatter(
            x=[latest_x, deadline],
            y=[latest_y, target],
            mode="lines",
            line={"color": MUTED, "width": 2, "dash": "dot"},
        )
        fig.add_scatter(
            x=[deadline],
            y=[target],
            mode="markers",
            marker={"symbol": "diamond", "size": 11, "color": DARK_PINK},
        )
        ys.append(target)
        legend += ["path", "target"]

    fig.add_scatter(
        x=s.index,
        y=s.values,
        mode="markers" if few else "lines",
        line={"color": DARK_BLUE, "width": 2.5},
        marker={"size": 9, "color": DARK_BLUE},
    )

    # Labels: start and end with dates; every dot when there are only a few points.
    rising = s.iloc[-1] >= s.iloc[0]
    end_x, end_y = latest_x, latest_y
    display_id = data.display_series_id(head)
    if display_id:  # label the end with the published figure shown in the headline
        end_x, end_y = head["display_date"], float(head["display_value"])
    start_text = f"{format_value(s.iloc[0], fmt)} · {_short_date(s.index[0])}"
    end_text = f"<b>{format_value(end_y, fmt)}</b> · {_short_date(end_x)}"
    if few:
        _note(fig, s.index[0], s.iloc[0], start_text, xanchor="left", yanchor="top", yshift=-8)
        for x, y in list(s.items())[1:-1]:
            _note(fig, x, y, format_value(y, fmt), yanchor="bottom", yshift=8)
        _note(fig, end_x, end_y, end_text, xanchor="left", yanchor="top", xshift=6, yshift=-2)
    else:
        # Put the start label on the emptier side: below if it sits in the lower half.
        in_lower_half = s.iloc[0] <= (min(ys) + max(ys)) / 2
        start_pos = (
            {"yanchor": "top", "yshift": -6}
            if in_lower_half
            else {"yanchor": "bottom", "yshift": 6}
        )
        end_pos = {"yanchor": "bottom", "yshift": 8} if rising else {"yanchor": "top", "yshift": -8}
        _note(fig, s.index[0], s.iloc[0], start_text, xanchor="left", **start_pos)
        _note(fig, end_x, end_y, end_text, xanchor="right", **end_pos)
        peak_x = s.idxmax()
        if peak_x not in (s.index[0], s.index[-1]) and s.max() > 1.2 * max(s.iloc[0], s.iloc[-1]):
            _note(
                fig,
                peak_x,
                s.max(),
                f"Peak {format_value(s.max(), fmt)} ({peak_x.year})",
                yanchor="bottom",
                yshift=6,
            )

    low, high = min(ys), max(ys)
    pad = (high - low) * 0.22 or abs(high) * 0.1 or 1
    span = x_end - s.index[0]
    fig.update_xaxes(visible=False, range=[s.index[0] - span * 0.02, x_end + span * 0.04])
    fig.update_yaxes(visible=False, range=[low - pad, high + pad])
    return Sparkline(fig, legend)


# --- context charts --------------------------------------------------------------------------


@dataclass
class ContextChart:
    """A secondary chart on a detail page."""

    title: str
    subtitle: str
    figure: go.Figure
    source_ids: list[str] | None = None


def _line(fig: go.Figure, s: pd.Series, colour: str, label: str, fmt: str, width=2.5) -> None:
    fig.add_scatter(
        x=s.index,
        y=s.values,
        mode="lines+markers" if len(s) < 20 else "lines",
        line={"color": colour, "width": width},
        name=label,
        hovertemplate=f"{label}: {_hover(fmt)}<extra></extra>",
    )
    _label(fig, s.index[-1], s.iloc[-1], label, colour)


def _a_year_before(s: pd.Series) -> float | None:
    try:
        return value_at(s, s.index[-1] - pd.DateOffset(years=1))
    except ValueError:
        return None


def context_charts(data: Data, metric_id: str) -> list[ContextChart]:
    """Return the secondary charts for a metric's detail page."""
    builders = {
        "rtt": _rtt_context,
        "housing": _housing_context,
        "police": _police_context,
        "migration": _migration_context,
    }
    return builders[metric_id](data) if metric_id in builders else []


def _rtt_context(data: Data) -> list[ContextChart]:
    s = data.series("rtt", "rtt_waiting_list")
    s = s[s.index >= HISTORY_START["rtt"]]
    fig = figure(320)
    _line(fig, s / 1e6, DARK_BLUE, "Waiting list", "x")
    fig.update_traces(hovertemplate="%{y:.2f} million<extra></extra>")
    fig.update_yaxes(ticksuffix="m", rangemode="tozero")
    fig.update_xaxes(range=[s.index[0], s.index[-1] + pd.DateOffset(months=18)])
    waiting = data.target_status("rtt_waiting_list")
    return [
        ContextChart(
            waiting["headline"],
            "Patients waiting to start consultant-led treatment, England, millions",
            fig,
        )
    ]


def _housing_context(data: Data) -> list[ContextChart]:
    annual = data.series("housing", "housing_net_additions_annual")
    rows = data.rows("housing", "housing_net_additions_annual").set_index("period_end")
    labels = [f"{d.year - 1}-{d.year % 100:02d}" for d in annual.index]
    colours = [FOCUS_GREY if rows.loc[d, "provisional"] else DARK_BLUE for d in annual.index]
    fig = figure(320)
    fig.add_bar(
        x=labels,
        y=annual.values,
        marker_color=colours,
        hovertemplate="%{x}: %{y:,.0f}<extra></extra>",
    )
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(tickformat=",")
    title = run_headline("Annual housing supply", annual, "thousands", "year")

    monthly = data.series("housing", "housing_net_additions_monthly").iloc[-36:]
    fig2 = figure(300)
    _line(fig2, monthly, DARK_BLUE, "Homes per month", "int")
    fig2.update_yaxes(tickformat=",", rangemode="tozero")
    fig2.update_xaxes(range=[monthly.index[0], monthly.index[-1] + pd.DateOffset(months=6)])
    last_year = monthly.iloc[-12:].mean()
    return [
        ContextChart(
            title + f" in {labels[-1]}",
            "Net additional dwellings, England, April to March (latest year provisional, in grey)",
            fig,
            ["live_table_118"],
        ),
        ContextChart(
            f"About {format_value(last_year, 'thousands')} homes a month were added over the "
            "last 12 months, with a regular winter dip",
            "Estimated net additional dwellings per month, England",
            fig2,
            ["epc_nb1", "epc_weekly"],
        ),
    ]


def _police_context(data: Data) -> list[ContextChart]:
    officers = data.series("police", "police_nhp_officers_fte")
    pcsos = data.series("police", "police_nhp_pcsos_fte")
    labels = [format_day(d) for d in officers.index]
    fig = figure(320)
    fig.add_bar(x=labels, y=officers.values, name="Police officers", marker_color=DARK_BLUE)
    fig.add_bar(x=labels, y=pcsos.values, name="PCSOs", marker_color=TURQUOISE)
    fig.update_layout(
        barmode="stack",
        showlegend=True,
        hovermode="x unified",
        legend={"orientation": "h", "y": -0.15},
    )
    fig.update_traces(hovertemplate="%{y:,.0f}")
    fig.update_yaxes(tickformat=",")
    growth_officers = officers.iloc[-1] - officers.iloc[0]
    growth_total = growth_officers + pcsos.iloc[-1] - pcsos.iloc[0]
    share = growth_officers / growth_total if growth_total else 0
    title = (
        f"Police officers account for {share:.0%} of the growth in neighbourhood roles since "
        f"{format_month(officers.index[0])}"
    )
    total = data.series("police", "police_officers_fte")
    fig2 = figure(300)
    _line(fig2, total, DARK_BLUE, "All officers", "int")
    fig2.update_yaxes(tickformat=",")
    fig2.update_xaxes(range=[total.index[0], total.index[-1] + pd.DateOffset(months=4)])
    return [
        ContextChart(
            title,
            "Full-time equivalent officers and PCSOs in neighbourhood roles, England and Wales",
            fig,
            ["police_workforce_nhp"],
        ),
        ContextChart(
            snapshot_headline(
                "FTE police officers in total",
                total.iloc[-1],
                _a_year_before(total),
                total.index[-1],
                "int",
            ),
            "All police officers in the 43 territorial forces, full-time equivalent. The overall "
            "headcount target was dropped in January 2026; shown for context.",
            fig2,
            ["police_workforce_main"],
        ),
    ]


def _migration_context(data: Data) -> list[ContextChart]:
    imm = data.series("migration", "immigration")
    emi = data.series("migration", "emigration")
    fig = figure(320)
    _line(fig, imm, DARK_BLUE, "Immigration", "thousands")
    _line(fig, emi, TURQUOISE, "Emigration", "thousands")
    fig.update_yaxes(tickformat=",", rangemode="tozero")
    fig.update_xaxes(range=[imm.index[0], imm.index[-1] + pd.DateOffset(months=24)])
    when = period_phrase(imm.index[-1], "rolling_year")
    title = (
        f"Immigration {percent_change_words(imm.iloc[-1], _a_year_before(imm))} in {when}, "
        f"while emigration {percent_change_words(emi.iloc[-1], _a_year_before(emi))}"
    )
    groups = {
        "British": data.series("migration", "net_migration_british"),
        "EU+": data.series("migration", "net_migration_eu"),
        "non-EU+": data.series("migration", "net_migration_non_eu"),
    }
    fig2 = figure(320)
    for (label, s), colour in zip(groups.items(), (DARK_PINK, ORANGE, DARK_BLUE), strict=True):
        _line(fig2, s, colour, label, "thousands")
    fig2.add_hline(y=0, line_color=MUTED, line_width=1)
    fig2.update_yaxes(tickformat=",")
    fig2.update_xaxes(range=[imm.index[0], imm.index[-1] + pd.DateOffset(months=24)])
    leaving = [name for name, s in groups.items() if s.iloc[-1] < 0]
    if leaving:
        title2 = f"More {' and '.join(leaving)} nationals left the UK than arrived in {when}"
    else:
        title2 = f"Every nationality group added to net migration in {when}"

    charts = [
        ContextChart(title, "Long-term migration over the previous 12 months, UK", fig),
        ContextChart(title2, "Net migration by nationality over the previous 12 months, UK", fig2),
    ]
    rows = data.rows("migration", "net_migration")
    vintages = sorted(rows["vintage"].unique(), reverse=True)
    if len(vintages) >= 2:
        newest = rows[rows["vintage"] == vintages[0]].set_index("period_end")["value"]
        older = rows[rows["vintage"] == vintages[1]].set_index("period_end")["value"]
        start = newest.index[-12] if len(newest) > 12 else newest.index[0]
        fig3 = figure(300)
        old_label = f"Released {format_month(pd.Timestamp(vintages[1]))}"
        new_label = f"Released {format_month(pd.Timestamp(vintages[0]))}"
        _line(fig3, older[older.index >= start], FOCUS_GREY, old_label, "thousands")
        _line(fig3, newest[newest.index >= start], DARK_BLUE, new_label, "thousands")
        fig3.update_yaxes(tickformat=",")
        fig3.update_xaxes(range=[start, newest.index[-1] + pd.DateOffset(months=12)])
        title3 = revision_headline("Net migration", newest, older, "thousands")
        if title3:
            charts.append(
                ContextChart(
                    title3,
                    "Net migration estimates for the same periods in the two latest releases",
                    fig3,
                )
            )
    return charts


# --- what would it take ----------------------------------------------------------------------


def rate_text(rate: float, unit: str, per: str) -> str:
    """Format the size of a monthly rate (no sign), optionally converted to a quarterly one."""
    factor = 3 if per == "quarter" else 1
    value = abs(rate * factor)
    if unit == "proportion":
        return f"{value * 100:.2f} percentage points a {per}"
    nouns = {"dwellings": "homes", "fte": "FTE", "people": "people", "pathways": "patients"}
    step = 100 if value >= 1_000 else 1
    return f"{round(value / step) * step:,.0f} {nouns.get(unit, unit)} a {per}"


def change_verb(rate: float, past: bool = False) -> str:
    """Return rise/fall (or rose/fell) for the sign of a rate."""
    if past:
        return "rose" if rate > 0 else "fell"
    return "rise" if rate > 0 else "fall"


def pace_figure(required: float, recent: float, unit: str, per: str) -> go.Figure:
    """Two bars: the pace needed from now and the pace over the last 12 months."""
    factor = 3 if per == "quarter" else 1
    scale = 100 if unit == "proportion" else 1
    values = [required * factor * scale, recent * factor * scale]
    labels = ["Needed from now", "Last 12 months"]
    fig = figure(170)
    fig.add_bar(
        y=labels,
        x=values,
        orientation="h",
        marker_color=[DARK_BLUE, FOCUS_GREY],
        text=[
            f"{change_verb(required).capitalize()} of {rate_text(required, unit, per)}",
            f"{change_verb(recent, past=True).capitalize()} by {rate_text(recent, unit, per)}",
        ],
        textposition="auto",
        hoverinfo="skip",
    )
    fig.update_layout(hovermode=False, margin={"l": 8, "r": 8, "t": 4, "b": 4})
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(zeroline=True, zerolinecolor=MUTED, showticklabels=False, showgrid=False)
    return fig


def deadline_marks(start: pd.Timestamp, months: int) -> dict[int, str]:
    """Slider marks: one label per year (each April) from ``start``."""
    marks = {}
    for k in range(months + 1):
        day = start + pd.DateOffset(months=k)
        if day.month == 4 or k == 0:
            marks[k] = format_month(day) if k == 0 else str(day.year)
    return marks
