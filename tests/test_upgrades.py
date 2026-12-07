"""Director-experience upgrades: briefing, KPI history, Decision Center lifecycle, forecasting, meeting
necessity, owner check-ins, live self-service lookups, impact tracking, rolling demo data and assistant intents."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest
from sqlalchemy import select, update

from database import models as m
from database import queries as q
from database.connection import demo_seed_date, refresh_demo_if_stale
from services import (assistant, briefing, config, decision_center as dc, forecasting, impact, meeting_insights as mi,
                      self_service, snapshots)
from services.authentication import AccessDenied, Actor
from services.automation import run_automations

AS_OF = date(2026, 12, 4)
DIRECTOR = Actor("Director", "Director of Operations")
FINANCE = Actor("Analyst", "Finance Analyst")
EMPLOYEE = Actor("Employee", "Employee")
COORD = Actor("Coordinator", "Operations Coordinator")


def _settings(engine):
    with engine.connect() as c:
        return q.get_settings(c)


# ---------------------------------------------------------------- KPI snapshots
def test_snapshots_backfill_are_idempotent_and_give_deltas(demo):
    snapshots.ensure_snapshots(demo, AS_OF)
    with demo.connect() as c:
        n1 = c.execute(select(m.kpi_snapshots)).fetchall()
    snapshots.ensure_snapshots(demo, AS_OF)
    with demo.connect() as c:
        n2 = c.execute(select(m.kpi_snapshots)).fetchall()
        d = snapshots.deltas(c, AS_OF)
        hist = snapshots.history(c, 14, AS_OF)
    assert len(n1) == len(n2) == 15 * len(snapshots.KPI_KEYS)  # 14 back-filled days + today
    assert set(hist.basis) == {"recomputed", "live"}
    assert (hist[hist.snapshot_date == pd.Timestamp(AS_OF)].basis == "live").all()
    for key in snapshots.KPI_KEYS:
        assert d[key]["yesterday"] is not None
    assert d["budget"]["direction"] in {"neutral", "flat"}  # budget use is neither good nor bad by itself


def test_deltas_without_history_say_so(factual):
    with factual.connect() as c:
        d = snapshots.deltas(c, AS_OF)
    assert all(v.get("yesterday") is None for v in d.values())


# ---------------------------------------------------------------- Decision Center
def _items(engine, actor=DIRECTOR):
    with engine.connect() as c:
        return dc.build_items(c, actor, AS_OF, _settings(engine))


def test_decision_items_are_ranked_with_transparent_scores(demo):
    items = _items(demo)
    assert not items.empty
    assert items.key.is_unique
    assert list(items.score) == sorted(items.score, reverse=True)
    for r in items.itertuples():
        assert r.band == dc.band(r.score)
        assert r.score_breakdown  # every score explains itself
        assert r.why and r.action and r.owner
    # A duplicate-invoice pair appears once, not twice.
    dups = items[items.kind == "Duplicate invoice"]
    assert dups.what.is_unique


def test_decision_lifecycle_validation_and_history(demo):
    item = _items(demo).iloc[0].to_dict()
    with demo.begin() as c:
        with pytest.raises(ValueError):
            dc.act(c, DIRECTOR, item, "assign", assigned_to="")
        with pytest.raises(ValueError):
            dc.act(c, DIRECTOR, item, "defer", note="", deferred_until=AS_OF + timedelta(days=3), as_of=AS_OF)
        with pytest.raises(ValueError):
            dc.act(c, DIRECTOR, item, "defer", note="waiting", deferred_until=AS_OF, as_of=AS_OF)
        with pytest.raises(ValueError):
            dc.act(c, DIRECTOR, item, "resolve", note="")
        assert dc.act(c, DIRECTOR, item, "acknowledge", as_of=AS_OF) == "Acknowledged"
        assert dc.act(c, DIRECTOR, item, "assign", assigned_to="Finance lead", as_of=AS_OF) == "Assigned"
        assert dc.act(c, DIRECTOR, item, "resolve", note="Handled with vendor", as_of=AS_OF) == "Resolved"
        ev = dc.events(c, item["key"])
    assert list(ev.action)[::-1] == ["acknowledge", "assign", "resolve"]
    assert ev.iloc[0].to_status == "Resolved" and ev.iloc[0].actor == "Director"
    after = _items(demo)
    with demo.connect() as c:
        rows = {r["metric"]: r for r in impact.metrics(c, DIRECTOR, AS_OF)}
    assert "1 resolved" in rows["Leadership items resolved"]["current"]
    assert item["key"] not in set(dc.active(after, AS_OF).key)
    assert after.set_index("key").loc[item["key"], "status"] == "Resolved"


def test_only_director_and_admin_can_act(demo):
    item = _items(demo).iloc[0].to_dict()
    for actor in (FINANCE, COORD, EMPLOYEE):
        with demo.begin() as c, pytest.raises(AccessDenied):
            dc.act(c, actor, item, "acknowledge")


def test_deferred_items_return_when_the_date_passes(demo):
    item = _items(demo).iloc[0].to_dict()
    until = AS_OF + timedelta(days=5)
    with demo.begin() as c:
        dc.act(c, DIRECTOR, item, "defer", note="Waiting for Q1 plan", deferred_until=until, as_of=AS_OF)
        assert item["key"] in dc.suppressed_keys(c, AS_OF)
        assert item["key"] not in dc.suppressed_keys(c, until)
    items = _items(demo)
    assert item["key"] not in set(dc.active(items, AS_OF).key)
    assert item["key"] in set(dc.active(items, until).key)


def test_resolved_exceptions_stop_automated_reminders(demo):
    items = _items(demo)
    crit = items[items.rule_id.str.match(r"^(FIN|ACT)-")]
    assert len(crit) >= 2
    resolved, control = crit.iloc[0].to_dict(), crit.iloc[1].to_dict()
    with demo.begin() as c:
        dc.act(c, DIRECTOR, resolved, "resolve", note="Fixed at source", as_of=AS_OF)
    run_automations(demo, AS_OF)
    with demo.connect() as c:
        keys = set(q.frame(c, "SELECT dedupe_key FROM notifications").dedupe_key)
    assert resolved["key"] not in keys
    assert control["key"] in keys


def test_resolving_a_pending_decision_records_it(demo):
    items = _items(demo)
    dec = items[items.entity_id.str.startswith("DEC-")]
    if dec.empty:
        pytest.skip("No pending decision in the seeded data")
    item = dec.iloc[0].to_dict()
    with demo.begin() as c:
        dc.act(c, DIRECTOR, item, "resolve", note="Approved the vendor change", as_of=AS_OF)
        row = q.frame(c, "SELECT status, outcome FROM decisions WHERE decision_id = :i",
                      {"i": int(item["entity_id"].split("-")[1])})
    assert row.iloc[0].status != "Pending"


# ---------------------------------------------------------------- Forecasting
def test_forecast_methods_and_scenario(demo):
    s = _settings(demo)
    with demo.connect() as c:
        base = forecasting.forecast(c, DIRECTOR, AS_OF, s)
        up = forecasting.forecast(c, DIRECTOR, AS_OF, s, 10.0)
    assert base["sufficient"] and base["complete_months"] >= forecasting.MIN_MONTHS
    names = [x["method"] for x in base["methods"]]
    assert names[:3] == ["A. Run-rate", "B. Plan", "C. Obligations floor"]
    a = base["methods"][0]
    assert a["projected"] == pytest.approx(base["actual_ytd"] + base["burn_rate"] * base["months_left"])
    for b_, u_ in zip(base["methods"], up["methods"]):
        if b_["scenario_applies"]:
            assert u_["projected"] > b_["projected"]
        else:
            assert u_["projected"] == pytest.approx(b_["projected"])
    worst = max(x["projected"] for x in base["methods"])
    expected = "critical" if worst > base["approved"] else "warning" if worst > base["approved"] * 0.95 else "good"
    assert base["warning"] == expected
    assert not forecasting.projection_paths(base).empty


def test_forecast_refuses_to_guess_without_history(factual):
    with factual.connect() as c:
        f = forecasting.forecast(c, DIRECTOR, AS_OF, q.get_settings(c))
    assert not f["sufficient"] and f["methods"] == []
    assert config.UNAVAILABLE_MSG in f["warning_text"] or "No approved budget" in f["warning_text"]


# ---------------------------------------------------------------- Meetings
def test_meeting_necessity_rules(demo):
    with demo.connect() as c:
        ser = mi.series(c, DIRECTOR, AS_OF)
    assert not ser.empty
    for r in ser.itertuples():
        if r.meeting_type == "Status Update" and r.decisions == 0:
            assert r.verdict == "Replace with async update"
        elif r.decisions_per_meeting >= 0.5 or r.meeting_type == "Decision Review":
            assert r.verdict.startswith("Keep")
    rep = mi.replaceable_summary(ser)
    assert rep["meetings_per_week"] >= 0 and rep["person_hours_per_week"] >= 0


def test_pre_meeting_brief_and_update_requests_are_idempotent(demo):
    with demo.connect() as c:
        title = mi.series(c, DIRECTOR, AS_OF).title.iloc[0]
        b = mi.pre_meeting_brief(c, DIRECTOR, title, AS_OF)
    md = mi.brief_markdown(b)
    assert title in md and b["recommendation"]
    first = mi.request_updates(demo, DIRECTOR, title, AS_OF)
    second = mi.request_updates(demo, DIRECTOR, title, AS_OF)
    assert second[0] == 0 and second[1] == first[0] + first[1]


def test_owner_check_in_rules(demo):
    with demo.connect() as c:
        items = q.frame(c, "SELECT action_id, owner FROM action_items WHERE status IN ('Not Started','In Progress') "
                           "AND owner IS NOT NULL ORDER BY action_id")
    aid, owner = items.iloc[0].action_id, items.iloc[0].owner
    other = next(o for o in items.owner if o != owner)
    with demo.begin() as c:
        with pytest.raises(PermissionError):
            mi.check_in(c, EMPLOYEE, other, aid, "On track")
        with pytest.raises(ValueError):
            mi.check_in(c, EMPLOYEE, owner, aid, "Blocked", blocker="")
        with pytest.raises(AccessDenied):  # employees cannot use the general editor
            q.update_action_item(c, EMPLOYEE, aid, {"status": "Completed"})
        mi.check_in(c, EMPLOYEE, owner, aid, "Blocked", note="vendor", blocker="Waiting on vendor quote", needs_decision=True)
        row = c.execute(select(m.action_items).where(m.action_items.c.action_id == aid)).mappings().first()
        hist = q.frame(c, "SELECT field, new_value FROM action_item_history WHERE action_id = :a", {"a": aid})
    assert row["status"] == "Blocked" and row["blocker"] == "Waiting on vendor quote" and row["requires_leadership"]
    assert "check-in" in set(hist.field)


# ---------------------------------------------------------------- Self-service
def test_invoice_lookup_returns_status_only_and_is_logged(demo):
    with demo.connect() as c:
        ref = q.frame(c, "SELECT invoice_ref FROM financial_transactions WHERE record_type = 'Actual' "
                         "AND invoice_ref IS NOT NULL LIMIT 1").invoice_ref.iloc[0]
    with demo.begin() as c:
        res = self_service.invoice_status(c, EMPLOYEE, ref.lower())
        missing = self_service.invoice_status(c, EMPLOYEE, "INV-DOES-NOT-EXIST")
        with pytest.raises(ValueError):
            self_service.invoice_status(c, EMPLOYEE, "ab")
        ev = q.frame(c, "SELECT outcome FROM self_service_events")
    assert res and "amount" not in res and res["meaning"]
    assert missing is None
    assert list(ev.outcome) == ["answered", "not_found"]


def test_deflection_counts_only_answers_without_a_follow_up_request(demo):
    with demo.begin() as c:
        self_service.log(c, EMPLOYEE, "kb_article", "Vendor Setup", "answered", "1")
        self_service.log(c, EMPLOYEE, "kb_article", "Billing Status", "not_answered", "2")
        d = self_service.deflection(c, AS_OF + timedelta(days=1))
    assert d["interactions"] == 2 and d["answered"] == 1 and d["deflected"] == 1
    assert d["rate"] == pytest.approx(50.0)


# ---------------------------------------------------------------- Impact tracker
def test_impact_metrics_separate_measured_logged_and_unmeasured(demo):
    with demo.connect() as c:
        rows = {r["metric"]: r for r in impact.metrics(c, DIRECTOR, AS_OF)}
    assert rows["Director status-checking hours / week"]["basis"] == "Not measured"
    with demo.begin() as c:
        with pytest.raises(ValueError):
            impact.log_director_hours(c, DIRECTOR, AS_OF, 95)
        with pytest.raises(AccessDenied):
            impact.log_director_hours(c, EMPLOYEE, AS_OF, 4)
        impact.log_director_hours(c, DIRECTOR, AS_OF, 6.5)
        impact.log_director_hours(c, DIRECTOR, AS_OF, 6.0)  # same week → updated, not duplicated
        rows = {r["metric"]: r for r in impact.metrics(c, DIRECTOR, AS_OF)}
        logs = impact.director_hours(c)
    assert len(logs) == 1 and logs.hours.iloc[0] == 6.0
    assert rows["Director status-checking hours / week"]["basis"] == "Logged"
    assert all(r["basis"] in {"Measured", "Logged", "Projection", "Not measured"} for r in rows.values())


def test_impact_requires_reporting_scope(demo):
    with demo.connect() as c, pytest.raises(AccessDenied):
        impact.metrics(c, EMPLOYEE, AS_OF)


# ---------------------------------------------------------------- Briefing
def test_briefing_is_a_one_minute_read(demo):
    snapshots.ensure_snapshots(demo, AS_OF)
    with demo.connect() as c:
        b = briefing.build(c, DIRECTOR, AS_OF, q.get_settings(c), "demo")
    assert b.read_seconds <= 90
    assert len(b.priorities) <= 3 and len(b.since_yesterday) <= 3 and len(b.upcoming) <= 3
    assert b.decision_total >= len(b.priorities)
    md = briefing.to_markdown(b)
    assert md.startswith("# Morning briefing") and config.DEMO_LABEL in md


def test_briefing_automation_writes_once_per_day(demo):
    run_automations(demo, AS_OF, ["RPT-DAILY"])
    run_automations(demo, AS_OF, ["RPT-DAILY"])
    with demo.connect() as c:
        n = q.frame(c, "SELECT COUNT(*) AS n FROM notifications WHERE dedupe_key = :k", {"k": f"RPT-DAILY|{AS_OF}"}).n.iloc[0]
    assert n == 1


def test_factual_briefing_does_not_invent(factual):
    with factual.connect() as c:
        b = briefing.build(c, DIRECTOR, AS_OF, q.get_settings(c), "factual")
    assert config.DEMO_LABEL not in briefing.to_markdown(b)
    assert b.priorities.empty or set(b.priorities.source_id.dropna()) <= set(q.sources(c).source_id) | {"CS-01"}


# ---------------------------------------------------------------- Rolling demo data
def test_demo_data_rolls_forward_but_facts_never_do(demo, factual, monkeypatch, tmp_path):
    assert demo_seed_date(demo) == AS_OF.isoformat()
    assert refresh_demo_if_stale(demo, "demo", str(demo.url)) is False
    with demo.begin() as c:
        c.execute(update(m.application_settings).where(m.application_settings.c.key == "system.seed_date").values(value="2026-11-01"))
    monkeypatch.setenv("EE_DEMO_ROLLING", "false")
    assert refresh_demo_if_stale(demo, "demo", str(demo.url)) is False
    monkeypatch.delenv("EE_DEMO_ROLLING")
    assert refresh_demo_if_stale(factual, "factual", str(factual.url)) is False
    from database.connection import get_engine

    assert refresh_demo_if_stale(demo, "demo", str(demo.url)) is True
    assert demo_seed_date(get_engine("demo", str(demo.url))) == AS_OF.isoformat()


# ---------------------------------------------------------------- Assistant
@pytest.mark.parametrize("question, intent", [
    ("What should I focus on today?", "focus_today"),
    ("What has changed since yesterday?", "since_yesterday"),
    ("Which operational activities are falling behind?", "falling_behind"),
    ("What decisions are waiting for my approval?", "my_approvals"),
    ("Which status meetings could be replaced with asynchronous reporting?", "meetings_replace"),
    ("How much time could this automation potentially save?", "time_saved"),
    ("Which operational processes consume the most administrative time?", "admin_load"),
    ("Which financial transactions require attention?", "invoices_attention"),
    ("What changed this week?", "changes"),
])
def test_assistant_routes_director_questions(question, intent):
    assert assistant.match_intent(question) == intent


def test_time_saved_answer_labels_projections(demo):
    with demo.connect() as c:
        a = assistant.answer(c, DIRECTOR, "How much time could this automation save?")
    assert "Not measured yet" in a.text and "Projection" in a.text and "not cash savings" in a.text
