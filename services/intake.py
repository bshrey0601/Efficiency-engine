"""Unified data intake: preview → validate → approve → commit (all-or-nothing)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import Connection, Engine, insert, select

from database import models as m
from database import queries as q
from services import config
from services.authentication import ENTITY_WRITE_SCOPE, Actor, require
from services.source_tracking import register_import_source
from services.validation import ValidationResult, natural_key, validate_frame


def existing_keys(conn: Connection, entity: str) -> set:
    keys: set = set()
    if entity == "financial_transactions":
        df = q.frame(conn, "SELECT t.txn_id, t.invoice_ref, v.name AS vendor FROM financial_transactions t "
                           "LEFT JOIN vendors v ON v.vendor_id = t.vendor_id")
    elif entity == "recruitment_requisitions":
        df = q.frame(conn, "SELECT r.req_id, r.title, d.name AS department FROM recruitment_requisitions r "
                           "LEFT JOIN departments d ON d.department_id = r.department_id")
        keys |= {("title", str(t).lower(), None if pd.isna(dp) else str(dp).lower()) for t, dp in zip(df.title, df.department)}
    elif entity == "candidate_applications":
        df = q.frame(conn, "SELECT candidate_id, req_id FROM candidate_applications")
    elif entity == "action_items":
        df = q.frame(conn, "SELECT title, owner, due_date FROM action_items")
        df["due_date"] = df.due_date.dt.date.astype(str).replace("NaT", "None")
    elif entity == "meetings":
        df = q.frame(conn, "SELECT title, meeting_date FROM meetings")
        df["meeting_date"] = df.meeting_date.dt.date.astype(str)
    elif entity == "administrative_requests":
        df = q.frame(conn, "SELECT category, title, requester FROM administrative_requests")
    elif entity == "vendors":
        df = q.frame(conn, "SELECT name FROM vendors")
    else:
        return keys
    for rec in df.to_dict("records"):
        key = natural_key(entity, rec)
        if key is not None:
            keys.add(key)
    return keys


def reference_ids(conn: Connection, entity: str) -> dict[str, set]:
    if entity == "candidate_applications":
        return {
            "candidate_id": set(conn.execute(select(m.candidates.c.candidate_id)).scalars()),
            "req_id": set(conn.execute(select(m.recruitment_requisitions.c.req_id)).scalars()),
        }
    return {}


def preview(conn: Connection, entity: str, mapped: pd.DataFrame) -> ValidationResult:
    return validate_frame(entity, mapped, existing_keys(conn, entity), reference_ids(conn, entity), config.today())


def _insert(conn: Connection, actor: Actor, entity: str, rec: dict) -> None:
    rec = {k: v for k, v in rec.items() if k != "_row"}
    if entity == "financial_transactions":
        q.add_transaction(conn, actor, rec)
    elif entity == "recruitment_requisitions":
        q.add_requisition(conn, actor, rec)
    elif entity == "candidate_applications":
        q.add_application(conn, actor, rec)
    elif entity == "action_items":
        q.add_action_item(conn, actor, rec)
    elif entity == "meetings":
        q.add_meeting(conn, actor, rec)
    elif entity == "administrative_requests":
        q.submit_admin_request(conn, actor, rec)
    elif entity == "vendors":
        conn.execute(insert(m.vendors).values(name=rec["name"], status=rec.get("status") or "Pending Setup",
                                              owner=rec.get("owner"), source_id=rec.get("source_id"), created_at=config.now()))
        q.audit(conn, actor, "create", "vendor", rec["name"], None)
    else:
        raise ValueError(f"Unsupported entity {entity}")


def commit(engine: Engine, actor: Actor, result: ValidationResult, filename: str) -> int:
    """Insert every valid row in ONE transaction. If any row fails, nothing is written.

    Returns the import_history id. On failure, a 'Failed' import record is written in a
    separate transaction and the exception is re-raised.
    """
    require(actor, ENTITY_WRITE_SCOPE[result.entity])
    s = result.summary
    if result.valid.empty:
        raise ValueError("There are no valid rows to import.")
    try:
        with engine.begin() as conn:
            sid = register_import_source(conn, actor, result.entity, filename, len(result.valid))
            for rec in result.valid.to_dict("records"):
                rec = {k: (None if (isinstance(v, float) and pd.isna(v)) else v) for k, v in rec.items()}
                rec["source_id"] = sid
                try:
                    _insert(conn, actor, result.entity, rec)
                except Exception as exc:
                    raise ValueError(f"Row {rec.get('_row', '?')}: {exc}") from exc
            import_id = conn.execute(insert(m.import_history).values(
                entity=result.entity, filename=filename, uploaded_by=actor.name, uploaded_at=config.now(),
                rows_total=s["rows_total"], rows_valid=s["rows_valid"], rows_rejected=s["rows_rejected"],
                rows_duplicate=s["rows_duplicate"], status="Committed", source_id=sid,
                error_summary=None if result.issues.empty else f"{len(result.issues)} issue(s) reported at preview",
            )).inserted_primary_key[0]
            q.audit(conn, actor, "import", result.entity, import_id, {"file": filename, **s, "source_id": sid})
        return import_id
    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(insert(m.import_history).values(
                entity=result.entity, filename=filename, uploaded_by=actor.name, uploaded_at=config.now(),
                rows_total=s["rows_total"], rows_valid=0, rows_rejected=s["rows_rejected"],
                rows_duplicate=s["rows_duplicate"], status="Failed", source_id=None,
                error_summary=f"Rolled back — no rows written. {exc}"[:1000]))
            q.audit(conn, actor, "import_failed", result.entity, filename, str(exc)[:500])
        raise
