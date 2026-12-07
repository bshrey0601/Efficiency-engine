"""Automation rules engine.

``run_automations`` evaluates every enabled rule, converts exceptions into
notification drafts and writes them to the outbox. Properties:

* **Idempotent** — each notification has a deterministic ``dedupe_key``
  (rule | entity | exception | episode date). Re-running never duplicates a
  reminder; a new reminder only appears when the situation changes (e.g. a new
  due date), or once per ISO week for digests.
* **Isolated** — each rule runs in its own transaction; one failing rule is
  logged as Failed and the others still run.
* **Retry-safe** — transient database errors (e.g. a locked SQLite file) are
  retried with back-off; every attempt count is recorded in ``automation_runs``.

Streamlit does not provide reliable background scheduling. Schedule
``scripts/run_automations.py`` with cron, Windows Task Scheduler, a cloud
scheduler or an approved enterprise automation platform.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Engine, insert, select
from sqlalchemy.exc import OperationalError

from database import models as m
from database import queries as q
from services import config, kpi_engine as k
from services.authentication import SYSTEM, Actor
from services.notifications import Draft, insert_notification

ESCALATION_RECIPIENT = "Director of Operations"
TRIAGE_RECIPIENT = "Operations Coordinator"


@dataclass
class RuleResult:
    rule_id: str
    status: str
    records_processed: int = 0
    created: int = 0
    suppressed: int = 0
    attempts: int = 1
    error: str | None = None


@dataclass
class RunSummary:
    run_group: str
    triggered_by: str
    as_of: date
    results: list[RuleResult] = field(default_factory=list)

    @property
    def created(self) -> int:
        return sum(r.created for r in self.results)

    @property
    def suppressed(self) -> int:
        return sum(r.suppressed for r in self.results)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == "Failed")


def _key(*parts) -> str:
    return "|".join("" if p is None or (isinstance(p, float) and pd.isna(p)) else str(p) for p in parts)


def _drafts_from_exceptions(df: pd.DataFrame, rule_id: str, escalate: bool = False,
                            suppressed: set[str] | None = None) -> list[Draft]:
    out = []
    if df.empty:
        return out
    suppressed = suppressed or set()
    owner_first = {"ACT-UPCOMING", "ACT-STALE", "ACT-OVERDUE", "REC-INTERVIEW", "REC-FOLLOWUP"}
    for _, e in df[df.rule_id == rule_id].iterrows():
        has_owner = isinstance(e.owner, str) and bool(e.owner.strip())
        if rule_id in owner_first and has_owner:
            recipient = e.owner  # remind the accountable owner first
        elif escalate or e.severity in ("critical", "decision"):
            recipient = ESCALATION_RECIPIENT
        else:
            recipient = e.owner if has_owner else TRIAGE_RECIPIENT
        episode = e.date if e.date is not None and not pd.isna(e.date) else "none"
        key = _key(rule_id, e.entity_type, e.entity_id, e.exception, episode)
        if key in suppressed:  # resolved, or deferred to a future date, in the Decision Center
            continue
        out.append(Draft(
            rule_id=rule_id,
            dedupe_key=key,
            entity_type=e.entity_type, entity_id=str(e.entity_id), recipient=recipient,
            subject=f"[{e.severity.upper()}] {e.exception}: {e.entity_id}",
            body=f"{e.detail}\n\nSource record: {e.entity_type} {e.entity_id} (source {e.source_id}). "
                 "Generated automatically by the Efficiency Engine rule " + rule_id + ".",
            severity=e.severity,
        ))
    return out


def _evaluate(rule_id: str, ctx: dict) -> tuple[int, list[Draft]]:
    as_of: date = ctx["as_of"]
    conn = ctx.get("conn")  # the rule's own transaction (set by run_automations)
    module = rule_id.split("-")[0]
    sup = ctx.get("suppressed", set())
    if module == "FIN":
        return ctx["n_fin"], _drafts_from_exceptions(ctx["fin"], rule_id, suppressed=sup)
    if module == "REC":
        return ctx["n_rec"], _drafts_from_exceptions(ctx["rec"], rule_id, suppressed=sup)
    if rule_id in ("ACT-UPCOMING", "ACT-OVERDUE", "ACT-BLOCKED", "ACT-MISSING", "ACT-STALE"):
        return ctx["n_act"], _drafts_from_exceptions(ctx["act"], rule_id, suppressed=sup)
    if rule_id == "OPS-SNAPSHOT":
        from services import decision_center as dc, snapshots

        written = snapshots.ensure_snapshots_conn(conn, as_of, 14, SYSTEM)
        registered = dc.register(conn, dc.build_items(conn, SYSTEM, as_of, ctx["settings"]), as_of)
        return written + registered, []
    if rule_id == "RPT-DAILY":
        from services import briefing

        mode = "demo" if ctx.get("is_demo") else "factual"
        b = briefing.build(conn, SYSTEM, as_of, ctx["settings"], mode)
        return len(b.priorities), [Draft(rule_id, _key(rule_id, as_of), "briefing", str(as_of), ESCALATION_RECIPIENT,
                                         f"Morning briefing — {as_of:%a %b %d}", briefing.to_markdown(b), "info")]
    iso = as_of.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"
    if rule_id == "ACT-WEEKLY":
        act = ctx["act"]
        unresolved = act[act.rule_id.isin(["ACT-OVERDUE", "ACT-BLOCKED", "ACT-MISSING"])] if not act.empty else act
        if unresolved.empty:
            return ctx["n_act"], []
        lines = "\n".join(f"- {r.exception}: {r.detail} (owner: {r.owner or 'unassigned'})" for _, r in unresolved.iterrows())
        return ctx["n_act"], [Draft(rule_id, _key(rule_id, week), "digest", week, ESCALATION_RECIPIENT,
                                    f"Weekly unresolved action items — {week} ({len(unresolved)})",
                                    "Replaces a round-robin status meeting. Only unresolved items are listed.\n\n" + lines,
                                    "warning")]
    if rule_id == "LEAD-QUEUE":
        lq = ctx["lead"]
        drafts = []
        for _, r in lq.iterrows():
            if _key(rule_id, r.entity_id, r.due) in sup:
                continue
            drafts.append(Draft(rule_id, _key(rule_id, r.entity_id, r.due), "leadership_item", str(r.entity_id),
                                ESCALATION_RECIPIENT, f"Decision required: {r.decision}"[:300],
                                f"{r.type} · {r.area} · due {r.due or 'not set'}\nWhy: {r.why}\nSource: {r.source_id}",
                                "decision"))
        return len(lq), drafts
    if rule_id == "DQ-VALIDATE":
        dq = ctx["dq"]
        bad = dq[(dq.completeness.notna()) & (dq.completeness < 100)]
        if bad.empty:
            return int(dq.records.sum()), []
        body = "\n".join(f"- {r.dataset}: {r.completeness:.0f}% complete ({r.issues})" for _, r in bad.iterrows())
        return int(dq.records.sum()), [Draft(rule_id, _key(rule_id, as_of), "data_quality", str(as_of), TRIAGE_RECIPIENT,
                                             f"Data-quality check {as_of}: {len(bad)} dataset(s) incomplete", body, "warning")]
    if rule_id == "RPT-WEEKLY":
        kpis = ctx["kpis"]
        body = "\n".join(f"- {x.name}: {x.display} — {x.headline}" for x in kpis)
        body += f"\n- Leadership items awaiting decision: {len(ctx['lead'])}"
        body += "\n\nOpen Executive Reporting to download the full PDF / Excel report."
        return len(kpis), [Draft(rule_id, _key(rule_id, week), "report", week, ESCALATION_RECIPIENT,
                                 f"Weekly executive summary ready — {week}", body, "info")]
    raise KeyError(f"No evaluator for rule {rule_id}")


def _context(engine: Engine, as_of: date, actor: Actor) -> dict:
    with engine.connect() as conn:
        settings = q.get_settings(conn)
        start, end = k.reporting_period("Last 7 days", as_of, int(settings.get("fiscal_year_start_month", 1)))
        items = q.action_items(conn, actor)
        from services.decision_center import suppressed_keys

        return dict(
            as_of=as_of, settings=settings, suppressed=suppressed_keys(conn, as_of),
            is_demo="SIM-01" in set(q.sources(conn).source_id),
            fin=k.finance_exceptions(conn, actor, as_of, settings),
            rec=k.recruitment_exceptions(conn, actor, as_of, settings),
            act=k.action_exceptions(conn, actor, as_of, settings),
            lead=k.leadership_queue(conn, actor, as_of, settings),
            dq=k.data_quality(conn),
            kpis=k.primary_kpis(conn, actor, as_of, start, end, settings),
            n_fin=len(q.transactions(conn, actor)),
            n_rec=len(q.requisitions(conn, actor, include_closed=False)) + int((q.applications(conn, actor).status == "Active").sum()),
            n_act=int(items.status.isin(config.OPEN_TASK_STATUSES).sum()) if not items.empty else 0,
        )


def run_automations(engine: Engine, as_of: date | None = None, rule_ids: list[str] | None = None,
                    triggered_by: str = "manual", actor: Actor = SYSTEM, max_attempts: int = 3) -> RunSummary:
    as_of = as_of or config.today()
    run_group = f"RUN-{config.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    summary = RunSummary(run_group, triggered_by, as_of)
    with engine.connect() as conn:
        rules = conn.execute(select(m.automation_rules.c.rule_id).where(m.automation_rules.c.enabled.is_(True))
                             .order_by(m.automation_rules.c.rule_id)).scalars().all()
    if rule_ids:
        rules = [r for r in rules if r in set(rule_ids)]
    try:
        ctx = _context(engine, as_of, SYSTEM)
    except Exception as exc:  # noqa: BLE001 - record and stop: no rule can run without context
        with engine.begin() as conn:
            for rid in rules:
                conn.execute(insert(m.automation_runs).values(run_group=run_group, rule_id=rid, started_at=config.now(),
                                                              finished_at=config.now(), status="Failed", error_message=str(exc)[:500],
                                                              triggered_by=triggered_by, attempts=1))
        summary.results = [RuleResult(r, "Failed", error=str(exc)) for r in rules]
        return summary

    for rid in rules:
        started = config.now()
        result = RuleResult(rid, "Failed")
        for attempt in range(1, max_attempts + 1):
            result.attempts = attempt
            try:
                with engine.begin() as conn:
                    ctx["conn"] = conn
                    processed, drafts = _evaluate(rid, ctx)
                    created = suppressed = 0
                    for d in drafts:
                        if insert_notification(conn, d):
                            created += 1
                        else:
                            suppressed += 1
                    conn.execute(insert(m.automation_runs).values(
                        run_group=run_group, rule_id=rid, started_at=started, finished_at=config.now(),
                        status="Success", records_processed=processed, notifications_created=created,
                        duplicates_suppressed=suppressed, error_message=None, triggered_by=triggered_by,
                        attempts=attempt))
                result = RuleResult(rid, "Success", processed, created, suppressed, attempt)
                break
            except OperationalError as exc:  # transient (e.g. database locked): retry with back-off
                result.error = str(exc)[:500]
                if attempt < max_attempts:
                    time.sleep(0.2 * attempt)
                    continue
            except Exception as exc:  # noqa: BLE001 - permanent failure for this rule only
                result.error = f"{type(exc).__name__}: {exc}"[:500]
                break
        if result.status == "Failed":
            with engine.begin() as conn:
                conn.execute(insert(m.automation_runs).values(
                    run_group=run_group, rule_id=rid, started_at=started, finished_at=config.now(), status="Failed",
                    records_processed=0, notifications_created=0, duplicates_suppressed=0,
                    error_message=result.error, triggered_by=triggered_by, attempts=result.attempts))
        summary.results.append(result)

    with engine.begin() as conn:
        q.audit(conn, actor, "run", "automation", run_group,
                {"triggered_by": triggered_by, "rules": len(rules), "created": summary.created,
                 "suppressed": summary.suppressed, "failed": summary.failed, "as_of": str(as_of)})
    return summary


def scheduler_status(engine: Engine) -> dict:
    """Report scheduling truthfully: only runs actually recorded by the external runner count as evidence."""
    with engine.connect() as conn:
        df = q.frame(conn, "SELECT MAX(started_at) AS last_started_at, COUNT(*) AS n FROM automation_runs "
                           "WHERE triggered_by = 'scheduler'")
    last = df["last_started_at"].iloc[0]
    if pd.isna(last):
        return {"configured": False, "last_scheduled_run": None,
                "message": "No external scheduler has run in this environment. Scheduled execution is NOT active. "
                           "Use scripts/run_automations.py with cron, Task Scheduler, a cloud scheduler or Power Automate."}
    return {"configured": True, "last_scheduled_run": last,
            "message": f"Last run recorded by an external scheduler: {last:%Y-%m-%d %H:%M}. The next run time is set by "
                       "that scheduler and cannot be confirmed from inside the app."}


def weekly_window(as_of: date) -> tuple[date, date]:
    start = as_of - timedelta(days=as_of.weekday())
    return start, start + timedelta(days=6)
