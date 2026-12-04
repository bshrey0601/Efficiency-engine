"""Acceptance criterion 10 (useful validation errors) plus mapping, duplicates and all-or-nothing imports."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from database import queries as q
from services import intake
from services.validation import auto_map_columns, apply_mapping, read_upload, validate_frame

ROOT = Path(__file__).resolve().parent.parent
ERR_FILE = ROOT / "data" / "synthetic_demo" / "financial_transactions_with_errors.csv"


def test_ac10_invalid_upload_produces_useful_errors(demo):
    raw = read_upload(ERR_FILE.name, ERR_FILE.read_bytes())
    mapped = apply_mapping(raw, auto_map_columns("financial_transactions", list(raw.columns)))
    with demo.connect() as c:
        res = intake.preview(c, "financial_transactions", mapped)
    s = res.summary
    assert s == {"rows_total": 4, "rows_valid": 1, "rows_rejected": 2, "rows_duplicate": 1, "warnings": 0}
    errors = res.issues[res.issues.severity == "error"]
    assert set(errors.row) == {3, 4}  # spreadsheet row numbers (header = row 1)
    msgs = " | ".join(errors.message)
    assert "not a valid date" in msgs and "not one of" in msgs and "'Maybe'" in msgs
    dup = res.issues[res.issues.severity == "duplicate"]
    assert list(dup.row) == [5] and "repeats row 2" in dup.message.iloc[0]


def test_column_mapping_accepts_aliases():
    m = auto_map_columns("action_items", ["Task", "Assigned To", "Deadline", "Priority", "Something Else"])
    assert m["title"] == "Task" and m["owner"] == "Assigned To" and m["due_date"] == "Deadline"
    assert m["blocker"] is None


def test_existing_records_are_detected_as_duplicates(demo, director):
    with demo.connect() as c:
        existing = q.transactions(c, director).iloc[0]
        df = pd.DataFrame([{"txn_date": "2026-12-01", "record_type": "Actual", "category": "Facilities",
                            "vendor": existing.vendor, "amount": "10", "invoice_ref": existing.invoice_ref}])
        res = intake.preview(c, "financial_transactions", df)
    assert res.summary["rows_duplicate"] == 1 and res.valid.empty


def test_commit_imports_valid_rows_and_records_source(demo, finance_user, as_of):
    df = pd.DataFrame([
        {"txn_date": "2026-12-01", "record_type": "Actual", "category": "Facilities", "vendor": "Import Co",
         "amount": "1,000.50", "invoice_ref": "INV-IMP-1", "approval_status": "Approved"},
        {"txn_date": "2026-12-02", "record_type": "Actual", "category": "Facilities", "vendor": "Import Co",
         "amount": "$2,000", "invoice_ref": "INV-IMP-2", "approval_status": "approved"},
    ])
    with demo.connect() as c:
        res = intake.preview(c, "financial_transactions", df)
    iid = intake.commit(demo, finance_user, res, "november_invoices.csv")
    with demo.connect() as c:
        tx = q.transactions(c, finance_user)
        hist = q.import_log(c)
        src = q.sources(c)
    imported = tx[tx.invoice_ref.isin(["INV-IMP-1", "INV-IMP-2"])]
    assert len(imported) == 2 and imported.amount.sum() == pytest.approx(3000.50)
    sid = imported.source_id.iloc[0]
    assert sid.startswith("IMP-") and "november_invoices.csv" in src.set_index("source_id").loc[sid, "reference"]
    assert hist.set_index("import_id").loc[iid, "status"] == "Committed"


def test_failed_import_rolls_back_everything(demo, finance_user, monkeypatch):
    df = pd.DataFrame([{"title": f"Imported task {i}", "owner": "Ops", "due_date": "2026-12-10"} for i in range(3)])
    with demo.connect() as c:
        res = intake.preview(c, "action_items", df)
        before = len(q.action_items(c, finance_user))
    calls = {"n": 0}
    real = q.add_action_item

    def boom(conn, actor, rec):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("disk full (simulated)")
        return real(conn, actor, rec)

    monkeypatch.setattr(q, "add_action_item", boom)
    from services.authentication import Actor

    coord = Actor("c", "Operations Coordinator")
    with pytest.raises(ValueError, match="Row 4"):
        intake.commit(demo, coord, res, "tasks.csv")
    with demo.connect() as c:
        assert len(q.action_items(c, finance_user)) == before  # rows 1–2 were rolled back too
        hist = q.import_log(c)
    assert hist.iloc[0].status == "Failed" and "Rolled back" in hist.iloc[0].error_summary


def test_applications_must_reference_existing_records(demo):
    df = pd.DataFrame([{"candidate_id": "CAND-999", "req_id": "REQ-101", "stage": "Screening"}])
    with demo.connect() as c:
        res = intake.preview(c, "candidate_applications", df)
    assert res.summary["rows_rejected"] == 1
    assert "does not exist" in res.issues.message.iloc[0]


def test_validate_frame_warns_but_accepts_tasks_without_owner():
    res = validate_frame("action_items", pd.DataFrame([{"title": "Write the brief"}]))
    assert res.summary["rows_valid"] == 1 and res.summary["warnings"] == 2
