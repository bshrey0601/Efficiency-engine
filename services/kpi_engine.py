"""KPI calculation, exception detection and decision support.

Three primary case-study KPIs:
  1. Budget Utilization (%)      = approved actual expenditure / approved budget × 100
  2. Hiring Exception Rate (%)   = open requisitions with overdue or missing next actions / open requisitions × 100
  3. On-Time Completion Rate (%) = items due in period completed by deadline / items due in period × 100

Every KPI returns the SQL, the parameters, the included records and the source
IDs used, so it can be traced in "View Source / Calculation". When a denominator
is zero or required data is missing, the value is ``None`` and displays as N/A.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
from sqlalchemy import Connection

from database import queries as q
from services import config
from services.authentication import Actor, can

# ---------------------------------------------------------------------------
# KPI SQL (parameterized; shown verbatim in the lineage panel)
# ---------------------------------------------------------------------------
SQL_BUDGET_ACTUAL = """SELECT t.txn_id, t.txn_date, t.category, t.amount, t.approval_status, t.source_id
FROM financial_transactions t
WHERE t.record_type = 'Actual' AND t.approval_status = 'Approved'
  AND t.txn_date >= :fy_start AND t.txn_date <= :as_of
ORDER BY t.txn_date"""

SQL_HIRING = """SELECT r.req_id, r.title, r.recruitment_owner, r.next_action, r.next_action_due, r.last_updated, r.source_id,
  (SELECT COUNT(*) FROM candidate_applications a
    WHERE a.req_id = r.req_id AND a.status = 'Active') AS active_candidates,
  (SELECT COUNT(*) FROM candidate_applications a
    WHERE a.req_id = r.req_id AND a.status = 'Active'
      AND (a.next_action IS NULL OR TRIM(a.next_action) = ''
           OR a.next_action_due IS NULL OR a.next_action_due < :as_of)) AS candidate_followups_missing_or_overdue
FROM recruitment_requisitions r
WHERE r.status = 'Open'
ORDER BY r.req_id"""

SQL_ON_TIME = """SELECT ai.action_id, ai.title, ai.owner, ai.due_date, ai.status, ai.completed_date, ai.source_id,
  CASE WHEN ai.status = 'Completed' AND ai.completed_date IS NOT NULL
            AND ai.completed_date <= ai.due_date THEN 1 ELSE 0 END AS completed_on_time
FROM action_items ai
WHERE ai.status <> 'Cancelled' AND ai.due_date IS NOT NULL
  AND ai.due_date >= :period_start AND ai.due_date <= :period_end
