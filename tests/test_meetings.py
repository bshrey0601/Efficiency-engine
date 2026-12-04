"""Acceptance criteria 6–7 (meetings & action items) plus note extraction."""
from __future__ import annotations

from datetime import date

import pytest

from database import queries as q
from services import kpi_engine as k
from services.note_extraction import SAMPLE_NOTES, extract, parse_due


def test_ac6_overdue_action_item_generates_exception(demo, coordinator, as_of):
    with demo.begin() as c:
        aid = q.add_action_item(c, coordinator, dict(title="Send vendor contract", owner="Ops Coordinator",
                                                     due_date="2026-11-30", priority="High"))
    with demo.connect() as c:
        exc = k.action_exceptions(c, coordinator, as_of, q.get_settings(c))
    row = exc[(exc.entity_id == aid) & (exc.exception == "Overdue action item")]
    assert len(row) == 1 and row.severity.iloc[0] == "critical"


def test_missing_owner_and_deadline_are_detected(demo, coordinator, as_of):
    with demo.begin() as c:
        aid = q.add_action_item(c, coordinator, dict(title="Draft escalation policy"))
    with demo.connect() as c:
        exc = k.action_exceptions(c, coordinator, as_of, q.get_settings(c))
    assert {"Missing owner", "Missing deadline"} <= set(exc[exc.entity_id == aid].exception)


def test_ac7_completing_task_updates_on_time_kpi(demo, coordinator, as_of):
    start, end = k.reporting_period("Last 30 days", as_of)
    with demo.connect() as c:
        before = k.on_time_completion(c, coordinator, as_of, start, end, q.get_settings(c))
    with demo.begin() as c:
        aid = q.add_action_item(c, coordinator, dict(title="Publish FAQ", owner="Ops Coordinator", due_date="2026-12-04"))
    with demo.connect() as c:
        mid = k.on_time_completion(c, coordinator, as_of, start, end, q.get_settings(c))
    assert mid.denominator == before.denominator + 1 and mid.numerator == before.numerator
    with demo.begin() as c:
        q.update_action_item(c, coordinator, aid, {"status": "Completed"})
    with demo.connect() as c:
        after = k.on_time_completion(c, coordinator, as_of, start, end, q.get_settings(c))
        hist = q.action_history(c, coordinator, aid)
    assert after.numerator == mid.numerator + 1
    assert after.value > mid.value
    assert "Completed" in set(hist.new_value)


def test_on_time_kpi_is_na_without_due_items(factual, director, as_of):
    start, end = k.reporting_period("Last 7 days", as_of)
    with factual.connect() as c:
        kpi = k.on_time_completion(c, director, as_of, start, end, q.get_settings(c))
    assert kpi.value is None and kpi.display == "N/A"


def test_blocked_requires_blocker_and_status_is_validated(demo, coordinator):
    with pytest.raises(ValueError, match="blocker"), demo.begin() as c:
        q.update_action_item(c, coordinator, "AI-001", {"status": "Blocked", "blocker": None})
    with pytest.raises(ValueError), demo.begin() as c:
        q.update_action_item(c, coordinator, "AI-001", {"status": "Done-ish"})


def test_decision_queue_and_outcome(demo, director, as_of):
    with demo.begin() as c:
        did = q.add_decision(c, director, dict(title="Approve pilot budget", area="Finance", due_date="2026-12-07"))
    with demo.connect() as c:
        lq = k.leadership_queue(c, director, as_of, q.get_settings(c))
    assert "Approve pilot budget" in set(lq.decision)
    with demo.begin() as c:
        q.record_decision(c, director, did, "Approved at $25k")
    with demo.connect() as c:
        lq = k.leadership_queue(c, director, as_of, q.get_settings(c))
    assert "Approve pilot budget" not in set(lq.decision)


def test_note_extraction_proposes_items_with_owner_and_due_date():
    as_of = date(2026, 12, 4)  # Friday
    props, decisions = extract(SAMPLE_NOTES, as_of)
    assert len(decisions) == 1
    assert len(props) == 5 and props["approve"].all()  # proposals only — approval is a separate human step
    by_owner = props.set_index("owner", drop=False)
    assert by_owner.loc["Priya", "due_date"] == date(2026, 12, 11)  # "by Friday" from a Friday = next Friday
    assert by_owner.loc["Marcus", "due_date"] == date(2026, 12, 10)
    blocked = props[props.status == "Blocked"].iloc[0]
    assert blocked.priority == "High" and bool(blocked.requires_leadership)
    assert not props.title.str.contains("holiday", case=False).any()  # plain discussion is not an action


@pytest.mark.parametrize("text, expected", [
    ("by 2026-12-15", date(2026, 12, 15)), ("due 12/18", date(2026, 12, 18)), ("by tomorrow", date(2026, 12, 5)),
    ("next week", date(2026, 12, 11)), ("by Monday", date(2026, 12, 7)), ("whenever", None),
])
def test_due_date_parsing(text, expected):
    assert parse_due(text, date(2026, 12, 4)) == expected
