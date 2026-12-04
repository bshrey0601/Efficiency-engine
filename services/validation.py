"""Data validation, cleaning, column mapping and duplicate detection.

Used by the manual-entry forms, the data-access layer and the Unified Data
Intake Center, so a record is held to the same rules however it arrives.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import pandas as pd

from services import config

# field -> spec. type: str | text | date | money | int | bool | enum
SPECS: dict[str, dict[str, dict[str, Any]]] = {
    "financial_transactions": {
        "txn_id": {"type": "str", "aliases": ["transaction_id", "id", "transaction"]},
        "txn_date": {"type": "date", "required": True, "aliases": ["date", "transaction_date", "invoice_date"]},
        "record_type": {"type": "enum", "required": True, "allowed": config.RECORD_TYPES, "default": "Actual",
                        "aliases": ["type", "financial_record_type"]},
        "category": {"type": "enum", "required": True, "allowed": config.EXPENSE_CATEGORIES,
                     "aliases": ["expense_category", "cost_category"]},
        "department": {"type": "enum", "allowed": config.DEPARTMENTS, "aliases": ["dept", "cost_center"]},
        "vendor": {"type": "str", "aliases": ["vendor_name", "supplier", "payee"]},
        "description": {"type": "text", "aliases": ["memo", "details"]},
        "amount": {"type": "money", "required": True, "aliases": ["transaction_amount", "value", "amount_usd"]},
        "invoice_ref": {"type": "str", "aliases": ["invoice", "invoice_reference", "invoice_number", "invoice_no"]},
        "approval_status": {"type": "enum", "allowed": config.APPROVAL_STATUSES, "default": "Pending",
                            "aliases": ["approval"]},
        "payment_status": {"type": "enum", "allowed": config.PAYMENT_STATUSES, "default": "Unpaid",
                           "aliases": ["payment"]},
        "owner": {"type": "str", "aliases": ["record_owner"]},
    },
    "recruitment_requisitions": {
        "req_id": {"type": "str", "aliases": ["requisition_id", "requisition", "req"]},
        "title": {"type": "str", "required": True, "aliases": ["role", "role_title", "position"]},
        "department": {"type": "enum", "allowed": config.DEPARTMENTS, "aliases": ["dept"]},
        "status": {"type": "enum", "allowed": config.REQUISITION_STATUSES, "default": "Open"},
        "recruitment_owner": {"type": "str", "aliases": ["owner", "recruiter"]},
        "hiring_manager": {"type": "str", "aliases": ["manager"]},
        "opened_date": {"type": "date", "aliases": ["open_date", "opened"]},
        "target_fill_date": {"type": "date", "aliases": ["target_date"]},
        "next_action": {"type": "text"},
        "next_action_due": {"type": "date", "aliases": ["next_action_date", "follow_up_date"]},
    },
    "candidate_applications": {
        "candidate_id": {"type": "str", "required": True, "aliases": ["candidate"]},
        "req_id": {"type": "str", "required": True, "aliases": ["requisition_id", "requisition"]},
        "stage": {"type": "enum", "required": True, "allowed": config.HIRING_STAGES, "default": "Application Received",
                  "aliases": ["hiring_stage"]},
        "recruitment_owner": {"type": "str", "aliases": ["owner", "recruiter"]},
        "next_action": {"type": "text"},
        "next_action_due": {"type": "date", "aliases": ["next_action_date", "follow_up_date"]},
        "interview_date": {"type": "date"},
        "decision_deadline": {"type": "date"},
        "decision_required": {"type": "bool", "default": False},
    },
    "action_items": {
        "action_id": {"type": "str", "aliases": ["id", "task_id"]},
        "title": {"type": "str", "required": True, "aliases": ["task", "action", "action_item"]},
        "owner": {"type": "str", "aliases": ["assignee", "assigned_to"]},
        "due_date": {"type": "date", "aliases": ["deadline", "due"]},
        "priority": {"type": "enum", "allowed": config.PRIORITIES, "default": "Medium"},
        "status": {"type": "enum", "allowed": config.TASK_STATUSES, "default": "Not Started"},
        "blocker": {"type": "text"},
        "requires_leadership": {"type": "bool", "default": False, "aliases": ["leadership", "escalate"]},
        "department": {"type": "enum", "allowed": config.DEPARTMENTS},
        "completed_date": {"type": "date"},
        "description": {"type": "text", "aliases": ["notes"]},
    },
    "meetings": {
        "title": {"type": "str", "required": True, "aliases": ["meeting", "meeting_title"]},
        "meeting_type": {"type": "enum", "required": True, "allowed": config.MEETING_TYPES, "aliases": ["type"]},
        "meeting_date": {"type": "date", "required": True, "aliases": ["date"]},
        "objective": {"type": "text", "aliases": ["purpose"]},
        "organizer": {"type": "str"},
        "duration_minutes": {"type": "int", "aliases": ["duration"]},
        "attendee_count": {"type": "int", "aliases": ["attendees"]},
        "department": {"type": "enum", "allowed": config.DEPARTMENTS},
    },
    "administrative_requests": {
        "category": {"type": "enum", "required": True, "allowed": config.ADMIN_CATEGORIES},
        "title": {"type": "str", "required": True, "aliases": ["subject", "summary"]},
        "details": {"type": "text", "aliases": ["description"]},
        "requester": {"type": "str", "required": True, "aliases": ["requested_by", "employee"]},
    },
    "vendors": {
        "name": {"type": "str", "required": True, "aliases": ["vendor", "vendor_name"]},
        "status": {"type": "enum", "allowed": ["Active", "Pending Setup", "Inactive"], "default": "Pending Setup"},
        "owner": {"type": "str"},
    },
}

ENTITY_LABELS = {
    "financial_transactions": "Financial records",
    "recruitment_requisitions": "Recruitment requisitions",
    "candidate_applications": "Candidate applications (candidate ↔ requisition)",
    "action_items": "Action items",
    "meetings": "Meetings",
    "administrative_requests": "Administrative requests",
    "vendors": "Vendors",
}

SAMPLE_ROWS = {
    "financial_transactions": [
        {"txn_date": "2026-11-20", "record_type": "Actual", "category": "Technology & Software", "department": "Technology",
         "vendor": "Example Vendor Inc.", "description": "EXAMPLE ROW — delete before import", "amount": 1250.00,
         "invoice_ref": "INV-EXAMPLE-001", "approval_status": "Pending", "payment_status": "Unpaid", "owner": "Finance Analyst"},
    ],
    "recruitment_requisitions": [
        {"title": "EXAMPLE — Business Analyst", "department": "Operations", "status": "Open",
         "recruitment_owner": "Talent Partner", "hiring_manager": "Director of Operations", "opened_date": "2026-11-01",
         "target_fill_date": "2027-01-15", "next_action": "Screen shortlisted candidates", "next_action_due": "2026-12-10"},
    ],
    "candidate_applications": [
        {"candidate_id": "CAND-001", "req_id": "REQ-101", "stage": "Screening", "recruitment_owner": "Talent Partner",
         "next_action": "Phone screen", "next_action_due": "2026-12-09", "interview_date": "", "decision_deadline": "",
         "decision_required": "false"},
    ],
    "action_items": [
        {"title": "EXAMPLE — Send revised vendor checklist", "owner": "Ops Coordinator", "due_date": "2026-12-11",
         "priority": "High", "status": "Not Started", "blocker": "", "requires_leadership": "false",
         "department": "Operations", "description": ""},
    ],
    "meetings": [
        {"title": "EXAMPLE — Weekly decision review", "meeting_type": "Decision Review", "meeting_date": "2026-12-07",
         "objective": "Decide items escalated this week", "organizer": "Director of Operations", "duration_minutes": 30,
         "attendee_count": 5, "department": "Operations"},
    ],
    "administrative_requests": [
        {"category": "Vendor Setup", "title": "EXAMPLE — Set up new research vendor", "details": "Details here",
         "requester": "Employee Name"},
    ],
    "vendors": [{"name": "EXAMPLE Vendor Inc.", "status": "Pending Setup", "owner": "Finance Analyst"}],
}

TRUE = {"true", "yes", "y", "1", "t"}
FALSE = {"false", "no", "n", "0", "f", ""}


@dataclass
class ValidationResult:
    entity: str
    valid: pd.DataFrame
    issues: pd.DataFrame  # row, field, severity, message
    duplicates: pd.DataFrame
    rows_total: int
    rejected_rows: list[int] = field(default_factory=list)

    @property
    def summary(self) -> dict[str, int]:
        return {
            "rows_total": self.rows_total,
            "rows_valid": len(self.valid),
            "rows_rejected": len(self.rejected_rows),
            "rows_duplicate": len(self.duplicates),
            "warnings": int((self.issues["severity"] == "warning").sum()) if not self.issues.empty else 0,
        }


def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def auto_map_columns(entity: str, columns: list[str]) -> dict[str, str | None]:
    """Map target field -> source column using names and aliases (case/space/punctuation-insensitive)."""
    spec = SPECS[entity]
    norm = {normalize(c): c for c in columns}
    mapping: dict[str, str | None] = {}
    for fld, fs in spec.items():
        candidates = [fld] + fs.get("aliases", [])
        mapping[fld] = next((norm[normalize(c)] for c in candidates if normalize(c) in norm), None)
    return mapping


def apply_mapping(df: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for fld, col in mapping.items():
        if col and col in df.columns:
            out[fld] = df[col]
    return out


def template(entity: str) -> pd.DataFrame:
    return pd.DataFrame(columns=list(SPECS[entity]))


def sample(entity: str) -> pd.DataFrame:
    return pd.DataFrame(SAMPLE_ROWS[entity], columns=list(SPECS[entity]))


def _blank(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and pd.isna(v):
        return True
    try:
        if pd.isna(v) is True:
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(v, str) and v.strip() == ""


def _coerce(fs: dict, value: Any) -> tuple[Any, str | None]:
    """Return (clean_value, error_message)."""
    if _blank(value):
        return fs.get("default"), None
    t = fs["type"]
    if t in ("str", "text"):
        s = str(value).strip()
        if t == "str" and len(s) > 300:
            return None, "is longer than 300 characters"
        return s, None
    if t == "enum":
        s = str(value).strip()
        allowed = fs["allowed"]
        match = next((a for a in allowed if a.lower() == s.lower()), None)
        if match is None:
            return None, f"'{s}' is not one of: {', '.join(allowed)}"
        return match, None
    if t == "date":
        if isinstance(value, date):
            return pd.Timestamp(value).date(), None
        ts = pd.to_datetime(str(value).strip(), errors="coerce")
        if pd.isna(ts):
            return None, f"'{value}' is not a valid date (use YYYY-MM-DD)"
        return ts.date(), None
    if t == "money":
        s = str(value).replace("$", "").replace(",", "").strip()
        try:
            amt = round(float(s), 2)
        except ValueError:
            return None, f"'{value}' is not a valid amount"
        if pd.isna(amt):
            return None, "amount is not a number"
        return amt, None
    if t == "int":
        try:
            return int(float(str(value).strip())), None
        except ValueError:
            return None, f"'{value}' is not a whole number"
    if t == "bool":
        if isinstance(value, bool):
            return value, None
        s = str(value).strip().lower()
        if s in TRUE:
            return True, None
        if s in FALSE:
            return False, None
        return None, f"'{value}' is not yes/no"
    return value, None


def _business_rules(entity: str, rec: dict, as_of: date) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (errors, warnings) as (field, message) lists."""
    errors, warnings = [], []
    if entity == "financial_transactions":
        amt = rec.get("amount")
        if amt is not None and amt <= 0:
            errors.append(("amount", "must be greater than zero (record credits as a separate adjustment)"))
        if amt is not None and amt > 15_000_000:
            errors.append(("amount", "exceeds the entire approved budget — check the value"))
        if rec.get("record_type") in ("Actual", "Commitment") and _blank(rec.get("vendor")):
            errors.append(("vendor", f"is required for {rec.get('record_type')} records"))
        if rec.get("record_type") == "Actual" and _blank(rec.get("invoice_ref")):
            errors.append(("invoice_ref", "is required for Actual expenditure"))
        d = rec.get("txn_date")
        if d and rec.get("record_type") == "Actual" and d > as_of:
            errors.append(("txn_date", "Actual expenditure cannot be dated in the future"))
        if d and d.year < as_of.year - 1:
            warnings.append(("txn_date", "is more than one fiscal year old"))
        if rec.get("record_type") == "Forecast" and rec.get("approval_status") == "Approved" and rec.get("payment_status") == "Paid":
            errors.append(("payment_status", "a Forecast cannot be Paid"))
    elif entity == "recruitment_requisitions":
        if rec.get("status") == "Open" and _blank(rec.get("next_action")):
            warnings.append(("next_action", "open requisition has no next action — it will be flagged"))
        if not _blank(rec.get("next_action")) and rec.get("next_action_due") is None:
            errors.append(("next_action_due", "is required when a next action is recorded"))
        if rec.get("status") == "Open" and _blank(rec.get("recruitment_owner")):
            warnings.append(("recruitment_owner", "no recruitment owner — it will be flagged"))
    elif entity == "candidate_applications":
        if not _blank(rec.get("next_action")) and rec.get("next_action_due") is None:
            errors.append(("next_action_due", "is required when a next action is recorded"))
        if rec.get("decision_required") and rec.get("decision_deadline") is None:
            errors.append(("decision_deadline", "is required when a decision is required"))
    elif entity == "action_items":
        if _blank(rec.get("owner")):
            warnings.append(("owner", "no owner — the task will be flagged until one is assigned"))
        if rec.get("due_date") is None:
            warnings.append(("due_date", "no due date — the task will be flagged until one is set"))
        if rec.get("status") == "Blocked" and _blank(rec.get("blocker")):
            errors.append(("blocker", "describe the blocker when status is Blocked"))
        if rec.get("completed_date") and rec.get("status") != "Completed":
            errors.append(("completed_date", "only Completed tasks can have a completion date"))
        if rec.get("title") and len(rec["title"]) < 4:
            errors.append(("title", "is too short to be actionable"))
    elif entity == "meetings":
        dur = rec.get("duration_minutes")
        if dur is not None and not (0 < dur <= 480):
            errors.append(("duration_minutes", "must be between 1 and 480"))
        att = rec.get("attendee_count")
        if att is not None and not (0 < att <= 500):
            errors.append(("attendee_count", "must be between 1 and 500"))
    elif entity == "administrative_requests":
        if rec.get("title") and len(rec["title"]) < 5:
            errors.append(("title", "please describe the request in at least 5 characters"))
    return errors, warnings


