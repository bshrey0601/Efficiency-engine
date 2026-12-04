"""Acceptance criteria 11–17: reports, exports, traceability, persistence, access control, N/A handling, demo labels."""
from __future__ import annotations

import io

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from database import queries as q
from database.connection import dispose_all, get_engine
from services import assistant, config, kpi_engine as k, report_generator as rg, roi
from services.authentication import AccessDenied


def test_ac11_report_reflects_latest_records(demo, director, coordinator, as_of):
    with demo.connect() as c:
        r1 = rg.build_report(c, director, "weekly", "demo", as_of)
    with demo.begin() as c:
        q.add_action_item(c, coordinator, dict(title="Escalate lease renewal", owner="Facilities Lead",
                                               due_date="2026-11-25", requires_leadership=True))
    with demo.connect() as c:
        r2 = rg.build_report(c, director, "weekly", "demo", as_of)
    assert "Escalate lease renewal" not in rg.to_markdown(r1)
    assert "Escalate lease renewal" in rg.to_markdown(r2)
    assert len(r2.leaders) == len(r1.leaders) + 1


def test_case_study_executive_summary_is_within_200_words():
    words = rg.word_count(rg.EXEC_SUMMARY)
    assert 120 <= words <= 200
    text = rg.EXEC_SUMMARY.lower()
    assert "bottleneck" in text and "recommendation 1" in text and "recommendation 2" in text
    assert "recommendation 3" not in text  # exactly two recommendations


def test_ac12_pdf_and_excel_exports_contain_correct_information(demo, director, as_of):
    with demo.connect() as c:
        r = rg.build_report(c, director, "monthly", "demo", as_of)
    pdf_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(rg.to_pdf(r))).pages)
    assert "Monthly Leadership Report" in pdf_text
    for kpi in r.kpis:
        assert kpi.display in pdf_text
    assert "Illustrative demonstration data" in pdf_text
    wb = load_workbook(io.BytesIO(rg.to_excel(r)))
    assert {"Summary", "KPIs", "Decisions Required", "Sources", "Limitations"} <= set(wb.sheetnames)
    ws = wb["KPIs"]
    header = [c.value for c in ws[1]]
    rows = {row[header.index("kpi")]: row for row in ws.iter_rows(min_row=2, values_only=True)}
    for kpi in r.kpis:
        assert rows[kpi.name][header.index("display")] == kpi.display
    csv = rg.to_csv(r).decode()
    assert "kpi,Budget Utilization" in csv


def test_ac13_every_kpi_is_traceable(demo, director, as_of):
    start, end = k.reporting_period("Last 30 days", as_of)
    with demo.connect() as c:
        kpis = k.primary_kpis(c, director, as_of, start, end, q.get_settings(c))
    for kpi in kpis:
        assert kpi.formula and kpi.sql and kpi.sources and not kpi.records.empty
    hiring, ontime = kpis[1], kpis[2]
    assert hiring.numerator == int(hiring.records.is_exception.sum())
    assert ontime.numerator == int(ontime.records.completed_on_time.sum())
    assert ontime.denominator == len(ontime.records)


def test_ac14_restart_preserves_data(tmp_path, finance_user):
    from database.connection import init_db
    from database.seed_demo_data import seed

    url = f"sqlite:///{(tmp_path / 'persist.db').as_posix()}"
    engine = get_engine("demo", url)
    init_db(engine)
    seed(engine, "demo")
    with engine.begin() as c:
        tid = q.add_transaction(c, finance_user, dict(record_type="Actual", category="Facilities", vendor="Persist Co",
                                                      amount=10.0, txn_date="2026-12-01", invoice_ref="INV-PERSIST",
                                                      approval_status="Approved"))
    dispose_all()  # simulate an application restart
    engine2 = get_engine("demo", url)
    with engine2.connect() as c:
        assert tid in set(q.transactions(c, finance_user).txn_id)
    dispose_all()


