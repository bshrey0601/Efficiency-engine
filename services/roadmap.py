"""Thirty-day implementation roadmap (shared by the app and the documentation). Owners are suggested roles."""
from __future__ import annotations

ROADMAP = [
    # week, workstream, task, suggested owner, depends on, milestone, success criterion
    (1, "Discovery & standardization", "Confirm existing workflows (budget emails, candidate spreadsheets, meeting notes, admin inquiries)", "Business Analyst", "—", "Current-state map signed off", "Director confirms the map in a 30-min review"),
    (1, "Discovery & standardization", "Identify a data owner for finance, recruitment, action items and admin requests", "Director of Operations", "Workflow map", "Data-owner RACI published", "Every dataset has one named owner"),
    (1, "Discovery & standardization", "Define standardized intake templates", "Business Analyst + data owners", "Data owners", "Templates v1 approved", "Templates cover all fields the three KPIs need"),
    (1, "Discovery & standardization", "Validate KPI definitions and thresholds", "Director + Finance", "Templates", "KPI definitions signed off", "Formulas and thresholds documented and approved"),
    (1, "Discovery & standardization", "Confirm security, privacy and hosting requirements", "IT / Information Security", "—", "Hosting & access approach approved", "Approved hosting, SSO and data-retention rules"),
    (1, "Discovery & standardization", "Establish baselines", "Business Analyst", "—", "Baseline captured", "Director logs status-question time for 1 week; meeting count confirmed"),
    (2, "System development", "Configure the central database (approved PostgreSQL or SharePoint Lists)", "IT + Business Analyst", "Hosting approval", "Database live in test", "Schema deployed; backups configured"),
    (2, "System development", "Implement meeting & action-item workflow", "Business Analyst", "Database", "Workflow in test", "Owners, due dates, history and decision log working"),
    (2, "System development", "Build finance and recruitment visibility", "Business Analyst + Finance + Talent", "Templates", "Modules in test", "Historic records imported with validation report"),
    (2, "System development", "Develop the Operations Health Dashboard", "Business Analyst", "Modules", "Dashboard v1", "Three KPIs traceable to records"),
    (3, "Automation & pilot", "Configure reminder workflows and scheduler", "Business Analyst + IT", "Dashboard v1", "Scheduled runs active in test", "Runs logged; no duplicate reminders across repeat runs"),
    (3, "Automation & pilot", "Test notification logic (outbox, then approved channel)", "Business Analyst", "Scheduler", "Notification test passed", "Right recipient, no duplicates, failures logged"),
    (3, "Automation & pilot", "Validate source tracking and audit trail", "Business Analyst + Finance", "Imports", "Lineage check passed", "Every KPI reconciles to source records"),
    (3, "Automation & pilot", "Controlled user testing with pilot group", "Pilot users", "All above", "UAT sign-off", "Critical defects closed"),
    (3, "Automation & pilot", "Refine the executive dashboard", "Business Analyst + Director", "UAT feedback", "Dashboard v2", "Director can answer the 12 morning questions unaided"),
    (4, "Adoption & evaluation", "Train pilot users (15-minute walkthroughs)", "Business Analyst", "Dashboard v2", "Pilot users trained", "≥90% of pilot users submit updates in the tool"),
    (4, "Adoption & evaluation", "Finalize SOPs with process owners", "Process owners", "Proposed templates", "SOPs approved", "Self-service articles replace 'procedure not yet provided'"),
    (4, "Adoption & evaluation", "Evaluate operational performance", "Business Analyst", "2 weeks of pilot data", "Pilot review pack", "KPI trends and data-quality score reported"),
    (4, "Adoption & evaluation", "Measure change in status-checking time", "Director + Business Analyst", "Baseline", "Time comparison", "Measured hours vs. 10 h/week baseline (not assumed)"),
    (4, "Adoption & evaluation", "Assess which status meetings can be removed", "Director of Operations", "Pilot review", "Meeting-cadence decision", "Decision logged; retained meetings have a decision purpose"),
    (4, "Adoption & evaluation", "Prepare production rollout recommendation", "Business Analyst", "All above", "Go/no-go paper", "Approvals list complete"),
]

APPROVALS = [
    "Director of Operations — scope, KPI definitions, thresholds and meeting-cadence changes",
    "Information Security — hosting, SSO / identity provider, data classification and retention",
    "IT — Microsoft 365 integrations (SharePoint Lists, Teams Workflows, Graph API permissions) and scheduler",
    "Finance — use of financial records, approval limits and export controls",
    "HR / Talent Acquisition — candidate-data handling, access and retention (no automated ranking or decisions)",
    "Process owners — final SOPs for vendor setup, billing status and system access",
    "Legal / Privacy (as required by company policy) — notification content and personal data",
]