def clean_record(entity: str, record: dict, as_of: date | None = None) -> tuple[dict, list[tuple[str, str]], list[tuple[str, str]]]:
    as_of = as_of or config.today()
    spec = SPECS[entity]
    clean, errors = {}, []
    for fld, fs in spec.items():
        value, err = _coerce(fs, record.get(fld))
        if err:
            errors.append((fld, err))
        elif fs.get("required") and _blank(value):
            errors.append((fld, "is required"))
        clean[fld] = value
    for k, v in record.items():  # keep pass-through fields (e.g. source_id, meeting_id)
        if k not in clean:
            clean[k] = v
    if not errors:
        e2, warnings = _business_rules(entity, clean, as_of)
        errors += e2
    else:
        warnings = []
    return clean, errors, warnings


def validate_single(entity: str, record: dict, as_of: date | None = None) -> list[str]:
    """Return human-readable errors for one record (empty list = valid)."""
    rec = dict(record)
    if entity == "financial_transactions" and "vendor" not in rec and rec.get("vendor_id") is None:
        rec["vendor"] = None
    _, errors, _ = clean_record(entity, rec, as_of)
    return [f"{fld.replace('_', ' ').capitalize()} {msg}" for fld, msg in errors]


def natural_key(entity: str, rec: dict) -> tuple | None:
    def low(v):
        return None if _blank(v) else str(v).strip().lower()

    if entity == "financial_transactions":
        if not _blank(rec.get("invoice_ref")):
            return ("inv", low(rec.get("vendor")), low(rec.get("invoice_ref")))
        if not _blank(rec.get("txn_id")):
            return ("id", low(rec.get("txn_id")))
        return None
    if entity == "recruitment_requisitions":
        return ("id", low(rec.get("req_id"))) if not _blank(rec.get("req_id")) else ("title", low(rec.get("title")), low(rec.get("department")))
    if entity == "candidate_applications":
        return (low(rec.get("candidate_id")), low(rec.get("req_id")))
    if entity == "action_items":
        return (low(rec.get("title")), low(rec.get("owner")), str(rec.get("due_date")))
    if entity == "meetings":
        return (low(rec.get("title")), str(rec.get("meeting_date")))
    if entity == "administrative_requests":
        return (low(rec.get("category")), low(rec.get("title")), low(rec.get("requester")))
    if entity == "vendors":
        return (low(rec.get("name")),)
    return None