def test_ac15_unauthorized_roles_cannot_read_restricted_records(demo, employee, recruiter, coordinator):
    with demo.connect() as c:
        with pytest.raises(AccessDenied):
            q.transactions(c, employee)
        with pytest.raises(AccessDenied):
            q.transactions(c, recruiter)
        with pytest.raises(AccessDenied):
            q.applications(c, employee)
        with pytest.raises(AccessDenied):
            q.audit_log(c, employee)
        with pytest.raises(AccessDenied):
            rg.build_report(c, employee, "weekly", "demo")
        ans = assistant.answer(c, employee, "What is our current budget utilization?")
        assert ans.denied and "$" not in ans.text
        lq = k.leadership_queue(c, coordinator, config.today(), q.get_settings(c))
        assert "Approval above limit" not in set(lq.type)  # finance approvals hidden without finance.read
    with pytest.raises(AccessDenied), demo.begin() as c:
        q.set_setting(c, coordinator, "finance.single_txn_limit", 1)


def test_ac16_missing_information_is_unavailable_not_invented(factual, director, as_of):
    start, end = k.reporting_period("Last 30 days", as_of)
    with factual.connect() as c:
        b, h, o = k.primary_kpis(c, director, as_of, start, end, q.get_settings(c))
        ans_budget = assistant.answer(c, director, "How much budget remains?")
        ans_tasks = assistant.answer(c, director, "Which action items are overdue?")
        r = rg.build_report(c, director, "weekly", "factual", as_of)
    assert b.value is None and b.display == "N/A" and b.denominator == 15_000_000
    assert o.value is None
    assert config.UNAVAILABLE_MSG in ans_budget.text and config.UNAVAILABLE_MSG in ans_tasks.text
    assert any("Budget Utilization is N/A" in x for x in r.limitations)
    md = rg.to_markdown(r)
    assert "SIM-01" not in md and config.DEMO_LABEL not in md


def test_ac17_demo_data_is_labelled_and_separated(demo, factual, director, as_of):
    with demo.connect() as c:
        src = q.sources(c)
        tx = q.transactions(c, director)
        md = rg.to_markdown(rg.build_report(c, director, "daily", "demo", as_of))
    sim = src.set_index("source_id").loc["SIM-01"]
    assert sim.category == "simulated" and sim.verification_status == config.DEMO_LABEL
    assert set(tx.source_id) == {"SIM-01"}
    assert config.DEMO_LABEL in md and "[Simulated record]" in md
    with factual.connect() as c:
        assert "SIM-01" not in set(q.sources(c).source_id)
        assert q.transactions(c, director).empty


def test_assistant_answers_from_records_with_sources(demo, director):
    with demo.connect() as c:
        for question, intent in [("What is our current budget utilization?", "budget"),
                                 ("Which recruitment roles remain open?", "roles"),
                                 ("Which action items are overdue?", "overdue"),
                                 ("What decisions require the Director's attention?", "decisions"),
                                 ("How can I submit a vendor setup request?", "vendor_howto")]:
            ans = assistant.answer(c, director, question)
            assert ans.intent == intent and not ans.denied
            assert ans.sources
        explained = assistant.answer(c, director, "How is the hiring exception rate calculated?")
        assert explained.calculation and "Hiring Exception Rate" in explained.calculation
        unknown = assistant.answer(c, director, "Who will win the football game?")
        assert unknown.intent == "unknown" and "won't guess" in unknown.text


def test_roi_never_double_counts_director_meeting_time():
    base = roi.ROIInputs(status_check_reduction_pct=50, meetings_replaced=3, meeting_minutes=60, attendees=6,
                         director_hours_include_meetings=True)
    res = roi.calculate(base)
    assert res["director_hours_week"] == 5
    assert res["meeting_hours_week_gross"] == 18 and res["overlap_removed_week"] == 3
    assert res["total_hours_week"] == 5 + 15
    no_overlap = roi.calculate(roi.ROIInputs(**{**base.__dict__, "director_hours_include_meetings": False}))
    assert no_overlap["total_hours_week"] == 5 + 18
    with pytest.raises(ValueError):
        roi.calculate(roi.ROIInputs(meetings_replaced=6))
    scen = {n: roi.calculate(s)["annual_hours"] for n, s in roi.SCENARIOS.items()}
    assert scen["Conservative"] < scen["Moderate"] < scen["Optimistic"]
