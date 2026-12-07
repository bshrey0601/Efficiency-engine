"""Module 4 — Meeting & Action-Item Automation (the primary end-to-end automated workflow)."""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from database import queries as q
from modules import charts, ui
from modules.shell import context, flash
from services import config, kpi_engine as k, meeting_insights as mi, note_extraction as ne
from services.authentication import can
from services.automation import run_automations

CURRENT = ["Meeting held", "Notes taken manually", "Action items sent by email", "Director chases updates",
           "Another status meeting is booked"]
FUTURE = ["Structured update or meeting notes submitted", "Action items captured", "Owners & deadlines assigned",
          "Validated & stored centrally", "Automated reminders", "Dashboard refreshes", "Weekly summary generated",
          "Only exceptions escalated"]


def _flow(steps: list[str], kind: str) -> str:
    parts = []
    for i, s in enumerate(steps):
        delay = f"animation-delay:{i * 0.09:.2f}s"
        if i:
            parts.append(f"<div class='ee-flow__arrow' style='{delay}'></div>")
        parts.append(f"<div class='ee-flow__step' style='{delay}'><b>Step {i + 1}</b>{escape(s)}</div>")
    return f"<div class='ee-flow ee-flow--{kind}'>{''.join(parts)}</div>"


def render() -> None:
    ctx = context()
    ui.page_header("Meeting & Action-Item Automation",
                   "Primary automated workflow: replace round-robin status meetings with structured updates, "
                   "automated reminders and exception-only escalation.", ctx)
    if not ui.guard(ctx, "meetings"):
        return
    a, s = ctx.actor, ctx.settings
    with ctx.engine.connect() as conn:
        kpi = k.on_time_completion(conn, a, ctx.as_of, ctx.start, ctx.end, s)
        items = q.action_items(conn, a, ctx.department)
        exc = k.action_exceptions(conn, a, ctx.as_of, s, ctx.department)
        mtgs = q.meetings(conn, a)
        decs = q.decisions(conn, a)
        support = k.supporting_measures(conn, a, ctx.as_of, ctx.start, ctx.end)

    with st.expander("Workflow: current state → future state", expanded=True, icon=":material/account_tree:"):
        st.html("<div class='ee-flow-label'>Current state (case study)</div>" + _flow(CURRENT, "current")
                + "<div class='ee-flow-label'>Future state (implemented in this module)</div>" + _flow(FUTURE, "future"))
        st.caption("Meetings that need discussion or a decision are kept. Status-only meetings are replaced by "
                   "asynchronous updates and the weekly unresolved-items digest (rule ACT-WEEKLY).")

    open_items = items[items.status.isin(config.OPEN_TASK_STATUSES)] if not items.empty else items
    c = st.columns(6)
    c[0].metric("Open items", len(open_items))
    c[1].metric("Overdue", support.get("overdue_items", 0))
    c[2].metric("Blocked", support.get("blocked_items", 0))
    c[3].metric("Completed in period", support.get("completed_in_period", 0))
    c[4].metric("On-time completion", kpi.display, help=kpi.formula)
    c[5].metric("Status meetings this week", support.get("status_meetings_this_week", 0), help="Case-study baseline: 5/week (CS-04)")
    ui.lineage(kpi, "mtg_kpi")

    tabs = st.tabs(["Meeting necessity", "Pre-meeting brief", "Action items", "Update progress", "New meeting",
                    "New action item", "Extract from notes", "Decision log", "Reminders & escalations", "Meeting records",
                    "History"])
    with tabs[0]:
        _necessity_tab(ctx)
    with tabs[1]:
        _brief_tab(ctx)
    tabs = tabs[2:]

    with tabs[0]:
        if items.empty:
            ui.empty("No action items recorded yet. Create a meeting or an action item to begin.")
        else:
            f = st.columns(4)
            sts = f[0].multiselect("Status", config.TASK_STATUSES, default=config.OPEN_TASK_STATUSES, key="mtg_f_status")
            owners = f[1].multiselect("Owner", sorted(items.owner.dropna().unique()), key="mtg_f_owner")
            only_od = f[2].toggle("Overdue only", key="mtg_f_od")
            only_lead = f[3].toggle("Needs leadership", key="mtg_f_lead")
            v = items.copy()
            v["overdue"] = v.status.isin(config.OPEN_TASK_STATUSES) & v.due_date.notna() & (v.due_date < pd.Timestamp(ctx.as_of))
            if sts:
                v = v[v.status.isin(sts)]
            if owners:
                v = v[v.owner.isin(owners)]
            if only_od:
                v = v[v.overdue]
            if only_lead:
                v = v[v.requires_leadership.astype(bool)]
            c1, c2 = st.columns([1.6, 1])
            with c1:
                st.dataframe(v[["action_id", "title", "owner", "priority", "status", "due_date", "overdue", "blocker",
                                "requires_leadership", "last_update_at", "meeting"]], hide_index=True, key="mtg_items", height=380,
                             column_config={"due_date": st.column_config.DateColumn("due"),
                                            "last_update_at": st.column_config.DatetimeColumn("last update", format="MMM D"),
                                            "requires_leadership": st.column_config.CheckboxColumn("leadership")})
            with c2:
                st.markdown("**Status distribution**")
                st.plotly_chart(charts.status_bars(items, ctx.as_of), key="mtg_status")
            st.caption("Overdue is calculated automatically: open status and due date before today.")

    with tabs[1]:
        if not can(a, "meetings.write"):
            st.info(f"The simulated role {a.role} can view but not update action items.")
        elif open_items.empty:
            ui.empty("No open action items.")
        else:
            labels = {r.action_id: f"{r.action_id} · {r.title} ({r.status})" for r in open_items.itertuples()}
            aid = st.selectbox("Action item", list(labels), format_func=labels.get, key="mtg_upd_sel")
            cur = open_items.set_index("action_id").loc[aid]
            with st.form("mtg_upd"):
                r1 = st.columns(4)
                status = r1[0].selectbox("Status", config.TASK_STATUSES, index=config.TASK_STATUSES.index(cur.status))
                owner = r1[1].text_input("Owner", value="" if pd.isna(cur.owner) else cur.owner)
                due = r1[2].date_input("Due date", value=None if pd.isna(cur.due_date) else cur.due_date.date())
                prio = r1[3].selectbox("Priority", config.PRIORITIES, index=config.PRIORITIES.index(cur.priority))
                blocker = st.text_input("Blocker (required if Blocked)", value="" if pd.isna(cur.blocker) else cur.blocker)
                lead = st.checkbox("Requires leadership input", value=bool(cur.requires_leadership))
                st.caption("Saving with no changes records a 'confirmed on track' check-in — the asynchronous replacement "
                           "for answering in a status meeting.")
                if st.form_submit_button("Save update", type="primary", icon=":material/check:"):
                    try:
                        with ctx.engine.begin() as conn:
                            diff = q.update_action_item(conn, a, aid, dict(status=status, owner=owner or None, due_date=due,
                                                                           priority=prio, blocker=blocker or None,
                                                                           requires_leadership=lead))
                        flash(f"{aid} updated ({', '.join(diff) or 'check-in recorded'}). KPI recalculated.")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Not saved — {e}")

    with tabs[2]:
        if not can(a, "meetings.write"):
            st.info(f"The simulated role {a.role} cannot create meetings.")
        else:
            with st.form("mtg_new", clear_on_submit=True):
                r1 = st.columns(3)
                title = r1[0].text_input("Meeting title")
                mtype = r1[1].selectbox("Meeting type", config.MEETING_TYPES, index=1)
                mdate = r1[2].date_input("Date", value=ctx.as_of)
                objective = st.text_input("Objective", placeholder="What must be decided or produced?")
                r2 = st.columns(3)
                dur = r2[0].number_input("Duration (minutes)", 5, 480, 30, step=5)
                att = r2[1].number_input("Attendees", 1, 100, 5)
                dept = r2[2].selectbox("Department", config.DEPARTMENTS, index=1)
                notes = st.text_area("Meeting notes", height=120)
                decision = st.text_input("Decision recorded (optional)")
                if mtype == "Status Update":
                    st.caption("Tip: status-only meetings are what the asynchronous update replaces.")
                if st.form_submit_button("Save meeting", type="primary"):
                    try:
                        with ctx.engine.begin() as conn:
                            mid = q.add_meeting(conn, a, dict(title=title, meeting_type=mtype, meeting_date=mdate,
                                                              objective=objective, duration_minutes=dur, attendee_count=att,
                                                              department=dept), notes)
                            if decision.strip():
                                q.add_decision(conn, a, dict(meeting_id=mid, title=decision, status="Decided",
                                                             outcome=decision, area="Meetings"))
                        flash(f"Meeting #{mid} saved. Add its action items in the next tab or extract them from notes.")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Not saved — {e}")

    with tabs[3]:
        if not can(a, "meetings.write"):
            st.info(f"The simulated role {a.role} cannot create action items.")
        else:
            with st.form("mtg_ai", clear_on_submit=True):
                r1 = st.columns([2, 1, 1])
                title = r1[0].text_input("Action item")
                owner = r1[1].text_input("Owner")
                due = r1[2].date_input("Due date", value=None)
                r2 = st.columns(4)
                prio = r2[0].selectbox("Priority", config.PRIORITIES, index=1)
                mt = r2[1].selectbox("Meeting", [None] + list(mtgs.meeting_id),
                                     format_func=lambda x: "— none —" if x is None else
                                     f"#{x} {mtgs.set_index('meeting_id').loc[x, 'title']}")
                dept = r2[2].selectbox("Department", config.DEPARTMENTS, index=1)
                lead = r2[3].checkbox("Requires leadership")
                if st.form_submit_button("Validate and save", type="primary"):
                    try:
                        with ctx.engine.begin() as conn:
                            aid = q.add_action_item(conn, a, dict(title=title, owner=owner, due_date=due, priority=prio,
                                                                  meeting_id=mt, department=dept, requires_leadership=lead))
                        warn = [] if owner and due else ["missing owner" if not owner else "", "missing due date" if not due else ""]
                        flash(f"{aid} saved." + (f" Flagged: {', '.join(x for x in warn if x)}." if any(warn) else ""),
                              "warning" if any(warn) else "success")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Not saved — {e}")

    with tabs[4]:
        st.markdown("Paste unstructured notes. The rule-based extractor **proposes** action items and decisions; "
                    "nothing is saved until you approve it.")
        st.caption("Recognized patterns: 'Action:', 'TODO:', '[ ]', '@owner', 'Name will …', 'owner: …', due phrases such as "
                   "'by Friday', 'next week', '2026-12-10', '12/10'. No external AI service is used.")
        notes = st.text_area("Meeting notes", value=ne.SAMPLE_NOTES, height=180, key="mtg_notes")
        if st.button("Extract proposed items", icon=":material/auto_awesome:", key="mtg_extract"):
            props, decisions = ne.extract(notes, ctx.as_of)
            st.session_state["mtg_props"] = props
            st.session_state["mtg_decs"] = decisions
        props = st.session_state.get("mtg_props")
        if props is not None:
            if props.empty:
                ui.empty("No action items recognized. Try 'Action: <task> @owner by <date>'.")
            else:
                st.markdown(f"**{len(props)} proposed action item(s) — review, edit and approve**")
                edited = st.data_editor(props, hide_index=True, key="mtg_editor", num_rows="fixed",
                                        column_config={
                                            "approve": st.column_config.CheckboxColumn("approve", default=True),
                                            "due_date": st.column_config.DateColumn("due date"),
                                            "priority": st.column_config.SelectboxColumn("priority", options=config.PRIORITIES),
                                            "status": st.column_config.SelectboxColumn("status", options=config.TASK_STATUSES[:3]),
                                            "confidence": st.column_config.TextColumn("confidence", disabled=True),
                                            "source_text": st.column_config.TextColumn("source text", disabled=True)})
            decs_ = st.session_state.get("mtg_decs") or []
            if decs_:
                st.markdown("**Proposed decisions:** " + "; ".join(decs_))
            if can(a, "meetings.write") and not props.empty:
                if st.button("Save approved items", type="primary", key="mtg_save_props", icon=":material/task_alt:"):
                    chosen = edited[edited["approve"].astype(bool)]
                    try:
                        with ctx.engine.begin() as conn:
                            ids = [q.add_action_item(conn, a, dict(title=r.title, owner=r.owner if isinstance(r.owner, str) and r.owner else None,
                                                                   due_date=r.due_date, priority=r.priority, status=r.status,
                                                                   blocker=r.blocker if isinstance(r.blocker, str) else None,
                                                                   requires_leadership=bool(r.requires_leadership),
                                                                   department="Operations",
                                                                   description=f"Extracted from notes: {r.source_text}"))
                                   for r in chosen.itertuples()]
                            for dtext in decs_:
                                q.add_decision(conn, a, dict(title=dtext, status="Decided", outcome=dtext, area="Meetings"))
                        st.session_state.pop("mtg_props", None)
                        st.session_state.pop("mtg_decs", None)
                        flash(f"Saved {len(ids)} approved action item(s) and {len(decs_)} decision(s).")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Nothing saved — {e}")
            elif not can(a, "meetings.write"):
                st.info("Your simulated role can extract proposals but not save them.")

    with tabs[5]:
        search = st.text_input("Search decisions", key="mtg_dec_search", placeholder="e.g. vendor, intake, meeting")
        dv = decs
        if search and not decs.empty:
            mask = decs.title.str.contains(search, case=False, na=False) | decs.outcome.fillna("").str.contains(search, case=False) \
                | decs.description.fillna("").str.contains(search, case=False)
            dv = decs[mask]
        st.dataframe(dv, hide_index=True, key="mtg_decs_tbl", column_config={
            "due_date": st.column_config.DateColumn("due"), "decided_date": st.column_config.DateColumn("decided"),
            "created_at": None})
        pending = decs[decs.status == "Pending"] if not decs.empty else decs
        c1, c2 = st.columns(2)
        if can(a, "meetings.write"):
            with c1, st.form("mtg_dec_new", clear_on_submit=True):
                st.markdown("**Log a pending decision**")
                t = st.text_input("Decision needed")
                area = st.selectbox("Area", ["Finance", "Recruitment", "Meetings", "Administration", "Governance"])
                due = st.date_input("Decide by", value=None)
                if st.form_submit_button("Add to decision queue"):
                    try:
                        with ctx.engine.begin() as conn:
                            q.add_decision(conn, a, dict(title=t, area=area, due_date=due, status="Pending"))
                        flash("Decision added to the leadership queue.")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
        if can(a, "executive") and can(a, "meetings.write") and not pending.empty:
            with c2, st.form("mtg_dec_decide"):
                st.markdown("**Record a decision outcome**")
                did = st.selectbox("Pending decision", pending.decision_id,
                                   format_func=lambda x: pending.set_index("decision_id").loc[x, "title"])
                outcome = st.text_input("Outcome")
                status = st.selectbox("Result", ["Decided", "Deferred"])
                if st.form_submit_button("Record outcome", type="primary"):
                    try:
                        with ctx.engine.begin() as conn:
                            q.record_decision(conn, a, int(did), outcome, status)
                        flash("Decision recorded and removed from the leadership queue.")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))

    with tabs[6]:
        st.caption(f"Reminder rules: due within {s['actions.upcoming_days']} days · overdue · blocked · missing owner/deadline · "
                   f"no update for {s['actions.stale_days']} days · weekly unresolved digest · leadership queue.")
        ui.exception_table(exc, "mtg_exc")
        if can(a, "automation.run"):
            if st.button("Run meeting & action-item automations now", icon=":material/play_arrow:", key="mtg_run"):
                summ = run_automations(ctx.engine, ctx.as_of, ["ACT-UPCOMING", "ACT-OVERDUE", "ACT-BLOCKED", "ACT-MISSING",
                                                               "ACT-STALE", "ACT-WEEKLY", "LEAD-QUEUE"], "manual", a)
                flash(f"Automation run {summ.run_group}: {summ.created} new notification(s), "
                      f"{summ.suppressed} duplicate(s) suppressed, {summ.failed} failed. See the Automation & Workflow Center outbox.")
                st.rerun()
        else:
            st.caption("Running automations requires the Operations Coordinator, Director or Administrator role.")

    with tabs[7]:
        if mtgs.empty:
            ui.empty("No meetings recorded.")
        else:
            st.dataframe(mtgs, hide_index=True, key="mtg_list", column_config={
                "meeting_date": st.column_config.DateColumn("date"),
                "requires_discussion": st.column_config.CheckboxColumn("needs discussion")})
            ui.download_df(mtgs, f"meeting_records_{ctx.as_of}.csv", "Export meeting records (CSV)", key="mtg_dl")
            with ctx.engine.connect() as conn:
                notes_df = q.meeting_notes(conn, a)
            ui.download_df(notes_df, f"meeting_notes_{ctx.as_of}.csv", "Export meeting notes (CSV)", key="mtg_dl_notes")

    with tabs[8]:
        with ctx.engine.connect() as conn:
            hist = q.action_history(conn, a)
        st.caption("Every status, owner and date change is kept, so progress can be reviewed without a meeting.")
        st.dataframe(hist.head(300), hide_index=True, key="mtg_hist", height=320)


