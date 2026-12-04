"""Acceptance criteria 4–5 (recruitment)."""
from __future__ import annotations

import pytest

from database import queries as q
from services import kpi_engine as k
from services.authentication import AccessDenied


def _app_id(conn, actor, cand, req):
    apps = q.applications(conn, actor)
    return int(apps[(apps.candidate_id == cand) & (apps.req_id == req)].application_id.iloc[0])


def test_ac4_stage_update_updates_pipeline_and_history(demo, recruiter, director, as_of):
    with demo.connect() as c:
        app_id = _app_id(c, recruiter, "CAND-003", "REQ-101")
    with demo.begin() as c:
        q.update_application(c, recruiter, app_id, {"stage": "Panel Interview", "next_action": "Panel on Tue",
                                                   "next_action_due": "2026-12-08"}, note="Moved after screen")
    with demo.connect() as c:
        apps = q.applications(c, director)
        hist = q.stage_history(c, recruiter)
    row = apps[apps.application_id == app_id].iloc[0]
    assert row.stage == "Panel Interview"
    active = apps[apps.status == "Active"].groupby("stage").size()
    assert active["Panel Interview"] == 2  # funnel input reflects the change
    assert hist.iloc[0].to_stage == "Panel Interview" and hist.iloc[0].from_stage == "First Interview"


def test_ac4_fixing_next_actions_lowers_hiring_exception_rate(demo, recruiter, as_of):
    with demo.connect() as c:
        before = k.hiring_exception_rate(c, recruiter, as_of, q.get_settings(c))
        a6 = _app_id(c, recruiter, "CAND-006", "REQ-102")
        a7 = _app_id(c, recruiter, "CAND-007", "REQ-102")
    with demo.begin() as c:
        q.update_requisition(c, recruiter, "REQ-102", {"next_action": "Reference check", "next_action_due": "2026-12-09"})
        q.update_application(c, recruiter, a6, {"next_action_due": "2026-12-09"})
        q.update_application(c, recruiter, a7, {"next_action": "Screen", "next_action_due": "2026-12-10"})
    with demo.connect() as c:
        after = k.hiring_exception_rate(c, recruiter, as_of, q.get_settings(c))
    assert before.numerator == 2 and after.numerator == 1
    assert after.value == pytest.approx(100 / 3)


def test_ac5_closing_requisition_updates_open_role_count(demo, recruiter, as_of):
    with demo.connect() as c:
        open_before = len(q.requisitions(c, recruiter, include_closed=False))
    with demo.begin() as c:
        q.close_requisition(c, recruiter, "REQ-103", "Closed")
    with demo.connect() as c:
        open_after = len(q.requisitions(c, recruiter, include_closed=False))
        kpi = k.hiring_exception_rate(c, recruiter, as_of, q.get_settings(c))
        closed = q.requisitions(c, recruiter).set_index("req_id").loc["REQ-103"]
    assert open_after == open_before - 1
    assert kpi.denominator == open_after
    assert closed.status == "Closed" and closed.closed_date.date() == as_of


def test_factual_mode_flags_missing_data_without_inventing_links(factual, director, as_of):
    with factual.connect() as c:
        kpi = k.hiring_exception_rate(c, director, as_of, q.get_settings(c))
        apps = q.applications(c, director)
        cands = q.candidates(c, director)
    assert kpi.denominator == 3  # case study: three open roles
    assert apps.empty  # candidate-to-role mapping was not supplied, so none is invented
    assert len(cands) == 3 and all("withheld" in x for x in cands.display_label)
    assert any("missing data" in c_ for c_ in kpi.caveats)


def test_candidate_must_exist_and_cannot_be_linked_twice(demo, recruiter):
    with pytest.raises(ValueError), demo.begin() as c:
        q.add_application(c, recruiter, {"candidate_id": "CAND-001", "req_id": "REQ-101", "stage": "Screening"})


def test_recruitment_writes_need_recruitment_scope(demo, employee, finance_user):
    for actor in (employee, finance_user):
        with pytest.raises(AccessDenied), demo.begin() as c:
            q.close_requisition(c, actor, "REQ-101")
