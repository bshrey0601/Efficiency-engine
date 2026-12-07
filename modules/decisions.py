"""Strategic Decision Center — management by exception with a documented lifecycle."""
from __future__ import annotations

import hashlib
from datetime import timedelta

import pandas as pd
import streamlit as st

from modules import ui
from modules.shell import context, flash
from services import decision_center as dc
from services.authentication import can

SCORING = """
**Priority score = severity + urgency + impact** (transparent rules — no AI risk score)

| Component | Points |
|---|---|
| Severity | critical 40 · decision 35 · warning 15 |
| Urgency | overdue 25 + 1 per day overdue (max +15) · needs action now 20 · due ≤ 2 days 20 · due ≤ 7 days 10 · no date 5 |
| Impact | amount ≥ authorized limit 20 · ≥ $50K 10 · ≥ $10K 5 · hiring decision 15 · blocked & escalated 10 |

**Bands:** ≥ 70 *Act today* · 45–69 *This week* · < 45 *Monitor*.
Only critical exceptions and items that need a decision reach this queue; warnings stay in each module.
"""


def render() -> None:
    ctx = context()
    ui.page_header("Decision Center", "Only what needs leadership — what happened, why it matters, who owns it, "
                   "what to consider and by when.", ctx)
    if not ui.guard(ctx, "decisions"):
        return
    a = ctx.actor
    with ctx.engine.begin() as conn:
        items = dc.build_items(conn, a, ctx.as_of, ctx.settings)
        dc.register(conn, items, ctx.as_of)
        hist = dc.events(conn)
    act = dc.active(items, ctx.as_of)
    week_ago = pd.Timestamp(ctx.as_of - timedelta(days=7))
    resolved_7 = int(((hist.action == "resolve") & (hist.created_at >= week_ago)).sum()) if not hist.empty else 0
    ui.chips([
        (int((act.band == "Act today").sum()) if not act.empty else 0, "Act today", "critical"),
        (int((act.band == "This week").sum()) if not act.empty else 0, "This week", "warning"),
        (int((act.band == "Monitor").sum()) if not act.empty else 0, "Monitor", "neutral"),
        (int((items.status == "Deferred").sum()) if not items.empty else 0, "Deferred", "decision"),
        (resolved_7, "Resolved (7 days)", "good"),
    ])
    with st.expander("How items are prioritized", icon=":material/rule:"):
        st.markdown(SCORING)
    manage = can(a, "decisions.manage")
    if not manage:
        st.info(f"The simulated role {a.role} can view this queue. Acknowledge / assign / defer / resolve is limited to "
                "the Director of Operations and Administrators.")

    tab_q, tab_h = st.tabs([f"Active queue ({len(act)})", "History"])
    with tab_q:
        f = st.columns([1, 1, 1, 1])
        bands = f[0].multiselect("Band", ["Act today", "This week", "Monitor"], key="dc_band")
        areas = f[1].multiselect("Area", sorted(items.area.dropna().unique()) if not items.empty else [], key="dc_area")
        stats = f[2].multiselect("Status", ["Open", "Acknowledged", "Assigned", "Deferred"], key="dc_status")
        show_all = f[3].toggle("Include resolved & deferred", key="dc_all")
        view = items if show_all else act
        if bands:
            view = view[view.band.isin(bands)]
        if areas:
            view = view[view.area.isin(areas)]
        if stats:
            view = view[view.status.isin(stats)]
        if view.empty:
            ui.empty("No leadership items match. Exceptions that don't need you stay in their modules.")
        for i, r in enumerate(view.to_dict("records")):
            st.html(ui.priority_card(r))
            c1, c2 = st.columns([3, 1])
            with c1:
                extra = []
                if r.get("assigned_to") and not pd.isna(r["assigned_to"]):
                    extra.append(f"Assigned to {r['assigned_to']}")
                if r.get("deferred_until") is not None and not pd.isna(r["deferred_until"]):
                    extra.append(f"Deferred until {pd.Timestamp(r['deferred_until']):%b %d}")
                st.caption(f"Score: {r['score_breakdown']} · source {r['source_id']} · record {r['entity_id']}"
                           + (" · " + " · ".join(extra) if extra else ""))
            if manage:
                with c2.popover("Take action", width="stretch", icon=":material/bolt:"):
                    with st.form(f"dc_form_{hashlib.md5(r['key'].encode()).hexdigest()[:10]}", clear_on_submit=True):
                        action = st.radio("Action", ["acknowledge", "assign", "defer", "resolve", "reopen"],
                                          format_func=str.capitalize, horizontal=True)
                        who = st.text_input("Assign to (for Assign)")
                        until = st.date_input("Defer until (for Defer)", value=ctx.as_of + timedelta(days=7),
                                              min_value=ctx.as_of + timedelta(days=1))
                        note = st.text_area("Note (required for Defer and Resolve)", height=70)
                        if st.form_submit_button("Save", type="primary"):
                            try:
                                with ctx.engine.begin() as conn:
                                    new = dc.act(conn, a, r, action, note, who, until if action == "defer" else None, ctx.as_of)
                                flash(f"'{r['title']}' → {new}. Logged in the history.")
                                st.rerun()
                            except ValueError as e:
                                st.error(str(e))
    with tab_h:
        st.caption("Every acknowledgement, assignment, deferral and resolution, with who did it and why.")
        if hist.empty:
            ui.empty("No actions recorded yet.")
        else:
            st.dataframe(hist[["created_at", "title", "action", "from_status", "to_status", "assigned_to",
                               "deferred_until", "note", "actor"]], hide_index=True, key="dc_hist",
                         column_config={"created_at": st.column_config.DatetimeColumn("when", format="MMM D HH:mm"),
                                        "deferred_until": st.column_config.DateColumn("deferred until")})
