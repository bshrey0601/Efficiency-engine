"""Seed data for both data modes.

* ``factual`` mode loads ONLY what the case study states (budget, open-role count,
  three anonymized candidates, baselines) plus reference data (roles, templates,
  automation rules). Anything the case study did not supply stays empty, so the
  dashboard shows N/A rather than invented numbers.
* ``demo`` mode adds deterministic synthetic records (random seed 42) dated
  relative to today, so every workflow and exception rule can be demonstrated.
  Every synthetic row references source SIM-01:
  "Illustrative demonstration data — not actual Cushman & Wakefield operational information."

Run directly:  python -m database.seed_demo_data --mode demo --reset
"""
from __future__ import annotations

import argparse
import calendar
import random
from datetime import date, datetime, time, timedelta

from sqlalchemy import Engine, insert

from database import models as m
from services import config

EXT_ACCESS_DATE = date(2026, 12, 4)  # date the external references below were opened and checked

EXTERNAL_SOURCES = [
    ("EXT-01", "Streamlit's native app testing framework (AppTest)", "https://docs.streamlit.io/develop/concepts/app-testing"),
    ("EXT-02", "st.navigation — Streamlit Docs", "https://docs.streamlit.io/develop/api-reference/navigation/st.navigation"),
    ("EXT-03", "Secrets management — Streamlit Docs", "https://docs.streamlit.io/develop/concepts/connections/secrets-management"),
    ("EXT-04", "Prep and deploy your app on Community Cloud — Streamlit Docs", "https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app"),
    ("EXT-05", "Building and testing Python — GitHub Docs", "https://docs.github.com/en/actions/tutorials/build-and-test-code/python"),
    ("EXT-06", "Appropriate Uses For SQLite — sqlite.org", "https://www.sqlite.org/whentouse.html"),
    ("EXT-07", "PostgreSQL Documentation — Backup and Restore", "https://www.postgresql.org/docs/current/backup.html"),
    ("EXT-08", "sqlite3 — How to use placeholders to bind values in SQL queries (Python docs)", "https://docs.python.org/3/library/sqlite3.html"),
    ("EXT-09", "venv — Creation of virtual environments (Python docs)", "https://docs.python.org/3/library/venv.html"),
    ("EXT-10", "pandas.read_sql — parameterized queries via params", "https://pandas.pydata.org/docs/reference/api/pandas.read_sql.html"),
    ("EXT-11", "Funnel chart in Python — Plotly", "https://plotly.com/python/funnel-charts/"),
    ("EXT-12", "SQLAlchemy Unified Tutorial (2.x)", "https://docs.sqlalchemy.org/en/20/tutorial/index.html"),
    ("EXT-13", "Run a cloud flow on a schedule — Power Automate (Microsoft Learn)", "https://learn.microsoft.com/en-us/power-automate/run-scheduled-tasks"),
    ("EXT-14", "Microsoft Graph overview (Microsoft Learn)", "https://learn.microsoft.com/en-us/graph/overview"),
    ("EXT-15", "List resource type (SharePoint lists) — Microsoft Graph v1.0", "https://learn.microsoft.com/en-us/graph/api/resources/list"),
    ("EXT-16", "Webhooks and connectors — Microsoft Teams (Workflows; Office 365 Connectors retired)", "https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/what-are-webhooks-and-connectors"),
    ("EXT-17", "ReportLab User Guide — Introduction", "https://docs.reportlab.com/reportlab/userguide/ch1_intro/"),
    ("EXT-18", "openpyxl documentation", "https://openpyxl.readthedocs.io/en/stable/"),
]

ROLES = [
    ("Director of Operations", "Full read access; approves leadership decisions."),
    ("Finance Analyst", "Maintains budget and financial records."),
    ("Recruitment Specialist", "Maintains requisitions, candidates and hiring stages."),
    ("Operations Coordinator", "Runs meetings, action items, intake and automations."),
    ("Employee", "Self-service knowledge center and request submission only."),
    ("Administrator", "System configuration, data management and audit."),
]

