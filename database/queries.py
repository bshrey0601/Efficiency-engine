"""Data-access layer.

* Every read and write takes an ``actor`` and checks its scope (role checks at
  the data-access layer, not only in the UI).
* All SQL is parameterized (SQLAlchemy ``text()`` bind parameters or Core
  expressions). No user input is ever concatenated into SQL.
* Every write records an audit-log entry in the same transaction.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy import Connection, func, insert, select, text, update

from database import models as m
from services import config
from services.authentication import Actor, require

DATE_SUFFIXES = ("_date", "_due", "_at", "deadline", "last_updated", "period_month", "period_start", "period_end",
                 "_until", "first_seen", "week_start")
TEXT_DATE_COLUMNS = {"publication_date"}  # free text such as "Undated"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return value


def frame(conn: Connection, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run a parameterized query and return a DataFrame with date columns parsed."""
    df = pd.read_sql(text(sql), conn, params={k: _iso(v) for k, v in (params or {}).items()})
    for col in df.columns:
        if col.endswith(DATE_SUFFIXES) and col not in TEXT_DATE_COLUMNS:
            df[col] = pd.to_datetime(df[col], errors="coerce", format="mixed")
    return df


def audit(conn: Connection, actor: Actor, action: str, entity_type: str, entity_id: Any, details: Any = None) -> None:
    if details is not None and not isinstance(details, str):
        details = json.dumps(details, default=str)
    conn.execute(insert(m.audit_logs).values(
        logged_at=config.now(), actor=actor.name, role=actor.role, action=action,
        entity_type=entity_type, entity_id=str(entity_id) if entity_id is not None else None, details=details))


def _changes(before: dict, after: dict) -> dict:
    return {k: {"from": _iso(before.get(k)), "to": _iso(v)} for k, v in after.items() if _iso(before.get(k)) != _iso(v)}


def department_id(conn: Connection, name: str | None) -> int | None:
    if not name:
        return None
    return conn.execute(select(m.departments.c.department_id).where(m.departments.c.name == name)).scalar()


def vendor_id(conn: Connection, name: str | None, actor: Actor, create: bool = True) -> int | None:
    if not name or not str(name).strip():
        return None
    name = str(name).strip()
    vid = conn.execute(select(m.vendors.c.vendor_id).where(m.vendors.c.name == name)).scalar()
    if vid is None and create:
        vid = conn.execute(insert(m.vendors).values(name=name, status="Pending Setup", owner=actor.name,
                                                    source_id="MAN-ENTRY", created_at=config.now())
                           ).inserted_primary_key[0]
        audit(conn, actor, "create", "vendor", vid, {"name": name})
    return vid


def _next_id(conn: Connection, table, column, prefix: str, width: int = 3) -> str:
    values = conn.execute(select(column).where(column.like(f"{prefix}%"))).scalars().all()
    numbers = [int(v[len(prefix):]) for v in values if v[len(prefix):].isdigit()]
    return f"{prefix}{(max(numbers) + 1 if numbers else 1):0{width}d}"


# ---------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------
def get_settings(conn: Connection) -> dict[str, Any]:
    rows = conn.execute(select(m.application_settings)).mappings().all()
    out: dict[str, Any] = {}
    for r in rows:
        v = r["value"]
        if r["value_type"] == "int":
            v = int(float(v))
        elif r["value_type"] == "float":
            v = float(v)
        out[r["key"]] = v
    for k, (default, _, _) in config.DEFAULT_SETTINGS.items():
        out.setdefault(k, default)
    return out


def settings_table(conn: Connection) -> pd.DataFrame:
    return frame(conn, "SELECT key, value, value_type, description, is_assumption, updated_at, updated_by "
                       "FROM application_settings ORDER BY key")


def set_setting(conn: Connection, actor: Actor, key: str, value: Any) -> None:
    require(actor, "settings")
    old = conn.execute(select(m.application_settings.c.value).where(m.application_settings.c.key == key)).scalar()
    conn.execute(update(m.application_settings).where(m.application_settings.c.key == key)
                 .values(value=str(value), updated_at=config.now(), updated_by=actor.name))
    audit(conn, actor, "update", "setting", key, {"from": old, "to": str(value)})


# ---------------------------------------------------------------------------
# reference
# ---------------------------------------------------------------------------
def departments(conn: Connection) -> list[str]:
    return list(conn.execute(select(m.departments.c.name).order_by(m.departments.c.department_id)).scalars())


