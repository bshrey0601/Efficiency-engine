"""Automation Impact Tracker — measured change vs. the case-study baselines."""
from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from database import queries as q
from modules import charts, nav, ui
from modules.shell import context, flash
from services import config, impact
from services.authentication import can


def render() -> None:
    ctx = context()
    ui.page_header("Automation Impact Tracker", "Is the Efficiency Engine actually reducing administrative work? "
                   "Measured results are kept separate from projections.", ctx)
    if not ui.guard(ctx, "impact"):
        return
    a = ctx.actor
    st.html("<div class='ee-banner'>" + " ".join([
        ui.basis_badge("Measured"), "counted from records in this application",
        ui.basis_badge("Logged"), "entered by a person",
        ui.basis_badge("Projection"), "calculated from adjustable assumptions — not a result",
        ui.basis_badge("Not measured"), "no data yet"]) + "</div>")
    with ctx.engine.connect() as conn:
        rows = impact.metrics(conn, a, ctx.as_of)
        wk = impact.weekly_status_meetings(conn, ctx.as_of)
        hours = impact.director_hours(conn)
        snaps = q.frame(conn, "SELECT snapshot_date, value, basis FROM kpi_snapshots WHERE kpi_key = 'ontime' ORDER BY snapshot_date")
    st.html("<table style='width:100%;border-collapse:collapse;font-size:.88rem'>"
            "<tr style='text-align:left;opacity:.75'><th>Metric</th><th>Baseline</th><th>Now</th><th>Basis</th><th>Note</th></tr>"
            + "".join(f"<tr style='border-top:1px solid rgba(138,148,166,.28)'><td style='padding:8px 6px'><b>{escape(r['metric'])}</b></td>"
                      f"<td style='padding:8px 6px'>{escape(r['baseline'])}<br><span class='ee-source'>{escape(r['baseline_source'])}</span></td>"
                      f"<td style='padding:8px 6px'>{escape(r['current'])}</td><td style='padding:8px 6px'>{ui.basis_badge(r['basis'])}</td>"
                      f"<td style='padding:8px 6px' class='ee-source'>{escape(r['note'])}</td></tr>" for r in rows)
            + "</table>")
    if ctx.is_demo:
        st.caption(f"In demonstration mode, 'measured' values are counted from synthetic records. {config.DEMO_LABEL}")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Status-update meetings per week** vs. case-study baseline of 5")
        fig = go.Figure(go.Bar(x=wk.week, y=wk.status_meetings, marker=dict(color=config.SERIES[0], cornerradius=4),
                               text=wk.status_meetings, textposition="outside", cliponaxis=False,
                               hovertemplate="Week of %{x|%b %d}: %{y} meeting(s)<extra></extra>"))
        fig.add_hline(y=5, line=dict(color=config.STATUS_COLORS["neutral"], dash="dash"), annotation_text="Baseline 5 (CS-04)")
        fig = charts._layout(fig, 260, legend=False)
        fig.update_xaxes(tickformat="%b %d")
        st.plotly_chart(fig, key="imp_mtg")
    with c2:
        st.markdown("**Director status-checking hours** (logged) vs. baseline of 10")
        if hours.empty:
            ui.empty("No hours logged yet. Log the first week below — the change is then measured, not assumed.")
        else:
            fig = go.Figure(go.Scatter(x=hours.week_start, y=hours.hours, mode="lines+markers",
                                       line=dict(color=config.SERIES[1], width=2.5), marker=dict(size=8),
                                       hovertemplate="Week of %{x|%b %d}: %{y} h<extra></extra>"))
            fig.add_hline(y=10, line=dict(color=config.STATUS_COLORS["neutral"], dash="dash"), annotation_text="Baseline 10 h (CS-01)")
            fig = charts._layout(fig, 260, legend=False)
            fig.update_yaxes(rangemode="tozero")
            st.plotly_chart(fig, key="imp_hours")
    if not snaps.dropna().empty:
        st.markdown("**On-time completion rate — daily history**")
        s2 = snaps.dropna()
        fig = go.Figure(go.Scatter(x=s2.snapshot_date, y=s2.value, mode="lines+markers", line=dict(color=config.SERIES[0], width=2),
                                   marker=dict(size=7), hovertemplate="%{x|%b %d}: %{y:.1f}%<extra></extra>"))
        fig = charts._layout(fig, 230, legend=False, yfmt=".0f")
        st.plotly_chart(fig, key="imp_ontime")

    st.markdown("#### Log the Director's routine status-checking time")
    if can(a, "decisions.manage"):
        with st.form("imp_log", clear_on_submit=True):
            r = st.columns([1, 1, 2])
            week = r[0].date_input("Week of", value=impact.week_start(ctx.as_of))
            hrs = r[1].number_input("Hours spent answering routine status questions", 0.0, 80.0, 0.0, step=0.5)
            note = r[2].text_input("Note (optional)", placeholder="e.g. mostly billing questions on Monday")
            if st.form_submit_button("Save week", type="primary"):
                try:
                    with ctx.engine.begin() as conn:
                        impact.log_director_hours(conn, a, week, hrs, note)
                    flash(f"Logged {hrs:.1f} h for the week of {impact.week_start(week):%b %d}.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        st.caption("One number a week is enough. Logged weeks replace the projection with a measured result.")
    else:
        st.caption("Only the Director (or an Administrator) logs these hours.")
    nav.link("reporting", "Adjust ROI projections (assumptions) in Executive Reporting →", ":material/calculate:")