def validate_frame(entity: str, df: pd.DataFrame, existing_keys: set | None = None,
                   reference_ids: dict[str, set] | None = None, as_of: date | None = None) -> ValidationResult:
    """Validate a mapped DataFrame. Row numbers in issues match the spreadsheet (header = row 1)."""
    existing_keys = existing_keys or set()
    reference_ids = reference_ids or {}
    issues, valid_rows, dup_rows, rejected = [], [], [], []
    seen: dict[tuple, int] = {}
    for pos, (_, row) in enumerate(df.iterrows()):
        excel_row = pos + 2
        rec = {k: row.get(k) for k in df.columns}
        clean, errors, warnings = clean_record(entity, rec, as_of)
        for fld, ref_set in reference_ids.items():
            val = clean.get(fld)
            if not _blank(val) and str(val) not in ref_set:
                errors.append((fld, f"'{val}' does not exist — add it first"))
        for fld, msg in errors:
            issues.append({"row": excel_row, "field": fld, "severity": "error", "message": msg})
        for fld, msg in warnings:
            issues.append({"row": excel_row, "field": fld, "severity": "warning", "message": msg})
        if errors:
            rejected.append(excel_row)
            continue
        key = natural_key(entity, clean)
        if key is not None and key in existing_keys:
            dup_rows.append({"row": excel_row, "reason": "Already exists in the database", **clean})
            issues.append({"row": excel_row, "field": "—", "severity": "duplicate", "message": "already exists in the database"})
            continue
        if key is not None and key in seen:
            dup_rows.append({"row": excel_row, "reason": f"Repeats row {seen[key]} in this file", **clean})
            issues.append({"row": excel_row, "field": "—", "severity": "duplicate", "message": f"repeats row {seen[key]}"})
            continue
        if key is not None:
            seen[key] = excel_row
        valid_rows.append({"_row": excel_row, **clean})
    return ValidationResult(
        entity=entity,
        valid=pd.DataFrame(valid_rows),
        issues=pd.DataFrame(issues, columns=["row", "field", "severity", "message"]),
        duplicates=pd.DataFrame(dup_rows),
        rows_total=len(df),
        rejected_rows=rejected,
    )


def read_upload(name: str, data: bytes) -> pd.DataFrame:
    """Read a CSV or Excel upload into strings (no silent type guessing)."""
    import io

    lower = name.lower()
    if lower.endswith(".csv"):
        return pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    if lower.endswith((".xlsx", ".xlsm")):
        return pd.read_excel(io.BytesIO(data), dtype=str, engine="openpyxl").fillna("")
    raise ValueError("Upload a .csv or .xlsx file")


def is_future(d: date | None, as_of: date, days: int) -> bool:
    return d is not None and as_of <= d <= as_of + timedelta(days=days)