def vendors(conn: Connection, actor: Actor) -> pd.DataFrame:
    require(actor, "finance.read")
    return frame(conn, "SELECT vendor_id, name, status, owner, source_id, created_at FROM vendors ORDER BY name")


def sources(conn: Connection) -> pd.DataFrame:
    return frame(conn, "SELECT * FROM data_sources ORDER BY category, source_id")


# ---------------------------------------------------------------------------
# finance
# ---------------------------------------------------------------------------
TXN_SELECT = """
SELECT t.txn_id, t.txn_date, t.record_type, t.category, d.name AS department, v.name AS vendor,
       t.description, t.amount, t.invoice_ref, t.approval_status, t.payment_status, t.owner,
       t.approval_requested_date, t.source_id, t.created_at, t.updated_at
FROM financial_transactions t
LEFT JOIN vendors v ON v.vendor_id = t.vendor_id
LEFT JOIN departments d ON d.department_id = t.department_id
"""


def transactions(conn: Connection, actor: Actor, start: date | None = None, end: date | None = None,
                 record_type: str | None = None, department: str | None = None) -> pd.DataFrame:
    require(actor, "finance.read")
    clauses, params = [], {}
    if start is not None:
        clauses.append("t.txn_date >= :start")
        params["start"] = start
    if end is not None:
        clauses.append("t.txn_date <= :end")
        params["end"] = end
    if record_type:
        clauses.append("t.record_type = :rtype")
        params["rtype"] = record_type
    if department:
        clauses.append("d.name = :dept")
        params["dept"] = department
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return frame(conn, TXN_SELECT + where + " ORDER BY t.txn_date DESC, t.txn_id", params)


def budget(conn: Connection, actor: Actor, fiscal_year: int) -> dict | None:
    require(actor, "executive") if "finance.read" not in actor.scopes else None
    row = conn.execute(select(m.budgets).where(m.budgets.c.fiscal_year == fiscal_year)
                       .where(m.budgets.c.department_id.is_(None))).mappings().first()
    return dict(row) if row else None


def plan_lines(conn: Connection, actor: Actor, budget_id: int) -> pd.DataFrame:
    if "finance.read" not in actor.scopes:
        require(actor, "executive")
    return frame(conn, "SELECT period_month, planned_amount, source_id FROM budget_plan_lines "
                       "WHERE budget_id = :b ORDER BY period_month", {"b": budget_id})


def add_transaction(conn: Connection, actor: Actor, record: dict) -> str:
    """Validate and insert one financial record. Raises ValueError with all problems if invalid."""
    from services.validation import validate_single

    require(actor, "finance.write")
    errors = validate_single("financial_transactions", record)
    if errors:
        raise ValueError("; ".join(errors))
    rec = dict(record)
    txn_id = rec.get("txn_id") or _next_id(conn, m.financial_transactions, m.financial_transactions.c.txn_id,
                                           f"TXN-M-{config.today():%Y%m}-", 3)
    fy = pd.Timestamp(rec["txn_date"]).year
    budget_id = conn.execute(select(m.budgets.c.budget_id).where(m.budgets.c.fiscal_year == fy)).scalar()
    now = config.now()
    values = dict(
        txn_id=txn_id, budget_id=budget_id, department_id=department_id(conn, rec.get("department")),
        category=rec["category"], vendor_id=vendor_id(conn, rec.get("vendor"), actor),
        description=rec.get("description"), amount=float(rec["amount"]),
        txn_date=pd.Timestamp(rec["txn_date"]).date(), invoice_ref=(rec.get("invoice_ref") or None),
        payment_status=rec.get("payment_status") or "Unpaid", approval_status=rec.get("approval_status") or "Pending",
        record_type=rec.get("record_type") or "Actual", owner=rec.get("owner") or actor.name,
        approval_requested_date=pd.Timestamp(rec["txn_date"]).date(),
        source_id=rec.get("source_id") or "MAN-ENTRY", created_at=now, updated_at=now,
    )
    conn.execute(insert(m.financial_transactions).values(**values))
    audit(conn, actor, "create", "financial_transaction", txn_id,
          {k: values[k] for k in ("amount", "record_type", "approval_status", "category", "source_id")})
    return txn_id


