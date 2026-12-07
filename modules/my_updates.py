"""My Action Items — owners post asynchronous updates instead of attending status meetings."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from database import queries as q
from modules import ui
from modules.shell import context, flash
from services import meeting_insights as mi


def render() -> None:
    ctx = context()
    ui.page_header("My Action Items", "Post a 30-second update on your own items — the replacement for answering in a "
                   "status meeting.", ctx)
    if not ui.guard(ctx, "my_updates"):
        return
    a = ctx.actor
    with ctx.engine.connect() as conn:
        owners = q.frame(conn, "SELECT DISTINCT owner FROM action_items WHERE owner IS NOT NULL ORDER BY owner")
    if owners.empty:
        ui.empty("No action items have owners yet.")
        return
    st.caption("Demonstration: choose who you are below. In production, your identity comes from company SSO and you "
               "only see your own items.")
    me = st.selectbox("I am", owners.owner.tolist(), key="my_owner")
    with ctx.engine.connect() as conn:
        mine = mi.owner_items(conn, a, me)
        inbox = q.frame(conn, "SELECT subject, body, created_at, status FROM notifications WHERE recipient = :r "
                              "AND status = 'Pending' ORDER BY created_at DESC", {"r": me})
    t = pd.Timestamp(ctx.as_of)
    c = st.columns(4)
    c[0].metric("Open items", len(mine))
    c[1].metric("Overdue", int((mine.due_date.notna() & (mine.due_date < t)).sum()) if not mine.empty else 0)
    c[2].metric("Blocked", int((mine.status == "Blocked").sum()) if not mine.empty else 0)
    c[3].metric("Reminders for you", len(inbox))
    if mine.empty:
        ui.empty(f"{me} has no open action items.")
    else:
        labels = {r.action_id: f"{r.action_id} · {r.title}" + (" (overdue)" if pd.notna(r.due_date) and r.due_date < t else "")
                  for r in mine.itertuples()}
        aid = st.selectbox("Item to update", list(labels), format_func=labels.get, key="my_item")
        cur = mine.set_index("action_id").loc[aid]
        st.caption(f"Status {cur.status} · due {'—' if pd.isna(cur.due_date) else f'{cur.due_date:%b %d}'} · last update "
                   f"{'—' if pd.isna(cur.last_update_at) else f'{cur.last_update_at:%b %d %H:%M}'} · from '{cur.meeting or '—'}'")
        with st.form("my_checkin", clear_on_submit=True):
            signal = st.segmented_control("How is it going?", list(mi.SIGNALS), default="On track", key="my_signal")
            note = st.text_input("One-line update (optional)")
            blocker = st.text_input("What's blocking you? (required if Blocked)")
            needs = st.checkbox("I need a leadership decision")
            if st.form_submit_button("Post update", type="primary", icon=":material/send:"):
                try:
                    with ctx.engine.begin() as conn:
                        mi.check_in(conn, a, me, aid, signal or "On track", note, blocker, needs)
                    flash(f"Update posted on {aid}. No meeting needed — the dashboard and briefing already reflect it.")
                    st.rerun()
                except (ValueError, PermissionError) as e:
                    st.error(str(e))
        st.dataframe(mine[["action_id", "title", "status", "priority", "due_date", "last_update_at", "meeting"]],
                     hide_index=True, key="my_tbl", column_config={
                         "due_date": st.column_config.DateColumn("due"),
                         "last_update_at": st.column_config.DatetimeColumn("last update", format="MMM D HH:mm")})
    if not inbox.empty:
        st.markdown("#### Reminders and update requests for you")
        for r in inbox.head(10).itertuples():
            with st.expander(f"{r.subject}  ·  {r.created_at:%b %d}"):
                st.text(r.body)
