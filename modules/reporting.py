"""Module 8 — Executive Reporting (reports, 200-word summary, ROI projections, 30-day roadmap)."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from modules import ui
from modules.shell import context
from services import config, report_generator as rg, roi
from services.roadmap import APPROVALS, ROADMAP


def render() -> None:
    ctx = context()
    ui.page_header("Executive Reporting",
                   "Standardized summaries generated from the latest stored records — preview, then export.", ctx)
    if not ui.guard(ctx, "reporting"):
        return
    tabs = st.tabs(["Generate report", "Case-study executive summary", "Business impact (ROI projections)", "30-day roadmap"])

    with tabs[0]:
        c1, c2 = st.columns([1.4, 1])
        key = c1.selectbox("Report", list(rg.REPORT_TYPES), format_func=lambda x: rg.REPORT_TYPES[x][0], key="rp_type")
        default_period = rg.REPORT_TYPES[key][1]
        period = c2.selectbox("Reporting period", config.REPORTING_PERIODS, index=config.REPORTING_PERIODS.index(default_period),
                              key=f"rp_period_{key}")
        with ctx.engine.connect() as conn:
            report = rg.build_report(conn, ctx.actor, key, ctx.mode, ctx.as_of, period)
        md = rg.to_markdown(report)
        stamp = f"{key}_{ctx.as_of:%Y%m%d}"
        d = st.columns(4)
        d[0].download_button("PDF", rg.to_pdf(report), f"efficiency_engine_{stamp}.pdf", mime="application/pdf",
                             key="rp_pdf", icon=":material/picture_as_pdf:", width="stretch", type="primary")
        d[1].download_button("Excel", rg.to_excel(report), f"efficiency_engine_{stamp}.xlsx", key="rp_xlsx",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             icon=":material/table_view:", width="stretch")
        d[2].download_button("CSV", rg.to_csv(report), f"efficiency_engine_{stamp}.csv", mime="text/csv", key="rp_csv",
                             icon=":material/csv:", width="stretch")
        d[3].download_button("Markdown", md.encode(), f"efficiency_engine_{stamp}.md", mime="text/markdown", key="rp_md",
                             icon=":material/article:", width="stretch")
        st.caption("Preview — exactly what the exports contain. Labels separate case-study facts, calculated metrics, "
                   "simulated records and recommendations.")
        with st.container(border=True, height=620):
            st.markdown(md.replace("\n# ", "\n### ").replace("# ", "### ", 1) if md.startswith("# ") else md)

    with tabs[1]:
        words = rg.word_count(rg.EXEC_SUMMARY)
        st.markdown(f"### {rg.EXEC_SUMMARY_TITLE}")
        st.caption(f"{words} words (limit 200) · To: Director of Operations · Basis: case-study facts CS-01 to CS-05 · "
                   "This summary is written from the case study only — it does not use demonstration data.")
        with st.container(border=True):
            st.markdown(rg.EXEC_SUMMARY)
        st.download_button("Download summary (Markdown)", f"# {rg.EXEC_SUMMARY_TITLE}\n\n{rg.EXEC_SUMMARY}\n".encode(),
                           "executive_summary.md", mime="text/markdown", key="rp_es_dl", icon=":material/download:")

    with tabs[2]:
        st.html("<div class='ee-banner ee-banner--future'><b>Projections, not results.</b> Recovered time is capacity, "
                "not guaranteed cash savings. No savings are claimed before a measured pilot. Baselines are case-study "
                "facts (10 h/week, 5 meetings/week); every other input is an adjustable assumption.</div>")
        scen = st.segmented_control("Start from scenario", list(roi.SCENARIOS), default="Moderate", key="roi_scen") or "Moderate"
        base = roi.SCENARIOS[scen]
        with st.form(f"roi_form_{scen}"):
            r1 = st.columns(4)
            red = r1[0].slider("Reduction in manual status checking (%)", 0, 100, int(base.status_check_reduction_pct))
            mrep = r1[1].slider("Status meetings replaced (of 5)", 0, 5, base.meetings_replaced)
            mins = r1[2].number_input("Avg meeting length (min)", 5, 180, base.meeting_minutes, step=5)
            att = r1[3].number_input("Attendees per meeting", 1, 50, base.attendees)
            r2 = st.columns(4)
            weeks = r2[0].number_input("Working weeks / year", 1, 52, base.working_weeks)
            dcost = r2[1].number_input("Director hourly cost ($, assumption)", 0.0, 1000.0, float(base.director_hourly_cost), step=5.0)
            tcost = r2[2].number_input("Team hourly cost ($, assumption)", 0.0, 1000.0, float(base.team_hourly_cost), step=5.0)
            overlap = r2[3].checkbox("Director's 10 h already includes status-meeting time", value=base.director_hours_include_meetings,
                                     help="Removes the Director's seat from meeting savings so no hour is counted twice.")
            r3 = st.columns(3)
            sw = r3[0].number_input("Software ($/year)", 0.0, 1e6, float(base.software_annual), step=500.0)
            impl = r3[1].number_input("Implementation ($, one-time)", 0.0, 1e6, float(base.implementation_cost), step=1000.0)
            maint = r3[2].number_input("Maintenance ($/year)", 0.0, 1e6, float(base.maintenance_annual), step=500.0)
            st.form_submit_button("Recalculate", type="primary")
        res = roi.calculate(roi.ROIInputs(red, mrep, mins, att, overlap, weeks, dcost, tcost, sw, impl, maint))
        c = st.columns(5)
        c[0].metric("Hours recovered / week", f"{res['total_hours_week']:.1f}")
        c[1].metric("Hours recovered / year", f"{res['annual_hours']:,.0f}")
        c[2].metric("Capacity value / year", f"${res['capacity_value']:,.0f}")
        c[3].metric("First-year ROI", "N/A" if res["roi_first_year_pct"] is None else f"{res['roi_first_year_pct']:.0f}%")
        c[4].metric("Payback", "Not reached" if res["payback_months"] is None else f"{res['payback_months']:.1f} months")
        st.caption(f"Director: {res['director_hours_week']:.1f} h/week · team meeting time: {res['meeting_hours_week_gross']:.1f} h/week "
                   f"gross − {res['overlap_removed_week']:.1f} h Director overlap = {res['team_hours_week']:.1f} h/week · "
                   f"first-year cost ${res['first_year_cost']:,.0f}.")
        rows = []
        for name, inp in roi.SCENARIOS.items():
            r = roi.calculate(inp)
            rows.append(dict(scenario=name, reduction_pct=inp.status_check_reduction_pct, meetings_replaced=inp.meetings_replaced,
                             hours_per_week=round(r["total_hours_week"], 1), hours_per_year=round(r["annual_hours"]),
                             capacity_value=round(r["capacity_value"]), first_year_cost=r["first_year_cost"],
                             first_year_roi_pct=None if r["roi_first_year_pct"] is None else round(r["roi_first_year_pct"]),
                             payback_months=None if r["payback_months"] is None else round(r["payback_months"], 1)))
        sc = pd.DataFrame(rows)
        st.markdown("**Scenario comparison (projections)**")
        st.dataframe(sc, hide_index=True, key="roi_tbl", column_config={
            "capacity_value": st.column_config.NumberColumn("capacity value", format="dollar"),
            "first_year_cost": st.column_config.NumberColumn("first-year cost", format="dollar")})
        fig = go.Figure(go.Bar(x=sc.scenario, y=sc.hours_per_year, marker=dict(color=config.SERIES[1], cornerradius=4),
                               text=sc.hours_per_year, textposition="outside", cliponaxis=False,
                               hovertemplate="%{x}: %{y:,} hours/year<extra></extra>"))
        fig.update_layout(height=260, margin=dict(l=8, r=8, t=20, b=8), paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", yaxis_title="Projected hours recovered per year")
        st.plotly_chart(fig, key="roi_chart")

    with tabs[3]:
        df = pd.DataFrame(ROADMAP, columns=["week", "workstream", "task", "suggested_owner", "depends_on", "milestone", "success_criterion"])
        for w in range(1, 5):
            part = df[df.week == w]
            with st.expander(f"Week {w}: {part.workstream.iloc[0]}", expanded=w == 1):
                st.dataframe(part.drop(columns=["week", "workstream"]), hide_index=True, key=f"rm_{w}")
        st.markdown("**Approvals needed before production use**")
        st.markdown("\n".join(f"- {x}" for x in APPROVALS))
        ui.download_df(df, "thirty_day_roadmap.csv", "Download roadmap (CSV)", key="rm_dl")