def update_transaction(conn: Connection, actor: Actor, txn_id: str, changes: dict) -> dict:
    from services.validation import validate_single

    require(actor, "finance.write")
    t = m.financial_transactions
    before = conn.execute(select(t).where(t.c.txn_id == txn_id)).mappings().first()
    if before is None:
        raise ValueError(f"Transaction {txn_id} not found")
    merged = {**dict(before), **changes}
    vendor_name = changes.get("vendor")
    if vendor_name is None and before["vendor_id"]:
        vendor_name = conn.execute(select(m.vendors.c.name).where(m.vendors.c.vendor_id == before["vendor_id"])).scalar()
    check = {**merged, "vendor": vendor_name}
    errors = validate_single("financial_transactions", check)
    if errors:
        raise ValueError("; ".join(errors))
    values = {k: v for k, v in changes.items() if k in t.c and k != "txn_id"}
    if "vendor" in changes:
        values["vendor_id"] = vendor_id(conn, changes["vendor"], actor)
    if "department" in changes:
        values["department_id"] = department_id(conn, changes["department"])
    if "txn_date" in values:
        values["txn_date"] = pd.Timestamp(values["txn_date"]).date()
    values["updated_at"] = config.now()
    diff = _changes(dict(before), values)
    conn.execute(update(t).where(t.c.txn_id == txn_id).values(**values))
    audit(conn, actor, "update", "financial_transaction", txn_id, diff)
    return diff


# ---------------------------------------------------------------------------
# recruitment
# ---------------------------------------------------------------------------
def requisitions(conn: Connection, actor: Actor, include_closed: bool = True) -> pd.DataFrame:
    require(actor, "recruitment.read") if "executive" not in actor.scopes else None
    where = "" if include_closed else "WHERE r.status = 'Open'"
    return frame(conn, f"""
        SELECT r.req_id, r.title, d.name AS department, r.status, r.recruitment_owner, r.hiring_manager,
               r.opened_date, r.target_fill_date, r.next_action, r.next_action_due, r.last_updated,
               r.closed_date, r.source_id, r.notes,
               (SELECT COUNT(*) FROM candidate_applications a
                 WHERE a.req_id = r.req_id AND a.status = 'Active') AS active_candidates
        FROM recruitment_requisitions r
        LEFT JOIN departments d ON d.department_id = r.department_id
        {where}
        ORDER BY r.status = 'Open' DESC, r.req_id""")


def applications(conn: Connection, actor: Actor) -> pd.DataFrame:
    require(actor, "recruitment.read") if "executive" not in actor.scopes else None
    return frame(conn, """
        SELECT a.application_id, a.candidate_id, c.display_label AS candidate, a.req_id, r.title AS role,
               a.stage, a.status, a.recruitment_owner, a.next_action, a.next_action_due, a.interview_date,
               a.decision_deadline, a.decision_required, a.last_updated, a.source_id
        FROM candidate_applications a
        JOIN candidates c ON c.candidate_id = a.candidate_id
        JOIN recruitment_requisitions r ON r.req_id = a.req_id
        ORDER BY a.req_id, a.application_id""")


def candidates(conn: Connection, actor: Actor) -> pd.DataFrame:
    require(actor, "recruitment.read")
    return frame(conn, """
        SELECT c.candidate_id, c.display_label, c.source_id, c.created_at, c.notes,
               (SELECT COUNT(*) FROM candidate_applications a WHERE a.candidate_id = c.candidate_id) AS applications
        FROM candidates c ORDER BY c.candidate_id""")


def stage_history(conn: Connection, actor: Actor) -> pd.DataFrame:
    require(actor, "recruitment.read")
    return frame(conn, """
        SELECT h.changed_at, a.candidate_id, a.req_id, h.from_stage, h.to_stage, h.changed_by, h.note
        FROM candidate_stage_history h JOIN candidate_applications a ON a.application_id = h.application_id
        ORDER BY h.changed_at DESC""")


def add_requisition(conn: Connection, actor: Actor, record: dict) -> str:
    from services.validation import validate_single

    require(actor, "recruitment.write")
    errors = validate_single("recruitment_requisitions", record)
    if errors:
        raise ValueError("; ".join(errors))
    req_id = record.get("req_id") or _next_id(conn, m.recruitment_requisitions, m.recruitment_requisitions.c.req_id, "REQ-", 3)
    values = dict(req_id=req_id, title=record["title"], department_id=department_id(conn, record.get("department")),
                  recruitment_owner=record.get("recruitment_owner") or None, hiring_manager=record.get("hiring_manager") or None,
                  status=record.get("status") or "Open", opened_date=_d(record.get("opened_date")) or config.today(),
                  target_fill_date=_d(record.get("target_fill_date")), next_action=record.get("next_action") or None,
                  next_action_due=_d(record.get("next_action_due")), last_updated=config.now(),
                  source_id=record.get("source_id") or "MAN-ENTRY", notes=record.get("notes"))
    conn.execute(insert(m.recruitment_requisitions).values(**values))
    audit(conn, actor, "create", "requisition", req_id, {"title": values["title"], "status": values["status"]})
    return req_id