def _necessity_tab(ctx) -> None:
    import plotly.graph_objects as go

    from modules import charts

    with ctx.engine.connect() as conn:
        ser = mi.series(conn, ctx.actor, ctx.as_of)
    if ser.empty:
        ui.empty("No meetings recorded in the last four weeks.")
        return
    rep = mi.replaceable_summary(ser)
    c = st.columns(3)
    c[0].metric("Status meetings that could go async", f"{rep['meetings_per_week']:.1f} / week",
                help="Case-study baseline: 5 status meetings per week (CS-04).")
    c[1].metric("Person-hours in those meetings", f"{rep['person_hours_per_week']:.1f} / week",
                help="Duration × attendees, from meeting records.")
    c[2].metric("Meeting series reviewed", len(ser))
    st.caption("Rules: a status-update meeting with no decisions recorded → replace with asynchronous updates; "
               "≥ 0.5 decisions per meeting or a decision review → keep; otherwise shorten or merge. Evidence is from the "
               "last 4 weeks of records" + (" (synthetic in demo mode)." if ctx.is_demo else "."))
    color = {"Replace with async update": config.STATUS_COLORS["warning"], "Keep — decision forum": config.STATUS_COLORS["good"],
             "Shorten or merge": config.STATUS_COLORS["neutral"]}
    sr = ser.sort_values("person_hours_per_week")
    fig = go.Figure(go.Bar(x=sr.person_hours_per_week, y=sr.title, orientation="h",
                           marker=dict(color=[color[v] for v in sr.verdict], cornerradius=4),
                           text=[f"{v} · {h:.1f} ph/wk" for v, h in zip(sr.verdict, sr.person_hours_per_week)],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:.1f} person-hours/week<extra></extra>"))
    fig = charts._layout(fig, max(240, 42 * len(sr) + 40), legend=False)
    fig.update_xaxes(title="person-hours per week", showgrid=True, gridcolor="rgba(138,148,166,0.18)")
    st.plotly_chart(fig, key="mtg_nec_chart")
    st.dataframe(ser, hide_index=True, key="mtg_nec_tbl", column_config={
        "per_week": st.column_config.NumberColumn("per week", format="%.1f"),
        "avg_minutes": st.column_config.NumberColumn("avg minutes", format="%.0f"),
        "avg_attendees": st.column_config.NumberColumn("avg attendees", format="%.1f"),
        "person_hours_per_week": st.column_config.NumberColumn("person-hours / week", format="%.1f"),
        "decisions_per_meeting": st.column_config.NumberColumn("decisions / meeting", format="%.2f")})


def _brief_tab(ctx) -> None:
    from services.authentication import can

    with ctx.engine.connect() as conn:
        ser = mi.series(conn, ctx.actor, ctx.as_of)
    if ser.empty:
        ui.empty("No recurring meetings recorded.")
        return
    title = st.selectbox("Meeting", ser.title, key="mtg_brief_sel")
    with ctx.engine.connect() as conn:
        b = mi.pre_meeting_brief(conn, ctx.actor, title, ctx.as_of)
    (st.success if b["can_skip"] else st.info)(b["recommendation"])
    c = st.columns(4)
    c[0].metric("Open items", len(b["open_items"]))
    c[1].metric("Blocked", len(b["blocked"]))
    c[2].metric("Awaiting decision", len(b["pending_decisions"]))
    c[3].metric("No update since last meeting", len(b["no_update"]))
    st.markdown("**Agenda — exceptions only**")
    st.markdown("\n".join(f"- {x}" for x in b["agenda"]) or "- Nothing needs live discussion.")
    if not b["open_items"].empty:
        st.dataframe(b["open_items"][["action_id", "title", "owner", "status", "due_date", "overdue", "checked_in"]],
                     hide_index=True, key="mtg_brief_tbl", column_config={"due_date": st.column_config.DateColumn("due")})
    d1, d2 = st.columns(2)
    d1.download_button("Download brief", mi.brief_markdown(b).encode(), f"pre_meeting_brief_{ctx.as_of}.md",
                       mime="text/markdown", key="mtg_brief_dl", icon=":material/download:")
    if can(ctx.actor, "meetings.write") and not b["no_update"].empty:
        if d2.button(f"Request async updates from {b['no_update'].owner.fillna('unassigned').nunique()} owner(s)",
                     key="mtg_req_upd", icon=":material/send:"):
            created, suppressed = mi.request_updates(ctx.engine, ctx.actor, title, ctx.as_of)
            flash(f"{created} update request(s) added to the outbox; {suppressed} already sent today.")
            st.rerun()