AUTOMATION_RULES = [
    ("FIN-DUP", "Duplicate invoice check", "Finance", "Stop double payment of the same invoice.",
     "Same vendor and invoice reference on more than one record", "Daily"),
    ("FIN-LIMIT", "Authorized limit check", "Finance", "Escalate unusually large single expenditures.",
     "Single transaction amount > finance.single_txn_limit", "Daily"),
    ("FIN-PHASE", "Spend vs. time-phased plan", "Finance", "Warn before the budget runs ahead of plan.",
     "Approved actual spend to date > plan to date × (1 + tolerance)", "Weekly"),
    ("FIN-APPROVAL", "Overdue approvals", "Finance", "Keep approvals from stalling payments.",
     "Approval pending longer than finance.pending_approval_days", "Daily"),
    ("FIN-DQ", "Financial data quality", "Finance", "Catch incomplete or invalid financial entries.",
     "Missing vendor, invoice reference or owner on an actual expense", "Daily"),
    ("REC-FOLLOWUP", "Candidate follow-up check", "Recruitment", "No candidate or requisition without a dated next action.",
     "Next action missing or past due", "Daily"),
    ("REC-DECISION", "Pending hiring decisions", "Recruitment", "Surface decisions before deadlines lapse.",
     "Decision required and deadline within recruitment.decision_window_days", "Daily"),
    ("REC-INTERVIEW", "Upcoming interviews", "Recruitment", "Prepare panels ahead of interviews.",
     "Interview within recruitment.interview_window_days", "Daily"),
    ("REC-STALE", "Requisition hygiene", "Recruitment", "Flag outdated requisitions and missing ownership.",
     "No update in recruitment.stale_days or no recruitment owner", "Weekly"),
    ("ACT-UPCOMING", "Upcoming deadline reminder", "Meetings", "Nudge owners before tasks slip.",
     "Open task due within actions.upcoming_days", "Daily"),
    ("ACT-OVERDUE", "Overdue task notification", "Meetings", "Make overdue work visible without a meeting.",
     "Open task past its due date", "Daily"),
    ("ACT-BLOCKED", "Blocker escalation", "Meetings", "Route blockers to someone who can clear them.",
     "Task status = Blocked", "Daily"),
    ("ACT-MISSING", "Missing owner / deadline", "Meetings", "Every task needs an owner and a date.",
     "Open task without owner or due date", "Daily"),
    ("ACT-STALE", "Stale status reminder", "Meetings", "Replace status meetings with async updates.",
     "No status update in actions.stale_days", "Daily"),
    ("ACT-WEEKLY", "Weekly unresolved summary", "Meetings", "One weekly digest instead of five status meetings.",
     "Once per ISO week", "Weekly"),
    ("LEAD-QUEUE", "Leadership decision queue", "Executive", "Only decisions that need the Director reach the Director.",
     "Pending decisions, leadership-flagged tasks and hiring decisions", "Daily"),
    ("DQ-VALIDATE", "Data-quality validation", "Data", "Keep KPIs trustworthy.",
     "Required fields missing in any operational table", "Daily"),
    ("RPT-WEEKLY", "Weekly executive summary", "Reporting", "Standardized summary replaces ad-hoc status requests.",
     "Once per ISO week", "Weekly"),
    ("RPT-DAILY", "Director morning briefing", "Reporting", "A 60-second briefing generated from the records each day.",
     "Once per business date", "Daily"),
    ("OPS-SNAPSHOT", "Daily operations snapshot", "Data", "Keeps KPI history for day-over-day deltas and registers open exceptions for resolution tracking.",
     "Once per business date", "Daily"),
]


def _ts(d: date, hour: int = 9) -> datetime:
    return datetime.combine(d, time(hour, 0))


def _knowledge_articles(source_id: str, as_of: date) -> list[dict]:
    pm = config.PROCEDURE_MISSING
    tpl = config.PROPOSED_TEMPLATE_LABEL
    owner_tbc = "Process owner to be confirmed by the Director of Operations"
    rows = []

    def add(category, article_type, title, body, approval):
        rows.append(dict(category=category, article_type=article_type, title=title, body=body,
                         process_owner=owner_tbc, escalation_path=pm, revision_date=as_of,
                         source_link="Not yet provided — official link to be supplied by the process owner",
                         approval_status=approval, source_id=source_id))

    add("Vendor Setup", "FAQ", "How do I set up a new vendor?",
        f"{pm}\n\nUntil the official procedure is supplied, submit the standardized **Vendor Setup** request "
        "form in this app so the request is tracked, routed to an owner and visible without a status email.",
        "Official procedure not yet provided")
    add("Vendor Setup", "SOP Template", "Proposed vendor setup intake checklist",
        f"**{tpl}**\n\n1. Vendor legal name and trading name\n2. Services to be provided and business justification\n"
        "3. Cost center / department and budget line\n4. Vendor contact details\n5. Required tax and compliance "
        "documents (as defined by Finance)\n6. Requesting manager and approver\n7. Target start date",
        "Proposed template — requires company approval")
    add("Billing Status", "FAQ", "How do I check the status of an invoice or bill?",
        f"{pm}\n\nUse the **Billing Status** request form and include the invoice reference, vendor and amount. "
        "Finance can then answer once, in writing, and the answer is searchable afterwards.",
        "Official procedure not yet provided")
    add("Billing Status", "SOP Template", "Proposed billing status inquiry checklist",
        f"**{tpl}**\n\n1. Invoice reference\n2. Vendor name\n3. Invoice amount and date\n4. Purchase order or "
        "commitment reference, if any\n5. What you need to know (received, approved, scheduled, paid)",
        "Proposed template — requires company approval")
    add("System Access", "FAQ", "How do I request access to a system?",
        f"{pm}\n\nSubmit the **System Access** request form. Access should follow least-privilege principles and "
        "manager approval as defined by the official IT procedure.",
        "Official procedure not yet provided")
    add("System Access", "SOP Template", "Proposed system access request checklist",
        f"**{tpl}**\n\n1. System or application name\n2. Access level requested (read / edit / admin)\n"
        "3. Business justification\n4. Approving manager\n5. Start date and, if temporary, end date",
        "Proposed template — requires company approval")
    add("Other", "SOP Template", "Proposed asynchronous status update (replaces a status meeting)",
        f"**{tpl}**\n\nUpdate each of your open action items in the Meeting & Action-Item module by the agreed "
        "cut-off: status, % progress, blocker (if any) and whether leadership input is required. Items that are "
        "on track need no meeting. Only blocked, overdue or leadership-flagged items are discussed live.",
        "Proposed template — requires company approval")
    add("Other", "FAQ", "Who do I contact if my question is not covered here?",
        f"{pm}\n\nSubmit an **Other** request with as much detail as possible. Repeated questions are reviewed so "
        "that new knowledge articles can be written.",
        "Official procedure not yet provided")
    return rows