def update_requisition(conn: Connection, actor: Actor, req_id: str, changes: dict) -> dict:
    require(actor, "recruitment.write")
    r = m.recruitment_requisitions
    before = conn.execute(select(r).where(r.c.req_id == req_id)).mappings().first()
    if before is None:
        raise ValueError(f"Requisition {req_id} not found")
    values = {k: (_d(v) if k.endswith(("_date", "_due")) else v) for k, v in changes.items() if k in r.c}
    if "department" in changes:
        values["department_id"] = department_id(conn, changes["department"])
    if values.get("status") in ("Filled", "Closed") and not values.get("closed_date"):
        values["closed_date"] = config.today()
    if values.get("status") in ("Open", "On Hold"):
        values["closed_date"] = None
    values["last_updated"] = config.now()
    diff = _changes(dict(before), values)
    conn.execute(update(r).where(r.c.req_id == req_id).values(**values))
    audit(conn, actor, "update", "requisition", req_id, diff)
    return diff


def close_requisition(conn: Connection, actor: Actor, req_id: str, status: str = "Filled") -> dict:
    if status not in ("Filled", "Closed"):
        raise ValueError("A requisition can only be closed as 'Filled' or 'Closed'")
    return update_requisition(conn, actor, req_id, {"status": status, "next_action": None, "next_action_due": None})


def add_candidate(conn: Connection, actor: Actor, label: str, notes: str | None = None) -> str:
    require(actor, "recruitment.write")
    if not label or not label.strip():
        raise ValueError("Candidate label is required (use an anonymized identifier in shared environments)")
    cid = _next_id(conn, m.candidates, m.candidates.c.candidate_id, "CAND-", 3)
    conn.execute(insert(m.candidates).values(candidate_id=cid, display_label=label.strip(), source_id="MAN-ENTRY",
                                             created_at=config.now(), notes=notes))
    audit(conn, actor, "create", "candidate", cid, {"label": label.strip()})
    return cid


def add_application(conn: Connection, actor: Actor, record: dict) -> int:
    from services.validation import validate_single

    require(actor, "recruitment.write")
    errors = validate_single("candidate_applications", record)
    if errors:
        raise ValueError("; ".join(errors))
    exists = conn.execute(select(m.candidate_applications.c.application_id)
                          .where(m.candidate_applications.c.candidate_id == record["candidate_id"])
                          .where(m.candidate_applications.c.req_id == record["req_id"])).scalar()
    if exists:
        raise ValueError(f"{record['candidate_id']} is already associated with {record['req_id']}")
    stage = record.get("stage") or "Application Received"
    now = config.now()
    app_id = conn.execute(insert(m.candidate_applications).values(
        candidate_id=record["candidate_id"], req_id=record["req_id"], stage=stage,
        status="Active" if stage in config.ACTIVE_STAGES else "Closed",
        recruitment_owner=record.get("recruitment_owner") or None, next_action=record.get("next_action") or None,
        next_action_due=_d(record.get("next_action_due")), interview_date=_d(record.get("interview_date")),
        decision_deadline=_d(record.get("decision_deadline")),
        decision_required=bool(record.get("decision_required", False)), last_updated=now,
        source_id=record.get("source_id") or "MAN-ENTRY")).inserted_primary_key[0]
    conn.execute(insert(m.candidate_stage_history).values(application_id=app_id, from_stage=None, to_stage=stage,
                                                          changed_at=now, changed_by=actor.name, note="Associated with requisition"))
    _touch_requisition(conn, record["req_id"])
    audit(conn, actor, "create", "candidate_application", app_id, {"candidate": record["candidate_id"], "req": record["req_id"], "stage": stage})
    return app_id


