"""Central configuration, labels, case-study facts and default thresholds.

Every constant that represents a *fact* carries a source reference. Every
constant that represents an *assumption* is labelled as such so the UI can
show it as an assumption rather than a fact.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"
PRIVATE_DIR = ROOT / "private"  # git-ignored; used only for an authorized private submission

APP_NAME = "Efficiency Engine"
SUBTITLE = "Unified Operations Intelligence & Automation Platform"
TAGLINE = "Less Administration. More Strategic Decisions."
AUTHOR = "Shrey Bhatt"

DISCLAIMER = (
    "Independent candidate-built proof of concept prepared for a Business Analyst case study. "
    "It is not an official, approved or endorsed Cushman & Wakefield product."
)
DEMO_LABEL = (
    "Illustrative demonstration data — not actual Cushman & Wakefield operational information."
)
UNAVAILABLE_MSG = (
    "Verified information is currently unavailable. Please update the relevant operational "
    "records or connect an authorized data source."
)
PROCEDURE_MISSING = "Internal procedure not yet provided. Contact the authorized process owner."
PROPOSED_TEMPLATE_LABEL = "Proposed template — requires company approval before use."

CASE_STUDY = {
    "title": 'Business Analyst Candidate Case Study: The "Efficiency Engine" Project',
    "issuer": "Portfolio Advisory Group (Director of Operations)",
    "pages": 2,
}

# ---------------------------------------------------------------------------
# Data modes
# ---------------------------------------------------------------------------
MODES = {
    "demo": "Demonstration data",
    "factual": "Case-study facts only",
}
MODE_HELP = {
    "demo": "Synthetic records that exercise every workflow. " + DEMO_LABEL,
    "factual": (
        "Only facts stated in the case study, plus anything you enter yourself. "
        "Metrics that need data the case study did not supply show N/A."
    ),
}
DEFAULT_MODE = os.getenv("EE_DEFAULT_MODE", "demo")


def database_url(mode: str) -> str:
    """Resolve the database URL for a data mode.

    Order: environment variable -> Streamlit secrets (handled in the UI shell)
    -> local SQLite file. SQLite is for local development and demonstration
    only; use PostgreSQL (or another approved managed database) for
    persistent multi-user deployment.
    """
    env_key = "DATABASE_URL_DEMO" if mode == "demo" else "DATABASE_URL_FACTUAL"
    url = os.getenv(env_key)
    if url:
        return url
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(DATA_DIR / f'{mode}.db').as_posix()}"


def today() -> date:
    """Business date used by every rule. EE_AS_OF=YYYY-MM-DD pins it for tests and demos."""
    value = os.getenv("EE_AS_OF")
    return date.fromisoformat(value) if value else date.today()


def now() -> datetime:
    value = os.getenv("EE_AS_OF")
    if value:
        return datetime.combine(date.fromisoformat(value), datetime.now().time()).replace(microsecond=0)
    return datetime.now().replace(microsecond=0)


# ---------------------------------------------------------------------------
# Case-study facts (category A sources). Page numbers refer to the 2-page PDF.
# ---------------------------------------------------------------------------
CASE_FACTS = [
    {
        "source_id": "CS-01",
        "fact": "The Director of Operations spends 10 hours per week answering routine questions "
                "about billing, candidate pipelines and project statuses.",
        "value": 10,
        "unit": "hours/week",
        "location": "Page 1 — Part 1, 'The Problem'",
    },
    {
        "source_id": "CS-02",
        "fact": "The current budget is $15 million; tracking is done via email.",
        "value": 15_000_000,
        "unit": "USD",
        "location": "Page 1 — Data Provided, 'Billing/Budgeting'",
    },
    {
        "source_id": "CS-03",
        "fact": "Three roles are open. Candidate data for three named candidates is stored in "
                "unlinked spreadsheets.",
        "value": 3,
        "unit": "open roles",
        "location": "Page 1 — Data Provided, 'Recruitment Pipeline'",
    },
    {
        "source_id": "CS-04",
        "fact": "The team holds 5 status-update meetings per week because action items are not "
                "centrally tracked.",
        "value": 5,
        "unit": "meetings/week",
        "location": "Page 1 — Data Provided, 'Meeting Hygiene'",
    },
    {
        "source_id": "CS-05",
        "fact": "60% of administrative inquiries concern vendor setup, billing status and system access.",
        "value": 0.60,
        "unit": "share of inquiries",
        "location": "Page 1 — Data Provided, 'Repetitive Tasks'",
    },
    {
        "source_id": "CS-06",
        "fact": "Deliverables: (1) Workflow Triage & Automation Plan, (2) 'Status-Free' Operations Health "
                "Dashboard with top 3 KPIs and justification, (3) executive summary of max 200 words with "
                "the #1 bottleneck and two 30-day recommendations.",
        "value": None,
        "unit": None,
        "location": "Pages 1–2 — Candidate Deliverables",
    },
]

# Anonymized identifiers for the three candidates named in the case study.
# Names are never stored in the public repository. For an authorized private
# submission, place {"CS-CAND-1": "<name>", ...} in private/case_study_candidates.json
# and set EE_SHOW_CASE_NAMES=true.
CASE_CANDIDATES = ["CS-CAND-1", "CS-CAND-2", "CS-CAND-3"]


def case_candidate_label(candidate_id: str, default: str) -> str:
    if os.getenv("EE_SHOW_CASE_NAMES", "").lower() != "true":
        return default
    path = PRIVATE_DIR / "case_study_candidates.json"
    if not path.exists():
        return default
    import json

    try:
        return json.loads(path.read_text()).get(candidate_id, default)
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------
SOURCE_CATEGORIES = {
    "case_study": "A. Case Study Fact",
    "internal_record": "B. Verified Internal Record",
    "official_external": "C. Official External Source",
    "simulated": "D. Simulated Data / Assumption",
}
RECORD_TYPES = ["Actual", "Commitment", "Forecast"]
APPROVAL_STATUSES = ["Pending", "Approved", "Rejected"]
PAYMENT_STATUSES = ["Unpaid", "Partially Paid", "Paid", "Not Applicable"]
EXPENSE_CATEGORIES = [
    "Professional Services",
    "Technology & Software",
    "Facilities",
    "Recruitment & Staffing",
    "Travel & Events",
    "Training & Development",
    "Marketing & Research",
]
HIRING_STAGES = [
    "Application Received",
    "Screening",
    "First Interview",
    "Panel Interview",
    "Final Interview",
    "Offer Pending",
    "Offer Accepted",
    "Hired",
    "Withdrawn",
    "Closed",
]
ACTIVE_STAGES = HIRING_STAGES[:7]
REQUISITION_STATUSES = ["Open", "On Hold", "Filled", "Closed"]
TASK_STATUSES = ["Not Started", "In Progress", "Blocked", "Completed", "Cancelled"]
OPEN_TASK_STATUSES = ["Not Started", "In Progress", "Blocked"]
PRIORITIES = ["High", "Medium", "Low"]
MEETING_TYPES = ["Status Update", "Decision Review", "Working Session", "Planning", "1:1"]
ADMIN_CATEGORIES = ["Vendor Setup", "Billing Status", "System Access", "Other"]
ADMIN_STATUSES = ["Submitted", "In Review", "Waiting on Requester", "Resolved", "Closed"]
NOTIFICATION_STATUSES = ["Pending", "Sent", "Failed", "Acknowledged"]
DEPARTMENTS = [
    "Advisory Delivery",
    "Operations",
    "Talent Acquisition",
    "Technology",
    "Facilities & Administration",
]

REPORTING_PERIODS = [
    "Last 7 days",
    "Last 30 days",
    "Month to date",
    "Quarter to date",
    "Fiscal year to date",
]

# ---------------------------------------------------------------------------
# Configurable thresholds. All values are demonstration ASSUMPTIONS, not
# company policy, and are editable in Settings & Administration.
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "finance.single_txn_limit": (250000, "float", "Single transaction amount above which approval escalation is required (USD)."),
    "finance.pending_approval_days": (5, "int", "Days a pending approval may wait before it is flagged as overdue."),
    "finance.plan_tolerance_pct": (5, "float", "Allowed % by which actual spend may exceed the time-phased plan before an exception."),
    "recruitment.stale_days": (10, "int", "Days without an update before a requisition or candidate is treated as stale."),
    "recruitment.decision_window_days": (3, "int", "Days before a decision deadline at which leadership is alerted."),
    "recruitment.interview_window_days": (7, "int", "Look-ahead window for upcoming interviews."),
    "actions.upcoming_days": (3, "int", "Days before a due date at which an owner reminder is prepared."),
    "actions.stale_days": (7, "int", "Days without a status update before an open task is treated as stale."),
    "fiscal_year_start_month": (1, "int", "First month of the fiscal year. The case study does not state the fiscal calendar."),
    "director.display_name": ("", "str", "Optional name used in the briefing greeting. Leave blank for shared or public deployments."),
    "routing.Vendor Setup": ("Vendor Management (process owner to be confirmed)", "str", "Default owner for vendor setup requests."),
    "routing.Billing Status": ("Finance Operations (process owner to be confirmed)", "str", "Default owner for billing status requests."),
    "routing.System Access": ("IT Service Desk (process owner to be confirmed)", "str", "Default owner for system access requests."),
    "routing.Other": ("Operations Coordinator (process owner to be confirmed)", "str", "Default owner for other requests."),
}

# Chart palette (validated for light and dark surfaces: lightness band, chroma,
# colour-vision-deficiency separation and 3:1 contrast all pass).
SERIES = ["#3A7BC8", "#0E9F8E", "#B9822A"]
STATUS_COLORS = {
    "good": "#0E9F8E",
    "info": "#3A7BC8",
    "warning": "#D69E2E",
    "critical": "#C53030",
    "neutral": "#8A94A6",
}
NAVY = "#0B1F3A"