def _seed_reference(conn, mode: str, as_of: date) -> None:
    now = _ts(as_of, 8)
    conn.execute(insert(m.roles), [dict(role_name=r, description=d) for r, d in ROLES])
    conn.execute(insert(m.departments), [dict(name=d) for d in config.DEPARTMENTS])
    conn.execute(insert(m.users), [
        dict(display_name=f"{r} (simulated)", email=None, role_id=i + 1, is_simulated=True, is_active=True)
        for i, (r, _) in enumerate(ROLES)
    ])

    sources = []
    for fact in config.CASE_FACTS:
        sources.append(dict(
            source_id=fact["source_id"], title=f"{config.CASE_STUDY['title']} — {fact['fact']}",
            category="case_study", reference="Case study PDF supplied by the Director of Operations (not published)",
            location=fact["location"], publication_date="Undated", access_date=as_of, last_updated=now,
            verification_status="Stated in case study; not independently verified",
            related_records=None, quality_notes="Treated as a case-study fact, not a verified corporate statistic.",
        ))
    for sid, title, url in EXTERNAL_SOURCES:
        sources.append(dict(
            source_id=sid, title=title, category="official_external", reference=url, location=None,
            publication_date=None, access_date=EXT_ACCESS_DATE, last_updated=now,
            verification_status="URL opened and content checked on access date",
            related_records="Technical documentation", quality_notes=None,
        ))
    sources += [
        dict(source_id="ASM-01", title="Demonstration thresholds and calendar assumptions", category="simulated",
             reference="Settings & Administration → Thresholds", location=None, publication_date=None,
             access_date=as_of, last_updated=now, verification_status="Assumption — not company policy",
             related_records="application_settings", quality_notes="Editable by an Administrator."),
        dict(source_id="KB-TPL", title="Proposed knowledge-center templates", category="simulated",
             reference="Authored for this proof of concept", location=None, publication_date=None,
             access_date=as_of, last_updated=now, verification_status="Proposed template — requires company approval",
             related_records="knowledge_articles", quality_notes="No internal procedures were supplied."),
        dict(source_id="MAN-ENTRY", title="Manual entry through Efficiency Engine forms", category="internal_record",
             reference="In-app forms (see audit_logs for author and time)", location=None, publication_date=None,
             access_date=as_of, last_updated=now, verification_status="User-entered — pending verification",
             related_records="Any operational table", quality_notes="Verification status should be confirmed by the data owner."),
    ]
    if mode == "demo":
        sources.append(dict(
            source_id="SIM-01", title="Synthetic demonstration data generator (seed 42)", category="simulated",
            reference="database/seed_demo_data.py", location=None, publication_date=None, access_date=as_of,
            last_updated=now, verification_status=config.DEMO_LABEL,
            related_records="All demo transactions, plan lines, vendors, requisitions, candidates, meetings, "
                            "action items, decisions and administrative requests",
            quality_notes="Dated relative to the day the database was seeded.",
        ))
    conn.execute(insert(m.data_sources), sources)

    conn.execute(insert(m.application_settings), [
        dict(key=k, value=str(v), value_type=t, description=d, is_assumption=True, updated_at=now, updated_by="seed")
        for k, (v, t, d) in config.DEFAULT_SETTINGS.items()
    ] + [dict(key="system.seed_date", value=as_of.isoformat(), value_type="str",
              description="Business date the seed data was generated for (demo data is regenerated when this is not today).",
              is_assumption=False, updated_at=now, updated_by="seed")])
    conn.execute(insert(m.automation_rules), [
        dict(rule_id=r, name=n, module=mod, purpose=p, trigger_condition=t, frequency=f, enabled=True)
        for r, n, mod, p, t, f in AUTOMATION_RULES
    ])
    conn.execute(insert(m.knowledge_articles), _knowledge_articles("KB-TPL", as_of))
    conn.execute(insert(m.audit_logs), [dict(logged_at=now, actor="system", role="Administrator", action="seed",
                                             entity_type="database", entity_id=mode,
                                             details=f"Database initialized in {config.MODES[mode]} mode")])


def _budget(conn, as_of: date, source_id: str, notes: str) -> int:
    fy = as_of.year
    return conn.execute(insert(m.budgets).values(
        fiscal_year=fy, department_id=None, approved_amount=15_000_000, period_start=date(fy, 1, 1),
        period_end=date(fy, 12, 31), source_id=source_id, notes=notes, created_at=_ts(as_of, 8),
    )).inserted_primary_key[0]