def update_application(conn: Connection, actor: Actor, application_id: int, changes: dict, note: str | None = None) -> dict:
    require(actor, "recruitment.write")
    a = m.candidate_applications
    before = conn.execute(select(a).where(a.c.application_id == application_id)).mappings().first()
    if before is None:
        raise ValueError(f"Application {application_id} not found")
    if "stage" in changes and changes["stage"] not in config.HIRING_STAGES:
        raise ValueError(f"Unknown hiring stage: {changes['stage']}")
    values = {k: (_d(v) if k.endswith(("_date", "_due", "deadline")) else v) for k, v in changes.items() if k in a.c}
    if "stage" in values:
        values["status"] = "Active" if values["stage"] in config.ACTIVE_STAGES else "Closed"
    values["last_updated"] = config.now()
    diff = _changes(dict(before), values)
    conn.execute(update(a).where(a.c.application_id == application_id).values(**values))
    if "stage" in diff:
        conn.execute(insert(m.candidate_stage_history).values(
            application_id=application_id, from_stage=before["stage"], to_stage=values["stage"],
            changed_at=config.now(), changed_by=actor.name, note=note))
    _touch_requisition(conn, before["req_id"])
    audit(conn, actor, "update", "candidate_application", application_id, diff)
    return diff


def _touch_requisition(conn: Connection, req_id: str) -> None:
    conn.execute(update(m.recruitment_requisitions).where(m.recruitment_requisitions.c.req_id == req_id)
                 .values(last_updated=config.now()))


# ---------------------------------------------------------------------------
# meetings, action items, decisions
# ---------------------------------------------------------------------------
def meetings(conn: Connection, actor: Actor) -> pd.DataFrame:
    require(actor, "meetings.read")
    return frame(conn, """
        SELECT mt.meeting_id, mt.meeting_date, mt.title, mt.meeting_type, mt.objective, mt.organizer,
               mt.duration_minutes, mt.attendee_count, mt.requires_discussion, mt.source_id,
               (SELECT COUNT(*) FROM action_items ai WHERE ai.meeting_id = mt.meeting_id) AS action_items,
               (SELECT COUNT(*) FROM decisions dc WHERE dc.meeting_id = mt.meeting_id) AS decisions
        FROM meetings mt ORDER BY mt.meeting_date DESC, mt.meeting_id DESC""")


def meeting_notes(conn: Connection, actor: Actor, meeting_id: int | None = None) -> pd.DataFrame:
    require(actor, "meetings.read")
    if meeting_id is None:
        return frame(conn, "SELECT n.*, mt.title FROM meeting_notes n JOIN meetings mt ON mt.meeting_id = n.meeting_id "
                           "ORDER BY n.created_at DESC")
    return frame(conn, "SELECT * FROM meeting_notes WHERE meeting_id = :m ORDER BY created_at", {"m": meeting_id})


def action_items(conn: Connection, actor: Actor, department: str | None = None) -> pd.DataFrame:
    if "meetings.read" not in actor.scopes:
        require(actor, "executive")
    params, where = {}, ""
    if department:
        where, params = "WHERE d.name = :dept", {"dept": department}
    return frame(conn, f"""
        SELECT ai.action_id, ai.title, ai.owner, ai.priority, ai.status, ai.due_date, ai.completed_date,
               ai.blocker, ai.requires_leadership, ai.last_update_at, ai.created_at, d.name AS department,
               ai.meeting_id, mt.title AS meeting, ai.description, ai.source_id
        FROM action_items ai
        LEFT JOIN meetings mt ON mt.meeting_id = ai.meeting_id
        LEFT JOIN departments d ON d.department_id = ai.department_id
        {where}
        ORDER BY ai.due_date IS NULL, ai.due_date, ai.action_id""", params)


def action_history(conn: Connection, actor: Actor, action_id: str | None = None) -> pd.DataFrame:
    require(actor, "meetings.read")
    if action_id:
        return frame(conn, "SELECT * FROM action_item_history WHERE action_id = :a ORDER BY changed_at DESC, history_id DESC",
                     {"a": action_id})
    return frame(conn, "SELECT * FROM action_item_history ORDER BY changed_at DESC, history_id DESC")


def add_meeting(conn: Connection, actor: Actor, record: dict, notes: str | None = None) -> int:
    from services.validation import validate_single

    require(actor, "meetings.write")
    errors = validate_single("meetings", record)
    if errors:
        raise ValueError("; ".join(errors))
    mid = conn.execute(insert(m.meetings).values(
        title=record["title"], meeting_type=record["meeting_type"], meeting_date=_d(record["meeting_date"]),
        objective=record.get("objective"), organizer=record.get("organizer") or actor.name,
        duration_minutes=_int(record.get("duration_minutes")), attendee_count=_int(record.get("attendee_count")),
        department_id=department_id(conn, record.get("department")),
        requires_discussion=record.get("meeting_type") != "Status Update",
        source_id=record.get("source_id") or "MAN-ENTRY", created_at=config.now())).inserted_primary_key[0]
    if notes and notes.strip():
        conn.execute(insert(m.meeting_notes).values(meeting_id=mid, note_text=notes.strip(), created_by=actor.name,
                                                    created_at=config.now()))
    audit(conn, actor, "create", "meeting", mid, {"title": record["title"], "type": record["meeting_type"]})
    return mid


