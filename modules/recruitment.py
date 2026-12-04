"""Module 3 — Recruitment Intelligence (replaces unlinked candidate spreadsheets)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from database import queries as q
from modules import charts, ui
from modules.shell import context, flash
from services import config, kpi_engine as k
from services.authentication import can


def _save(ctx, fn, *args, ok: str) -> None:
    try:
        with ctx.engine.begin() as conn:
            fn(conn, ctx.actor, *args)
        flash(ok)
        st.rerun()
    except ValueError as e:
        st.error(f"Not saved — please fix: {e}")


def render() -> None:
    ctx = context()
    ui.page_header("Recruitment Intelligence",
                   "Requisitions, candidates and hiring stages in one linked record — with a dated next action for each.", ctx)
    if not ui.guard(ctx, "recruitment"):
        return
    a, s = ctx.actor, ctx.settings
    with ctx.engine.connect() as conn:
        kpi = k.hiring_exception_rate(conn, a, ctx.as_of, s)
        reqs = q.requisitions(conn, a)
        apps = q.applications(conn, a)
        cands = q.candidates(conn, a)
        exc = k.recruitment_exceptions(conn, a, ctx.as_of, s)
        hist = q.stage_history(conn, a)
    open_reqs = reqs[reqs.status == "Open"]
    active = apps[apps.status == "Active"] if not apps.empty else apps
    awaiting = active[active.decision_required.astype(bool)] if not active.empty else active
    upcoming = exc[exc.exception == "Upcoming interview"] if not exc.empty else exc

    c = st.columns(5)
    c[0].metric("Open roles", len(open_reqs), help="Case-study fact: three roles open (CS-03)." if not ctx.is_demo else None)
    c[1].metric("Active candidates", len(active))
    c[2].metric("Awaiting decision", len(awaiting))
    c[3].metric("Upcoming interviews", len(upcoming), help=f"Next {s['recruitment.interview_window_days']} days")
    c[4].metric("Hiring exception rate", kpi.display, help=kpi.formula)
    ui.lineage(kpi, "rec_kpi")
    if not ctx.is_demo:
        st.caption("The case study names three candidates but does not say which role each applied for, so they are not "
                   "linked to requisitions here. Candidate names are withheld; anonymized IDs are used.")

    c1, c2 = st.columns([1, 1.3])
    with c1:
        st.markdown("**Recruitment funnel (active candidates)**")
        if active.empty:
            ui.empty("No candidates are linked to requisitions yet.")
        else:
            st.plotly_chart(charts.funnel(apps, config.ACTIVE_STAGES), key="rec_funnel")
    with c2:
        st.markdown("**Pipeline**")
        if apps.empty:
            ui.empty(config.UNAVAILABLE_MSG)
        else:
            pipe = apps.copy()
            pipe["days_since_update"] = (pd.Timestamp(ctx.as_of) - pipe.last_updated.dt.normalize()).dt.days
            st.dataframe(pipe[["candidate_id", "candidate", "req_id", "role", "stage", "status", "recruitment_owner",
                               "next_action", "next_action_due", "interview_date", "decision_deadline", "days_since_update"]],
                         hide_index=True, key="rec_pipe", height=330,
                         column_config={c_: st.column_config.DateColumn(c_.replace("_", " ")) for c_ in
                                        ("next_action_due", "interview_date", "decision_deadline")})
    st.caption("Stages are proposed workflow stages, not verified company hiring policy. The system does not rank "
               "candidates or make hiring decisions.")

    tabs = st.tabs(["Exceptions", "Requisitions", "Update candidate stage", "Add candidate", "Stage history"])
    with tabs[0]:
        ui.exception_table(exc, "rec_exc")
    with tabs[1]:
        st.dataframe(reqs, hide_index=True, key="rec_reqs", column_config={
            c_: st.column_config.DateColumn(c_.replace("_", " ")) for c_ in ("opened_date", "target_fill_date", "next_action_due", "closed_date")})
        if can(a, "recruitment.write"):
            c1, c2 = st.columns(2)
            with c1, st.form("rec_req_add", clear_on_submit=True):
                st.markdown("**Add requisition**")
                title = st.text_input("Role title")
                dept = st.selectbox("Department", config.DEPARTMENTS)
                owner = st.text_input("Recruitment owner")
                nxt = st.text_input("Next action")
                due = st.date_input("Next action due", value=None)
                if st.form_submit_button("Save requisition", type="primary"):
                    _save(ctx, q.add_requisition, dict(title=title, department=dept, recruitment_owner=owner,
                                                       next_action=nxt, next_action_due=due, status="Open"),
                          ok="Requisition saved. Open-role count updated.")
            with c2:
                st.markdown("**Update or close requisition**")
                rid = st.selectbox("Requisition", reqs.req_id if not reqs.empty else [], key="rec_req_sel")
                cur = reqs.set_index("req_id").loc[rid] if rid else None
            with c2, st.form("rec_req_upd"):
                status = st.selectbox("Status", config.REQUISITION_STATUSES,
                                      index=config.REQUISITION_STATUSES.index(cur.status) if cur is not None else 0)
                owner2 = st.text_input("Recruitment owner", value="" if cur is None or pd.isna(cur.recruitment_owner) else cur.recruitment_owner)
                nxt2 = st.text_input("Next action", value="" if cur is None or pd.isna(cur.next_action) else cur.next_action)
                due2 = st.date_input("Next action due", value=None if cur is None or pd.isna(cur.next_action_due) else cur.next_action_due.date())
                if st.form_submit_button("Update requisition", type="primary") and rid:
                    if status in ("Filled", "Closed"):
                        _save(ctx, q.close_requisition, rid, status, ok=f"{rid} closed as {status}. Open-role count updated.")
                    else:
                        _save(ctx, q.update_requisition, rid, dict(status=status, recruitment_owner=owner2 or None,
                                                                   next_action=nxt2 or None, next_action_due=due2),
                              ok=f"{rid} updated.")
    with tabs[2]:
        if not can(a, "recruitment.write"):
            st.info(f"The simulated role {a.role} cannot update hiring stages.")
        elif apps.empty:
            ui.empty("Associate a candidate with a requisition first (Add candidate tab).")
        else:
            labels = {r.application_id: f"{r.candidate_id} · {r.role} ({r.stage})" for r in apps.itertuples()}
            app_id = st.selectbox("Candidate application", list(labels), format_func=labels.get, key="rec_app_sel")
            cur = apps.set_index("application_id").loc[app_id]
            with st.form("rec_stage"):
                r1 = st.columns(3)
                stage = r1[0].selectbox("Stage", config.HIRING_STAGES, index=config.HIRING_STAGES.index(cur.stage))
                owner = r1[1].text_input("Recruitment owner", value="" if pd.isna(cur.recruitment_owner) else cur.recruitment_owner)
                nxt = r1[2].text_input("Next action", value="" if pd.isna(cur.next_action) else cur.next_action)
                r2 = st.columns(4)
                due = r2[0].date_input("Next action due", value=None if pd.isna(cur.next_action_due) else cur.next_action_due.date())
                iv = r2[1].date_input("Interview date", value=None if pd.isna(cur.interview_date) else cur.interview_date.date())
                dl = r2[2].date_input("Decision deadline", value=None if pd.isna(cur.decision_deadline) else cur.decision_deadline.date())
                dr = r2[3].checkbox("Leadership decision required", value=bool(cur.decision_required))
                note = st.text_input("Note for stage history")
                if st.form_submit_button("Save update", type="primary"):
                    if nxt and due is None:
                        st.error("Add a due date for the next action.")
                    elif dr and dl is None:
                        st.error("Add a decision deadline when a decision is required.")
                    else:
                        _save(ctx, q.update_application, int(app_id),
                              dict(stage=stage, recruitment_owner=owner or None, next_action=nxt or None, next_action_due=due,
                                   interview_date=iv, decision_deadline=dl, decision_required=dr), note or None,
                              ok="Candidate updated. Funnel, KPI and stage history refreshed.")
    with tabs[3]:
        if not can(a, "recruitment.write"):
            st.info(f"The simulated role {a.role} cannot add candidates.")
        else:
            c1, c2 = st.columns(2)
            with c1, st.form("rec_cand", clear_on_submit=True):
                st.markdown("**New candidate**")
                st.caption("Use an anonymized label in shared or public environments. No sensitive attributes are collected.")
                label = st.text_input("Candidate label", placeholder="e.g. Candidate 010")
                if st.form_submit_button("Add candidate", type="primary"):
                    _save(ctx, q.add_candidate, label, ok="Candidate added.")
            with c2, st.form("rec_assoc", clear_on_submit=True):
                st.markdown("**Associate candidate with requisition**")
                cid = st.selectbox("Candidate", cands.candidate_id if not cands.empty else [],
                                   format_func=lambda x: f"{x} · {cands.set_index('candidate_id').loc[x, 'display_label']}")
                rid = st.selectbox("Requisition", open_reqs.req_id if not open_reqs.empty else [])
                stage = st.selectbox("Starting stage", config.ACTIVE_STAGES)
                owner = st.text_input("Recruitment owner")
                nxt = st.text_input("Next action")
                due = st.date_input("Next action due", value=None)
                if st.form_submit_button("Associate", type="primary") and cid and rid:
                    _save(ctx, q.add_application, dict(candidate_id=cid, req_id=rid, stage=stage, recruitment_owner=owner,
                                                       next_action=nxt, next_action_due=due),
                          ok=f"{cid} linked to {rid}.")
            st.dataframe(cands, hide_index=True, key="rec_cands")
    with tabs[4]:
        if hist.empty:
            ui.empty("No stage changes recorded yet.")
        else:
            st.dataframe(hist, hide_index=True, key="rec_hist", height=320)
