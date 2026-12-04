"""Acceptance criteria 1–3 (finance) and 13 (KPI traceability)."""
from __future__ import annotations

import pytest

from database import queries as q
from services import kpi_engine as k


def _valid(**over):
    rec = dict(record_type="Actual", category="Technology & Software", department="Technology",
               vendor="Test Vendor LLC", amount=150_000.00, txn_date="2026-12-02", invoice_ref="INV-TEST-1",
               approval_status="Approved", payment_status="Unpaid")
    rec.update(over)
    return rec


def test_ac1_adding_authorized_expense_updates_budget_utilization(demo, finance_user, as_of):
    with demo.connect() as c:
        before = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    with demo.begin() as c:
        q.add_transaction(c, finance_user, _valid())
    with demo.connect() as c:
        after = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    assert after.numerator == pytest.approx(before.numerator + 150_000)
    assert after.value == pytest.approx(before.value + 1.0)  # 150k / 15M = 1 percentage point


def test_ac1_factual_mode_turns_from_na_to_value_once_actuals_exist(factual, finance_user, as_of):
    with factual.connect() as c:
        kpi = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    assert kpi.value is None and kpi.display == "N/A"
    with factual.begin() as c:
        q.add_transaction(c, finance_user, _valid(amount=1_500_000))
    with factual.connect() as c:
        kpi = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    assert kpi.value == pytest.approx(10.0)


def test_pending_and_commitments_are_not_counted_as_actual(demo, finance_user, as_of):
    with demo.connect() as c:
        before = k.budget_utilization(c, finance_user, as_of, q.get_settings(c)).numerator
    with demo.begin() as c:
        q.add_transaction(c, finance_user, _valid(invoice_ref="INV-P1", approval_status="Pending"))
        q.add_transaction(c, finance_user, _valid(record_type="Commitment", invoice_ref=None, amount=90_000))
        q.add_transaction(c, finance_user, _valid(record_type="Forecast", vendor=None, invoice_ref=None, txn_date="2026-12-20"))
    with demo.connect() as c:
        kpi = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    assert kpi.numerator == pytest.approx(before)  # no double counting


@pytest.mark.parametrize("bad, fragment", [
    (dict(amount=-10), "greater than zero"),
    (dict(amount=0), "greater than zero"),
    (dict(vendor=""), "Vendor is required"),
    (dict(invoice_ref=""), "Invoice ref is required"),
    (dict(category="Snacks"), "not one of"),
    (dict(txn_date="2027-03-01"), "future"),
    (dict(txn_date="yesterday-ish"), "not a valid date"),
])
def test_ac2_invalid_financial_records_are_rejected(demo, finance_user, bad, fragment):
    with pytest.raises(ValueError, match=fragment), demo.begin() as c:
        q.add_transaction(c, finance_user, _valid(**bad))
    with demo.connect() as c:
        assert q.frame(c, "SELECT COUNT(*) AS n FROM financial_transactions WHERE invoice_ref = 'INV-TEST-1'")["n"].iloc[0] == 0


def test_ac3_duplicate_invoice_generates_exception(demo, finance_user, as_of):
    with demo.begin() as c:
        q.add_transaction(c, finance_user, _valid(invoice_ref="INV-DUP-77", amount=5000))
        q.add_transaction(c, finance_user, _valid(invoice_ref="INV-DUP-77", amount=5000, txn_date="2026-12-03"))
    with demo.connect() as c:
        exc = k.finance_exceptions(c, finance_user, as_of, q.get_settings(c))
    dups = exc[(exc.exception == "Duplicate invoice") & exc.detail.str.contains("INV-DUP-77")]
    assert len(dups) == 2 and set(dups.severity) == {"critical"}


def test_seeded_demo_exceptions_cover_every_finance_rule(demo, finance_user, as_of):
    with demo.connect() as c:
        exc = k.finance_exceptions(c, finance_user, as_of, q.get_settings(c))
    assert {"FIN-DUP", "FIN-LIMIT", "FIN-APPROVAL", "FIN-DQ"} <= set(exc.rule_id)


def test_ac13_budget_kpi_is_traceable_to_records(demo, finance_user, as_of):
    with demo.connect() as c:
        kpi = k.budget_utilization(c, finance_user, as_of, q.get_settings(c))
    assert kpi.records.amount.sum() == pytest.approx(kpi.numerator)
    assert set(kpi.records.source_id) <= set(kpi.sources)
    assert "CS-02" in kpi.sources  # approved budget is a case-study fact
    assert ":fy_start" in kpi.sql and ":as_of" in kpi.sql  # parameterized, shown in the lineage panel


def test_edit_is_validated_and_audited(demo, finance_user):
    with demo.begin() as c:
        tid = q.add_transaction(c, finance_user, _valid(invoice_ref="INV-EDIT-1"))
        q.update_transaction(c, finance_user, tid, {"amount": 175_000.0, "approval_status": "Approved"})
    with pytest.raises(ValueError), demo.begin() as c:
        q.update_transaction(c, finance_user, tid, {"amount": -1})
    with demo.connect() as c:
        log = q.frame(c, "SELECT action, details FROM audit_logs WHERE entity_id = :i ORDER BY log_id", {"i": tid})
    assert list(log.action) == ["create", "update"] and "175000" in log.details.iloc[1]
