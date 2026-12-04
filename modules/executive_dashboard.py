"""Module 1 — Executive Command Center: the 'status-free' Operations Health Dashboard."""
from __future__ import annotations

from datetime import timedelta
from html import escape

import pandas as pd
import streamlit as st

from database import queries as q
from modules import charts, ui
from modules.shell import context, show_flash
from services import config, kpi_engine as k
from services.authentication import can

DECISION_HYGIENE = """
**Decision Hygiene** means every leadership decision is made from current, sourced and complete information —
not from whoever answered the last email. These three KPIs give that coverage across the three things the
case study says the Director is asked about:

| KPI | Question it answers without asking anyone | Decision it supports |
|---|---|---|
| **Budget Utilization** | *Where are we against the $15M?* | Re-phase, hold or release spend; approve exceptions early |
| **Hiring Exception Rate** | *Which roles are stuck and who owns the next step?* | Intervene on specific requisitions instead of reviewing all of them |
| **On-Time Completion Rate** | *Are commitments from meetings being kept?* | Replace round-robin status meetings with an exception review |

Together they cover **financial visibility, recruitment accountability and execution reliability**. Each is
calculated from stored records, shows its formula and sources, and displays **N/A** rather than a guess when
data is missing — so leadership can trust the number or see exactly what is missing.
"""


def hero(ctx) -> None:
    intro = not st.session_state.get("_intro_seen")
    st.session_state["_intro_seen"] = True
    logo = ui.LOGO_ANIMATED if intro else ui.LOGO_SVG
    st.html(f"<div class='ee-hero{' ee-hero--intro' if intro else ''}'>{logo}<div><h1>{config.APP_NAME}</h1>"
            f"<p>{config.SUBTITLE} · <span class='ee-tag'>{config.TAGLINE}</span></p></div>"
            f"<div class='ee-hero__meta'>Business date <b>{ctx.as_of:%a %b %d, %Y}</b><br>"
            f"Period <b>{escape(ctx.period)}</b> ({ctx.start:%b %d} – {ctx.end:%b %d})<br>"
            f"Viewing as <b>{escape(ctx.actor.role)}</b></div></div>")