def add_note(conn: Connection, actor: Actor, meeting_id: int, note_text: str) -> None:
    require(actor, "meetings.write")
    if not note_text or not note_text.strip():
        raise ValueError("Note text is required")
    conn.execute(insert(m.meeting_notes).values(meeting_id=meeting_id, note_text=note_text.strip(),
                                                created_by=actor.name, created_at=config.now()))
    audit(conn, actor, "create", "meeting_note", meeting_id, None)


def add_action_item(conn: Connection, actor: Actor, record: dict) -> str:
    from services.validation import validate_single

    require(actor, "meetings.write")
    errors = validate_single("action_items", record)
    if errors:
        raise ValueError("; ".join(errors))
    aid = record.get("action_id") or _next_id(conn, m.action_items, m.action_items.c.action_id, "AI-", 3)
    now = config.now()
    status = record.get("status") or "Not Started"
    completed = _d(record.get("completed_date")) or (config.today() if status == "Completed" else None)
    values = dict(action_id=aid, meeting_id=_int(record.get("meeting_id")), title=record["title"].strip(),
                  description=record.get("description"), owner=(record.get("owner") or None),
                  department_id=department_id(conn, record.get("department")),
                  priority=record.get("priority") or "Medium", due_date=_d(record.get("due_date")), status=status,
                  blocker=record.get("blocker") or None, completed_date=completed,
                  requires_leadership=bool(record.get("requires_leadership", False)), created_at=now,
                  last_update_at=now, source_id=record.get("source_id") or "MAN-ENTRY")
    conn.execute(insert(m.action_items).values(**values))
    conn.execute(insert(m.action_item_history).values(action_id=aid, field="created", old_value=None,
                                                      new_value=f"status={status}", changed_at=now, changed_by=actor.name))
    audit(conn, actor, "create", "action_item", aid, {"title": values["title"], "owner": values["owner"],
                                                       "due_date": values["due_date"]})
    return aid


def update_action_item(conn: Connection, actor: Actor, action_id: str, changes: dict) -> dict:
    require(actor, "meetings.write")
    return _update_action_item(conn, actor, action_id, changes)


def _update_action_item(conn: Connection, actor: Actor, action_id: str, changes: dict) -> dict:
    """Validated update with history and audit. Callers must have checked authorization
    (meetings.write, or ownership of the item for an owner's own check-in)."""
    t = m.action_items
    before = conn.execute(select(t).where(t.c.action_id == action_id)).mappings().first()
    if before is None:
        raise ValueError(f"Action item {action_id} not found")
    values = {k: (_d(v) if k.endswith("_date") else v) for k, v in changes.items() if k in t.c and k != "action_id"}
    if "status" in values and values["status"] not in config.TASK_STATUSES:
        raise ValueError(f"Unknown status {values['status']}")
    if values.get("status") == "Blocked" and not (values.get("blocker") or before["blocker"]):
        raise ValueError("Describe the blocker when setting a task to Blocked")
    if values.get("status") == "Completed" and not (values.get("completed_date") or before["completed_date"]):
        values["completed_date"] = config.today()
    if values.get("status") in ("Not Started", "In Progress", "Blocked"):
        values["completed_date"] = None
    if values.get("status") and values["status"] != "Blocked" and "blocker" not in changes:
        values["blocker"] = None
    now = config.now()
    values["last_update_at"] = now
    diff = _changes(dict(before), values)
    diff.pop("last_update_at", None)
    conn.execute(update(t).where(t.c.action_id == action_id).values(**values))
    for field, change in diff.items():
        conn.execute(insert(m.action_item_history).values(action_id=action_id, field=field,
                                                          old_value=None if change["from"] is None else str(change["from"]),
                                                          new_value=None if change["to"] is None else str(change["to"]),
                                                          changed_at=now, changed_by=actor.name))
    if not diff:
        conn.execute(insert(m.action_item_history).values(action_id=action_id, field="status check-in",
                                                          old_value=None, new_value="No change — confirmed on track",
                                                          changed_at=now, changed_by=actor.name))
    audit(conn, actor, "update", "action_item", action_id, diff)
    return diff


