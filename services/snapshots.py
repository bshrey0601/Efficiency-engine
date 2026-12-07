"""Daily KPI snapshots → day-over-day deltas and short trends.

* Today's row (basis = "live") is refreshed whenever it is requested, so it always
  matches the dashboard.
* Missing earlier days are filled once by recomputing the same KPI functions at that
  business date (basis = "recomputed"). Budget and on-time completion recompute
  exactly from dated records; the hiring rate is recomputed from *current*
  requisition records at the earlier date, which is labelled in the UI.
* Past rows are never overwritten, so history cannot be rewritten after the fact.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection, Engine, delete, insert, select

from database import models as m
from database import queries as q
from services import config, kpi_engine as k
from services.authentication import SYSTEM, Actor

KPI_KEYS = ("budget", "hiring", "ontime")
LABEL = {"budget": "Budget Utilization", "hiring": "Hiring Exception Rate", "ontime": "On-Time Completion Rate"}
# Lower is better for the hiring exception rate; higher is better for on-time completion.
BETTER_WHEN_LOWER = {"hiring"}


def _kpis_at(conn: Connection, actor: Actor, d: date, settings: dict) -> list[k.KPI]:
    start, end = k.reporting_period("Last 30 days", d, int(settings.get("fiscal_year_start_month", 1)))
    return k.primary_kpis(conn, actor, d, start, end, settings)


def _rows(kpis: list[k.KPI], d: date, basis: str) -> list[dict]:
    return [dict(snapshot_date=d, kpi_key=x.key, value=x.value, numerator=x.numerator, denominator=x.denominator,
                 status=x.status, basis=basis, created_at=config.now()) for x in kpis]


def ensure_snapshots(engine: Engine, as_of: date | None = None, days: int = 14, actor: Actor = SYSTEM) -> int:
    """Upsert today's live snapshot and backfill missing earlier days. Returns rows written."""
    with engine.begin() as conn:
        return ensure_snapshots_conn(conn, as_of, days, actor)


def ensure_snapshots_conn(conn: Connection, as_of: date | None = None, days: int = 14, actor: Actor = SYSTEM) -> int:
    as_of = as_of or config.today()
    written = 0
    if True:
        settings = q.get_settings(conn)
        have = set(pd.to_datetime(pd.Series(conn.execute(
            select(m.kpi_snapshots.c.snapshot_date).where(m.kpi_snapshots.c.snapshot_date >= as_of - timedelta(days=days))
        ).scalars().all()), errors="coerce").dt.date)
        for i in range(days, 0, -1):
            d = as_of - timedelta(days=i)
            if d not in have:
                conn.execute(insert(m.kpi_snapshots), _rows(_kpis_at(conn, actor, d, settings), d, "recomputed"))
                written += 3
        conn.execute(delete(m.kpi_snapshots).where(m.kpi_snapshots.c.snapshot_date == as_of))
        conn.execute(insert(m.kpi_snapshots), _rows(_kpis_at(conn, actor, as_of, settings), as_of, "live"))
        written += 3
    return written


def history(conn: Connection, days: int = 14, as_of: date | None = None) -> pd.DataFrame:
    as_of = as_of or config.today()
    return q.frame(conn, "SELECT snapshot_date, kpi_key, value, numerator, denominator, status, basis "
                         "FROM kpi_snapshots WHERE snapshot_date >= :s AND snapshot_date <= :e ORDER BY snapshot_date",
                   {"s": as_of - timedelta(days=days), "e": as_of})


def deltas(conn: Connection, as_of: date | None = None, current: dict | None = None) -> dict[str, dict]:
    """KPI value now vs. yesterday's snapshot. Pass ``current`` (live KPI values) so the delta
    reflects edits made today; otherwise today's stored snapshot is used."""
    as_of = as_of or config.today()
    h = history(conn, 2, as_of)
    out: dict[str, dict] = {}
    for key in KPI_KEYS:
        rows = h[h.kpi_key == key].sort_values("snapshot_date")
        today = rows[rows.snapshot_date.dt.date == as_of]
        prev = rows[rows.snapshot_date.dt.date == as_of - timedelta(days=1)]
        if current is not None and key in current:
            t = None if current[key] is None else float(current[key])
        else:
            t = None if today.empty or pd.isna(today.value.iloc[0]) else float(today.value.iloc[0])
        y = None if prev.empty or pd.isna(prev.value.iloc[0]) else float(prev.value.iloc[0])
        delta = None if t is None or y is None else t - y
        if delta is None or abs(delta) < 0.05:
            direction = "flat"
        else:
            improved = (delta < 0) if key in BETTER_WHEN_LOWER else (delta > 0)
            direction = "better" if improved else "worse"
        if key == "budget" and direction != "flat":
            direction = "neutral"  # spending more is not inherently good or bad
        out[key] = dict(today=t, yesterday=y, delta=delta, direction=direction,
                        basis=None if prev.empty else prev.basis.iloc[0])
    return out