ORDER BY ai.due_date"""

STATUS_LABEL = {"good": "On track", "warning": "Needs attention", "critical": "Action required",
                "na": "Data unavailable", "neutral": "For context"}


@dataclass
class KPI:
    key: str
    name: str
    value: float | None
    status: str
    headline: str
    formula: str
    explanation: str
    period_label: str
    numerator: float | None = None
    denominator: float | None = None
    numerator_label: str = ""
    denominator_label: str = ""
    sql: str = ""
    params: dict = field(default_factory=dict)
    records: pd.DataFrame = field(default_factory=pd.DataFrame)
    sources: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    why_it_matters: str = ""

    @property
    def display(self) -> str:
        return "N/A" if self.value is None else f"{self.value:.1f}%"

    @property
    def status_label(self) -> str:
        return STATUS_LABEL.get(self.status, self.status)


def fiscal_year_bounds(as_of: date, start_month: int = 1) -> tuple[date, date]:
    year = as_of.year if as_of.month >= start_month else as_of.year - 1
    start = date(year, start_month, 1)
    end = date(year + 1, start_month, 1) - timedelta(days=1)
    return start, end


def reporting_period(label: str, as_of: date, start_month: int = 1) -> tuple[date, date]:
    if label == "Last 7 days":
        return as_of - timedelta(days=6), as_of
    if label == "Last 30 days":
        return as_of - timedelta(days=29), as_of
    if label == "Month to date":
        return as_of.replace(day=1), as_of
    if label == "Quarter to date":
        q_month = 3 * ((as_of.month - 1) // 3) + 1
        return date(as_of.year, q_month, 1), as_of
    fy_start, _ = fiscal_year_bounds(as_of, start_month)
    return fy_start, as_of


def _sources(df: pd.DataFrame, extra: list[str] | None = None) -> list[str]:
    ids = set(extra or [])
    if not df.empty and "source_id" in df.columns:
        ids |= {s for s in df["source_id"].dropna().unique()}
    return sorted(ids)


def money(v: float | None) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "N/A"
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:,.2f}M"
    if abs(v) >= 1_000:
        return f"${v / 1_000:,.1f}K"
    return f"${v:,.0f}"


# ---------------------------------------------------------------------------
# KPI 1 — Budget utilization
# ---------------------------------------------------------------------------
def budget_utilization(conn: Connection, actor: Actor, as_of: date, settings: dict) -> KPI:
    fy_start, fy_end = fiscal_year_bounds(as_of, int(settings.get("fiscal_year_start_month", 1)))
    formula = "Budget Utilization (%) = Approved actual expenditure (fiscal year to date) ÷ Approved budget × 100"
    why = ("Shows how much of the approved budget has been consumed without an email thread. Read it next to the "
           "time-phased plan: a high percentage late in the year can be exactly on plan.")
    period = f"Fiscal year to date ({fy_start:%b %d, %Y} – {as_of:%b %d, %Y})"
    bud = q.budget(conn, actor, fy_start.year)
    if bud is None:
        return KPI("budget", "Budget Utilization", None, "na", config.UNAVAILABLE_MSG, formula,
                   "No approved budget is recorded for this fiscal year.", period, why_it_matters=why,
                   caveats=["No approved budget record for the current fiscal year."])
    approved = float(bud["approved_amount"])
    records = q.frame(conn, SQL_BUDGET_ACTUAL, {"fy_start": fy_start, "as_of": as_of})
    actual = float(records["amount"].sum()) if not records.empty else 0.0
    txns = q.frame(conn, "SELECT record_type, approval_status, amount, txn_date FROM financial_transactions "
                         "WHERE txn_date >= :s AND txn_date <= :e", {"s": fy_start, "e": fy_end})
    pending = float(txns.loc[(txns.record_type == "Actual") & (txns.approval_status == "Pending"), "amount"].sum()) if not txns.empty else 0.0
    commitments = float(txns.loc[(txns.record_type == "Commitment") & (txns.approval_status != "Rejected"), "amount"].sum()) if not txns.empty else 0.0
    forecast = float(txns.loc[(txns.record_type == "Forecast"), "amount"].sum()) if not txns.empty else 0.0
    plan = q.plan_lines(conn, actor, bud["budget_id"])
    plan_to_date = None
    if not plan.empty:
        plan_to_date = 0.0
        for _, row in plan.iterrows():
            month = row["period_month"].date()
            if month.year == as_of.year and month.month == as_of.month:
                days = calendar.monthrange(month.year, month.month)[1]
                plan_to_date += float(row["planned_amount"]) * as_of.day / days
            elif month < as_of.replace(day=1):
                plan_to_date += float(row["planned_amount"])
    elapsed = ((as_of - fy_start).days + 1) / ((fy_end - fy_start).days + 1) * 100
    details = dict(approved=approved, actual=actual, pending_actuals=pending, commitments=commitments,
                   forecast=forecast, remaining=approved - actual, remaining_after_commitments=approved - actual - commitments,
                   plan_to_date=plan_to_date, year_elapsed_pct=elapsed, fiscal_year_start=fy_start, fiscal_year_end=fy_end,
                   budget_notes=bud.get("notes"), transactions=len(records))
    sources = _sources(records, [bud["source_id"], "ASM-01"])
    caveats = ["Fiscal calendar is an assumption (ASM-01); the case study does not state it."]
    if records.empty:
        return KPI("budget", "Budget Utilization", None, "na",
                   "Actual expenditure has not been supplied — utilization cannot be calculated.", formula,
                   f"Approved budget {money(approved)} is known (source {bud['source_id']}); no approved actual "
                   "expenditure records exist for this fiscal year, so the numerator is unknown — not zero.",
                   period, numerator=None, denominator=approved, numerator_label="Approved actual expenditure",
                   denominator_label="Approved budget", sql=SQL_BUDGET_ACTUAL,
                   params={"fy_start": str(fy_start), "as_of": str(as_of)}, records=records, sources=sources,
                   caveats=caveats + [config.UNAVAILABLE_MSG], details=details, why_it_matters=why)
    value = actual / approved * 100
    tol = float(settings.get("finance.plan_tolerance_pct", 5)) / 100
    if plan_to_date:
        ratio = actual / plan_to_date
        details["plan_ratio"] = ratio
        if ratio > 1 + tol:
            status, headline = "critical", f"{money(actual - plan_to_date)} above the time-phased plan"
        elif ratio > 1:
            status, headline = "warning", f"Slightly above plan ({ratio * 100:.0f}% of plan to date)"
        else:
            status, headline = "good", f"Within plan — {ratio * 100:.0f}% of planned spend to date"
    else:
        status = "warning" if value > elapsed + tol * 100 else "neutral"
        headline = f"{elapsed:.0f}% of the fiscal year has elapsed; no time-phased plan supplied"
        caveats.append("No time-phased plan supplied — compare with the share of the year elapsed.")
    if pending:
        caveats.append(f"{money(pending)} of actual expenditure awaits approval and is excluded until approved.")
    explanation = (f"{money(actual)} approved actual expenditure ÷ {money(approved)} approved budget = {value:.1f}%. "
                   f"Commitments ({money(commitments)}) and forecasts ({money(forecast)}) are reported separately and "
                   "are not added to actual spend, so nothing is double-counted.")
    return KPI("budget", "Budget Utilization", value, status, headline, formula, explanation, period,
               numerator=actual, denominator=approved, numerator_label="Approved actual expenditure",
               denominator_label="Approved budget", sql=SQL_BUDGET_ACTUAL,
               params={"fy_start": str(fy_start), "as_of": str(as_of)}, records=records, sources=sources,
               caveats=caveats, details=details, why_it_matters=why)


# ---------------------------------------------------------------------------
# KPI 2 — Recruitment pipeline health
# ---------------------------------------------------------------------------
def hiring_exception_rate(conn: Connection, actor: Actor, as_of: date, settings: dict) -> KPI:
    formula = ("Hiring Exception Rate (%) = Open requisitions with an overdue or missing next action ÷ "
               "Total open requisitions × 100")
    why = ("A requisition with no dated next action is where hiring silently stalls. Tracking the exception rate "
           "replaces 'where are we with the candidates?' questions with a list of exactly which roles need a push.")
    records = q.frame(conn, SQL_HIRING, {"as_of": as_of})
    period = f"Open requisitions as of {as_of:%b %d, %Y}"
    if records.empty:
        return KPI("hiring", "Hiring Exception Rate", None, "na", "No open requisitions are recorded.", formula,
                   "Denominator is zero — there are no open requisitions.", period, sql=SQL_HIRING,
                   params={"as_of": str(as_of)}, records=records, why_it_matters=why,
                   caveats=["N/A because the denominator is zero."])
    due = pd.to_datetime(records["next_action_due"], errors="coerce")
    missing = records["next_action"].isna() | (records["next_action"].astype(str).str.strip() == "") | due.isna()
    overdue = due.notna() & (due < pd.Timestamp(as_of))
    cand = records["candidate_followups_missing_or_overdue"].fillna(0).astype(int) > 0
    records = records.assign(
        requisition_next_action=missing.map({True: "Missing", False: "Recorded"}),
        requisition_next_action_overdue=overdue,
        candidate_followups_flagged=records["candidate_followups_missing_or_overdue"].fillna(0).astype(int),
        is_exception=(missing | overdue | cand),
    )
    exceptions = int(records["is_exception"].sum())
    total = len(records)
    value = exceptions / total * 100
    status = "good" if exceptions == 0 else ("warning" if value <= 34 else "critical")
    caveats = ["A requisition is an exception if its own next action is missing/overdue, or any active candidate "
               "on it has a missing/overdue next action."]
    if bool(missing.all()) and int(records["active_candidates"].sum()) == 0:
        caveats.append("No next actions or candidate–role links have been recorded, so every open requisition is "
                       "flagged until they are. This reflects missing data, not a judgement of hiring progress.")
    headline = f"{exceptions} of {total} open requisitions need a dated next action"
    explanation = f"{exceptions} flagged ÷ {total} open requisitions = {value:.1f}%."
    return KPI("hiring", "Hiring Exception Rate", value, status, headline, formula, explanation, period,
               numerator=exceptions, denominator=total, numerator_label="Open requisitions with exceptions",
               denominator_label="Open requisitions", sql=SQL_HIRING, params={"as_of": str(as_of)},
               records=records, sources=_sources(records), caveats=caveats,
               details={"open": total, "exceptions": exceptions,
                        "active_candidates": int(records["active_candidates"].sum())}, why_it_matters=why)


# ---------------------------------------------------------------------------
# KPI 3 — Action-item reliability
# ---------------------------------------------------------------------------
def on_time_completion(conn: Connection, actor: Actor, as_of: date, start: date, end: date, settings: dict) -> KPI:
    period_end = min(end, as_of)
    formula = ("On-Time Completion Rate (%) = Action items due in the period and completed by their deadline ÷ "
               "Action items due in the period × 100")
    why = ("Measures whether commitments made in meetings are kept. If this is reliable, most status meetings are "
           "unnecessary — leadership only needs the exceptions.")
    period = f"Items due {start:%b %d} – {period_end:%b %d, %Y}"
    records = q.frame(conn, SQL_ON_TIME, {"period_start": start, "period_end": period_end})
    if records.empty:
        return KPI("ontime", "On-Time Completion Rate", None, "na",
                   "No action items were due in this period.", formula,
                   "Denominator is zero — no action items with due dates fall in the reporting period.", period,
                   sql=SQL_ON_TIME, params={"period_start": str(start), "period_end": str(period_end)},
                   records=records, why_it_matters=why, caveats=["N/A because the denominator is zero."])
    total = len(records)
    on_time = int(records["completed_on_time"].sum())
    value = on_time / total * 100
    status = "good" if value >= 90 else ("warning" if value >= 75 else "critical")
    late = int(((records["status"] == "Completed") & (records["completed_on_time"] == 0)).sum())
    open_ = total - on_time - late
    headline = f"{on_time} of {total} due items done on time · {late} late · {open_} still open"
    explanation = (f"{on_time} completed on or before the due date ÷ {total} items due = {value:.1f}%. "
                   "The period ends today, so items due later are not yet counted.")
    return KPI("ontime", "On-Time Completion Rate", value, status, headline, formula, explanation, period,
               numerator=on_time, denominator=total, numerator_label="Completed by deadline",
               denominator_label="Due in period", sql=SQL_ON_TIME,
               params={"period_start": str(start), "period_end": str(period_end)}, records=records,
               sources=_sources(records, ["ASM-01"]),
               caveats=["Status bands (≥90% on track, ≥75% needs attention) are demonstration assumptions (ASM-01)."],
               details={"on_time": on_time, "late": late, "open": open_, "total": total}, why_it_matters=why)


def primary_kpis(conn: Connection, actor: Actor, as_of: date, start: date, end: date, settings: dict) -> list[KPI]:
    return [budget_utilization(conn, actor, as_of, settings),
            hiring_exception_rate(conn, actor, as_of, settings),
            on_time_completion(conn, actor, as_of, start, end, settings)]


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
EXC_COLUMNS = ["severity", "exception", "rule_id", "entity_type", "entity_id", "detail", "owner", "date", "amount", "source_id"]
SEVERITY_ORDER = {"critical": 0, "decision": 1, "warning": 2, "info": 3}


def _exc(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=EXC_COLUMNS)
    if df.empty:
        return df
    df["_o"] = df["severity"].map(SEVERITY_ORDER).fillna(9)
    return df.sort_values(["_o", "date"]).drop(columns="_o").reset_index(drop=True)


def _d(v) -> date | None:
    if v is None or v is pd.NaT:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, datetime):  # includes pd.Timestamp
        return v.date()
    if isinstance(v, date):
        return v
    ts = pd.to_datetime(v, errors="coerce")
    return None if pd.isna(ts) else ts.date()


def finance_exceptions(conn: Connection, actor: Actor, as_of: date, settings: dict) -> pd.DataFrame:
    tx = q.transactions(conn, actor)
    rows: list[dict] = []
    if tx.empty:
        return _exc(rows)
    limit = float(settings.get("finance.single_txn_limit", 250000))
    days = int(settings.get("finance.pending_approval_days", 5))
    act = tx[tx.record_type == "Actual"]
    with_inv = act[act.invoice_ref.notna() & (act.invoice_ref.astype(str).str.strip() != "")]
    dup_mask = with_inv.duplicated(subset=["vendor", "invoice_ref"], keep=False)
    for _, r in with_inv[dup_mask].iterrows():
        rows.append(dict(severity="critical", exception="Duplicate invoice", rule_id="FIN-DUP", entity_type="financial_transaction",
                         entity_id=r.txn_id, detail=f"{r.vendor} invoice {r.invoice_ref} appears on more than one record",
                         owner=r.owner, date=_d(r.txn_date), amount=r.amount, source_id=r.source_id))
    # same vendor + same amount within 7 days with different invoice refs -> potential duplicate
    flagged = set(with_inv[dup_mask].txn_id)
    for vendor, grp in act[act.vendor.notna()].groupby("vendor"):
        g = grp.sort_values("txn_date")
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                a, b = g.iloc[i], g.iloc[j]
                if abs(a.amount - b.amount) < 0.01 and abs((b.txn_date - a.txn_date).days) <= 7 and b.txn_id not in flagged:
                    rows.append(dict(severity="warning", exception="Potential duplicate (same vendor & amount)", rule_id="FIN-DUP",
                                     entity_type="financial_transaction", entity_id=b.txn_id,
                                     detail=f"Matches {a.txn_id}: {vendor}, {money(b.amount)} within 7 days",
                                     owner=b.owner, date=_d(b.txn_date), amount=b.amount, source_id=b.source_id))
    for _, r in act.iterrows():
        missing = [lbl for lbl, col in (("vendor", "vendor"), ("invoice reference", "invoice_ref"), ("owner", "owner"))
                   if pd.isna(r[col]) or str(r[col]).strip() == ""]
        if missing:
            rows.append(dict(severity="warning", exception="Missing required information", rule_id="FIN-DQ",
                             entity_type="financial_transaction", entity_id=r.txn_id,
                             detail="Missing " + ", ".join(missing), owner=r.owner, date=_d(r.txn_date),
                             amount=r.amount, source_id=r.source_id))
        if _d(r.txn_date) and _d(r.txn_date) > as_of:
            rows.append(dict(severity="critical", exception="Invalid entry", rule_id="FIN-DQ", entity_type="financial_transaction",
                             entity_id=r.txn_id, detail="Actual expenditure dated in the future", owner=r.owner,
                             date=_d(r.txn_date), amount=r.amount, source_id=r.source_id))
    for _, r in tx[(tx.record_type != "Forecast") & (tx.amount > limit)].iterrows():
        rows.append(dict(severity="warning", exception="Exceeds authorized limit", rule_id="FIN-LIMIT",
                         entity_type="financial_transaction", entity_id=r.txn_id,
                         detail=f"{money(r.amount)} exceeds the {money(limit)} single-transaction limit (assumption)",
                         owner=r.owner, date=_d(r.txn_date), amount=r.amount, source_id=r.source_id))
    pend = tx[(tx.approval_status == "Pending") & tx.approval_requested_date.notna()]
    for _, r in pend.iterrows():
        age = (as_of - _d(r.approval_requested_date)).days
        if age > days:
            rows.append(dict(severity="warning", exception="Overdue approval", rule_id="FIN-APPROVAL",
                             entity_type="financial_transaction", entity_id=r.txn_id,
                             detail=f"Pending approval for {age} days (limit {days})", owner=r.owner,
                             date=_d(r.approval_requested_date), amount=r.amount, source_id=r.source_id))
    kpi = budget_utilization(conn, actor, as_of, settings)
    ptd = kpi.details.get("plan_to_date")
    tol = float(settings.get("finance.plan_tolerance_pct", 5)) / 100
    if kpi.value is not None and ptd and kpi.numerator > ptd * (1 + tol):
        rows.append(dict(severity="critical", exception="Spend above time-phased plan", rule_id="FIN-PHASE",
                         entity_type="budget", entity_id=str(kpi.details["fiscal_year_start"].year),
                         detail=f"Actual {money(kpi.numerator)} vs plan to date {money(ptd)}", owner="Finance Analyst",
                         date=as_of, amount=kpi.numerator - ptd, source_id="SIM-01"))
    return _exc(rows)


def recruitment_exceptions(conn: Connection, actor: Actor, as_of: date, settings: dict) -> pd.DataFrame:
    stale = int(settings.get("recruitment.stale_days", 10))
    window = int(settings.get("recruitment.decision_window_days", 3))
    iwin = int(settings.get("recruitment.interview_window_days", 7))
    reqs = q.requisitions(conn, actor, include_closed=False)
    apps = q.applications(conn, actor)
    rows: list[dict] = []
    for _, r in reqs.iterrows():
        due = _d(r.next_action_due)
        if pd.isna(r.next_action) or not str(r.next_action).strip() or due is None:
            rows.append(dict(severity="warning", exception="Missing next action", rule_id="REC-FOLLOWUP", entity_type="requisition",
                             entity_id=r.req_id, detail=f"{r.title}: no dated next action recorded", owner=r.recruitment_owner,
                             date=due, amount=None, source_id=r.source_id))
        elif due < as_of:
            rows.append(dict(severity="critical", exception="Overdue next action", rule_id="REC-FOLLOWUP", entity_type="requisition",
                             entity_id=r.req_id, detail=f"{r.title}: '{r.next_action}' was due {due:%b %d}",
                             owner=r.recruitment_owner, date=due, amount=None, source_id=r.source_id))
        if pd.isna(r.recruitment_owner) or not str(r.recruitment_owner).strip():
            rows.append(dict(severity="warning", exception="Missing recruitment owner", rule_id="REC-STALE", entity_type="requisition",
                             entity_id=r.req_id, detail=f"{r.title} has no accountable recruitment owner", owner=None,
                             date=None, amount=None, source_id=r.source_id))
        last = _d(r.last_updated)
        if last is None or (as_of - last).days > stale:
            rows.append(dict(severity="warning", exception="Outdated requisition", rule_id="REC-STALE", entity_type="requisition",
                             entity_id=r.req_id,
                             detail=f"{r.title}: " + ("no update recorded" if last is None else f"last updated {(as_of - last).days} days ago"),
                             owner=r.recruitment_owner, date=last, amount=None, source_id=r.source_id))
    active = apps[apps.status == "Active"] if not apps.empty else apps
    for _, a in active.iterrows():
        due = _d(a.next_action_due)
        label = f"{a.candidate_id} · {a.role}"
        if pd.isna(a.next_action) or not str(a.next_action).strip() or due is None:
            rows.append(dict(severity="warning", exception="Candidate missing next action", rule_id="REC-FOLLOWUP",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label} ({a.stage}) has no dated next action", owner=a.recruitment_owner,
                             date=due, amount=None, source_id=a.source_id))
        elif due < as_of:
            rows.append(dict(severity="critical", exception="Overdue candidate follow-up", rule_id="REC-FOLLOWUP",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label}: '{a.next_action}' was due {due:%b %d}", owner=a.recruitment_owner,
                             date=due, amount=None, source_id=a.source_id))
        dl = _d(a.decision_deadline)
        if bool(a.decision_required) and dl is not None:
            sev = "critical" if dl < as_of else ("decision" if dl <= as_of + timedelta(days=window) else "info")
            rows.append(dict(severity=sev, exception="Hiring decision pending", rule_id="REC-DECISION",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label} at {a.stage}: decision due {dl:%b %d}", owner="Director of Operations",
                             date=dl, amount=None, source_id=a.source_id))
        iv = _d(a.interview_date)
        if iv is not None and as_of <= iv <= as_of + timedelta(days=iwin):
            rows.append(dict(severity="info", exception="Upcoming interview", rule_id="REC-INTERVIEW",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label}: interview on {iv:%a %b %d}", owner=a.recruitment_owner, date=iv,
                             amount=None, source_id=a.source_id))
        last = _d(a.last_updated)
        if last is not None and (as_of - last).days > stale:
            rows.append(dict(severity="warning", exception="Stalled candidate", rule_id="REC-STALE",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label}: no update for {(as_of - last).days} days", owner=a.recruitment_owner,
                             date=last, amount=None, source_id=a.source_id))
        if pd.isna(a.recruitment_owner) or not str(a.recruitment_owner).strip():
            rows.append(dict(severity="warning", exception="Missing recruitment owner", rule_id="REC-STALE",
                             entity_type="candidate_application", entity_id=f"APP-{a.application_id}",
                             detail=f"{label} has no recruitment owner", owner=None, date=None, amount=None,
                             source_id=a.source_id))
    return _exc(rows)


def action_exceptions(conn: Connection, actor: Actor, as_of: date, settings: dict, department: str | None = None) -> pd.DataFrame:
    upcoming = int(settings.get("actions.upcoming_days", 3))
    stale = int(settings.get("actions.stale_days", 7))
    items = q.action_items(conn, actor, department)
    rows: list[dict] = []
    if items.empty:
        return _exc(rows)
    open_items = items[items.status.isin(config.OPEN_TASK_STATUSES)]
    for _, t in open_items.iterrows():
        due = _d(t.due_date)
        base = dict(entity_type="action_item", entity_id=t.action_id, owner=t.owner, date=due, amount=None,
                    source_id=t.source_id)
        if due is not None and due < as_of:
            rows.append(dict(base, severity="critical", exception="Overdue action item", rule_id="ACT-OVERDUE",
                             detail=f"{t.title} — {(as_of - due).days} days overdue"))
        elif due is not None and due <= as_of + timedelta(days=upcoming):
            rows.append(dict(base, severity="info", exception="Due soon", rule_id="ACT-UPCOMING",
                             detail=f"{t.title} — due {due:%a %b %d}"))
        if t.status == "Blocked":
            rows.append(dict(base, severity="critical" if bool(t.requires_leadership) else "warning",
                             exception="Blocked", rule_id="ACT-BLOCKED", detail=f"{t.title} — {t.blocker or 'blocker not described'}"))
        if pd.isna(t.owner) or not str(t.owner).strip():
            rows.append(dict(base, severity="warning", exception="Missing owner", rule_id="ACT-MISSING",
                             detail=f"{t.title} has no owner"))
        if due is None:
            rows.append(dict(base, severity="warning", exception="Missing deadline", rule_id="ACT-MISSING",
                             detail=f"{t.title} has no due date"))
        last = _d(t.last_update_at)
        if last is not None and (as_of - last).days > stale:
            rows.append(dict(base, severity="warning", exception="Stale status", rule_id="ACT-STALE",
                             detail=f"{t.title} — no update for {(as_of - last).days} days"))
        if bool(t.requires_leadership):
            rows.append(dict(base, severity="decision", exception="Leadership input required", rule_id="LEAD-QUEUE",
                             detail=t.title))
    return _exc(rows)


def leadership_queue(conn: Connection, actor: Actor, as_of: date, settings: dict) -> pd.DataFrame:
    """Decisions that need the Director — and nothing else."""
    rows = []
    dec = q.decisions(conn, actor)
    for _, d in dec[dec.status == "Pending"].iterrows():
        due = _d(d.due_date)
        rows.append(dict(decision=d.title, area=d.area or "General", type="Pending decision", due=due,
                         owner=d.decision_owner, why="Logged decision awaiting an outcome" + (" — overdue" if due and due < as_of else ""),
                         entity_id=f"DEC-{d.decision_id}", source_id=d.source_id))
    items = q.action_items(conn, actor)
    if not items.empty:
        for _, t in items[items.requires_leadership.astype(bool) & items.status.isin(config.OPEN_TASK_STATUSES)].iterrows():
            rows.append(dict(decision=t.title, area="Operations", type="Escalated task", due=_d(t.due_date), owner=t.owner,
                             why=("Blocked: " + str(t.blocker)) if t.status == "Blocked" else "Flagged for leadership input",
                             entity_id=t.action_id, source_id=t.source_id))
    if can(actor, "recruitment.read") or can(actor, "executive"):
        apps = q.applications(conn, actor)
        if not apps.empty:
            for _, a in apps[(apps.status == "Active") & apps.decision_required.astype(bool)].iterrows():
                rows.append(dict(decision=f"Hiring decision: {a.candidate_id} for {a.role}", area="Recruitment",
                                 type="Hiring decision", due=_d(a.decision_deadline), owner="Director of Operations",
                                 why=f"Candidate at {a.stage}", entity_id=f"APP-{a.application_id}", source_id=a.source_id))
    if can(actor, "finance.read"):  # least privilege: finance approvals only for finance-scoped roles
        tx = q.transactions(conn, actor)
        limit = float(settings.get("finance.single_txn_limit", 250000))
        if not tx.empty:
            for _, t in tx[(tx.approval_status == "Pending") & (tx.amount > limit)].iterrows():
                rows.append(dict(decision=f"Approve {money(t.amount)} — {t.description}", area="Finance",
                                 type="Approval above limit", due=_d(t.approval_requested_date), owner="Director of Operations",
                                 why=f"Exceeds {money(limit)} single-transaction limit (assumption)",
                                 entity_id=t.txn_id, source_id=t.source_id))
    df = pd.DataFrame(rows, columns=["decision", "area", "type", "due", "owner", "why", "entity_id", "source_id"])
    if df.empty:
        return df
    df["overdue"] = df["due"].apply(lambda d: d is not None and not pd.isna(d) and d < as_of)
    return df.sort_values(["overdue", "due"], ascending=[False, True], na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Supporting measures, data quality, trends, changes, insights
# ---------------------------------------------------------------------------
def supporting_measures(conn: Connection, actor: Actor, as_of: date, start: date, end: date) -> dict[str, Any]:
    out: dict[str, Any] = {}
    items = q.action_items(conn, actor) if (can(actor, "meetings.read") or can(actor, "executive")) else pd.DataFrame()
    if not items.empty:
        open_ = items[items.status.isin(config.OPEN_TASK_STATUSES)]
        out["open_items"] = len(open_)
        out["overdue_items"] = int((open_.due_date.notna() & (open_.due_date < pd.Timestamp(as_of))).sum())
        out["blocked_items"] = int((open_.status == "Blocked").sum())
        done = items[(items.status == "Completed") & items.completed_date.notna()]
        out["completed_in_period"] = int(done.completed_date.between(pd.Timestamp(start), pd.Timestamp(end)).sum())
    week_start = as_of - timedelta(days=as_of.weekday())
    mt = q.frame(conn, "SELECT meeting_type, meeting_date FROM meetings WHERE meeting_date >= :s AND meeting_date <= :e",
                 {"s": week_start, "e": as_of})
    out["status_meetings_this_week"] = int((mt.meeting_type == "Status Update").sum()) if not mt.empty else 0
    out["status_meetings_baseline"] = 5
    adm = q.frame(conn, "SELECT category, status, submitted_at FROM administrative_requests")
    if not adm.empty:
        out["admin_open"] = int(adm.status.isin(["Submitted", "In Review", "Waiting on Requester"]).sum())
        in_p = adm[adm.submitted_at.between(pd.Timestamp(start), pd.Timestamp(end) + pd.Timedelta(days=1))]
        out["admin_in_period"] = len(in_p)
        out["admin_top3_share"] = (in_p.category.isin(["Vendor Setup", "Billing Status", "System Access"]).mean() * 100) if len(in_p) else None
    out["notifications_pending"] = int(q.frame(conn, "SELECT COUNT(*) AS n FROM notifications WHERE status = 'Pending'")["n"].iloc[0])
    return out


DQ_RULES = {
    "financial_transactions": ("Financial records (actual)", "record_type = 'Actual'", ["vendor_id", "invoice_ref", "owner"], "updated_at"),
    "recruitment_requisitions": ("Open requisitions", "status = 'Open'", ["recruitment_owner", "next_action", "next_action_due"], "last_updated"),
    "candidate_applications": ("Active candidate applications", "status = 'Active'", ["recruitment_owner", "next_action", "next_action_due"], "last_updated"),
    "action_items": ("Open action items", "status IN ('Not Started','In Progress','Blocked')", ["owner", "due_date"], "last_update_at"),
    "administrative_requests": ("Administrative requests", "1 = 1", ["assigned_owner", "category"], "updated_at"),
}


def data_quality(conn: Connection) -> pd.DataFrame:
    """Completeness of required fields and freshness per operational table.

    Table and column names come from the fixed DQ_RULES map above (never from user input).
    """
    rows = []
    for table, (label, where, fields, ts_col) in DQ_RULES.items():
        df = q.frame(conn, f"SELECT {', '.join(fields)}, {ts_col} AS last_updated FROM {table} WHERE {where}")
        n = len(df)
        if n == 0:
            rows.append(dict(dataset=label, records=0, completeness=None, missing_values=0, latest_update=None,
                             issues="No records — metric unavailable"))
            continue
        blanks = df[fields].isna() | df[fields].astype(str).apply(lambda s: s.str.strip() == "")
        missing = int(blanks.values.sum())
        completeness = 100 * (1 - missing / (n * len(fields)))
        worst = blanks.sum().sort_values(ascending=False)
        issues = ", ".join(f"{c.replace('_id', '').replace('_', ' ')}: {int(v)}" for c, v in worst.items() if v) or "None"
        rows.append(dict(dataset=label, records=n, completeness=completeness, missing_values=missing,
                         latest_update=df["last_updated"].max(), issues=issues))
    return pd.DataFrame(rows)


def monthly_spend(conn: Connection, actor: Actor, as_of: date, settings: dict) -> pd.DataFrame:
    fy_start, fy_end = fiscal_year_bounds(as_of, int(settings.get("fiscal_year_start_month", 1)))
    tx = q.frame(conn, "SELECT txn_date, amount, record_type, approval_status FROM financial_transactions "
                       "WHERE txn_date >= :s AND txn_date <= :e", {"s": fy_start, "e": fy_end})
    months = pd.date_range(fy_start, fy_end, freq="MS")
    out = pd.DataFrame({"month": months})
    if not tx.empty:
        tx["month"] = tx.txn_date.dt.to_period("M").dt.to_timestamp()
        act = tx[(tx.record_type == "Actual") & (tx.approval_status == "Approved")].groupby("month")["amount"].sum()
        fc = tx[tx.record_type == "Forecast"].groupby("month")["amount"].sum()
        com = tx[tx.record_type == "Commitment"].groupby("month")["amount"].sum()
        out["actual"] = out.month.map(act).fillna(0.0)
        out["forecast"] = out.month.map(fc).fillna(0.0)
        out["commitments"] = out.month.map(com).fillna(0.0)
    else:
        out["actual"] = out["forecast"] = out["commitments"] = 0.0
    bud = q.budget(conn, actor, fy_start.year)
    plan = q.plan_lines(conn, actor, bud["budget_id"]) if bud else pd.DataFrame()
    out["plan"] = out.month.map(plan.set_index("period_month")["planned_amount"]) if not plan.empty else None
    out.loc[out.month > pd.Timestamp(as_of), "actual"] = None
    out["cumulative_actual"] = out["actual"].cumsum()
    out["cumulative_plan"] = out["plan"].cumsum() if not plan.empty else None
    return out


def weekly_action_trend(conn: Connection, actor: Actor, as_of: date, weeks: int = 8) -> pd.DataFrame:
    items = q.action_items(conn, actor)
    start = as_of - timedelta(days=as_of.weekday()) - timedelta(weeks=weeks - 1)
    rows = []
    for w in range(weeks):
        ws = start + timedelta(weeks=w)
        we = min(ws + timedelta(days=6), as_of)
        if items.empty:
            rows.append(dict(week=ws, created=0, completed=0, overdue_open=0))
            continue
        ws_t, we_t = pd.Timestamp(ws), pd.Timestamp(we)
        created = items.created_at.between(ws_t, we_t + pd.Timedelta(days=1)).sum()
        completed = items.completed_date.between(ws_t, we_t).sum()
        due, comp = items.due_date, items.completed_date
        overdue = ((due < we_t) & (comp.isna() | (comp > we_t)) & (items.status != "Cancelled")).sum()
        rows.append(dict(week=ws, created=int(created), completed=int(completed), overdue_open=int(overdue)))
    return pd.DataFrame(rows)


def changes_since(conn: Connection, since: date, as_of: date) -> list[tuple[str, int]]:
    p = {"s": since, "e": as_of}
    stmts = [
        ("Financial records added", "SELECT COUNT(*) AS n FROM financial_transactions WHERE created_at >= :s"),
        ("Action items completed", "SELECT COUNT(*) AS n FROM action_items WHERE completed_date >= :s AND completed_date <= :e"),
        ("Action items created", "SELECT COUNT(*) AS n FROM action_items WHERE created_at >= :s"),
        ("Candidate stage changes", "SELECT COUNT(*) AS n FROM candidate_stage_history WHERE changed_at >= :s"),
        ("Requisitions closed", "SELECT COUNT(*) AS n FROM recruitment_requisitions WHERE closed_date >= :s"),
        ("Decisions recorded", "SELECT COUNT(*) AS n FROM decisions WHERE decided_date >= :s"),
        ("Admin requests submitted", "SELECT COUNT(*) AS n FROM administrative_requests WHERE submitted_at >= :s"),
        ("Admin requests resolved", "SELECT COUNT(*) AS n FROM administrative_requests WHERE resolved_at >= :s"),
        ("Records imported", "SELECT COALESCE(SUM(rows_valid), 0) AS n FROM import_history WHERE status = 'Committed' AND uploaded_at >= :s"),
    ]
    return [(label, int(q.frame(conn, sql, p)["n"].iloc[0] or 0)) for label, sql in stmts]


def insights(kpis: list[KPI], fin: pd.DataFrame, rec: pd.DataFrame, act: pd.DataFrame, leaders: pd.DataFrame,
             support: dict) -> list[tuple[str, str]]:
    """Plain-English, rule-generated insights. Each sentence is derived from a calculated value."""
    out: list[tuple[str, str]] = []
    k = {x.key: x for x in kpis}
    b = k.get("budget")
    if b and b.value is not None:
        d = b.details
        extra = f" against a time-phased plan of {money(d['plan_to_date'])}" if d.get("plan_to_date") else ""
        out.append((b.status, f"Budget: {b.display} of {money(d['approved'])} used with {d['year_elapsed_pct']:.0f}% of the "
                              f"fiscal year elapsed{extra}. {money(d['remaining_after_commitments'])} remains after "
                              f"{money(d['commitments'])} of open commitments."))
    elif b:
        out.append(("na", "Budget: utilization is unavailable because actual expenditure has not been supplied."))
    h = k.get("hiring")
    if h and h.value is not None:
        out.append((h.status, f"Recruitment: {h.headline.lower()} ({h.display})."))
    o = k.get("ontime")
    if o and o.value is not None:
        out.append((o.status, f"Execution: {o.display} of action items due this period were completed on time; "
                              f"{support.get('overdue_items', 0)} open items are overdue and {support.get('blocked_items', 0)} are blocked."))
    elif o:
        out.append(("na", "Execution: no action items were due in this period, so on-time completion is not measurable yet."))
    if not fin.empty:
        crit = fin[fin.severity == "critical"]
        if len(crit):
            out.append(("critical", f"Finance: {len(crit)} critical exception(s), led by '{crit.iloc[0].exception}' on {crit.iloc[0].entity_id}."))
    if not leaders.empty:
        overdue = int(leaders["overdue"].sum())
        out.append(("decision", f"Leadership: {len(leaders)} item(s) need a Director decision" +
                                (f", {overdue} already past due." if overdue else ".")))
    sm = support.get("status_meetings_this_week")
    if sm is not None and sm:
        out.append(("neutral", f"Meetings: {sm} status-update meeting(s) logged this week against the case-study baseline of 5."))
    share = support.get("admin_top3_share")
    if share is not None:
        out.append(("neutral", f"Self-service: {share:.0f}% of recorded admin requests this period are vendor setup, billing "
                               "status or system access (case-study figure: 60%)."))
    return out
