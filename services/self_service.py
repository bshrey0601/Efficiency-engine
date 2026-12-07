"""Self-service answers from live records (least privilege) and deflection measurement.

Employees can check the status of an invoice, a vendor setup or a request without
finance access: lookups return status fields only — never amounts or other records.

Deflection follows a published, transparent definition (ServiceNow's "Now on Now"
practice): a self-service interaction counts as deflected when the answer was found and
the same person did not submit a request in the same category within 24 hours.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection, insert

from database import models as m
from database import queries as q
from services import config
from services.authentication import Actor, require


def log(conn: Connection, actor: Actor, channel: str, category: str, outcome: str, reference: str | None = None) -> None:
    conn.execute(insert(m.self_service_events).values(created_at=config.now(), actor=actor.name, channel=channel,
                                                      category=category, outcome=outcome, reference=(reference or "")[:120]))


def invoice_status(conn: Connection, actor: Actor, invoice_ref: str) -> dict | None:
    require(actor, "admin.self_service")
    ref = (invoice_ref or "").strip()
    if len(ref) < 4:
        raise ValueError("Enter the full invoice reference")
    df = q.frame(conn, """
        SELECT t.invoice_ref, v.name AS vendor, t.approval_status, t.payment_status, t.updated_at
        FROM financial_transactions t LEFT JOIN vendors v ON v.vendor_id = t.vendor_id
        WHERE UPPER(t.invoice_ref) = UPPER(:r) AND t.record_type = 'Actual'
        ORDER BY t.updated_at DESC""", {"r": ref})
    log(conn, actor, "billing_lookup", "Billing Status", "answered" if not df.empty else "not_found", ref)
    if df.empty:
        return None
    r = df.iloc[0]
    if r.approval_status == "Pending":
        meaning = "Received and waiting for approval. Payment is scheduled after approval."
    elif r.approval_status == "Rejected":
        meaning = "Rejected — contact the Billing Status process owner."
    elif r.payment_status == "Paid":
        meaning = "Approved and paid."
    else:
        meaning = "Approved and queued for payment."
    return dict(invoice_ref=r.invoice_ref, vendor=r.vendor, approval_status=r.approval_status,
                payment_status=r.payment_status, last_updated=r.updated_at, meaning=meaning, records=len(df))


def vendor_status(conn: Connection, actor: Actor, name: str) -> list[dict]:
    require(actor, "admin.self_service")
    term = (name or "").strip()
    if len(term) < 3:
        raise ValueError("Enter at least 3 characters of the vendor name")
    df = q.frame(conn, "SELECT name, status, created_at FROM vendors WHERE LOWER(name) LIKE :n ORDER BY name LIMIT 5",
                 {"n": f"%{term.lower()}%"})
    log(conn, actor, "vendor_lookup", "Vendor Setup", "answered" if not df.empty else "not_found", term)
    return [dict(name=r.name, status=r.status, since=r.created_at) for r in df.itertuples()]


def deflection(conn: Connection, as_of: date, days: int = 28) -> dict:
    start = pd.Timestamp(as_of - timedelta(days=days))
    ev = q.frame(conn, "SELECT created_at, actor, channel, category, outcome FROM self_service_events WHERE created_at >= :s",
                 {"s": start})
    req = q.frame(conn, "SELECT submitted_at, requester, category FROM administrative_requests WHERE submitted_at >= :s",
                  {"s": start})
    if ev.empty:
        return dict(interactions=0, answered=0, deflected=0, rate=None, requests=len(req))
    answered = ev[ev.outcome == "answered"]
    deflected = 0
    for r in answered.itertuples():
        follow = req[(req.requester == r.actor) & (req.category == r.category) & (req.submitted_at >= r.created_at)
                     & (req.submitted_at <= r.created_at + pd.Timedelta(hours=24))]
        deflected += int(follow.empty)
    return dict(interactions=len(ev), answered=len(answered), deflected=deflected,
                rate=deflected / len(ev) * 100 if len(ev) else None, requests=len(req))
