"""Intelligent meeting replacement — evidence-based, rule-driven.

Meeting necessity assessment (per recurring meeting, last 4 weeks of records):
  * "Replace with async update"  — status-update meeting that recorded no decisions
  * "Keep — decision forum"      — ≥ 0.5 decisions per occurrence, or a Decision Review
  * "Shorten or merge"           — everything else
Person-hours = duration × attendees, so the cost of each recurring meeting is visible.

Pre-meeting brief: what is open, blocked, overdue and waiting for a decision for that
meeting's items, which owners have already checked in asynchronously, and whether the
meeting can be skipped this week.

Update requests: ask owners of open items for an asynchronous check-in (written to the
outbox once per owner per day — idempotent, like every other rule).
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection, Engine

from database import queries as q
from services import config
from services.authentication import Actor, require
from services.notifications import Draft, insert_notification

WINDOW_WEEKS = 4


def series(conn: Connection, actor: Actor, as_of: date, weeks: int = WINDOW_WEEKS) -> pd.DataFrame:
    require(actor, "meetings.read")
    start = as_of - timedelta(weeks=weeks)
    mt = q.frame(conn, """
        SELECT mt.meeting_id, mt.title, mt.meeting_type, mt.meeting_date, mt.duration_minutes, mt.attendee_count,
               (SELECT COUNT(*) FROM decisions d WHERE d.meeting_id = mt.meeting_id) AS decisions,
               (SELECT COUNT(*) FROM action_items a WHERE a.meeting_id = mt.meeting_id) AS action_items
        FROM meetings mt WHERE mt.meeting_date >= :s AND mt.meeting_date <= :e""", {"s": start, "e": as_of})
    cols = ["title", "meeting_type", "occurrences", "per_week", "avg_minutes", "avg_attendees", "person_hours_per_week",
            "decisions", "decisions_per_meeting", "action_items", "verdict", "reason"]
    if mt.empty:
        return pd.DataFrame(columns=cols)
    mt["person_hours"] = mt.duration_minutes.fillna(0) * mt.attendee_count.fillna(1) / 60
    g = mt.groupby("title").agg(meeting_type=("meeting_type", "first"), occurrences=("meeting_id", "count"),
                                avg_minutes=("duration_minutes", "mean"), avg_attendees=("attendee_count", "mean"),
                                person_hours=("person_hours", "sum"), decisions=("decisions", "sum"),
                                action_items=("action_items", "sum")).reset_index()
    g["per_week"] = g.occurrences / weeks
    g["person_hours_per_week"] = g.person_hours / weeks
    g["decisions_per_meeting"] = g.decisions / g.occurrences

    def verdict(r):
        if r.meeting_type == "Decision Review" or r.decisions_per_meeting >= 0.5:
            return "Keep — decision forum", f"{r.decisions} decision(s) recorded in {r.occurrences} meeting(s)."
        if r.meeting_type == "Status Update" and r.decisions == 0:
            return ("Replace with async update",
                    f"{r.occurrences} status meeting(s), 0 decisions recorded; updates can be collected asynchronously.")
        return "Shorten or merge", f"{r.decisions} decision(s) in {r.occurrences} meeting(s); review agenda and length."

    g[["verdict", "reason"]] = g.apply(lambda r: pd.Series(verdict(r)), axis=1)
    order = {"Replace with async update": 0, "Shorten or merge": 1, "Keep — decision forum": 2}
    g = g.sort_values(["verdict", "person_hours_per_week"], key=lambda c: c.map(order) if c.name == "verdict" else -c)
    return g[cols].reset_index(drop=True)


def replaceable_summary(df: pd.DataFrame) -> dict:
    if df.empty:
        return dict(meetings_per_week=0.0, person_hours_per_week=0.0, series=0)
    r = df[df.verdict == "Replace with async update"]
    return dict(meetings_per_week=float(r.per_week.sum()), person_hours_per_week=float(r.person_hours_per_week.sum()),
                series=len(r))


def _series_items(conn: Connection, actor: Actor, title: str) -> pd.DataFrame:
    items = q.action_items(conn, actor)
    return items[items.meeting == title] if not items.empty else items


def pre_meeting_brief(conn: Connection, actor: Actor, title: str, as_of: date) -> dict:
    require(actor, "meetings.read")
    items = _series_items(conn, actor, title)
    mt = q.frame(conn, "SELECT MAX(meeting_date) AS last_date FROM meetings WHERE title = :t AND meeting_date <= :d",
                 {"t": title, "d": as_of})
    last = mt.last_date.iloc[0]
    open_ = items[items.status.isin(config.OPEN_TASK_STATUSES)].copy() if not items.empty else items
    t = pd.Timestamp(as_of)
    if not open_.empty:
        open_["overdue"] = open_.due_date.notna() & (open_.due_date < t)
        open_["due_soon"] = open_.due_date.notna() & (open_.due_date >= t) & (open_.due_date <= t + pd.Timedelta(days=3))
        since = last if pd.notna(last) else t - pd.Timedelta(days=7)
        open_["checked_in"] = open_.last_update_at.notna() & (open_.last_update_at >= since)
    blocked = open_[open_.status == "Blocked"] if not open_.empty else open_
    overdue = open_[open_.overdue] if not open_.empty else open_
    no_update = open_[~open_.checked_in] if not open_.empty else open_
    decisions = q.decisions(conn, actor)
    pending = decisions[(decisions.status == "Pending") & (decisions.meeting == title)] if not decisions.empty else decisions
    can_skip = blocked.empty and pending.empty and no_update.empty
    agenda = [f"Unblock: {r.title} ({r.owner or 'unassigned'}) — {r.blocker}" for r in blocked.itertuples()]
    agenda += [f"Decide: {r.title}" for r in pending.itertuples()]
    agenda += [f"Overdue: {r.title} ({r.owner or 'unassigned'}), due {r.due_date:%b %d}" for r in overdue.itertuples()
               if r.status != "Blocked"]
    if can_skip:
        recommendation = "All owners have updated asynchronously and nothing is blocked or awaiting a decision — this meeting can be cancelled this week."
    elif not blocked.empty or not pending.empty:
        recommendation = f"Hold a short session for {len(blocked) + len(pending)} item(s) that need discussion; skip round-robin updates."
    else:
        recommendation = f"Request updates from {no_update.owner.fillna('unassigned').nunique()} owner(s) first; the meeting may then be unnecessary."
    return dict(title=title, last_meeting=None if pd.isna(last) else pd.Timestamp(last).date(), open_items=open_,
                blocked=blocked, overdue=overdue, no_update=no_update, pending_decisions=pending, agenda=agenda,
                can_skip=can_skip, recommendation=recommendation)


def brief_markdown(b: dict) -> str:
    lines = [f"# Pre-meeting brief — {b['title']}", "",
             f"Last held: {b['last_meeting'] or 'no record'} · Generated {config.now():%Y-%m-%d %H:%M}", "",
             f"**Recommendation:** {b['recommendation']}", "", "## Agenda (exceptions only)"]
    lines += [f"- {a}" for a in b["agenda"]] or ["- Nothing needs live discussion."]
    lines += ["", f"## Open items ({len(b['open_items'])})"]
    for r in b["open_items"].itertuples() if not b["open_items"].empty else []:
        due = "no date" if pd.isna(r.due_date) else f"{r.due_date:%b %d}"
        lines.append(f"- {r.action_id} {r.title} — {r.owner or 'unassigned'}, {r.status}, due {due}"
                     + (" · checked in" if r.checked_in else " · no update yet"))
    return "\n".join(lines)


def request_updates(engine: Engine, actor: Actor, title: str, as_of: date) -> tuple[int, int]:
    """Send one asynchronous update request per owner (per day) to the outbox. Returns (created, suppressed)."""
    require(actor, "meetings.write")
    with engine.connect() as conn:
        b = pre_meeting_brief(conn, actor, title, as_of)
    owners = b["no_update"].groupby(b["no_update"].owner.fillna("Operations Coordinator")) if not b["no_update"].empty else []
    created = suppressed = 0
    with engine.begin() as conn:
        for owner, rows in owners:
            body = (f"Please update these items before '{title}' (takes under a minute in 'My Action Items'):\n"
                    + "\n".join(f"- {r.action_id} {r.title} (due {'—' if pd.isna(r.due_date) else f'{r.due_date:%b %d}'})"
                                for r in rows.itertuples()))
            ok = insert_notification(conn, Draft("ACT-STALE", f"UPDATE-REQ|{title}|{owner}|{as_of}", "update_request",
                                                 title[:60], owner, f"Update request: {len(rows)} item(s) before {title}",
                                                 body, "info"))
            created, suppressed = (created + 1, suppressed) if ok else (created, suppressed + 1)
        q.audit(conn, actor, "request_updates", "meeting_series", title[:60], {"created": created, "suppressed": suppressed})
    return created, suppressed


def owner_items(conn: Connection, actor: Actor, owner: str) -> pd.DataFrame:
    require(actor, "meetings.self_update")
    return q.frame(conn, """
        SELECT ai.action_id, ai.title, ai.status, ai.priority, ai.due_date, ai.blocker, ai.requires_leadership,
               ai.last_update_at, mt.title AS meeting
        FROM action_items ai LEFT JOIN meetings mt ON mt.meeting_id = ai.meeting_id
        WHERE ai.owner = :o AND ai.status IN ('Not Started','In Progress','Blocked')
        ORDER BY ai.due_date IS NULL, ai.due_date""", {"o": owner})


SIGNALS = {"On track": "In Progress", "At risk": "In Progress", "Blocked": "Blocked", "Done": "Completed"}


def check_in(conn: Connection, actor: Actor, owner: str, action_id: str, signal: str, note: str = "",
             blocker: str | None = None, needs_decision: bool = False) -> dict:
    """An owner's asynchronous status update on their own item (replaces answering in a status meeting)."""
    from sqlalchemy import insert, select

    from database import models as m

    require(actor, "meetings.self_update")
    if signal not in SIGNALS:
        raise ValueError(f"Choose one of: {', '.join(SIGNALS)}")
    row = conn.execute(select(m.action_items.c.owner, m.action_items.c.status)
                       .where(m.action_items.c.action_id == action_id)).mappings().first()
    if row is None:
        raise ValueError(f"{action_id} not found")
    if (row["owner"] or "") != owner:
        raise PermissionError("You can only update action items you own.")
    if signal == "Blocked" and not (blocker or "").strip():
        raise ValueError("Describe what is blocking you")
    changes = {"status": SIGNALS[signal]}
    if signal == "Blocked":
        changes["blocker"] = blocker.strip()
    if needs_decision:
        changes["requires_leadership"] = True
    diff = q._update_action_item(conn, actor, action_id, changes)  # ownership verified above
    conn.execute(insert(m.action_item_history).values(
        action_id=action_id, field="check-in", old_value=None,
        new_value=f"{signal}" + (f" — {note.strip()}" if note and note.strip() else ""),
        changed_at=config.now(), changed_by=owner))
    q.audit(conn, actor, "check_in", "action_item", action_id, {"signal": signal, "note": note, "owner": owner})
    return diff
