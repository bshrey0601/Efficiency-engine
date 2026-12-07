"""Strategic Decision Center — management by exception with a documented lifecycle.

Only items that need leadership reach this queue: critical exceptions, items that
explicitly require a decision, escalated tasks and approvals above the authorized
limit. Warnings stay in their module's exception list.

Each item answers: what happened · why it matters · business impact · who is
responsible · what leadership should consider · when a decision is needed.

Priority is a transparent points score (no AI risk score):
  severity   critical 40 · decision 35 · warning 15
  urgency    overdue 25 + 1 per day overdue (max 15) · due ≤ 2 days 20 · ≤ 7 days 10 · no date 5
  impact     amount ≥ authorized limit 20 · ≥ $50K 10 · ≥ $10K 5 · hiring decision 15 · blocked & escalated 10
  band       ≥ 70 Act today · 45–69 This week · < 45 Monitor

Lifecycle: Open → Acknowledged / Assigned / Deferred (until a date) / Resolved, with
every change recorded in exception_events. Resolved items and items deferred to a
future date leave the active queue, and automation does not send reminders for them.
The key includes the episode date, so a problem that recurs later re-enters as new.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import Connection, insert, select, update

from database import models as m
from database import queries as q
from services import config, kpi_engine as k
from services.authentication import Actor, can, require

ACTIONS = {"acknowledge": "Acknowledged", "assign": "Assigned", "defer": "Deferred", "resolve": "Resolved", "reopen": "Open"}
SEVERITY_POINTS = {"critical": 40, "decision": 35, "warning": 15, "info": 5}
COLUMNS = ["key", "band", "score", "title", "area", "kind", "what", "why", "impact", "owner", "action", "due",
           "days_overdue", "severity", "score_breakdown", "status", "assigned_to", "deferred_until", "entity_type",
           "entity_id", "source_id", "rule_id"]

WHY = {
    "Duplicate invoice": "Paying the same invoice twice leaks budget and needs a vendor credit to recover.",
    "Invalid entry": "Invalid financial records make utilization and forecasts unreliable.",
    "Spend above time-phased plan": "Spending ahead of plan reduces room for commitments later in the year.",
    "Overdue next action": "Hiring stalls silently when the next step on a role has slipped.",
    "Overdue candidate follow-up": "Candidates disengage or accept other offers when follow-ups slip.",
    "Overdue action item": "Overdue commitments are exactly what status meetings exist to chase.",
    "Blocked": "Work cannot continue until someone with authority removes the blocker.",
    "Hiring decision pending": "Strong candidates accept other offers when decisions slip.",
    "Pending decision": "Work that depends on this decision is waiting.",
    "Escalated task": "The owner has flagged that leadership input is required to proceed.",
    "Hiring decision": "Strong candidates accept other offers when decisions slip.",
    "Approval above limit": "The amount exceeds the single-transaction authority limit, so it cannot proceed without approval.",
}
ACTION = {
    "Duplicate invoice": "Hold payment on the later record until Finance confirms with the vendor.",
    "Invalid entry": "Ask the record owner to correct the entry today.",
    "Spend above time-phased plan": "Review the largest categories with Finance; pause discretionary spend.",
    "Overdue next action": "Ask the recruitment owner for a dated next step today.",
    "Overdue candidate follow-up": "Ask the recruitment owner to contact the candidate and set a new date.",
    "Overdue action item": "Agree a new date with the owner, or reassign the task.",
    "Blocked": "Decide, unblock, or redirect the work.",
    "Hiring decision pending": "Approve or decline before the decision deadline.",
    "Pending decision": "Decide, defer to a dated review, or delegate.",
    "Escalated task": "Give the owner a decision or direction.",
    "Hiring decision": "Approve or decline before the decision deadline.",
    "Approval above limit": "Approve or reject the expenditure.",
}
AREA = {"FIN": "Finance", "REC": "Recruitment", "ACT": "Operations", "LEAD": "Leadership"}


def _d(v) -> date | None:
    return k._d(v)


def _key(*parts) -> str:
    return "|".join("" if p is None or (isinstance(p, float) and pd.isna(p)) else str(p) for p in parts)


def exception_key(row) -> str:
    """Same key the automation uses for notification dedupe (rule | entity | exception | episode)."""
    episode = row["date"] if row["date"] is not None and not pd.isna(row["date"]) else "none"
    return _key(row["rule_id"], row["entity_type"], row["entity_id"], row["exception"], episode)


def leadership_key(row) -> str:
    return _key("LEAD-QUEUE", row["entity_id"], row["due"])


IMMEDIATE = {"Duplicate invoice", "Invalid entry", "Spend above time-phased plan", "Blocked"}


def _score(severity: str, due: date | None, as_of: date, amount: float | None, kind: str, limit: float,
           blocked_escalated: bool) -> tuple[int, str, int]:
    parts = []
    pts = SEVERITY_POINTS.get(severity, 5)
    parts.append(f"severity {severity} +{pts}")
    days_overdue = 0
    if due is None and kind in IMMEDIATE:
        u = 20
        parts.append("needs action now +20")
    elif due is None:
        u = 5
        parts.append("no due date +5")
    elif due < as_of:
        days_overdue = (as_of - due).days
        u = 25 + min(days_overdue, 15)
        parts.append(f"overdue {days_overdue}d +{u}")
    elif due <= as_of + timedelta(days=2):
        u = 20
        parts.append("due ≤2 days +20")
    elif due <= as_of + timedelta(days=7):
        u = 10
        parts.append("due ≤7 days +10")
    else:
        u = 0
    pts += u
    imp = 0
    if amount is not None and not pd.isna(amount):
        if amount >= limit:
            imp = 20
        elif amount >= 50_000:
            imp = 10
        elif amount >= 10_000:
            imp = 5
        if imp:
            parts.append(f"amount {k.money(amount)} +{imp}")
    if kind in ("Hiring decision", "Hiring decision pending"):
        imp += 15
        parts.append("hiring decision +15")
    if blocked_escalated:
        imp += 10
        parts.append("blocked & escalated +10")
    pts += imp
    return pts, " · ".join(parts), days_overdue


def band(score: int) -> str:
    return "Act today" if score >= 70 else ("This week" if score >= 45 else "Monitor")


def _impact(kind: str, amount, days_overdue: int, detail: str) -> str:
    bits = []
    if amount is not None and not pd.isna(amount):
        bits.append(f"{k.money(float(amount))} involved")
    if days_overdue:
        bits.append(f"{days_overdue} day(s) overdue")
    if kind in ("Hiring decision", "Hiring decision pending"):
        bits.append("candidate may be lost if the deadline passes")
    return "; ".join(bits) or "Delays dependent work"


def build_items(conn: Connection, actor: Actor, as_of: date, settings: dict) -> pd.DataFrame:
    """All leadership items with their current lifecycle state (including closed ones)."""
    limit = float(settings.get("finance.single_txn_limit", 250000))
    rows: list[dict] = []
    sources = []
    if can(actor, "finance.read"):
        sources.append(k.finance_exceptions(conn, actor, as_of, settings))
    if can(actor, "recruitment.read") or can(actor, "executive"):
        sources.append(k.recruitment_exceptions(conn, actor, as_of, settings))
    if can(actor, "meetings.read") or can(actor, "executive"):
        sources.append(k.action_exceptions(conn, actor, as_of, settings))
    for df in sources:
        if df.empty:
            continue
        # Hiring decisions and leadership-flagged blocked tasks come from the leadership queue below.
        crit = df[(df.severity == "critical") & ~df.rule_id.isin(["REC-DECISION", "ACT-BLOCKED"])]
        for _, e in crit.iterrows():
            kind = e.exception
            # Only "overdue" exceptions carry a due date in e.date; for the others it is a record date.
            due = _d(e.date) if kind.startswith("Overdue") else None
            blocked_esc = kind == "Blocked"
            score, why_pts, overdue = _score("critical", due, as_of, e.amount, kind, limit, blocked_esc)
            rows.append(dict(key=exception_key(e), score=score, band=band(score), title=f"{kind}: {e.entity_id}",
                             area=AREA.get(e.rule_id.split("-")[0], "Operations"), kind=kind, what=e.detail,
                             why=WHY.get(kind, "Requires leadership attention."),
                             impact=_impact(kind, e.amount, overdue, e.detail),
                             owner=e.owner if isinstance(e.owner, str) and e.owner else "Unassigned",
                             action=ACTION.get(kind, "Review and decide."), due=due, days_overdue=overdue,
                             severity="critical", score_breakdown=why_pts, entity_type=e.entity_type,
                             entity_id=str(e.entity_id), source_id=e.source_id, rule_id=e.rule_id))
    lq = k.leadership_queue(conn, actor, as_of, settings)
    tx = q.transactions(conn, actor) if can(actor, "finance.read") else pd.DataFrame()
    amounts = tx.set_index("txn_id").amount.to_dict() if not tx.empty else {}
    for _, r in lq.iterrows():
        kind = {"Pending decision": "Pending decision", "Escalated task": "Escalated task",
                "Hiring decision": "Hiring decision", "Approval above limit": "Approval above limit"}.get(r.type, r.type)
        due = _d(r.due)
        amount = amounts.get(r.entity_id)
        blocked = str(r.why).startswith("Blocked")
        score, why_pts, overdue = _score("decision", due, as_of, amount, kind, limit, blocked)
        rows.append(dict(key=leadership_key(r), score=score, band=band(score), title=r.decision, area=r.area, kind=kind,
                         what=r.why, why=WHY.get(kind, "Requires a leadership decision."),
                         impact=_impact(kind, amount, overdue, r.why), owner=r.owner or "Director of Operations",
                         action=ACTION.get(kind, "Decide."), due=due, days_overdue=overdue, severity="decision",
                         score_breakdown=why_pts, entity_type="leadership_item", entity_id=str(r.entity_id),
                         source_id=r.source_id, rule_id="LEAD-QUEUE"))
    items = pd.DataFrame(rows, columns=[c for c in COLUMNS if c not in ("status", "assigned_to", "deferred_until")])
    if items.empty:
        return pd.DataFrame(columns=COLUMNS)
    items = items.drop_duplicates("key")
    # One item per duplicate-invoice pair (both records carry the same detail text).
    dup = items.kind == "Duplicate invoice"
    items = pd.concat([items[~dup], items[dup].sort_values("entity_id").drop_duplicates("what", keep="last")])
    states = q.frame(conn, "SELECT exception_key AS key, status, assigned_to, deferred_until FROM exception_states")
    items = items.merge(states, on="key", how="left")
    items["status"] = items["status"].fillna("Open")
    return items.sort_values(["score", "due"], ascending=[False, True], na_position="last").reset_index(drop=True)[COLUMNS]


def active(items: pd.DataFrame, as_of: date) -> pd.DataFrame:
    if items.empty:
        return items
    deferred_future = (items.status == "Deferred") & items.deferred_until.notna() & (
        pd.to_datetime(items.deferred_until) > pd.Timestamp(as_of))
    return items[(items.status != "Resolved") & ~deferred_future].reset_index(drop=True)


def suppressed_keys(conn: Connection, as_of: date) -> set[str]:
    """Keys automation must not remind about: resolved, or deferred to a future date."""
    df = q.frame(conn, "SELECT exception_key, status, deferred_until FROM exception_states WHERE status IN ('Resolved','Deferred')")
    if df.empty:
        return set()
    until = pd.to_datetime(df.deferred_until, errors="coerce")
    keep = (df.status == "Resolved") | (until.notna() & (until > pd.Timestamp(as_of)))
    return set(df[keep].exception_key)


def register(conn: Connection, items: pd.DataFrame, as_of: date) -> int:
    """Record first-seen dates for items not yet in the register (for time-to-resolve)."""
    if items.empty:
        return 0
    have = set(conn.execute(select(m.exception_states.c.exception_key)).scalars())
    new = items[~items.key.isin(have)]
    if new.empty:
        return 0
    conn.execute(insert(m.exception_states), [
        dict(exception_key=r.key, title=str(r.title)[:300], area=r.area, first_seen=as_of, status="Open",
             updated_at=config.now(), updated_by="system") for r in new.itertuples()])
    return len(new)


def act(conn: Connection, actor: Actor, item: dict, action: str, note: str | None = None,
        assigned_to: str | None = None, deferred_until: date | None = None, as_of: date | None = None) -> str:
    """Apply a lifecycle action to one item. Returns the new status."""
    require(actor, "decisions.manage")
    as_of = as_of or config.today()
    if action not in ACTIONS:
        raise ValueError(f"Unknown action {action}")
    note = (note or "").strip() or None
    if action == "assign" and not (assigned_to or "").strip():
        raise ValueError("Choose who the item is assigned to")
    if action == "defer":
        if deferred_until is None or deferred_until <= as_of:
            raise ValueError("Defer to a future date")
        if not note:
            raise ValueError("Add a reason for deferring")
    if action == "resolve" and not note:
        raise ValueError("Record how the item was resolved")
    key = item["key"]
    register(conn, pd.DataFrame([item]), as_of)
    before = conn.execute(select(m.exception_states).where(m.exception_states.c.exception_key == key)).mappings().first()
    new_status = ACTIONS[action]
    values = dict(status=new_status, note=note, updated_at=config.now(), updated_by=actor.name,
                  assigned_to=(assigned_to or "").strip() or (before["assigned_to"] if before else None),
                  deferred_until=deferred_until if action == "defer" else None,
                  resolved_at=config.now() if action == "resolve" else None)
    conn.execute(update(m.exception_states).where(m.exception_states.c.exception_key == key).values(**values))
    conn.execute(insert(m.exception_events).values(
        exception_key=key, action=action, from_status=before["status"] if before else "Open", to_status=new_status,
        assigned_to=values["assigned_to"], deferred_until=values["deferred_until"], note=note, actor=actor.name,
        role=actor.role, created_at=config.now()))
    if action == "resolve" and item.get("entity_id", "").startswith("DEC-"):
        q.record_decision(conn, actor, int(item["entity_id"].split("-")[1]), note)
    q.audit(conn, actor, action, "leadership_item", key[:60], {"title": item.get("title"), "to": new_status, "note": note})
    return new_status


def events(conn: Connection, key: str | None = None, limit: int = 300) -> pd.DataFrame:
    if key:
        return q.frame(conn, "SELECT * FROM exception_events WHERE exception_key = :k ORDER BY created_at DESC, event_id DESC",
                       {"k": key})
    return q.frame(conn, "SELECT e.*, s.title FROM exception_events e JOIN exception_states s "
                         "ON s.exception_key = e.exception_key ORDER BY e.created_at DESC, e.event_id DESC LIMIT :n",
                   {"n": int(limit)})
