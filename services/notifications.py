"""Notification outbox.

In this proof of concept every notification is written to a local outbox
(table ``notifications``). Nothing is emailed or posted. External delivery
(Microsoft Teams via a Workflows webhook, or email through an approved relay)
requires approved credentials, explicit configuration and organizational
authorization — see docs/security_and_privacy.md. ``deliver_pending`` accepts
a sender function so that a reviewed delivery adapter can be plugged in
later; no adapter ships with this repository.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable

from sqlalchemy import Connection, insert, select, update

from database import models as m
from database.queries import audit
from services import config
from services.authentication import Actor, require


@dataclass(frozen=True)
class Draft:
    rule_id: str
    dedupe_key: str
    entity_type: str | None
    entity_id: str | None
    recipient: str
    subject: str
    body: str
    severity: str = "info"


def insert_notification(conn: Connection, draft: Draft) -> bool:
    """Insert a notification once. Returns False if the dedupe key already exists (idempotent)."""
    exists = conn.execute(select(m.notifications.c.notification_id)
                          .where(m.notifications.c.dedupe_key == draft.dedupe_key)).first()
    if exists:
        return False
    now = config.now()
    nested = conn.begin_nested()  # savepoint: a unique-key race cannot poison the outer transaction
    try:
        conn.execute(insert(m.notifications).values(
            rule_id=draft.rule_id, dedupe_key=draft.dedupe_key, entity_type=draft.entity_type,
            entity_id=draft.entity_id, recipient=draft.recipient or "Operations Coordinator",
            channel="Local outbox", subject=draft.subject[:300], body=draft.body, severity=draft.severity,
            status="Pending", created_at=now, updated_at=now))
        nested.commit()
        return True
    except Exception as exc:  # IntegrityError on the unique dedupe_key
        nested.rollback()
        if "unique" in str(exc).lower() or "constraint" in str(exc).lower():
            return False
        raise


def acknowledge(conn: Connection, actor: Actor, notification_ids: list[int]) -> int:
    require(actor, "automation.run")
    if not notification_ids:
        return 0
    res = conn.execute(update(m.notifications)
                       .where(m.notifications.c.notification_id.in_([int(i) for i in notification_ids]))
                       .where(m.notifications.c.status != "Acknowledged")
                       .values(status="Acknowledged", acknowledged_by=actor.name, updated_at=config.now()))
    audit(conn, actor, "acknowledge", "notification", ",".join(map(str, notification_ids)), None)
    return res.rowcount or 0


def delivery_status() -> dict:
    enabled = os.getenv("EE_NOTIFICATION_DELIVERY", "").lower() == "enabled"
    return {
        "configured": False,
        "requested": enabled,
        "message": "External delivery is not configured. Notifications are generated into the local outbox only; "
                   "no email or Teams message is sent." + (" (EE_NOTIFICATION_DELIVERY is set, but no approved "
                                                           "delivery adapter is installed.)" if enabled else ""),
    }


def deliver_pending(conn: Connection, actor: Actor, sender: Callable[[dict], None], limit: int = 50) -> dict:
    """Deliver pending notifications with an approved sender. Marks each Sent or Failed.

    ``sender`` must raise on failure. It is supplied by the caller (tests use a fake sender);
    the application UI does not call this function because no delivery channel is approved.
    """
    require(actor, "automation.run")
    rows = conn.execute(select(m.notifications).where(m.notifications.c.status == "Pending")
                        .order_by(m.notifications.c.notification_id).limit(limit)).mappings().all()
    sent = failed = 0
    for row in rows:
        try:
            sender(dict(row))
            status, sent = "Sent", sent + 1
        except Exception:  # noqa: BLE001 - any delivery error marks the message Failed
            status, failed = "Failed", failed + 1
        conn.execute(update(m.notifications).where(m.notifications.c.notification_id == row["notification_id"])
                     .values(status=status, updated_at=config.now()))
    audit(conn, actor, "deliver", "notification", None, {"sent": sent, "failed": failed})
    return {"sent": sent, "failed": failed}