def render() -> None:
    ctx = context()
    hero(ctx)
    if not ui.guard(ctx, "executive"):
        return
    ui.mode_banner(ctx)
    show_flash()
    a, s = ctx.actor, ctx.settings
    with ctx.engine.connect() as conn:
        kpis = k.primary_kpis(conn, a, ctx.as_of, ctx.start, ctx.end, s)
        fin = k.finance_exceptions(conn, a, ctx.as_of, s) if can(a, "finance.read") else pd.DataFrame(columns=k.EXC_COLUMNS)
        rec = k.recruitment_exceptions(conn, a, ctx.as_of, s)
        act = k.action_exceptions(conn, a, ctx.as_of, s, ctx.department)
        leaders = k.leadership_queue(conn, a, ctx.as_of, s)
        support = k.supporting_measures(conn, a, ctx.as_of, ctx.start, ctx.end)
        dq = k.data_quality(conn)
        monthly = k.monthly_spend(conn, a, ctx.as_of, s)
        trend = k.weekly_action_trend(conn, a, ctx.as_of, weeks=6)
        items = q.action_items(conn, a, ctx.department)
        apps = q.applications(conn, a)
        reqs = q.requisitions(conn, a, include_closed=False)
        changes = k.changes_since(conn, ctx.as_of - timedelta(days=7), ctx.as_of)
        last = q.latest_update(conn)

    all_exc = pd.concat([x for x in (fin, rec, act) if not x.empty], ignore_index=True) if any(
        not x.empty for x in (fin, rec, act)) else pd.DataFrame(columns=k.EXC_COLUMNS)
    dq_score = dq.completeness.dropna().mean() if dq.completeness.notna().any() else None
    ui.chips([
        (int((all_exc.severity == "critical").sum()), "Critical exceptions", "critical"),
        (len(leaders), "Decisions required", "decision"),
        (int((all_exc.severity == "warning").sum()), "Warnings", "warning"),
        (support.get("overdue_items", 0), "Overdue tasks", "warning" if support.get("overdue_items") else "good"),
        (support.get("notifications_pending", 0), "Outbox pending", "neutral"),
        ("N/A" if dq_score is None else f"{dq_score:.0f}%", "Data completeness", "good" if (dq_score or 0) >= 95 else "warning"),
    ])

    st.markdown("#### Operations health — three primary KPIs")
    ui.kpi_row(kpis)
    cols = st.columns(3)
    for col, kpi in zip(cols, kpis):
        with col:
            ui.lineage(kpi, f"exec_{kpi.key}")
    with st.expander("Why these three KPIs? — Decision Hygiene", icon=":material/psychology:"):
        st.markdown(DECISION_HYGIENE)
        st.caption("Supporting efficiency measures (below) are kept separate so the three primary KPIs stay focused.")

    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.markdown(f"#### Leadership decisions required · {len(leaders)}")
        st.caption("Only items that need the Director: pending decisions, escalated tasks, hiring decisions"
                   + (" and approvals above the authorized limit." if can(a, "finance.read") else ". Finance approvals are hidden for this role."))
        ui.leadership_panel(leaders)
    with right:
        st.markdown("#### Automatically generated insights")
        st.caption("Rule-generated from the calculated values on this page — no AI model involved.")
        ui.insight_list(k.insights(kpis, fin, rec, act, leaders, support))

    tabs = st.tabs(["Finance", "Recruitment", "Action items", "Weekly trends", "Data quality", "Supporting measures"])
    with tabs[0]:
        b = kpis[0]
        if b.value is None:
            ui.empty(b.headline + " " + config.UNAVAILABLE_MSG)
        else:
            st.plotly_chart(charts.budget_bullet(b.details), key="exec_bullet", config={"displayModeBar": False})
            c1, c2 = st.columns([1.3, 1])
            c1.plotly_chart(charts.cumulative_vs_plan(monthly, b.details["approved"]), key="exec_cum")
            with c2:
                st.markdown("**Top financial exceptions**")
                if can(a, "finance.read"):
                    ui.exception_table(fin.head(8), "exec_fin", height=280)
                else:
                    st.info("Financial exception details require the finance.read scope.")
    with tabs[1]:
        if apps.empty and reqs.empty:
            ui.empty()
        else:
            c1, c2 = st.columns([1, 1.2])
            with c1:
                st.markdown("**Active candidates by stage**")
                if apps.empty or not (apps.status == "Active").any():
                    ui.empty("No candidates are linked to requisitions. " + config.UNAVAILABLE_MSG)
                else:
                    st.plotly_chart(charts.funnel(apps, config.ACTIVE_STAGES), key="exec_funnel")
            with c2:
                st.markdown("**Open requisitions**")
                flagged = set(kpis[1].records.loc[kpis[1].records.is_exception, "req_id"]) if not kpis[1].records.empty else set()
                show = reqs.assign(flag=reqs.req_id.map(lambda r: "⚠️ Exception" if r in flagged else "✅ OK"))
                st.dataframe(show[["flag", "req_id", "title", "recruitment_owner", "active_candidates", "next_action", "next_action_due"]],
                             hide_index=True, key="exec_reqs",
                             column_config={"next_action_due": st.column_config.DateColumn("next action due")})
            st.markdown("**Recruitment exceptions**")
            ui.exception_table(rec, "exec_rec", height=260)
    with tabs[2]:
        if items.empty:
            ui.empty()
        else:
            c1, c2 = st.columns([1, 1.3])
            c1.markdown("**Status distribution**" + (f" · {ctx.department}" if ctx.department else ""))
            c1.plotly_chart(charts.status_bars(items, ctx.as_of), key="exec_status")
            with c2:
                st.markdown("**Action-item exceptions**")
                ui.exception_table(act, "exec_act", height=300)
    with tabs[3]:
        if items.empty:
            ui.empty()
        else:
            st.plotly_chart(charts.weekly_trend(trend), key="exec_trend")
        st.markdown("**What changed in the last 7 days**")
        ui.chips([(n, lbl, "neutral") for lbl, n in changes])
    with tabs[4]:
        st.caption("Completeness = share of required fields filled in for records that drive the KPIs.")
        st.dataframe(dq, hide_index=True, key="exec_dq", column_config={
            "completeness": st.column_config.ProgressColumn("completeness", format="%.0f%%", min_value=0, max_value=100),
            "latest_update": st.column_config.DatetimeColumn("latest update", format="MMM D, HH:mm")})
    with tabs[5]:
        st.caption("Efficiency measures tracked alongside — but separate from — the three primary KPIs.")
        c = st.columns(4)
        c[0].metric("Status meetings this week", support.get("status_meetings_this_week", 0),
                    help="Case-study baseline: 5 per week (CS-04).")
        c[0].caption("Baseline 5/week [Case-study fact CS-04]")
        c[1].metric("Open admin requests", support.get("admin_open", "N/A"))
        share = support.get("admin_top3_share")
        c[2].metric("Top-3 topic share (period)", "N/A" if share is None else f"{share:.0f}%",
                    help="Vendor setup, billing status, system access. Case-study figure: 60% (CS-05).")
        c[2].caption("Case-study figure 60% [CS-05]")
        c[3].metric("Director status-checking time", "Not measured",
                    help="Baseline 10 h/week (CS-01). Requires time tracking during the pilot — not estimated here.")
        c[3].caption("Baseline 10 h/week [CS-01]")
    st.caption(f"Last data change: {last:%Y-%m-%d %H:%M}" if last else "No data changes recorded yet.")
