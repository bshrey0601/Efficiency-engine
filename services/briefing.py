"""Director Morning Briefing — a 60-second read generated from the records.

Sections: health line · KPI deltas vs. yesterday · today's priorities (Decision Center) ·
changes since yesterday · next 3 days · blocked work · financial outlook.
Every statement is computed from stored records; priorities come from the transparent
Decision Center score. Read time is estimated at 230 words per minute.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection

from database import queries as q
from services import config, decision_center as dc, forecasting, kpi_engine as k, snapshots
from services.authentication import Actor, can

WPM = 230


@dataclass
class Briefing:
    as_of: date
    mode: str
    headline: str
    kpis: list[k.KPI]
    deltas: dict
    priorities: pd.DataFrame
    since_yesterday: list[tuple[str, str]] = field(default_factory=list)
    upcoming: list[tuple[date, str, str]] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    outlook: tuple[str, str] | None = None
    decision_total: int = 0

    @property
    def read_seconds(self) -> int:
        words = len(re.findall(r"\w+", to_markdown(self)))
        return max(10, round(words / WPM * 60))


def _changes(conn: Connection, actor: Actor, as_of: date) -> list[tuple[str, str]]:
    y = as_of - timedelta(days=1)
    out: list[tuple[str, str]] = []
    if can(actor, "meetings.read") or can(actor, "executive"):
        items = q.action_items(conn, actor)
        if not items.empty:
            done = items[items.completed_date.notna() & (items.completed_date >= pd.Timestamp(y))]
            if len(done):
                out.append(("good", f"{len(done)} action item(s) completed: " + ", ".join(done.title.head(2))
                            + ("…" if len(done) > 2 else "")))
            slipped = items[items.status.isin(config.OPEN_TASK_STATUSES) & items.due_date.notna()
                            & (items.due_date >= pd.Timestamp(y)) & (items.due_date < pd.Timestamp(as_of))]
            if len(slipped):
                out.append(("critical", f"{len(slipped)} item(s) became overdue: " + ", ".join(
                    f"{r.title} ({r.owner or 'unassigned'})" for r in slipped.head(2).itertuples())))
            new = items[items.created_at >= pd.Timestamp(y)]
            if len(new):
                out.append(("info", f"{len(new)} new action item(s) captured"))
    hist = q.frame(conn, "SELECT h.to_stage, a.candidate_id, r.title FROM candidate_stage_history h "
                         "JOIN candidate_applications a ON a.application_id = h.application_id "
                         "JOIN recruitment_requisitions r ON r.req_id = a.req_id WHERE h.changed_at >= :s", {"s": y})
    if len(hist):
        out.append(("info", f"{len(hist)} candidate stage change(s): " + ", ".join(
            f"{r.candidate_id} → {r.to_stage}" for r in hist.head(2).itertuples())))
    dec = q.frame(conn, "SELECT title FROM decisions WHERE decided_date >= :s", {"s": y})
    if len(dec):
        out.append(("good", f"{len(dec)} decision(s) recorded: " + ", ".join(dec.title.head(2))))
    if can(actor, "finance.read"):
        tx = q.frame(conn, "SELECT amount, record_type FROM financial_transactions WHERE created_at >= :s", {"s": y})
        if len(tx):
            out.append(("info", f"{len(tx)} financial record(s) added ({k.money(float(tx.amount.sum()))})"))
    adm = q.frame(conn, "SELECT status, resolved_at, submitted_at FROM administrative_requests "
                        "WHERE submitted_at >= :s OR resolved_at >= :s", {"s": y})
    if len(adm):
        sub = int((adm.submitted_at >= pd.Timestamp(y)).sum())
        res = int((adm.resolved_at.notna() & (adm.resolved_at >= pd.Timestamp(y))).sum())
        out.append(("info", f"Admin requests: {sub} submitted, {res} resolved"))
    nt = q.frame(conn, "SELECT COUNT(*) AS n FROM notifications WHERE created_at >= :s", {"s": y})
    if int(nt.n.iloc[0]):
        out.append(("info", f"{int(nt.n.iloc[0])} automated reminder(s) sent to owners (outbox)"))
    if not out:
        out.append(("neutral", "No recorded changes since yesterday."))
    order = {"critical": 0, "good": 1, "info": 2, "neutral": 3}
    return sorted(out, key=lambda x: order.get(x[0], 9))[:3]


def _upcoming(conn: Connection, actor: Actor, as_of: date, days: int = 3) -> list[tuple[date, str, str]]:
    end = as_of + timedelta(days=days)
    rows: list[tuple[date, str, str]] = []
    if can(actor, "meetings.read") or can(actor, "executive"):
        items = q.action_items(conn, actor)
        if not items.empty:
            soon = items[items.status.isin(config.OPEN_TASK_STATUSES) & items.due_date.notna()
                         & (items.due_date >= pd.Timestamp(as_of)) & (items.due_date <= pd.Timestamp(end))]
            rows += [(r.due_date.date(), "Task due", f"{r.title} — {r.owner or 'unassigned'}") for r in soon.itertuples()]
    if can(actor, "recruitment.read") or can(actor, "executive"):
        apps = q.applications(conn, actor)
        if not apps.empty:
            act = apps[apps.status == "Active"]
            for r in act.itertuples():
                if pd.notna(r.interview_date) and as_of <= r.interview_date.date() <= end:
                    rows.append((r.interview_date.date(), "Interview", f"{r.candidate_id} · {r.role}"))
                if bool(r.decision_required) and pd.notna(r.decision_deadline) and as_of <= r.decision_deadline.date() <= end:
                    rows.append((r.decision_deadline.date(), "Hiring decision", f"{r.candidate_id} · {r.role}"))
    dec = q.frame(conn, "SELECT title, due_date FROM decisions WHERE status = 'Pending' AND due_date >= :s AND due_date <= :e",
                  {"s": as_of, "e": end})
    rows += [(r.due_date.date(), "Decision due", r.title) for r in dec.itertuples()]
    return sorted(rows, key=lambda x: x[0])[:3]


def build(conn: Connection, actor: Actor, as_of: date, settings: dict, mode: str, top: int = 3) -> Briefing:
    start, end = k.reporting_period("Last 30 days", as_of, int(settings.get("fiscal_year_start_month", 1)))
    kpis = k.primary_kpis(conn, actor, as_of, start, end, settings)
    deltas = snapshots.deltas(conn, as_of, {x.key: x.value for x in kpis})
    items = dc.active(dc.build_items(conn, actor, as_of, settings), as_of)
    blocked = []
    if can(actor, "meetings.read") or can(actor, "executive"):
        it = q.action_items(conn, actor)
        if not it.empty:
            blocked = [f"{r.title} — {r.owner or 'unassigned'}" for r in it[it.status == "Blocked"].itertuples()][:2]
    outlook = None
    if can(actor, "finance.read") or can(actor, "executive"):
        f = forecasting.forecast(conn, actor, as_of, settings)
        outlook = (f["warning"], f["warning_text"])
    act_today = int((items.band == "Act today").sum()) if not items.empty else 0
    bits = []
    bits.append(f"{act_today} item(s) need you today" if act_today else "Nothing needs you urgently today")
    b = kpis[0]
    if b.value is not None:
        bits.append(f"budget {b.display} used ({b.status_label.lower()})")
    h = kpis[1]
    if h.value is not None:
        bits.append(f"{int(h.numerator)} of {int(h.denominator)} open roles need a next step")
    o = kpis[2]
    if o.value is not None:
        bits.append(f"{o.display} of due tasks done on time")
    headline = "; ".join(bits) + "."
    return Briefing(as_of=as_of, mode=mode, headline=headline[0].upper() + headline[1:], kpis=kpis, deltas=deltas,
                    priorities=items.head(top), since_yesterday=_changes(conn, actor, as_of),
                    upcoming=_upcoming(conn, actor, as_of), blocked=blocked, outlook=outlook, decision_total=len(items))


def delta_text(kpi: k.KPI, d: dict) -> str:
    if not d or d.get("delta") is None:
        return "no history yet"
    v = d["delta"]
    if abs(v) < 0.05:
        return "unchanged"
    return f"{v:+.1f} pts"


def to_markdown(b: Briefing) -> str:
    lines = [f"# Morning briefing — {b.as_of:%a %b %d, %Y}", "", b.headline, ""]
    if b.mode == "demo":
        lines += [f"_{config.DEMO_LABEL}_", ""]
    lines.append("## Health (vs. yesterday)")
    for x in b.kpis:
        lines.append(f"- {x.name} **{x.display}** · {x.status_label.lower()} · {delta_text(x, b.deltas.get(x.key, {}))}")
    lines += ["", f"## Today's priorities ({len(b.priorities)} of {b.decision_total} open leadership items)"]
    for r in b.priorities.itertuples() if not b.priorities.empty else []:
        due = "" if r.due is None or pd.isna(r.due) else f" · due {r.due:%b %d}"
        lines.append(f"- **[{r.band}] {r.title}**{due} — {r.action}")
    if b.priorities.empty:
        lines.append("- Nothing requires a leadership decision.")
    lines += ["", "## Since yesterday"] + [f"- {t}" for _, t in b.since_yesterday]
    lines += ["", "## Next 3 days"] + ([f"- {d:%a %b %d} · {kind}: {txt}" for d, kind, txt in b.upcoming] or ["- Nothing scheduled."])
    if b.blocked:
        lines += ["", "## Blocked"] + [f"- {x}" for x in b.blocked]
    if b.outlook:
        lines += ["", "## Financial outlook", f"- {b.outlook[1]}"]
    return "\n".join(lines)