def _seed_factual(conn, as_of: date) -> None:
    _budget(conn, as_of, "CS-02",
            "Approved amount from case study (CS-02). Fiscal period not stated — calendar year assumed (ASM-01). "
            "Actual expenditure not supplied.")
    conn.execute(insert(m.recruitment_requisitions), [
        dict(req_id=f"REQ-CS-{i}", title=f"Open role {i} — title not provided in case study", department_id=None,
             recruitment_owner=None, hiring_manager=None, status="Open", opened_date=None, next_action=None,
             next_action_due=None, last_updated=None, source_id="CS-03",
             notes="Case study states three open roles; titles, owners and next actions were not supplied.")
        for i in (1, 2, 3)
    ])
    conn.execute(insert(m.candidates), [
        dict(candidate_id=cid, display_label=config.case_candidate_label(cid, f"Case-study candidate {i} (name withheld)"),
             source_id="CS-03", created_at=_ts(as_of, 8),
             notes="Named in the case study. Role assignment and stage were not supplied.")
        for i, cid in enumerate(config.CASE_CANDIDATES, start=1)
    ])


# ---------------------------------------------------------------------------
# Demonstration data
# ---------------------------------------------------------------------------
VENDORS = [
    "Acme Analytics Co.", "Brightline Facilities", "Cobalt Software Ltd.", "Delta Talent Partners",
    "Evergreen Consulting", "Fulcrum Research", "Granite Workplace Services", "Harbor Travel Desk",
    "Ionic Cloud Services", "Juniper Learning",
]
VENDOR_CATEGORY = {
    "Acme Analytics Co.": "Professional Services", "Brightline Facilities": "Facilities",
    "Cobalt Software Ltd.": "Technology & Software", "Delta Talent Partners": "Recruitment & Staffing",
    "Evergreen Consulting": "Professional Services", "Fulcrum Research": "Marketing & Research",
    "Granite Workplace Services": "Facilities", "Harbor Travel Desk": "Travel & Events",
    "Ionic Cloud Services": "Technology & Software", "Juniper Learning": "Training & Development",
}
VENDOR_DEPT = {
    "Professional Services": 1, "Facilities": 5, "Technology & Software": 4, "Recruitment & Staffing": 3,
    "Marketing & Research": 1, "Travel & Events": 2, "Training & Development": 2,
}
PHASING = [0.072, 0.076, 0.084, 0.080, 0.086, 0.088, 0.078, 0.074, 0.090, 0.088, 0.088, 0.096]
OWNERS = ["Ops Coordinator", "Finance Analyst", "Talent Partner A", "Talent Partner B", "IT Liaison",
          "Facilities Lead", "Director of Operations"]
TASKS = [
    "Reconcile vendor invoices against commitments", "Publish weekly hiring pipeline update",
    "Confirm SharePoint list structure for intake", "Draft vendor setup checklist for approval",
    "Update access request routing table", "Close out Q3 accruals", "Schedule panel interviews",
    "Collect references for finalist", "Renew facilities maintenance contract", "Review travel policy exceptions",
    "Prepare budget variance commentary", "Consolidate duplicate status meetings", "Migrate candidate tracker",
    "Validate billing inquiry FAQ with Finance", "Confirm data owners for each workflow",
    "Set up Teams channel for async updates", "Review software licence renewals", "Finalize onboarding plan",
    "Approve training vendor shortlist", "Clean up open purchase orders", "Document escalation path for access issues",
    "Test reminder notifications", "Prepare leadership decision brief", "Archive closed requisitions",
    "Verify vendor tax documentation", "Update meeting cadence proposal", "Publish knowledge-center FAQ",
    "Review overdue approvals with Finance", "Map billing status questions to owners", "Refresh workspace allocation",
    "Confirm interview feedback deadlines", "Prepare month-end operations brief", "Review vendor performance scores",
    "Draft intake form for system access", "Validate KPI definitions with Director", "Pilot asynchronous status update",
]


