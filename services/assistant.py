"""Intelligent Operations Assistant — deterministic, no external AI required.

Questions are matched to a fixed set of intents. Each intent calls a validated
query function from the data-access layer (which enforces role scopes) and
returns an answer with sources, reporting period, freshness and — when
asked — the calculation. The assistant never generates SQL, never writes to
the database and never invents records: if the data is not there it says so.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection

from database import queries as q
from services import config, kpi_engine as k
from services.authentication import AccessDenied, Actor, can

EXPLAIN = re.compile(r"\b(how (is|was|do you|did you)\b.*calculat|explain|formula|calculation|show (the )?math)", re.I)


@dataclass
class Answer:
    intent: str
    text: str
    sources: list[str] = field(default_factory=list)
    period: str | None = None
    last_updated: str | None = None
    calculation: str | None = None
    table: pd.DataFrame | None = None
    denied: bool = False
    unavailable: bool = False


INTENTS: list[tuple[str, list[str], str]] = [
    ("vendor_howto", [r"vendor (setup|set up|onboard)", r"set ?up (a |new )?vendor", r"new vendor", r"add (a )?vendor"], "admin.self_service"),
    ("billing_howto", [r"billing status", r"invoice status", r"been paid", r"status of (my|an|the) (invoice|bill)", r"check .*(bill|invoice|payment)"], "admin.self_service"),
    ("access_howto", [r"system access", r"request access", r"access to (a |the )?(system|tool|application|workspace)", r"permission", r"\blog ?in\b"], "admin.self_service"),
    ("budget_remaining", [r"budget.*(remain|left|available)", r"(remain|left|available).*budget", r"headroom", r"how much .*left"], "finance.read|executive"),
    ("budget_utilization", [r"utili[sz]ation", r"budget.*(used|spent|consum)", r"how much .*(spent|used)", r"spend to date", r"burn"], "finance.read|executive"),
    ("invoices_attention", [r"invoice", r"approvals?", r"duplicate", r"financial exception", r"finance exception", r"payment"], "finance.read"),
    ("open_roles", [r"\broles?\b", r"position", r"requisition", r"hiring", r"open jobs?"], "recruitment.read|executive"),
    ("candidate_followups", [r"candidate", r"follow[- ]?ups?", r"interview"], "recruitment.read"),
    ("overdue_actions", [r"overdue", r"\blate\b", r"past due", r"slipp", r"behind"], "meetings.read|executive"),
    ("task_owners", [r"who owns", r"\bowners?\b", r"assigned", r"outstanding (tasks?|items?|action)", r"responsible"], "meetings.read|executive"),
    ("director_decisions", [r"decision", r"director", r"leadership", r"escalat", r"my attention"], "executive"),
    ("changes", [r"chang", r"what'?s new", r"since last", r"this week", r"lately"], "executive"),
    ("kpis", [r"\bkpis?\b", r"health", r"overview", r"summary", r"how are we doing", r"status of (the )?department"], "executive"),
]

SUGGESTED = [
    "What is our current budget utilization?",
    "How much budget remains?",
    "Which invoices require attention?",
    "Which recruitment roles remain open?",
    "Which candidates require follow-up?",
    "Which action items are overdue?",
    "Who owns the outstanding tasks?",
    "What decisions require the Director's attention?",
    "What changed this week?",
    "How can I submit a vendor setup request?",
    "How is the hiring exception rate calculated?",
]


def match_intent(question: str) -> str | None:
    text = question.lower()
    best, best_score = None, 0
    howto = bool(re.search(r"\bhow (do|can|should) i\b|\bwhere (do|can) i\b|\bsubmit\b|\brequest\b", text))
    for intent, patterns, _ in INTENTS:
        score = sum(1 for p in patterns if re.search(p, text))
        if score and intent.endswith("_howto") and howto:
            score += 2
        if score > best_score:
            best, best_score = intent, score
    return best


def _scope_for(intent: str) -> str:
    return next(s for i, _, s in INTENTS if i == intent)


def _allowed(actor: Actor, scope_expr: str) -> bool:
    return any(can(actor, s) for s in scope_expr.split("|"))


def _fresh(conn: Connection, table: str, column: str) -> str | None:
    # table/column come from the fixed handler code below, never from the question.
    df = q.frame(conn, f"SELECT MAX({column}) AS last_updated FROM {table}")
    v = df["last_updated"].iloc[0]
    return None if pd.isna(v) else pd.Timestamp(v).strftime("%Y-%m-%d %H:%M")


def _kb(conn: Connection, category: str, intent: str) -> Answer:
    arts = q.knowledge(conn, category=category)
    lines = [f"**{category} requests** — use the standardized *{category}* form in **Administrative Self-Service → "
             "Submit a request**. You'll get a tracking ID, an assigned owner and a status you can check yourself."]
    official = arts[arts.approval_status.str.startswith("Approved")] if not arts.empty else arts
    if official.empty:
        lines.append(f"\n{config.PROCEDURE_MISSING}")
    tpl = arts[arts.article_type == "SOP Template"] if not arts.empty else arts
    if not tpl.empty:
        lines.append(f"\nA *proposed* checklist is available in the knowledge center ({config.PROPOSED_TEMPLATE_LABEL})")
    return Answer(intent, "\n".join(lines), sources=sorted(set(arts.source_id)) if not arts.empty else [],
                  last_updated=None if arts.empty else str(arts.revision_date.max().date()))


def answer(conn: Connection, actor: Actor, question: str, as_of: date | None = None) -> Answer:
    as_of = as_of or config.today()
    question = (question or "").strip()
    if not question:
        return Answer("none", "Ask a question about budget, recruitment, action items, decisions or admin requests.")
    intent = match_intent(question)
    explain = bool(EXPLAIN.search(question))
    if intent is None and explain:
        intent = "kpis"
    if intent is None:
        return Answer("unknown", "I can answer questions about these topics only:\n\n" +
                      "\n".join(f"- {s}" for s in SUGGESTED) +
                      "\n\nI only answer from records stored in this application, so I won't guess beyond them.")
    scope = _scope_for(intent)
    if not _allowed(actor, scope):
        return Answer(intent, f"Your role (**{actor.role}**) is not authorized to view this information. "
                              "Ask the Director of Operations or the data owner, or use Administrative Self-Service "
                              "for general questions.", denied=True)
    try:
        return _HANDLERS[intent](conn, actor, as_of, explain)
    except AccessDenied:
        return Answer(intent, f"Your role (**{actor.role}**) is not authorized to view this information.", denied=True)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------
def _settings(conn):
    return q.get_settings(conn)


def _budget(conn, actor, as_of, explain, remaining=False) -> Answer:
    kpi = k.budget_utilization(conn, actor, as_of, _settings(conn))
    d = kpi.details
    fresh = _fresh(conn, "financial_transactions", "updated_at")
    if kpi.value is None:
        text = config.UNAVAILABLE_MSG
        if d.get("approved"):
            text = (f"The approved budget is **{k.money(d['approved'])}** (source {', '.join(kpi.sources)}). "
                    f"Actual expenditure has not been supplied, so {'remaining budget' if remaining else 'utilization'} "
                    f"cannot be calculated.\n\n{config.UNAVAILABLE_MSG}")
        return Answer("budget", text, kpi.sources, kpi.period_label, fresh, kpi.formula if explain else None, unavailable=True)
    if remaining:
        text = (f"**{k.money(d['remaining'])}** of the {k.money(d['approved'])} approved budget remains after approved "
                f"actual spend. After **{k.money(d['commitments'])}** of open commitments, "
                f"**{k.money(d['remaining_after_commitments'])}** is uncommitted.")
        if d.get("pending_actuals"):
            text += f" A further {k.money(d['pending_actuals'])} of expenditure is awaiting approval."
    else:
        text = (f"Budget utilization is **{kpi.display}** — {k.money(d['actual'])} of {k.money(d['approved'])} "
                f"— {kpi.period_label}. {kpi.headline}.")
    calc = f"{kpi.formula}\n\n{kpi.explanation}" if explain else None
    return Answer("budget", text, kpi.sources, kpi.period_label, fresh, calc)


def h_budget_utilization(conn, actor, as_of, explain):
    return _budget(conn, actor, as_of, explain)


def h_budget_remaining(conn, actor, as_of, explain):
    return _budget(conn, actor, as_of, explain, remaining=True)


def h_invoices(conn, actor, as_of, explain):
    exc = k.finance_exceptions(conn, actor, as_of, _settings(conn))
    fresh = _fresh(conn, "financial_transactions", "updated_at")
    if q.transactions(conn, actor).empty:
        return Answer("invoices", config.UNAVAILABLE_MSG, period=f"As of {as_of}", last_updated=fresh, unavailable=True)
    if exc.empty:
        return Answer("invoices", "No invoices or financial records currently require attention.", ["financial_transactions"],
                      f"As of {as_of}", fresh)
    top = exc[exc.severity.isin(["critical", "warning"])]
    lines = [f"**{len(top)} financial record(s) need attention:**"]
    for _, e in top.head(8).iterrows():
        lines.append(f"- **{e.exception}** — {e.entity_id}: {e.detail}")
    return Answer("invoices", "\n".join(lines), sorted(set(exc.source_id.dropna())), f"As of {as_of}", fresh,
                  "Rules FIN-DUP, FIN-LIMIT, FIN-APPROVAL, FIN-DQ with thresholds from Settings (ASM-01)." if explain else None,
                  table=top[["severity", "exception", "entity_id", "detail", "amount"]])


def h_open_roles(conn, actor, as_of, explain):
    kpi = k.hiring_exception_rate(conn, actor, as_of, _settings(conn))
    reqs = q.requisitions(conn, actor, include_closed=False)
    fresh = _fresh(conn, "recruitment_requisitions", "last_updated")
    if reqs.empty:
        return Answer("roles", "No open requisitions are recorded.", period=kpi.period_label, last_updated=fresh)
    lines = [f"**{len(reqs)} role(s) are open:**"]
    flagged = set(kpi.records.loc[kpi.records.is_exception, "req_id"]) if not kpi.records.empty else set()
    for _, r in reqs.iterrows():
        nxt = r.next_action if isinstance(r.next_action, str) and r.next_action else "no next action recorded"
        lines.append(f"- {r.req_id} · {r.title} — {int(r.active_candidates)} active candidate(s); next: {nxt}"
                     + (" ⚠️" if r.req_id in flagged else ""))
    lines.append(f"\nHiring exception rate: **{kpi.display}** ({kpi.headline}).")
    return Answer("roles", "\n".join(lines), kpi.sources, kpi.period_label, fresh,
                  f"{kpi.formula}\n\n{kpi.explanation}\n\n" + "\n".join(kpi.caveats) if explain else None)


def h_candidates(conn, actor, as_of, explain):
    exc = k.recruitment_exceptions(conn, actor, as_of, _settings(conn))
    fresh = _fresh(conn, "candidate_applications", "last_updated")
    apps = q.applications(conn, actor)
    if apps.empty:
        return Answer("candidates", "No candidates are linked to requisitions yet. " + config.UNAVAILABLE_MSG,
                      period=f"As of {as_of}", last_updated=fresh, unavailable=True)
    cand = exc[exc.entity_type == "candidate_application"] if not exc.empty else exc
    if cand.empty:
        return Answer("candidates", "No candidates currently need a follow-up.", period=f"As of {as_of}", last_updated=fresh)
    lines = ["**Candidates needing follow-up or a decision:**"]
    for _, e in cand.iterrows():
        lines.append(f"- {e.exception}: {e.detail}" + (f" (owner: {e.owner})" if isinstance(e.owner, str) else ""))
    return Answer("candidates", "\n".join(lines), sorted(set(cand.source_id.dropna())), f"As of {as_of}", fresh)


def h_overdue(conn, actor, as_of, explain):
    items = q.action_items(conn, actor)
    fresh = _fresh(conn, "action_items", "last_update_at")
    if items.empty:
        return Answer("overdue", config.UNAVAILABLE_MSG, period=f"As of {as_of}", last_updated=fresh, unavailable=True)
    open_ = items[items.status.isin(config.OPEN_TASK_STATUSES)]
    od = open_[open_.due_date.notna() & (open_.due_date < pd.Timestamp(as_of))]
    if od.empty:
        return Answer("overdue", "No open action items are overdue.", ["action_items"], f"As of {as_of}", fresh)
    lines = [f"**{len(od)} action item(s) are overdue:**"]
    for _, t in od.iterrows():
        lines.append(f"- {t.action_id} · {t.title} — owner {t.owner or 'unassigned'}, due {t.due_date:%b %d} "
                     f"({(pd.Timestamp(as_of) - t.due_date).days} days late), status {t.status}")
    return Answer("overdue", "\n".join(lines), sorted(set(od.source_id)), f"As of {as_of}", fresh,
                  "Overdue = status is Not Started, In Progress or Blocked and the due date is before today." if explain else None)


def h_owners(conn, actor, as_of, explain):
    items = q.action_items(conn, actor)
    fresh = _fresh(conn, "action_items", "last_update_at")
    if items.empty:
        return Answer("owners", config.UNAVAILABLE_MSG, period=f"As of {as_of}", last_updated=fresh, unavailable=True)
    open_ = items[items.status.isin(config.OPEN_TASK_STATUSES)].copy()
    open_["owner"] = open_["owner"].fillna("⚠️ Unassigned")
    open_["overdue"] = open_.due_date.notna() & (open_.due_date < pd.Timestamp(as_of))
    g = open_.groupby("owner").agg(open_items=("action_id", "count"), overdue=("overdue", "sum"),
                                   blocked=("status", lambda s: int((s == "Blocked").sum()))).reset_index()
    g = g.sort_values(["overdue", "open_items"], ascending=False)
    lines = [f"**{len(open_)} outstanding task(s) across {len(g)} owner(s):**"]
    for _, r in g.iterrows():
        lines.append(f"- {r.owner}: {r.open_items} open · {int(r.overdue)} overdue · {r.blocked} blocked")
    return Answer("owners", "\n".join(lines), sorted(set(open_.source_id)), f"As of {as_of}", fresh, table=g)


def h_decisions(conn, actor, as_of, explain):
    lq = k.leadership_queue(conn, actor, as_of, _settings(conn))
    fresh = _fresh(conn, "decisions", "created_at")
    if lq.empty:
        return Answer("decisions", "Nothing currently requires the Director's decision.", period=f"As of {as_of}", last_updated=fresh)
    lines = [f"**{len(lq)} item(s) need the Director's decision:**"]
    for _, r in lq.iterrows():
        due = "no due date" if r.due is None or pd.isna(r.due) else f"due {r.due:%b %d}"
        lines.append(f"- {'🔴 ' if r.overdue else ''}{r.decision} — {r.type}, {due}. {r.why}")
    return Answer("decisions", "\n".join(lines), sorted(set(lq.source_id.dropna())), f"As of {as_of}", fresh)


def h_changes(conn, actor, as_of, explain):
    since = as_of - timedelta(days=7)
    ch = k.changes_since(conn, since, as_of)
    nonzero = [(lbl, n) for lbl, n in ch if n]
    if not nonzero:
        return Answer("changes", "No recorded changes in the last 7 days.", period=f"{since} to {as_of}")
    text = "**Changes in the last 7 days:**\n" + "\n".join(f"- {lbl}: {n}" for lbl, n in nonzero)
    return Answer("changes", text, ["audit_logs", "operational tables"], f"{since} to {as_of}",
                  _fresh(conn, "audit_logs", "logged_at"))


def h_kpis(conn, actor, as_of, explain):
    s = _settings(conn)
    start, end = k.reporting_period("Last 30 days", as_of, int(s.get("fiscal_year_start_month", 1)))
    kpis = k.primary_kpis(conn, actor, as_of, start, end, s)
    lines = ["**Operations health (three primary KPIs):**"]
    calc = []
    for x in kpis:
        lines.append(f"- **{x.name}: {x.display}** — {x.headline}")
        calc.append(f"**{x.name}** — {x.formula}\n\n{x.explanation}")
    src = sorted({s_ for x in kpis for s_ in x.sources})
    return Answer("kpis", "\n".join(lines), src, "Budget: fiscal YTD · Hiring: as of today · Actions: last 30 days",
                  _fresh(conn, "audit_logs", "logged_at"), "\n\n".join(calc) if explain else None)


def h_vendor(conn, actor, as_of, explain):
    return _kb(conn, "Vendor Setup", "vendor_howto")


def h_billing(conn, actor, as_of, explain):
    return _kb(conn, "Billing Status", "billing_howto")


def h_access(conn, actor, as_of, explain):
    return _kb(conn, "System Access", "access_howto")


_HANDLERS = {
    "budget_utilization": h_budget_utilization, "budget_remaining": h_budget_remaining,
    "invoices_attention": h_invoices, "open_roles": h_open_roles, "candidate_followups": h_candidates,
    "overdue_actions": h_overdue, "task_owners": h_owners, "director_decisions": h_decisions,
    "changes": h_changes, "kpis": h_kpis, "vendor_howto": h_vendor, "billing_howto": h_billing,
    "access_howto": h_access,
}
