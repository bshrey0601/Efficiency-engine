"""Module 5 — Administrative Self-Service (vendor setup, billing status, system access)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from database import queries as q
from modules import charts, ui
from modules.shell import context, flash
from services import config
from services.authentication import can

FORM_HELP = {
    "Vendor Setup": ("Vendor legal name, services, cost center, contact and target start date",
                     "e.g. Set up 'Example Research Ltd.' for market data, cost center Operations, start Jan 5"),
    "Billing Status": ("Invoice reference, vendor, amount and what you need to know",
                       "e.g. Has invoice INV-123 from Example Vendor ($4,200, Nov 12) been paid?"),
    "System Access": ("System, access level, business justification and approving manager",
                      "e.g. Read access to the portfolio reporting workspace for quarterly analysis; approver: J. Smith"),
    "Other": ("Describe the request", ""),
}


def render() -> None:
    ctx = context()
    ui.page_header("Administrative Self-Service",
                   "Answers and standardized request forms for the three topics behind 60% of administrative inquiries "
                   "[Case-study fact CS-05].", ctx)
    if not ui.guard(ctx, "self_service"):
        return
    a = ctx.actor
    tabs = st.tabs(["Knowledge center", "Submit a request", "Track a request", "Request queue", "Feedback"])

    with tabs[0]:
        c1, c2 = st.columns([2, 1])
        search = c1.text_input("Search procedures, FAQs and templates", key="kb_search",
                               placeholder="e.g. vendor, invoice, access", icon=":material/search:")
        cat = c2.selectbox("Category", ["All"] + config.ADMIN_CATEGORIES, key="kb_cat")
        with ctx.engine.connect() as conn:
            arts = q.knowledge(conn, search or None, None if cat == "All" else cat)
        st.html(f"<div class='ee-banner ee-banner--future'><b>No official internal procedures were supplied.</b> "
                f"FAQ answers state: “{config.PROCEDURE_MISSING}” Templates are labelled “{config.PROPOSED_TEMPLATE_LABEL}”</div>")
        if arts.empty:
            ui.empty("No articles match your search. Submit an 'Other' request and the gap will be reviewed.")
        for r in arts.itertuples():
            icon = ":material/help:" if r.article_type == "FAQ" else ":material/checklist:"
            with st.expander(f"{r.category} · {r.title}", icon=icon):
                st.markdown(r.body)
                st.caption(f"Type: {r.article_type} · Status: {r.approval_status} · Process owner: {r.process_owner} · "
                           f"Revised {pd.Timestamp(r.revision_date):%b %d, %Y} · Source link: {r.source_link} · Source ID {r.source_id}")
                st.caption(f"Escalation: {r.escalation_path}")

    with tabs[1]:
        cat = st.segmented_control("Request type", config.ADMIN_CATEGORIES, default="Vendor Setup", key="adm_form_cat")
        cat = cat or "Vendor Setup"
        need, example = FORM_HELP[cat]
        with st.form("adm_submit", clear_on_submit=True):
            st.caption(f"Include: {need}.")
            title = st.text_input("Short title", placeholder=example[:80] if example else "")
            details = st.text_area("Details", placeholder=example, height=110)
            requester = st.text_input("Your name", value=a.name)
            if st.form_submit_button("Submit request", type="primary", icon=":material/send:"):
                try:
                    with ctx.engine.begin() as conn:
                        rid = q.submit_admin_request(conn, a, dict(category=cat, title=title, details=details, requester=requester))
                    st.session_state["adm_last_id"] = rid
                    flash(f"Request submitted. Tracking ID **{rid}** — keep it to check status yourself.")
                    st.rerun()
                except ValueError as e:
                    st.error(f"Not submitted — {e}")
        st.caption("Each request receives a unique tracking ID, category, assigned owner (from the routing table in "
                   "Settings), timestamp, status, required next action and a resolution history.")

    with tabs[2]:
        rid = st.text_input("Tracking ID", value=st.session_state.get("adm_last_id", ""), key="adm_track_id",
                            placeholder="ADM-YYYYMMDD-###")
        if rid:
            with ctx.engine.connect() as conn:
                row, hist = q.admin_request(conn, a, rid)
            if row is None:
                st.warning("No request found with that tracking ID.")
            else:
                c = st.columns(4)
                c[0].metric("Status", row["status"])
                c[1].metric("Category", row["category"])
                c[2].metric("Assigned owner", row["assigned_owner"].split(" (")[0])
                c[3].metric("Submitted", pd.Timestamp(row["submitted_at"]).strftime("%b %d, %H:%M"))
                st.markdown(f"**{row['title']}**  \n{row['details'] or ''}")
                st.markdown(f"**Required next action:** {row['next_action'] or '— none (resolved)'}")
                st.markdown("**Resolution history**")
                st.dataframe(hist, hide_index=True, key="adm_hist")

    with tabs[3]:
        if not (can(a, "admin.queue") or can(a, "executive")):
            st.info(f"The simulated role {a.role} can submit and track requests but not work the queue.")
        else:
            with ctx.engine.connect() as conn:
                reqs = q.admin_requests(conn, a)
            if reqs.empty:
                ui.empty("No administrative requests recorded.")
            else:
                c1, c2 = st.columns([1, 1.6])
                with c1:
                    st.markdown("**Requests by category**")
                    st.plotly_chart(charts.bar_counts(reqs.category.value_counts()), key="adm_cat")
                    share = reqs.category.isin(config.ADMIN_CATEGORIES[:3]).mean() * 100
                    st.caption(f"{share:.0f}% of recorded requests are in the three standardized categories "
                               "(case-study figure: 60%).")
                with c2:
                    sts = st.multiselect("Status", config.ADMIN_STATUSES, default=["Submitted", "In Review", "Waiting on Requester"],
                                         key="adm_q_status")
                    v = reqs[reqs.status.isin(sts)] if sts else reqs
                    st.dataframe(v[["request_id", "category", "title", "requester", "assigned_owner", "status", "next_action", "submitted_at"]],
                                 hide_index=True, key="adm_queue", height=300,
                                 column_config={"submitted_at": st.column_config.DatetimeColumn("submitted", format="MMM D HH:mm")})
                if can(a, "admin.queue"):
                    open_ids = reqs[~reqs.status.isin(["Resolved", "Closed"])].request_id
                    if not open_ids.empty:
                        with st.form("adm_update"):
                            st.markdown("**Update a request**")
                            r1 = st.columns([1.2, 1, 2])
                            rid = r1[0].selectbox("Request", open_ids)
                            status = r1[1].selectbox("New status", config.ADMIN_STATUSES[1:])
                            nxt = r1[2].text_input("Next action (if not resolved)")
                            note = st.text_input("Resolution note (required)")
                            if st.form_submit_button("Save update", type="primary"):
                                try:
                                    with ctx.engine.begin() as conn:
                                        q.update_admin_request(conn, a, rid, status, note, nxt)
                                    flash(f"{rid} → {status}. History updated.")
                                    st.rerun()
                                except ValueError as e:
                                    st.error(str(e))

    with tabs[4]:
        st.markdown("Couldn't find an answer, or is an article wrong? Feedback becomes an **Other** request so the "
                    "knowledge center improves over time.")
        with st.form("adm_feedback", clear_on_submit=True):
            topic = st.selectbox("Topic", config.ADMIN_CATEGORIES)
            msg = st.text_area("Feedback or missing question")
            helpful = st.radio("Was the knowledge center helpful?", ["Yes", "Partly", "No"], horizontal=True)
            if st.form_submit_button("Send feedback"):
                try:
                    with ctx.engine.begin() as conn:
                        rid = q.submit_admin_request(conn, a, dict(category="Other", title=f"Knowledge feedback: {topic}",
                                                                   details=f"Helpful: {helpful}. {msg}", requester=a.name))
                    flash(f"Thanks — feedback logged as {rid}.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