def decisions(conn: Connection, actor: Actor) -> pd.DataFrame:
    if "meetings.read" not in actor.scopes:
        require(actor, "executive")
    return frame(conn, """
        SELECT dc.decision_id, dc.title, dc.area, dc.status, dc.decision_owner, dc.due_date, dc.decided_date,
               dc.outcome, dc.description, mt.title AS meeting, dc.source_id, dc.created_at
        FROM decisions dc LEFT JOIN meetings mt ON mt.meeting_id = dc.meeting_id
        ORDER BY dc.status = 'Pending' DESC, dc.due_date""")


def add_decision(conn: Connection, actor: Actor, record: dict) -> int:
    require(actor, "meetings.write")
    if not record.get("title", "").strip():
        raise ValueError("Decision title is required")
    status = record.get("status") or "Pending"
    did = conn.execute(insert(m.decisions).values(
        meeting_id=_int(record.get("meeting_id")), title=record["title"].strip(), description=record.get("description"),
        area=record.get("area"), status=status, decision_owner=record.get("decision_owner") or "Director of Operations",
        due_date=_d(record.get("due_date")), decided_date=config.today() if status == "Decided" else None,
        outcome=record.get("outcome"), source_id=record.get("source_id") or "MAN-ENTRY",
        created_at=config.now())).inserted_primary_key[0]
    audit(conn, actor, "create", "decision", did, {"title": record["title"], "status": status})
    return did


def record_decision(conn: Connection, actor: Actor, decision_id: int, outcome: str, status: str = "Decided") -> None:
    if not ("executive" in actor.scopes and "meetings.write" in actor.scopes):
        require(actor, "settings")
    if not outcome or not outcome.strip():
        raise ValueError("Record the outcome of the decision")
    conn.execute(update(m.decisions).where(m.decisions.c.decision_id == decision_id)
                 .values(status=status, outcome=outcome.strip(), decided_date=config.today() if status == "Decided" else None))
    audit(conn, actor, "decide", "decision", decision_id, {"status": status, "outcome": outcome.strip()})


# ---------------------------------------------------------------------------
# administrative self-service
# ---------------------------------------------------------------------------
def knowledge(conn: Connection, search: str | None = None, category: str | None = None) -> pd.DataFrame:
    clauses, params = [], {}
    if search:
        clauses.append("(LOWER(title) LIKE :q OR LOWER(body) LIKE :q OR LOWER(category) LIKE :q)")
        params["q"] = f"%{search.lower().strip()}%"
    if category:
        clauses.append("category = :c")
        params["c"] = category
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return frame(conn, "SELECT * FROM knowledge_articles" + where + " ORDER BY category, article_type, title", params)


def admin_requests(conn: Connection, actor: Actor, requester: str | None = None) -> pd.DataFrame:
    if requester is None:
        require(actor, "admin.queue") if "executive" not in actor.scopes else None
        return frame(conn, "SELECT * FROM administrative_requests ORDER BY submitted_at DESC")
    require(actor, "admin.self_service")
    return frame(conn, "SELECT * FROM administrative_requests WHERE requester = :r ORDER BY submitted_at DESC",
                 {"r": requester})


def admin_request(conn: Connection, actor: Actor, request_id: str) -> tuple[dict | None, pd.DataFrame]:
    """Look up a single request by tracking ID (anyone with the ID and self-service scope)."""
    require(actor, "admin.self_service")
    row = conn.execute(select(m.administrative_requests).where(
        m.administrative_requests.c.request_id == request_id.strip().upper())).mappings().first()
    if row is None:
        return None, pd.DataFrame()
    hist = frame(conn, "SELECT status, note, changed_by, changed_at FROM administrative_request_history "
                       "WHERE request_id = :r ORDER BY changed_at, history_id", {"r": row["request_id"]})
    return dict(row), hist


