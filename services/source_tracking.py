"""Source registration and provenance lookups (category A–D source model)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import Connection, func, insert, select

from database import models as m
from database import queries as q
from services import config
from services.authentication import Actor


def register_import_source(conn: Connection, actor: Actor, entity: str, filename: str, rows: int) -> str:
    n = (conn.execute(select(func.count()).select_from(m.data_sources)
                      .where(m.data_sources.c.source_id.like("IMP-%"))).scalar() or 0) + 1
    sid = f"IMP-{n:04d}"
    conn.execute(insert(m.data_sources).values(
        source_id=sid, title=f"Import of {rows} {entity.replace('_', ' ')} record(s) from {filename}",
        category="internal_record", reference=filename, location=None, publication_date=None,
        access_date=config.today(), last_updated=config.now(),
        verification_status="Imported by user — pending verification by data owner",
        related_records=entity, quality_notes=f"Uploaded by {actor.name} ({actor.role})"))
    return sid


def category_label(category: str) -> str:
    return config.SOURCE_CATEGORIES.get(category, category)


def provenance(conn: Connection, actor: Actor, entity_type: str, entity_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Audit history for a record plus its registered source."""
    hist = q.frame(conn, "SELECT logged_at, actor, role, action, details FROM audit_logs "
                         "WHERE entity_type = :t AND entity_id = :i ORDER BY logged_at DESC",
                   {"t": entity_type, "i": str(entity_id)})
    table_map = {
        "financial_transaction": ("financial_transactions", "txn_id"),
        "requisition": ("recruitment_requisitions", "req_id"),
        "action_item": ("action_items", "action_id"),
        "administrative_request": ("administrative_requests", "request_id"),
        "candidate": ("candidates", "candidate_id"),
    }
    src = pd.DataFrame()
    if entity_type in table_map:
        table, key = table_map[entity_type]  # fixed whitelist — never user input
        row = q.frame(conn, f"SELECT source_id FROM {table} WHERE {key} = :i", {"i": str(entity_id)})
        if not row.empty:
            src = q.frame(conn, "SELECT * FROM data_sources WHERE source_id = :s", {"s": row.source_id.iloc[0]})
    return hist, src
