"""Automation Impact Tracker — is the tool actually reducing administrative work?

Every metric is labelled with its basis:
  * Measured     — counted from records in this application (in demo mode, those records are synthetic)
  * Logged       — entered by a person (e.g. the Director's weekly status-checking hours)
  * Projection   — calculated from adjustable assumptions (never presented as a result)
  * Not measured — no data yet; the tracker says what to record
Baselines are case-study facts: 10 h/week (CS-01), 5 status meetings/week (CS-04), 60% (CS-05).
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection, delete, insert

from database import models as m
from database import queries as q
from services import config, meeting_insights, roi, self_service
from services.authentication import Actor, require


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def log_director_hours(conn: Connection, actor: Actor, week: date, hours: float, note: str | None = None) -> None:
    require(actor, "decisions.manage")
    if hours < 0 or hours > 80:
        raise ValueError("Hours must be between 0 and 80")
    wk = week_start(week)
    conn.execute(delete(m.time_logs).where(m.time_logs.c.week_start == wk).where(m.time_logs.c.measure == "director_status_hours"))
    conn.execute(insert(m.time_logs).values(week_start=wk, measure="director_status_hours", value=float(hours),
                                            note=(note or "").strip() or None, entered_by=actor.name, entered_at=config.now()))
    q.audit(conn, actor, "log_time", "time_log", str(wk), {"hours": hours})


def director_hours(conn: Connection) -> pd.DataFrame:
    return q.frame(conn, "SELECT week_start, value AS hours, note, entered_by, entered_at FROM time_logs "
                         "WHERE measure = 'director_status_hours' ORDER BY week_start")


def weekly_status_meetings(conn: Connection, as_of: date, weeks: int = 6) -> pd.DataFrame:
    start = week_start(as_of) - timedelta(weeks=weeks - 1)
    mt = q.frame(conn, "SELECT meeting_date, meeting_type, duration_minutes, attendee_count FROM meetings "
                       "WHERE meeting_date >= :s AND meeting_date <= :e", {"s": start, "e": as_of})
    rows = []
    for w in range(weeks):
        ws = start + timedelta(weeks=w)
        we = ws + timedelta(days=6)
        sub = mt[(mt.meeting_date >= pd.Timestamp(ws)) & (mt.meeting_date <= pd.Timestamp(we)) & (mt.meeting_type == "Status Update")] \
            if not mt.empty else mt
        ph = float((sub.duration_minutes.fillna(0) * sub.attendee_count.fillna(1)).sum() / 60) if not sub.empty else 0.0
        rows.append(dict(week=ws, status_meetings=len(sub), person_hours=ph, complete=we < as_of))
    return pd.DataFrame(rows)


def metrics(conn: Connection, actor: Actor, as_of: date) -> list[dict]:
    require(actor, "reports")
    out: list[dict] = []
    logs = director_hours(conn)
    recent = logs.tail(4)
    if recent.empty:
        out.append(dict(metric="Director status-checking hours / week", baseline="10 h", baseline_source="CS-01",
                        current="—", basis="Not measured",
                        note="Log the Director's hours weekly below to measure the real change against the 10-hour baseline."))
    else:
        avg = float(recent.hours.mean())
        out.append(dict(metric="Director status-checking hours / week", baseline="10 h", baseline_source="CS-01",
                        current=f"{avg:.1f} h (avg of last {len(recent)} logged week(s))", basis="Logged",
                        note=f"{10 - avg:+.1f} h/week vs. baseline" if avg <= 10 else f"{avg - 10:.1f} h above baseline"))
    wk = weekly_status_meetings(conn, as_of)
    done = wk[wk.complete]
    if done.empty or done.status_meetings.sum() == 0:
        out.append(dict(metric="Status-update meetings / week", baseline="5", baseline_source="CS-04", current="—",
                        basis="Not measured", note="No status-update meetings recorded in complete weeks yet."))
    else:
        last = done.iloc[-1]
        out.append(dict(metric="Status-update meetings / week", baseline="5", baseline_source="CS-04",
                        current=f"{int(last.status_meetings)} (week of {last.week:%b %d}) · {last.person_hours:.1f} person-hours",
                        basis="Measured", note="Counted from meeting records."))
    ser = meeting_insights.series(conn, actor, as_of) if "meetings.read" in actor.scopes else pd.DataFrame()
    rep = meeting_insights.replaceable_summary(ser) if not ser.empty else dict(meetings_per_week=0, person_hours_per_week=0)
    out.append(dict(metric="Status meetings that could be replaced", baseline="—", baseline_source="",
                    current=f"{rep['meetings_per_week']:.1f} / week · {rep['person_hours_per_week']:.1f} person-hours",
                    basis="Measured" if not ser.empty else "Not measured",
                    note="From the meeting-necessity assessment (status meetings with no decisions recorded)."))
    adm = q.frame(conn, "SELECT category, submitted_at FROM administrative_requests WHERE submitted_at >= :s",
                  {"s": as_of - timedelta(days=28)})
    share = adm.category.isin(config.ADMIN_CATEGORIES[:3]).mean() * 100 if not adm.empty else None
    out.append(dict(metric="Admin requests (last 4 weeks)", baseline="60% in 3 topics", baseline_source="CS-05",
                    current="—" if adm.empty else f"{len(adm)} requests · {share:.0f}% in the 3 topics",
                    basis="Measured" if not adm.empty else "Not measured", note="Counted from administrative requests."))
    d = self_service.deflection(conn, as_of)
    out.append(dict(metric="Self-service deflection rate", baseline="0% (no self-service existed)",
                    baseline_source="Assumption", current="—" if d["rate"] is None else
                    f"{d['rate']:.0f}% ({d['deflected']} of {d['interactions']} interactions)",
                    basis="Measured" if d["interactions"] else "Not measured",
                    note="Deflected = answer found and no request in the same category within 24 h."))
    runs = q.frame(conn, "SELECT COUNT(DISTINCT run_group) AS runs, COALESCE(SUM(notifications_created),0) AS created, "
                         "COALESCE(SUM(duplicates_suppressed),0) AS suppressed FROM automation_runs WHERE started_at >= :s",
                   {"s": as_of - timedelta(days=7)})
    r = runs.iloc[0]
    out.append(dict(metric="Automation runs (last 7 days)", baseline="0 (manual follow-up)", baseline_source="CS-04",
                    current=f"{int(r.runs)} runs · {int(r.created)} reminders · {int(r.suppressed)} duplicates prevented",
                    basis="Measured" if int(r.runs) else "Not measured", note="From the automation run log."))
    snaps = q.frame(conn, "SELECT snapshot_date, value FROM kpi_snapshots WHERE kpi_key = 'ontime' ORDER BY snapshot_date")
    if len(snaps.dropna()) >= 2:
        s2 = snaps.dropna()
        out.append(dict(metric="On-time completion (30-day window)", baseline=f"{s2.value.iloc[0]:.1f}% ({s2.snapshot_date.iloc[0]:%b %d})",
                        baseline_source="KPI history", current=f"{s2.value.iloc[-1]:.1f}% ({s2.snapshot_date.iloc[-1]:%b %d})",
                        basis="Measured", note="From daily KPI snapshots."))
    ex = q.frame(conn, "SELECT status, first_seen, resolved_at FROM exception_states")
    res = ex[ex.status == "Resolved"] if not ex.empty else ex
    if not res.empty:
        days = (res.resolved_at.dt.normalize() - res.first_seen).dt.days
        out.append(dict(metric="Leadership items resolved", baseline="—", baseline_source="",
                        current=f"{len(res)} resolved · median {days.median():.0f} day(s) to resolve · {int((ex.status != 'Resolved').sum())} still open",
                        basis="Measured", note="From the Decision Center lifecycle."))
    else:
        out.append(dict(metric="Leadership items resolved", baseline="—", baseline_source="", current="—",
                        basis="Not measured", note="Resolve items in the Decision Center to measure time-to-resolution."))
    if not recent.empty:
        rec_h = max(0.0, 10 - float(recent.hours.mean()))
        out.append(dict(metric="Director time recovered", baseline="—", baseline_source="CS-01",
                        current=f"{rec_h:.1f} h / week", basis="Logged", note="10 h baseline minus logged hours."))
    else:
        proj = roi.calculate(roi.SCENARIOS["Moderate"])
        out.append(dict(metric="Director time recovered", baseline="—", baseline_source="CS-01",
                        current=f"{proj['director_hours_week']:.1f} h / week (moderate scenario)", basis="Projection",
                        note="Projection from adjustable assumptions — replace with logged hours during the pilot."))
    return out
