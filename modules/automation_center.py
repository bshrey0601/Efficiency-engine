"""Module 9 — Automation & Workflow Center."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from database import queries as q
from modules import ui
from modules.shell import context, flash
from services import config
from services.automation import run_automations, scheduler_status
from services.notifications import acknowledge, delivery_status

CRON = """# Run every weekday at 07:00 (server time) — example crontab entry
0 7 * * 1-5  cd /path/to/efficiency-engine && .venv/bin/python scripts/run_automations.py --mode demo >> logs/automation.log 2>&1"""


def render() -> None:
    ctx = context()
    ui.page_header("Automation & Workflow Center",
                   "Rules that watch the records so people don't have to — with logs, retries and duplicate prevention.", ctx)
    if not ui.guard(ctx, "automation"):
        return
    sched = scheduler_status(ctx.engine)
    deliv = delivery_status()
    c1, c2 = st.columns(2)
    with c1:
        (st.success if sched["configured"] else st.warning)(f"**Scheduler:** {sched['message']}", icon=":material/schedule:")
    with c2:
        st.info(f"**Notification delivery:** {deliv['message']}", icon=":material/outbox:")

    with ctx.engine.connect() as conn:
        rules = q.automation_rules(conn)
        runs = q.automation_runs(conn)
        outbox = q.notifications(conn)

    st.markdown("#### Run automations")
    r = st.columns([2, 1])
    picked = r[0].multiselect("Rules (leave empty to run all enabled rules)", rules.rule_id,
                              format_func=lambda x: f"{x} · {rules.set_index('rule_id').loc[x, 'name']}", key="au_pick")
    r[1].write("")
    if r[1].button("Run Automation Now", type="primary", icon=":material/play_arrow:", key="au_run", width="stretch"):
        with st.spinner("Evaluating rules…"):
            summ = run_automations(ctx.engine, ctx.as_of, picked or None, "manual", ctx.actor)
        flash(f"Run {summ.run_group}: {len(summ.results)} rule(s) · {summ.created} new notification(s) · "
              f"{summ.suppressed} duplicate(s) suppressed · {summ.failed} failed.",
              "warning" if summ.failed else "success")
        st.rerun()
    st.caption("Running twice creates no duplicate reminders: each notification has a deterministic key "
               "(rule | record | exception | episode date). New reminders appear only when the situation changes.")

    st.markdown("#### Rules")
    show = rules.copy()
    show["next_scheduled_run"] = "Set by external scheduler" if sched["configured"] else "Not scheduled"
    st.dataframe(show[["rule_id", "name", "module", "purpose", "trigger_condition", "frequency", "last_run_at", "last_status",
                       "last_records", "last_new_notifications", "last_error", "next_scheduled_run"]],
                 hide_index=True, key="au_rules", height=360,
                 column_config={"last_run_at": st.column_config.DatetimeColumn("last run", format="MMM D HH:mm"),
                                "frequency": st.column_config.TextColumn("intended frequency")})

    t1, t2, t3 = st.tabs([f"Notification outbox ({int((outbox.status == 'Pending').sum()) if not outbox.empty else 0} pending)",
                          "Execution log", "Schedule it"])
    with t1:
        if outbox.empty:
            ui.empty("The outbox is empty. Click 'Run Automation Now' to evaluate the rules.")
        else:
            f = st.columns(3)
            sts = f[0].multiselect("Status", config.NOTIFICATION_STATUSES, default=["Pending"], key="au_f_status")
            sev = f[1].multiselect("Severity", sorted(outbox.severity.unique()), key="au_f_sev")
            rec = f[2].multiselect("Recipient", sorted(outbox.recipient.dropna().unique()), key="au_f_rec")
            v = outbox
            if sts:
                v = v[v.status.isin(sts)]
            if sev:
                v = v[v.severity.isin(sev)]
            if rec:
                v = v[v.recipient.isin(rec)]
            v = v[["notification_id", "status", "severity", "recipient", "subject", "rule_id", "entity_id", "created_at", "body"]].copy()
            v.insert(0, "select", False)
            edited = st.data_editor(v, hide_index=True, key="au_outbox", height=360, disabled=[c for c in v.columns if c != "select"],
                                    column_config={"select": st.column_config.CheckboxColumn("ack"),
                                                   "created_at": st.column_config.DatetimeColumn("created", format="MMM D HH:mm")})
            ids = edited.loc[edited.select.astype(bool), "notification_id"].tolist()
            if st.button(f"Acknowledge selected ({len(ids)})", disabled=not ids, key="au_ack", icon=":material/done_all:"):
                with ctx.engine.begin() as conn:
                    n = acknowledge(conn, ctx.actor, ids)
                flash(f"{n} notification(s) acknowledged.")
                st.rerun()
            st.caption("Demonstration mode writes to this local outbox only — no email or Teams message is sent. "
                       "Statuses: Pending → Sent / Failed (when an approved channel exists) → Acknowledged.")
    with t2:
        if runs.empty:
            ui.empty("No automation runs yet.")
        else:
            groups = runs.groupby("run_group").agg(started=("started_at", "min"), triggered_by=("triggered_by", "first"),
                                                     rules=("rule_id", "count"), created=("notifications_created", "sum"),
                                                     suppressed=("duplicates_suppressed", "sum"),
                                                     failed=("status", lambda s: int((s == "Failed").sum()))).reset_index()
            st.dataframe(groups.sort_values("started", ascending=False), hide_index=True, key="au_groups")
            with st.expander("Per-rule execution detail"):
                st.dataframe(runs, hide_index=True, key="au_runs")
    with t3:
        st.markdown("Streamlit does not provide reliable background scheduling. Run the standalone runner from an "
                    "approved external scheduler:")
        st.code("python scripts/run_automations.py --mode demo            # all enabled rules\n"
                "python scripts/run_automations.py --mode factual --rules ACT-OVERDUE ACT-WEEKLY", language="bash")
        st.code(CRON, language="bash")
        st.markdown("- **Windows Task Scheduler**, a **cloud scheduler**, or **Power Automate** (scheduled cloud flow "
                    "with a Recurrence trigger — EXT-13) can call the same script or an approved endpoint.\n"
                    "- Runs started by the script are recorded with `triggered_by = scheduler`; only then does this page "
                    "report a scheduler as active.\n- GitHub Actions is used for tests/CI only, not as a production "
                    "scheduler for confidential data.")
