"""Regenerate the documentation pages that are derived from code, so they never drift:
docs/data_dictionary.md, docs/implementation_roadmap.md and docs/source_references.md.

python scripts/generate_docs.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database.models import metadata  # noqa: E402
from database.seed_demo_data import AUTOMATION_RULES, EXT_ACCESS_DATE, EXTERNAL_SOURCES  # noqa: E402
from services import config  # noqa: E402
from services.roadmap import APPROVALS, ROADMAP  # noqa: E402

TABLE_PURPOSE = {
    "kpi_snapshots": "One row per KPI per day. Today's row is 'live'; earlier days back-filled from dated records are 'recomputed'. Powers 'vs. yesterday' deltas and sparklines.",
    "exception_states": "Decision Center register: lifecycle state (Open, Acknowledged, Assigned, Deferred, Resolved) of each leadership item, keyed like the notification dedupe key.",
    "exception_events": "Append-only history of every Decision Center action, with actor, role and reason.",
    "time_logs": "Weekly values a person enters (for example the Director's routine status-checking hours) so impact is measured, not assumed.",
    "self_service_events": "Self-service lookups and knowledge-article feedback, used for the deflection rate.",
    "roles": "Role catalogue for role-based access control.",
    "departments": "Cost centers / teams used for filtering.",
    "users": "Users mapped to roles (simulated in the demo).",
    "data_sources": "Provenance registry: one row per source (case-study fact, internal record, official external, simulated).",
    "budgets": "Approved budget per fiscal year (group level).",
    "budget_plan_lines": "Time-phased (monthly) budget plan.",
    "vendors": "Vendor master.",
    "financial_transactions": "Actual expenditure, commitments (POs) and forecasts — kept separate to prevent double counting.",
    "recruitment_requisitions": "Open and closed roles with owner and dated next action.",
    "candidates": "Candidates (anonymized labels in shared environments).",
    "candidate_applications": "Link between a candidate and a requisition, with stage and next action.",
    "candidate_stage_history": "Every stage change for audit and cycle-time analysis.",
    "meetings": "Meetings with objective and whether they need live discussion.",
    "meeting_notes": "Notes captured for a meeting.",
    "action_items": "Central action-item register (owner, due date, status, blocker, leadership flag).",
    "action_item_history": "Field-level change history and asynchronous check-ins.",
    "decisions": "Decision log and leadership decision queue.",
    "administrative_requests": "Self-service requests with tracking ID, owner, status and next action.",
    "administrative_request_history": "Resolution history per request.",
    "knowledge_articles": "FAQs, proposed SOP templates and escalation paths.",
    "import_history": "Every import attempt with counts and outcome.",
    "automation_rules": "Rule catalogue (purpose, trigger, intended frequency).",
    "automation_runs": "One row per rule per run: status, records, notifications, duplicates suppressed, errors, attempts.",
    "notifications": "Local outbox; unique dedupe_key makes automation idempotent.",
    "audit_logs": "Who changed what and when.",
    "application_settings": "Thresholds and routing (demonstration assumptions).",
}


def data_dictionary() -> str:
    out = ["# Data Dictionary", "", "Generated from `database/models.py` by `scripts/generate_docs.py`.", ""]
    for t in sorted(metadata.tables.values(), key=lambda x: x.name):
        out += [f"## `{t.name}`", "", TABLE_PURPOSE.get(t.name, ""), "",
                "| Column | Type | Null | Key / constraint |", "|---|---|---|---|"]
        for c in t.columns:
            keys = []
            if c.primary_key:
                keys.append("PK")
            for fk in c.foreign_keys:
                keys.append(f"FK → {fk.target_fullname}")
            if c.unique:
                keys.append("unique")
            out.append(f"| {c.name} | {c.type} | {'yes' if c.nullable else 'no'} | {', '.join(keys)} |")
        checks = [str(con.sqltext) for con in t.constraints if con.__class__.__name__ == "CheckConstraint"]
        uniques = [", ".join(col.name for col in con.columns) for con in t.constraints if con.__class__.__name__ == "UniqueConstraint"]
        if checks:
            out += ["", "Checks: " + "; ".join(f"`{x}`" for x in checks)]
        if uniques:
            out += ["", "Unique: " + "; ".join(f"({x})" for x in uniques)]
        if t.indexes:
            out += ["", "Indexes: " + "; ".join(f"`{i.name}`" for i in t.indexes)]
        out.append("")
    out += ["## Controlled vocabularies", "",
            f"- Record types: {', '.join(config.RECORD_TYPES)}",
            f"- Expense categories: {', '.join(config.EXPENSE_CATEGORIES)}",
            f"- Hiring stages (proposed, not company policy): {', '.join(config.HIRING_STAGES)}",
            f"- Task statuses: {', '.join(config.TASK_STATUSES)}",
            f"- Admin request categories: {', '.join(config.ADMIN_CATEGORIES)}",
            f"- Notification statuses: {', '.join(config.NOTIFICATION_STATUSES)}", ""]
    return "\n".join(out)


def roadmap() -> str:
    out = ["# Thirty-Day Implementation Roadmap", "",
           "Owners are suggested roles. The same plan is shown in the app (Executive Reporting → 30-day roadmap).", ""]
    for w, title in ((1, "Discovery and standardization"), (2, "System development"), (3, "Automation and pilot"),
                     (4, "Adoption and evaluation")):
        out += [f"## Week {w}: {title}", "", "| Task | Suggested owner | Depends on | Milestone | Success criterion |",
                "|---|---|---|---|---|"]
        out += [f"| {t} | {o} | {d} | {m} | {s} |" for (wk, _, t, o, d, m, s) in ROADMAP if wk == w]
        out.append("")
    out += ["## Approvals needed before production use", ""] + [f"- {a}" for a in APPROVALS]
    out += ["", "## Overlap with the executive summary", "",
            "Recommendation 1 (standardize intake and documentation) maps to Week 1–2. Recommendation 2 (pilot automated "
            "tracking and the Operations Health Dashboard) maps to Weeks 2–4. Benefits are measured in Week 4 against the "
            "case-study baselines rather than assumed."]
    return "\n".join(out) + "\n"


def sources() -> str:
    out = ["# Source References", "",
           "Every fact, record and KPI in the application references one of four source categories. The same registry is "
           "browsable in the app (Data Sources & Audit Trail).", "",
           "## A. Case-study facts", "",
           f"Document: *{config.CASE_STUDY['title']}* — {config.CASE_STUDY['issuer']}, {config.CASE_STUDY['pages']} pages, "
           "undated. The PDF itself is **not** stored in this repository. Facts are treated as stated by the case study, "
           "not as independently verified corporate statistics.", "",
           "| ID | Fact | Location |", "|---|---|---|"]
    out += [f"| {f['source_id']} | {f['fact']} | {f['location']} |" for f in config.CASE_FACTS]
    out += ["", "Candidate names given in the case study are replaced by anonymized IDs `CS-CAND-1..3` in this public repository.",
            "", "## B. Verified internal records", "",
            "None were supplied. Records entered through the app are registered as `MAN-ENTRY` and imports as `IMP-nnnn` "
            "(category *internal record*, status *pending verification*) with file name, user and time.", "",
            f"## C. Official external sources (opened and checked on {EXT_ACCESS_DATE:%B %d, %Y})", "",
            "Used only for technical and platform documentation — never as evidence for private budgets, candidates or "
            "internal performance.", "", "| ID | Title | URL |", "|---|---|---|"]
    out += [f"| {sid} | {title} | {url} |" for sid, title, url in EXTERNAL_SOURCES]
    out += ["", "## D. Simulated data and assumptions", "",
            f"- **SIM-01** — synthetic demonstration data (`database/seed_demo_data.py`, random seed 42, dated relative to "
            f"the seeding date). Label: *{config.DEMO_LABEL}*",
            "- **ASM-01** — demonstration thresholds, calendar fiscal year and KPI status bands (editable in Settings).",
            "- **KB-TPL** — proposed knowledge-center templates. No internal procedures were supplied.", "",
            "### Assumptions register", "", "| Assumption | Why | Where to change |", "|---|---|---|"]
    for key, (val, _, desc) in config.DEFAULT_SETTINGS.items():
        out.append(f"| `{key}` = {val} | {desc} | Settings & Administration |")
    out += ["| Calendar fiscal year | Fiscal period not stated in the case study | `fiscal_year_start_month` |",
            "| KPI status bands: on-time ≥ 90% on track, ≥ 75% needs attention; hiring exceptions 0% on track, ≤ 34% needs attention | Demonstration only | `services/kpi_engine.py` |",
            "| ROI hourly costs, software, implementation and maintenance costs | Illustrative; adjustable in the app | Executive Reporting → ROI |",
            "", "## Automation rules", "", "| Rule | Name | Trigger |", "|---|---|---|"]
    out += [f"| {r} | {n} | {t} |" for r, n, _, _, t, _ in AUTOMATION_RULES]
    return "\n".join(out) + "\n"


def main() -> None:
    docs = ROOT / "docs"
    (docs / "data_dictionary.md").write_text(data_dictionary())
    (docs / "implementation_roadmap.md").write_text(roadmap())
    (docs / "source_references.md").write_text(sources())
    print("Wrote docs/data_dictionary.md, docs/implementation_roadmap.md, docs/source_references.md")


if __name__ == "__main__":
    main()
