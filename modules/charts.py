"""Plotly figure builders.

Palette: three categorical hues validated for light and dark surfaces
(lightness band, chroma, colour-vision-deficiency separation, 3:1 contrast).
Status colours are reserved for status and always appear with a text label.
One y-axis per chart; thin marks; hover on every mark.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from services import config

S1, S2, S3 = config.SERIES
GRAY = "rgba(138,148,166,0.55)"
STATUS = config.STATUS_COLORS


def _layout(fig: go.Figure, height: int = 300, legend: bool = True, yfmt: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=30, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified" if legend else "closest", showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        font=dict(size=12),
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor="rgba(138,148,166,0.18)", zeroline=False, tickformat=yfmt)
    return fig


def cumulative_vs_plan(monthly: pd.DataFrame, approved: float | None) -> go.Figure:
    fig = go.Figure()
    if monthly["cumulative_plan"].notna().any():
        fig.add_scatter(x=monthly.month, y=monthly.cumulative_plan, name="Plan (cumulative)", mode="lines",
                        line=dict(color=GRAY, width=2, dash="dash"), hovertemplate="%{y:$,.0f}")
    fig.add_scatter(x=monthly.month, y=monthly.cumulative_actual, name="Actual (cumulative)", mode="lines+markers",
                    line=dict(color=S1, width=2.5), marker=dict(size=8), hovertemplate="%{y:$,.0f}")
    if approved:
        fig.add_hline(y=approved, line=dict(color=STATUS["critical"], width=1, dash="dot"),
                      annotation_text=f"Approved budget ${approved / 1e6:,.1f}M", annotation_position="top left")
    return _layout(fig, 320, yfmt="$,.2s")


def monthly_bars(monthly: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=monthly.month, y=monthly.actual, name="Actual (approved)", marker=dict(color=S1, cornerradius=4),
                hovertemplate="%{y:$,.0f}")
    if monthly["plan"].notna().any():
        fig.add_scatter(x=monthly.month, y=monthly.plan, name="Plan", mode="markers+lines",
                        line=dict(color=GRAY, width=2, dash="dot"), marker=dict(size=8, symbol="line-ew-open"),
                        hovertemplate="%{y:$,.0f}")
    if monthly["forecast"].sum() > 0:
        fig.add_bar(x=monthly.month, y=monthly.forecast, name="Forecast", marker=dict(color=S2, cornerradius=4, opacity=.55),
                    hovertemplate="%{y:$,.0f}")
    fig.update_layout(bargap=0.35, barmode="overlay")
    return _layout(fig, 300, yfmt="$,.2s")


def category_bars(tx: pd.DataFrame) -> go.Figure:
    g = tx.groupby("category", as_index=False)["amount"].sum().sort_values("amount")
    fig = go.Figure(go.Bar(x=g.amount, y=g.category, orientation="h", marker=dict(color=S1, cornerradius=4),
                           text=[f"${v / 1e6:,.2f}M" if v >= 1e6 else f"${v / 1e3:,.0f}K" for v in g.amount],
                           textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:$,.0f}<extra></extra>"))
    fig = _layout(fig, max(220, 44 * len(g) + 40), legend=False, yfmt=None)
    fig.update_xaxes(tickformat="$,.2s", showgrid=True, gridcolor="rgba(138,148,166,0.18)")
    return fig


def funnel(apps: pd.DataFrame, stages: list[str]) -> go.Figure:
    counts = apps[apps.status == "Active"].groupby("stage").size().reindex(stages, fill_value=0)
    fig = go.Figure(go.Funnel(y=counts.index, x=counts.values, textinfo="value",
                              marker=dict(color=S2), connector=dict(line=dict(color=GRAY, width=1)),
                              hovertemplate="%{y}: %{x} active candidate(s)<extra></extra>"))
    return _layout(fig, 320, legend=False)


def status_bars(items: pd.DataFrame, as_of) -> go.Figure:
    t = pd.Timestamp(as_of)
    open_mask = items.status.isin(config.OPEN_TASK_STATUSES)
    overdue = int((open_mask & items.due_date.notna() & (items.due_date < t)).sum())
    order = ["Completed", "In Progress", "Not Started", "Blocked", "Cancelled"]
    counts = items.status.value_counts().reindex(order, fill_value=0)
    labels = list(counts.index) + ["Overdue (open)"]
    values = list(counts.values) + [overdue]
    colors = [STATUS["good"], STATUS["info"], STATUS["neutral"], STATUS["critical"], GRAY, STATUS["warning"]]
    fig = go.Figure(go.Bar(x=labels, y=values, marker=dict(color=colors, cornerradius=4), text=values,
                           textposition="outside", cliponaxis=False, hovertemplate="%{x}: %{y}<extra></extra>"))
    fig = _layout(fig, 290, legend=False)
    fig.update_yaxes(rangemode="tozero")
    return fig


def weekly_trend(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_scatter(x=df.week, y=df.created, name="Created", mode="lines+markers", line=dict(color=S1, width=2), marker=dict(size=8))
    fig.add_scatter(x=df.week, y=df.completed, name="Completed", mode="lines+markers", line=dict(color=S2, width=2), marker=dict(size=8))
    fig.add_scatter(x=df.week, y=df.overdue_open, name="Overdue at week end", mode="lines+markers",
                    line=dict(color=S3, width=2, dash="dot"), marker=dict(size=8, symbol="diamond"))
    fig.update_xaxes(tickformat="%b %d")
    return _layout(fig, 300)


def bar_counts(series: pd.Series, color: str = S1, height: int = 260) -> go.Figure:
    s = series.sort_values()
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker=dict(color=color, cornerradius=4), text=s.values,
                           textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x}<extra></extra>"))
    return _layout(fig, height, legend=False)


def budget_bullet(details: dict) -> go.Figure:
    approved = details["approved"]
    actual = details["actual"]
    commit = details.get("commitments", 0.0)
    fig = go.Figure()
    fig.add_bar(y=["Budget"], x=[actual], name="Approved actual", orientation="h", marker=dict(color=S1),
                hovertemplate="Actual: %{x:$,.0f}<extra></extra>")
    fig.add_bar(y=["Budget"], x=[commit], name="Open commitments", orientation="h", marker=dict(color=S2),
                hovertemplate="Commitments: %{x:$,.0f}<extra></extra>")
    fig.add_bar(y=["Budget"], x=[max(approved - actual - commit, 0)], name="Uncommitted", orientation="h",
                marker=dict(color="rgba(138,148,166,0.25)"), hovertemplate="Uncommitted: %{x:$,.0f}<extra></extra>")
    if details.get("plan_to_date"):
        fig.add_vline(x=details["plan_to_date"], line=dict(color=STATUS["warning"], width=2),
                      annotation_text="Plan to date", annotation_position="top")
    fig.update_layout(barmode="stack", bargap=0.45, legend_traceorder="normal")
    fig = _layout(fig, 170, legend=True)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(tickformat="$,.2s", range=[0, approved * 1.02], showgrid=True, gridcolor="rgba(138,148,166,0.18)")
    fig.update_yaxes(showticklabels=False)
    return fig