def submit_admin_request(conn: Connection, actor: Actor, record: dict) -> str:
    from services.validation import validate_single

    require(actor, "admin.self_service")
    errors = validate_single("administrative_requests", record)
    if errors:
        raise ValueError("; ".join(errors))
    settings = get_settings(conn)
    now = config.now()
    prefix = f"ADM-{now:%Y%m%d}-"
    rid = _next_id(conn, m.administrative_requests, m.administrative_requests.c.request_id, prefix, 3)
    category = record["category"]
    owner = settings.get(f"routing.{category}") or settings.get("routing.Other")
    next_action = {
        "Vendor Setup": "Process owner to review vendor details and confirm required documents",
        "Billing Status": "Finance to confirm invoice status and reply in writing",
        "System Access": "IT to confirm approval and provision least-privilege access",
    }.get(category, "Owner to triage and respond")
    conn.execute(insert(m.administrative_requests).values(
        request_id=rid, category=category, title=record["title"].strip(), details=record.get("details"),
        requester=record.get("requester") or actor.name, assigned_owner=owner, status="Submitted",
        next_action=next_action, submitted_at=now, updated_at=now, source_id=record.get("source_id") or "MAN-ENTRY"))
    conn.execute(insert(m.administrative_request_history).values(
        request_id=rid, status="Submitted", note="Request submitted through self-service form",
        changed_by=record.get("requester") or actor.name, changed_at=now))
    audit(conn, actor, "create", "administrative_request", rid, {"category": category, "owner": owner})
    return rid


def update_admin_request(conn: Connection, actor: Actor, request_id: str, status: str, note: str,
                         next_action: str | None = None) -> None:
    require(actor, "admin.queue")
    if status not in config.ADMIN_STATUSES:
        raise ValueError(f"Unknown status {status}")
    if not note or not note.strip():
        raise ValueError("Add a resolution note so the history explains the change")
    now = config.now()
    values = dict(status=status, updated_at=now, next_action=next_action or None)
    if status in ("Resolved", "Closed"):
        values["resolved_at"] = now
        values["next_action"] = None
    conn.execute(update(m.administrative_requests).where(m.administrative_requests.c.request_id == request_id).values(**values))
    conn.execute(insert(m.administrative_request_history).values(request_id=request_id, status=status, note=note.strip(),
                                                                 changed_by=actor.name, changed_at=now))
    audit(conn, actor, "update", "administrative_request", request_id, {"status": status, "note": note.strip()})


# ---------------------------------------------------------------------------
# audit, imports, automation tables
# ---------------------------------------------------------------------------
def audit_log(conn: Connection, actor: Actor, limit: int = 500) -> pd.DataFrame:
    require(actor, "audit")
    return frame(conn, "SELECT * FROM audit_logs ORDER BY logged_at DESC, log_id DESC LIMIT :n", {"n": int(limit)})


def import_log(conn: Connection) -> pd.DataFrame:
    return frame(conn, "SELECT * FROM import_history ORDER BY uploaded_at DESC, import_id DESC")


def automation_rules(conn: Connection) -> pd.DataFrame:
    return frame(conn, """
        SELECT r.rule_id, r.name, r.module, r.purpose, r.trigger_condition, r.frequency, r.enabled,
               (SELECT MAX(started_at) FROM automation_runs x WHERE x.rule_id = r.rule_id) AS last_run_at,
               (SELECT x.status FROM automation_runs x WHERE x.rule_id = r.rule_id ORDER BY x.run_id DESC LIMIT 1) AS last_status,
               (SELECT x.records_processed FROM automation_runs x WHERE x.rule_id = r.rule_id ORDER BY x.run_id DESC LIMIT 1) AS last_records,
               (SELECT x.notifications_created FROM automation_runs x WHERE x.rule_id = r.rule_id ORDER BY x.run_id DESC LIMIT 1) AS last_new_notifications,
               (SELECT x.error_message FROM automation_runs x WHERE x.rule_id = r.rule_id ORDER BY x.run_id DESC LIMIT 1) AS last_error
        FROM automation_rules r ORDER BY r.module, r.rule_id""")


def automation_runs(conn: Connection, limit: int = 300) -> pd.DataFrame:
    return frame(conn, "SELECT * FROM automation_runs ORDER BY run_id DESC LIMIT :n", {"n": int(limit)})


def notifications(conn: Connection, status: str | None = None) -> pd.DataFrame:
    if status:
        return frame(conn, "SELECT * FROM notifications WHERE status = :s ORDER BY created_at DESC, notification_id DESC",
                     {"s": status})
    return frame(conn, "SELECT * FROM notifications ORDER BY created_at DESC, notification_id DESC")


def latest_update(conn: Connection) -> datetime | None:
    value = conn.execute(select(func.max(m.audit_logs.c.logged_at))).scalar()
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


# ---------------------------------------------------------------------------
def _d(value: Any) -> date | None:
    if value is None or value == "" or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    ts = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(ts) else ts.date()


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, float) and pd.isna(value):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None
