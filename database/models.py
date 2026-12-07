"""Relational schema (SQLAlchemy Core). Works on SQLite (demo) and PostgreSQL (production).

`database/schema.sql` is generated from these definitions by
`python scripts/initialize_database.py --export-schema`, so the two never drift.
"""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

MONEY = Numeric(14, 2, asdecimal=False)


def _in(column: str, values: list[str]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


roles = Table(
    "roles", metadata,
    Column("role_id", Integer, primary_key=True),
    Column("role_name", String(64), nullable=False, unique=True),
    Column("description", Text),
)

departments = Table(
    "departments", metadata,
    Column("department_id", Integer, primary_key=True),
    Column("name", String(120), nullable=False, unique=True),
)

users = Table(
    "users", metadata,
    Column("user_id", Integer, primary_key=True),
    Column("display_name", String(120), nullable=False),
    Column("email", String(200)),
    Column("role_id", Integer, ForeignKey("roles.role_id"), nullable=False),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("is_simulated", Boolean, nullable=False, default=True),
    Column("is_active", Boolean, nullable=False, default=True),
)

data_sources = Table(
    "data_sources", metadata,
    Column("source_id", String(40), primary_key=True),
    Column("title", String(300), nullable=False),
    Column("category", String(40), nullable=False),
    Column("reference", Text),
    Column("location", String(200)),
    Column("publication_date", String(40)),
    Column("access_date", Date),
    Column("last_updated", DateTime),
    Column("verification_status", String(120), nullable=False),
    Column("related_records", Text),
    Column("quality_notes", Text),
    CheckConstraint(_in("category", ["case_study", "internal_record", "official_external", "simulated"]),
                    name="ck_source_category"),
)

budgets = Table(
    "budgets", metadata,
    Column("budget_id", Integer, primary_key=True),
    Column("fiscal_year", Integer, nullable=False),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("approved_amount", MONEY, nullable=False),
    Column("period_start", Date, nullable=False),
    Column("period_end", Date, nullable=False),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("notes", Text),
    Column("created_at", DateTime),
    CheckConstraint("approved_amount > 0", name="ck_budget_positive"),
)

budget_plan_lines = Table(
    "budget_plan_lines", metadata,
    Column("line_id", Integer, primary_key=True),
    Column("budget_id", Integer, ForeignKey("budgets.budget_id"), nullable=False),
    Column("period_month", Date, nullable=False),
    Column("planned_amount", MONEY, nullable=False),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    UniqueConstraint("budget_id", "period_month", name="uq_plan_month"),
)

vendors = Table(
    "vendors", metadata,
    Column("vendor_id", Integer, primary_key=True),
    Column("name", String(200), nullable=False, unique=True),
    Column("status", String(40), nullable=False, default="Active"),
    Column("owner", String(120)),
    Column("source_id", String(40), ForeignKey("data_sources.source_id")),
    Column("created_at", DateTime),
)

financial_transactions = Table(
    "financial_transactions", metadata,
    Column("txn_id", String(40), primary_key=True),
    Column("budget_id", Integer, ForeignKey("budgets.budget_id")),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("category", String(80), nullable=False),
    Column("vendor_id", Integer, ForeignKey("vendors.vendor_id")),
    Column("description", Text),
    Column("amount", MONEY, nullable=False),
    Column("txn_date", Date, nullable=False),
    Column("invoice_ref", String(80)),
    Column("payment_status", String(40), nullable=False, default="Unpaid"),
    Column("approval_status", String(40), nullable=False, default="Pending"),
    Column("record_type", String(20), nullable=False, default="Actual"),
    Column("owner", String(120)),
    Column("approval_requested_date", Date),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("created_at", DateTime),
    Column("updated_at", DateTime),
    CheckConstraint("amount > 0", name="ck_txn_amount_positive"),
    CheckConstraint(_in("record_type", ["Actual", "Commitment", "Forecast"]), name="ck_txn_record_type"),
    CheckConstraint(_in("approval_status", ["Pending", "Approved", "Rejected"]), name="ck_txn_approval"),
)
Index("ix_txn_vendor_invoice", financial_transactions.c.vendor_id, financial_transactions.c.invoice_ref)
Index("ix_txn_date", financial_transactions.c.txn_date)

recruitment_requisitions = Table(
    "recruitment_requisitions", metadata,
    Column("req_id", String(20), primary_key=True),
    Column("title", String(200), nullable=False),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("recruitment_owner", String(120)),
    Column("hiring_manager", String(120)),
    Column("status", String(20), nullable=False, default="Open"),
    Column("opened_date", Date),
    Column("target_fill_date", Date),
    Column("next_action", Text),
    Column("next_action_due", Date),
    Column("last_updated", DateTime),
    Column("closed_date", Date),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("notes", Text),
    CheckConstraint(_in("status", ["Open", "On Hold", "Filled", "Closed"]), name="ck_req_status"),
)

candidates = Table(
    "candidates", metadata,
    Column("candidate_id", String(20), primary_key=True),
    Column("display_label", String(120), nullable=False),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("created_at", DateTime),
    Column("notes", Text),
)

candidate_applications = Table(
    "candidate_applications", metadata,
    Column("application_id", Integer, primary_key=True),
    Column("candidate_id", String(20), ForeignKey("candidates.candidate_id"), nullable=False),
    Column("req_id", String(20), ForeignKey("recruitment_requisitions.req_id"), nullable=False),
    Column("stage", String(40), nullable=False, default="Application Received"),
    Column("status", String(20), nullable=False, default="Active"),
    Column("recruitment_owner", String(120)),
    Column("next_action", Text),
    Column("next_action_due", Date),
    Column("interview_date", Date),
    Column("decision_deadline", Date),
    Column("decision_required", Boolean, nullable=False, default=False),
    Column("last_updated", DateTime),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    UniqueConstraint("candidate_id", "req_id", name="uq_candidate_req"),
    CheckConstraint(_in("status", ["Active", "Closed"]), name="ck_app_status"),
)

candidate_stage_history = Table(
    "candidate_stage_history", metadata,
    Column("history_id", Integer, primary_key=True),
    Column("application_id", Integer, ForeignKey("candidate_applications.application_id"), nullable=False),
    Column("from_stage", String(40)),
    Column("to_stage", String(40), nullable=False),
    Column("changed_at", DateTime, nullable=False),
    Column("changed_by", String(120)),
    Column("note", Text),
)

meetings = Table(
    "meetings", metadata,
    Column("meeting_id", Integer, primary_key=True),
    Column("title", String(200), nullable=False),
    Column("meeting_type", String(40), nullable=False),
    Column("meeting_date", Date, nullable=False),
    Column("objective", Text),
    Column("organizer", String(120)),
    Column("duration_minutes", Integer),
    Column("attendee_count", Integer),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("requires_discussion", Boolean, nullable=False, default=True),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("created_at", DateTime),
)

meeting_notes = Table(
    "meeting_notes", metadata,
    Column("note_id", Integer, primary_key=True),
    Column("meeting_id", Integer, ForeignKey("meetings.meeting_id"), nullable=False),
    Column("note_text", Text, nullable=False),
    Column("created_by", String(120)),
    Column("created_at", DateTime),
)

action_items = Table(
    "action_items", metadata,
    Column("action_id", String(20), primary_key=True),
    Column("meeting_id", Integer, ForeignKey("meetings.meeting_id")),
    Column("title", String(300), nullable=False),
    Column("description", Text),
    Column("owner", String(120)),
    Column("department_id", Integer, ForeignKey("departments.department_id")),
    Column("priority", String(10), nullable=False, default="Medium"),
    Column("due_date", Date),
    Column("status", String(20), nullable=False, default="Not Started"),
    Column("blocker", Text),
    Column("completed_date", Date),
    Column("requires_leadership", Boolean, nullable=False, default=False),
    Column("created_at", DateTime),
    Column("last_update_at", DateTime),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    CheckConstraint(_in("status", ["Not Started", "In Progress", "Blocked", "Completed", "Cancelled"]),
                    name="ck_action_status"),
    CheckConstraint(_in("priority", ["High", "Medium", "Low"]), name="ck_action_priority"),
)
Index("ix_action_due", action_items.c.due_date)

action_item_history = Table(
    "action_item_history", metadata,
    Column("history_id", Integer, primary_key=True),
    Column("action_id", String(20), ForeignKey("action_items.action_id"), nullable=False),
    Column("field", String(40), nullable=False),
    Column("old_value", Text),
    Column("new_value", Text),
    Column("changed_at", DateTime, nullable=False),
    Column("changed_by", String(120)),
)

decisions = Table(
    "decisions", metadata,
    Column("decision_id", Integer, primary_key=True),
    Column("meeting_id", Integer, ForeignKey("meetings.meeting_id")),
    Column("title", String(300), nullable=False),
    Column("description", Text),
    Column("area", String(40)),
    Column("status", String(20), nullable=False, default="Pending"),
    Column("decision_owner", String(120)),
    Column("due_date", Date),
    Column("decided_date", Date),
    Column("outcome", Text),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
    Column("created_at", DateTime),
    CheckConstraint(_in("status", ["Pending", "Decided", "Deferred"]), name="ck_decision_status"),
)

administrative_requests = Table(
    "administrative_requests", metadata,
    Column("request_id", String(30), primary_key=True),
    Column("category", String(40), nullable=False),
    Column("title", String(200), nullable=False),
    Column("details", Text),
    Column("requester", String(120), nullable=False),
    Column("assigned_owner", String(160)),
    Column("status", String(30), nullable=False, default="Submitted"),
    Column("next_action", Text),
    Column("submitted_at", DateTime, nullable=False),
    Column("updated_at", DateTime),
    Column("resolved_at", DateTime),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
)

administrative_request_history = Table(
    "administrative_request_history", metadata,
    Column("history_id", Integer, primary_key=True),
    Column("request_id", String(30), ForeignKey("administrative_requests.request_id"), nullable=False),
    Column("status", String(30), nullable=False),
    Column("note", Text),
    Column("changed_by", String(120)),
    Column("changed_at", DateTime, nullable=False),
)

knowledge_articles = Table(
    "knowledge_articles", metadata,
    Column("article_id", Integer, primary_key=True),
    Column("category", String(40), nullable=False),
    Column("article_type", String(40), nullable=False),
    Column("title", String(200), nullable=False),
    Column("body", Text, nullable=False),
    Column("process_owner", String(160)),
    Column("escalation_path", Text),
    Column("revision_date", Date),
    Column("source_link", Text),
    Column("approval_status", String(120), nullable=False),
    Column("source_id", String(40), ForeignKey("data_sources.source_id"), nullable=False),
)

import_history = Table(
    "import_history", metadata,
    Column("import_id", Integer, primary_key=True),
    Column("entity", String(60), nullable=False),
    Column("filename", String(260)),
    Column("uploaded_by", String(120)),
    Column("uploaded_at", DateTime, nullable=False),
    Column("rows_total", Integer, nullable=False, default=0),
    Column("rows_valid", Integer, nullable=False, default=0),
    Column("rows_rejected", Integer, nullable=False, default=0),
    Column("rows_duplicate", Integer, nullable=False, default=0),
    Column("status", String(20), nullable=False),
    Column("source_id", String(40), ForeignKey("data_sources.source_id")),
    Column("error_summary", Text),
)

automation_rules = Table(
    "automation_rules", metadata,
    Column("rule_id", String(30), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("module", String(40), nullable=False),
    Column("purpose", Text),
    Column("trigger_condition", Text),
    Column("frequency", String(60)),
    Column("enabled", Boolean, nullable=False, default=True),
)

automation_runs = Table(
    "automation_runs", metadata,
    Column("run_id", Integer, primary_key=True),
    Column("run_group", String(40), nullable=False),
    Column("rule_id", String(30), ForeignKey("automation_rules.rule_id"), nullable=False),
    Column("started_at", DateTime, nullable=False),
    Column("finished_at", DateTime),
    Column("status", String(20), nullable=False),
    Column("records_processed", Integer, nullable=False, default=0),
    Column("notifications_created", Integer, nullable=False, default=0),
    Column("duplicates_suppressed", Integer, nullable=False, default=0),
    Column("error_message", Text),
    Column("triggered_by", String(40), nullable=False),
    Column("attempts", Integer, nullable=False, default=1),
)

notifications = Table(
    "notifications", metadata,
    Column("notification_id", Integer, primary_key=True),
    Column("rule_id", String(30), ForeignKey("automation_rules.rule_id"), nullable=False),
    Column("dedupe_key", String(240), nullable=False, unique=True),
    Column("entity_type", String(60)),
    Column("entity_id", String(60)),
    Column("recipient", String(160)),
    Column("channel", String(40), nullable=False, default="Local outbox"),
    Column("subject", String(300), nullable=False),
    Column("body", Text),
    Column("severity", String(20), nullable=False, default="info"),
    Column("status", String(20), nullable=False, default="Pending"),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime),
    Column("acknowledged_by", String(120)),
    CheckConstraint(_in("status", ["Pending", "Sent", "Failed", "Acknowledged"]), name="ck_notification_status"),
)

audit_logs = Table(
    "audit_logs", metadata,
    Column("log_id", Integer, primary_key=True),
    Column("logged_at", DateTime, nullable=False),
    Column("actor", String(120)),
    Column("role", String(60)),
    Column("action", String(60), nullable=False),
    Column("entity_type", String(60)),
    Column("entity_id", String(60)),
    Column("details", Text),
)
Index("ix_audit_time", audit_logs.c.logged_at)

application_settings = Table(
    "application_settings", metadata,
    Column("key", String(80), primary_key=True),
    Column("value", Text),
    Column("value_type", String(10), nullable=False, default="str"),
    Column("description", Text),
    Column("is_assumption", Boolean, nullable=False, default=True),
    Column("updated_at", DateTime),
    Column("updated_by", String(120)),
)


# ---------------------------------------------------------------------------
# Upgrade (Dec 2026): KPI history, exception lifecycle, impact measurement
# New tables only — create_all() adds them to existing databases safely.
# ---------------------------------------------------------------------------
kpi_snapshots = Table(
    "kpi_snapshots", metadata,
    Column("snapshot_id", Integer, primary_key=True),
    Column("snapshot_date", Date, nullable=False),
    Column("kpi_key", String(20), nullable=False),
    Column("value", Numeric(9, 3, asdecimal=False)),
    Column("numerator", Numeric(16, 2, asdecimal=False)),
    Column("denominator", Numeric(16, 2, asdecimal=False)),
    Column("status", String(20)),
    Column("basis", String(30), nullable=False),  # live | recomputed
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("snapshot_date", "kpi_key", name="uq_snapshot_day_kpi"),
)

exception_states = Table(
    "exception_states", metadata,
    Column("exception_key", String(240), primary_key=True),
    Column("title", String(300)),
    Column("area", String(40)),
    Column("first_seen", Date, nullable=False),
    Column("status", String(20), nullable=False, default="Open"),
    Column("assigned_to", String(120)),
    Column("deferred_until", Date),
    Column("note", Text),
    Column("updated_at", DateTime),
    Column("updated_by", String(120)),
    Column("resolved_at", DateTime),
    CheckConstraint(_in("status", ["Open", "Acknowledged", "Assigned", "Deferred", "Resolved"]), name="ck_exc_status"),
)

exception_events = Table(
    "exception_events", metadata,
    Column("event_id", Integer, primary_key=True),
    Column("exception_key", String(240), ForeignKey("exception_states.exception_key"), nullable=False),
    Column("action", String(20), nullable=False),
    Column("from_status", String(20)),
    Column("to_status", String(20), nullable=False),
    Column("assigned_to", String(120)),
    Column("deferred_until", Date),
    Column("note", Text),
    Column("actor", String(120)),
    Column("role", String(60)),
    Column("created_at", DateTime, nullable=False),
)

time_logs = Table(
    "time_logs", metadata,
    Column("log_id", Integer, primary_key=True),
    Column("week_start", Date, nullable=False),
    Column("measure", String(60), nullable=False),
    Column("value", Numeric(8, 2, asdecimal=False), nullable=False),
    Column("note", Text),
    Column("entered_by", String(120)),
    Column("entered_at", DateTime, nullable=False),
    UniqueConstraint("week_start", "measure", name="uq_time_log_week_measure"),
    CheckConstraint("value >= 0", name="ck_time_log_nonneg"),
)

self_service_events = Table(
    "self_service_events", metadata,
    Column("event_id", Integer, primary_key=True),
    Column("created_at", DateTime, nullable=False),
    Column("actor", String(120)),
    Column("channel", String(40), nullable=False),   # billing_lookup | vendor_lookup | request_lookup | kb_article
    Column("category", String(40)),
    Column("outcome", String(20), nullable=False),   # answered | not_found | not_answered
    Column("reference", String(120)),
)