def _seed_demo(conn, as_of: date) -> None:
    rng = random.Random(42)
    sim = "SIM-01"
    fy = as_of.year
    budget_id = _budget(conn, as_of, "CS-02",
                        "Approved amount from case study (CS-02). Calendar fiscal year assumed (ASM-01). "
                        "Time-phased plan and all transactions are simulated (SIM-01).")
    plan = [round(15_000_000 * w / sum(PHASING), 2) for w in PHASING]
    conn.execute(insert(m.budget_plan_lines), [
        dict(budget_id=budget_id, period_month=date(fy, i + 1, 1), planned_amount=plan[i], source_id=sim)
        for i in range(12)
    ])
    conn.execute(insert(m.vendors), [
        dict(name=v, status="Active" if i < 9 else "Pending Setup", owner="Finance Analyst", source_id=sim,
             created_at=_ts(date(fy, 1, 2)))
        for i, v in enumerate(VENDORS)
    ])
    vendor_id = {v: i + 1 for i, v in enumerate(VENDORS)}
    now = _ts(as_of, 8)

    txns: list[dict] = []
    inv_counter = 1000
    for month in range(1, as_of.month + 1):
        days = calendar.monthrange(fy, month)[1]
        last_day = days if month < as_of.month else max(as_of.day - 1, 1)
        share = 1.0 if month < as_of.month else last_day / days
        target = plan[month - 1] * share * rng.uniform(0.86, 1.02)
        n = rng.randint(7, 11)
        weights = [rng.uniform(0.5, 1.5) for _ in range(n)]
        for k in range(n):
            vendor = rng.choice(VENDORS[:9])
            category = VENDOR_CATEGORY[vendor]
            amount = round(target * weights[k] / sum(weights), 2)
            d = date(fy, month, rng.randint(1, last_day))
            inv_counter += 1
            recent = (as_of - d).days <= 30
            txns.append(dict(
                txn_id=f"TXN-{fy}{month:02d}-{k + 1:02d}", budget_id=budget_id, department_id=VENDOR_DEPT[category],
                category=category, vendor_id=vendor_id[vendor],
                description=f"{category} — {vendor}", amount=amount, txn_date=d,
                invoice_ref=f"INV-{vendor[:3].upper()}-{inv_counter}",
                payment_status="Unpaid" if recent and rng.random() < 0.6 else "Paid",
                approval_status="Approved", record_type="Actual", owner="Finance Analyst",
                approval_requested_date=d, source_id=sim, created_at=_ts(d), updated_at=_ts(d),
            ))
    # Injected exceptions (all simulated) -------------------------------------------------
    recent_txn = max((t for t in txns if t["vendor_id"] == vendor_id["Evergreen Consulting"]),
                     key=lambda t: t["txn_date"], default=txns[-1])
    dup_date = min(recent_txn["txn_date"] + timedelta(days=2), as_of)
    txns.append({**recent_txn, "txn_id": "TXN-DEMO-DUP", "txn_date": dup_date, "approval_status": "Pending",
                 "payment_status": "Unpaid", "approval_requested_date": dup_date,
                 "description": recent_txn["description"] + " (resubmitted)"})
    txns.append(dict(txn_id="TXN-DEMO-MISS", budget_id=budget_id, department_id=2, category="Travel & Events",
                     vendor_id=None, description="Client workshop catering — vendor and invoice not recorded",
                     amount=4_850.00, txn_date=as_of - timedelta(days=4), invoice_ref=None, payment_status="Unpaid",
                     approval_status="Pending", record_type="Actual", owner=None,
                     approval_requested_date=as_of - timedelta(days=4), source_id=sim, created_at=now, updated_at=now))
    txns.append(dict(txn_id="TXN-DEMO-LIMIT", budget_id=budget_id, department_id=1, category="Professional Services",
                     vendor_id=vendor_id["Acme Analytics Co."], description="Portfolio data-strategy engagement (phase 2)",
                     amount=318_500.00, txn_date=as_of - timedelta(days=3), invoice_ref="INV-ACM-2201",
                     payment_status="Unpaid", approval_status="Pending", record_type="Actual",
                     owner="Finance Analyst", approval_requested_date=as_of - timedelta(days=3), source_id=sim,
                     created_at=now, updated_at=now))
    for j, (vend, amt, age) in enumerate([("Cobalt Software Ltd.", 42_300.00, 9), ("Granite Workplace Services", 18_760.00, 12)]):
        d = as_of - timedelta(days=age)
        txns.append(dict(txn_id=f"TXN-DEMO-APR{j + 1}", budget_id=budget_id, department_id=VENDOR_DEPT[VENDOR_CATEGORY[vend]],
                         category=VENDOR_CATEGORY[vend], vendor_id=vendor_id[vend],
                         description=f"{VENDOR_CATEGORY[vend]} — {vend} (awaiting approval)", amount=amt, txn_date=d,
                         invoice_ref=f"INV-{vend[:3].upper()}-{3100 + j}", payment_status="Unpaid",
                         approval_status="Pending", record_type="Actual", owner="Finance Analyst",
                         approval_requested_date=d, source_id=sim, created_at=_ts(d), updated_at=_ts(d)))
    # Commitments (purchase orders not yet invoiced) and forecasts — kept separate from actuals.
    for j, (vend, amt) in enumerate([("Ionic Cloud Services", 240_000), ("Evergreen Consulting", 310_000),
                                     ("Brightline Facilities", 125_000), ("Juniper Learning", 60_000),
                                     ("Delta Talent Partners", 95_000)]):
        d = as_of - timedelta(days=rng.randint(5, 40))
        txns.append(dict(txn_id=f"PO-DEMO-{j + 1:02d}", budget_id=budget_id, department_id=VENDOR_DEPT[VENDOR_CATEGORY[vend]],
                         category=VENDOR_CATEGORY[vend], vendor_id=vendor_id[vend],
                         description=f"Purchase order — {vend}", amount=float(amt), txn_date=d, invoice_ref=None,
                         payment_status="Not Applicable", approval_status="Approved", record_type="Commitment",
                         owner="Finance Analyst", approval_requested_date=d, source_id=sim, created_at=_ts(d), updated_at=_ts(d)))
    for month in range(as_of.month + 1, 13):
        d = date(fy, month, 1)
        txns.append(dict(txn_id=f"FC-DEMO-{month:02d}", budget_id=budget_id, department_id=2,
                         category="Professional Services", vendor_id=None,
                         description=f"Forecast spend for {calendar.month_name[month]}",
                         amount=round(plan[month - 1] * 0.95, 2), txn_date=d, invoice_ref=None,
                         payment_status="Not Applicable", approval_status="Approved", record_type="Forecast",
                         owner="Finance Analyst", approval_requested_date=None, source_id=sim, created_at=now, updated_at=now))
    conn.execute(insert(m.financial_transactions), txns)

    # Recruitment -----------------------------------------------------------------------
    d = lambda n: as_of + timedelta(days=n)  # noqa: E731
    reqs = [
        ("REQ-101", "Senior Business Analyst", 1, "Talent Partner A", "Director of Operations", "Open", d(-40), d(2), "Schedule panel interview for CAND-003", d(-2), None),
        ("REQ-102", "Operations Coordinator", 2, "Talent Partner B", "Director of Operations", "Open", d(-28), d(-3), "Collect references for CAND-006", d(-6), None),
        ("REQ-103", "Data & Reporting Analyst", 4, None, "Director of Operations", "Open", d(-35), None, None, d(-15), None),
        ("REQ-095", "Portfolio Associate", 1, "Talent Partner A", "Director of Operations", "Filled", d(-90), None, None, d(-20), d(-20)),
        ("REQ-090", "Research Analyst", 1, "Talent Partner B", "Director of Operations", "Closed", d(-120), None, None, d(-45), d(-45)),
    ]
    conn.execute(insert(m.recruitment_requisitions), [
        dict(req_id=r[0], title=r[1], department_id=r[2], recruitment_owner=r[3], hiring_manager=r[4], status=r[5],
             opened_date=r[6], target_fill_date=r[6] + timedelta(days=75), next_action=r[8], next_action_due=r[7],
             last_updated=_ts(r[9]), closed_date=r[10], source_id=sim, notes=None)
        for r in reqs
    ])
    conn.execute(insert(m.candidates), [
        dict(candidate_id=f"CAND-{i:03d}", display_label=f"Candidate {i:03d} (synthetic)", source_id=sim,
             created_at=_ts(d(-45 + i)), notes=None)
        for i in range(1, 10)
    ])
    apps = [
        # cand, req, stage, status, owner, next_action, due, interview, decision_deadline, decision_required, updated
        ("CAND-001", "REQ-101", "Final Interview", "Active", "Talent Partner A", "Director decision on offer", d(2), d(-1), d(2), True, d(-1)),
        ("CAND-002", "REQ-101", "Panel Interview", "Active", "Talent Partner A", "Run panel interview", d(3), d(3), None, False, d(-2)),
        ("CAND-003", "REQ-101", "First Interview", "Active", "Talent Partner A", "Schedule panel interview", d(2), d(-4), None, False, d(-3)),
        ("CAND-004", "REQ-101", "Withdrawn", "Closed", "Talent Partner A", None, None, None, None, False, d(-12)),
        ("CAND-005", "REQ-102", "Offer Pending", "Active", "Talent Partner B", "Approve compensation package", d(1), d(-6), d(1), True, d(-1)),
        ("CAND-006", "REQ-102", "Screening", "Active", "Talent Partner B", "Collect references", d(-3), None, None, False, d(-6)),
        ("CAND-007", "REQ-102", "Application Received", "Active", "Talent Partner B", None, None, None, None, False, d(-4)),
        ("CAND-008", "REQ-103", "Screening", "Active", None, "Phone screen", d(-5), None, None, False, d(-15)),
        ("CAND-009", "REQ-095", "Hired", "Closed", "Talent Partner A", None, None, None, None, False, d(-20)),
    ]
    result_ids = []
    for a in apps:
        res = conn.execute(insert(m.candidate_applications).values(
            candidate_id=a[0], req_id=a[1], stage=a[2], status=a[3], recruitment_owner=a[4], next_action=a[5],
            next_action_due=a[6], interview_date=a[7], decision_deadline=a[8], decision_required=a[9],
            last_updated=_ts(a[10]), source_id=sim))
        result_ids.append((res.inserted_primary_key[0], a))
    history = []
    for app_id, a in result_ids:
        target = config.HIRING_STAGES.index(a[2]) if a[2] in config.ACTIVE_STAGES + ["Hired"] else 2
        path = config.HIRING_STAGES[: target + 1]
        if a[2] == "Withdrawn":
            path = path + ["Withdrawn"]
        start = a[10] - timedelta(days=4 * len(path))
        prev = None
        for k, stage in enumerate(path):
            history.append(dict(application_id=app_id, from_stage=prev, to_stage=stage,
                                changed_at=_ts(start + timedelta(days=4 * (k + 1))), changed_by=a[4] or "Recruitment",
                                note="Synthetic stage history"))
            prev = stage
    conn.execute(insert(m.candidate_stage_history), history)

    # Meetings ------------------------------------------------------------------------------
    status_series = [
        ("Weekly Operations Status", 0), ("Finance Status Sync", 1), ("Recruitment Pipeline Status", 2),
        ("Project Status Round-up", 3), ("Admin Requests Status", 4),
    ]
    meetings_rows = []
    monday = as_of - timedelta(days=as_of.weekday())
    for week in range(3, -1, -1):
        week_start = monday - timedelta(weeks=week)
        for title, offset in status_series:
            md = week_start + timedelta(days=offset)
            if md > as_of:
                continue
            meetings_rows.append(dict(title=title, meeting_type="Status Update", meeting_date=md,
                                      objective="Round-robin status updates on open items",
                                      organizer="Director of Operations", duration_minutes=rng.choice([30, 45, 60]),
                                      attendee_count=rng.randint(5, 9), department_id=2, requires_discussion=False,
                                      source_id=sim, created_at=_ts(md)))
    meetings_rows += [
        dict(title="Vendor Consolidation Working Session", meeting_type="Working Session", meeting_date=d(-9),
             objective="Agree a shortlist of vendors to consolidate", organizer="Finance Analyst", duration_minutes=60,
             attendee_count=4, department_id=2, requires_discussion=True, source_id=sim, created_at=_ts(d(-9))),
        dict(title="Intake Standardization Decision Review", meeting_type="Decision Review", meeting_date=d(-5),
             objective="Decide pilot scope for standardized intake", organizer="Director of Operations",
             duration_minutes=45, attendee_count=5, department_id=2, requires_discussion=True, source_id=sim,
             created_at=_ts(d(-5))),
    ]
    meeting_ids = [conn.execute(insert(m.meetings).values(**row)).inserted_primary_key[0] for row in meetings_rows]
    notes = []
    for mid, row in zip(meeting_ids, meetings_rows):
        notes.append(dict(meeting_id=mid, created_by=row["organizer"], created_at=_ts(row["meeting_date"], 11),
                          note_text=f"Synthetic notes for '{row['title']}'. Updates captured as action items."))
    conn.execute(insert(m.meeting_notes), notes)

    # Action items ---------------------------------------------------------------------------
    items, item_history = [], []
    due_offsets = [-30, -27, -25, -23, -21, -20, -18, -16, -14, -13, -12, -11, -10, -9, -8, -7, -7, -6, -5, -4,
                   -4, -3, -2, -1, 0, 1, 1, 2, 3, 4, 5, 6, 8, 10, 12, 14]
    for i, off in enumerate(due_offsets):
        due = d(off)
        created = due - timedelta(days=rng.randint(7, 16))
        if created > as_of:
            created = as_of - timedelta(days=1)
        owner = OWNERS[i % len(OWNERS)]
        mid = meeting_ids[min(i % len(meeting_ids), len(meeting_ids) - 1)]
        status, completed, last_update = "In Progress", None, created + timedelta(days=2)
        if off < -2:
            if rng.random() < 0.9:
                status = "Completed"
                late = rng.random() < 0.18
                completed = due + timedelta(days=rng.randint(1, 3)) if late else due - timedelta(days=rng.randint(0, 3))
                completed = min(completed, as_of)
                last_update = completed
            else:
                status = "In Progress"
                last_update = due - timedelta(days=1)
        elif off <= 0:
            status = "Completed" if rng.random() < 0.7 else "In Progress"
            if status == "Completed":
                completed = min(due, as_of)
                last_update = completed
            else:
                last_update = as_of - timedelta(days=1)
        else:
            status = rng.choice(["Not Started", "In Progress", "In Progress"])
            last_update = min(as_of - timedelta(days=rng.randint(0, 3)), as_of)
        items.append(dict(action_id=f"AI-{i + 1:03d}", meeting_id=mid, title=TASKS[i], description=None, owner=owner,
                          department_id=2, priority=rng.choice(["High", "Medium", "Medium", "Low"]), due_date=due,
                          status=status, blocker=None, completed_date=completed, requires_leadership=False,
                          created_at=_ts(created), last_update_at=_ts(min(last_update, as_of)), source_id=sim))
    # Force specific, explainable exception cases.
    by_id = {it["action_id"]: it for it in items}
    by_id["AI-030"].update(status="Blocked", blocker="Waiting on IT security review of SharePoint permissions",
                           requires_leadership=True, priority="High")
    by_id["AI-027"].update(status="Blocked", blocker="Vendor has not returned signed contract")
    by_id["AI-031"].update(owner=None)  # missing owner
    by_id["AI-033"].update(due_date=None)  # missing deadline
    by_id["AI-035"].update(requires_leadership=True, title="Validate KPI definitions with Director")
    by_id["AI-028"].update(status="In Progress", last_update_at=_ts(d(-11)))  # stale
    by_id["AI-032"].update(status="Not Started", last_update_at=_ts(d(-10)))  # stale
    conn.execute(insert(m.action_items), items)
    for it in items:
        item_history.append(dict(action_id=it["action_id"], field="created", old_value=None,
                                 new_value=f"status={'Not Started'}", changed_at=it["created_at"], changed_by="Ops Coordinator"))
        if it["status"] != "Not Started":
            item_history.append(dict(action_id=it["action_id"], field="status", old_value="Not Started",
                                     new_value=it["status"], changed_at=it["last_update_at"],
                                     changed_by=it["owner"] or "Ops Coordinator"))
    conn.execute(insert(m.action_item_history), item_history)

    # Decisions -------------------------------------------------------------------------------
    conn.execute(insert(m.decisions), [
        dict(meeting_id=meeting_ids[-1], title="Pilot standardized intake for vendor setup, billing status and system access",
             description="Start with the three categories that drive most inquiries.", area="Administration",
             status="Decided", decision_owner="Director of Operations", due_date=d(-5), decided_date=d(-5),
             outcome="Approved for a 30-day pilot", source_id=sim, created_at=_ts(d(-5))),
        dict(meeting_id=meeting_ids[-2], title="Consolidate facilities vendors from three to two",
             description=None, area="Finance", status="Decided", decision_owner="Director of Operations",
             due_date=d(-9), decided_date=d(-8), outcome="Approved; Finance to issue notice", source_id=sim,
             created_at=_ts(d(-9))),
        dict(meeting_id=meeting_ids[-1], title="Replace three weekly status meetings with asynchronous updates",
             description="Keep the decision review and one weekly operations meeting.", area="Meetings",
             status="Pending", decision_owner="Director of Operations", due_date=d(3), decided_date=None,
             outcome=None, source_id=sim, created_at=_ts(d(-5))),
        dict(meeting_id=meeting_ids[-2], title="Approve reallocation of $120k from Travel & Events to Technology & Software",
             description="Funds the intake workflow licences.", area="Finance", status="Pending",
             decision_owner="Director of Operations", due_date=d(5), decided_date=None, outcome=None, source_id=sim,
             created_at=_ts(d(-9))),
        dict(meeting_id=None, title="Confirm data owners for finance, recruitment and meeting records",
             description=None, area="Governance", status="Pending", decision_owner="Director of Operations",
             due_date=d(-1), decided_date=None, outcome=None, source_id=sim, created_at=_ts(d(-6))),
    ])

    # Administrative requests -------------------------------------------------------------
    cats = ["Vendor Setup"] * 4 + ["Billing Status"] * 4 + ["System Access"] * 4 + ["Other"] * 8
    rng.shuffle(cats)
    subjects = {
        "Vendor Setup": ["New catering vendor for client workshop", "Set up research data provider", "Add translation service vendor", "Register facilities subcontractor"],
        "Billing Status": ["Has invoice INV-EVE-1043 been paid?", "Status of October software invoice", "Missing payment to travel desk", "When will PO-DEMO-03 be invoiced?"],
        "System Access": ["Access to portfolio reporting workspace", "Reset access to expense tool", "Read access to vendor master list", "New joiner system access bundle"],
        "Other": ["Conference room booking policy", "Request for org chart", "Update team distribution list", "Parking permit renewal", "Where is the holiday calendar?", "Laptop replacement timeline", "Expense policy for client dinners", "Request for desk move"],
    }
    counters = {k: 0 for k in subjects}
    reqs_rows, hist_rows = [], []
    for i, cat in enumerate(cats):
        title = subjects[cat][counters[cat] % len(subjects[cat])]
        counters[cat] += 1
        sub = d(-rng.randint(0, 28))
        status = rng.choice(["Submitted", "In Review", "Resolved", "Resolved", "Closed", "Waiting on Requester"])
        rid = f"ADM-{sub.strftime('%Y%m%d')}-{i + 1:03d}"
        resolved = _ts(min(sub + timedelta(days=rng.randint(1, 4)), as_of), 15) if status in ("Resolved", "Closed") else None
        reqs_rows.append(dict(request_id=rid, category=cat, title=title, details="Synthetic request",
                              requester=f"Employee {rng.randint(10, 99)}",
                              assigned_owner=config.DEFAULT_SETTINGS[f"routing.{cat}"][0], status=status,
                              next_action=None if resolved else "Owner to respond", submitted_at=_ts(sub, 10),
                              updated_at=resolved or _ts(sub, 12), resolved_at=resolved, source_id=sim))
        hist_rows.append(dict(request_id=rid, status="Submitted", note="Request submitted", changed_by="requester", changed_at=_ts(sub, 10)))
        if status != "Submitted":
            hist_rows.append(dict(request_id=rid, status=status, note="Synthetic status change", changed_by="owner",
                                  changed_at=resolved or _ts(sub, 12)))
    conn.execute(insert(m.administrative_requests), reqs_rows)
    conn.execute(insert(m.administrative_request_history), hist_rows)


def seed(engine: Engine, mode: str) -> None:
    if mode not in config.MODES:
        raise ValueError(f"Unknown mode {mode!r}")
    as_of = config.today()
    with engine.begin() as conn:
        _seed_reference(conn, mode, as_of)
        if mode == "demo":
            _seed_demo(conn, as_of)
        else:
            _seed_factual(conn, as_of)


def main() -> None:
    from database.connection import ensure_ready, reset_database

    parser = argparse.ArgumentParser(description="Seed the Efficiency Engine database.")
    parser.add_argument("--mode", choices=list(config.MODES), default="demo")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables first.")
    args = parser.parse_args()
    (reset_database if args.reset else ensure_ready)(args.mode)
    print(f"Database ready: {config.database_url(args.mode)} ({config.MODES[args.mode]})")


if __name__ == "__main__":
    main()
