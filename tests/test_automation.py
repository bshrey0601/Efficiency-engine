"""Acceptance criteria 8–9 (automation & notifications) plus failure isolation and scheduler truthfulness."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from database import queries as q
from services import automation
from services.automation import run_automations, scheduler_status
from services.notifications import Draft, acknowledge, deliver_pending, insert_notification

ROOT = Path(__file__).resolve().parent.parent


def test_ac8_run_creates_notifications_for_each_exception_type(demo, coordinator, as_of):
    summary = run_automations(demo, as_of, triggered_by="test")
    assert summary.failed == 0 and summary.created > 0
    with demo.connect() as c:
        out = q.notifications(c)
        runs = q.automation_runs(c)
    assert {"ACT-OVERDUE", "ACT-BLOCKED", "FIN-DUP", "REC-FOLLOWUP", "LEAD-QUEUE", "ACT-WEEKLY", "RPT-WEEKLY"} <= set(out.rule_id)
    assert set(out.status) == {"Pending"} and set(out.channel) == {"Local outbox"}
    assert len(runs) == len(summary.results) and set(runs.status) == {"Success"}
    assert not out.subject.str.contains("bound method").any()


def test_ac9_repeated_runs_do_not_duplicate(demo, as_of):
    first = run_automations(demo, as_of, triggered_by="test")
    second = run_automations(demo, as_of, triggered_by="test")
    third = run_automations(demo, as_of, triggered_by="test")
    assert second.created == 0 and third.created == 0
    assert second.suppressed == first.created
    with demo.connect() as c:
        out = q.notifications(c)
    assert len(out) == first.created and out.dedupe_key.is_unique


def test_new_episode_creates_new_reminder(demo, coordinator, as_of):
    run_automations(demo, as_of, ["ACT-OVERDUE"], "test")
    with demo.begin() as c:
        q.update_action_item(c, coordinator, "AI-024", {"due_date": "2026-12-02"})  # still overdue, new date
    again = run_automations(demo, as_of, ["ACT-OVERDUE"], "test")
    assert again.created >= 1


def test_insert_notification_is_idempotent():
    from sqlalchemy import create_engine

    from database.models import metadata
    from database.seed_demo_data import seed

    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    seed(engine, "factual")
    d = Draft("ACT-OVERDUE", "k1", "action_item", "AI-1", "Owner", "Subject", "Body")
    with engine.begin() as c:
        assert insert_notification(c, d) is True
        assert insert_notification(c, d) is False


def test_failing_rule_is_isolated_and_logged(demo, as_of, monkeypatch):
    real = automation._evaluate

    def flaky(rule_id, ctx):
        if rule_id == "FIN-DUP":
            raise RuntimeError("simulated rule failure")
        return real(rule_id, ctx)

    monkeypatch.setattr(automation, "_evaluate", flaky)
    summary = run_automations(demo, as_of, triggered_by="test")
    assert summary.failed == 1
    assert sum(r.status == "Success" for r in summary.results) == len(summary.results) - 1
    with demo.connect() as c:
        runs = q.automation_runs(c)
    failed = runs[runs.status == "Failed"]
    assert list(failed.rule_id) == ["FIN-DUP"] and "simulated rule failure" in failed.error_message.iloc[0]


def test_delivery_statuses_and_acknowledgement(demo, coordinator, as_of):
    run_automations(demo, as_of, ["ACT-OVERDUE", "ACT-BLOCKED"], "test")
    calls = []

    def sender(n):  # fake approved channel: fail one message to exercise the Failed status
        calls.append(n["notification_id"])
        if len(calls) == 1:
            raise ConnectionError("channel unavailable")

    with demo.begin() as c:
        res = deliver_pending(c, coordinator, sender)
    with demo.connect() as c:
        out = q.notifications(c)
    assert res["failed"] == 1 and res["sent"] == len(calls) - 1
    assert {"Sent", "Failed"} <= set(out.status)
    with demo.begin() as c:
        n = acknowledge(c, coordinator, out.notification_id.head(2).tolist())
    assert n == 2


def test_scheduler_reported_only_when_scheduler_runs_exist(demo, as_of):
    assert scheduler_status(demo)["configured"] is False
    run_automations(demo, as_of, ["DQ-VALIDATE"], "manual")
    assert scheduler_status(demo)["configured"] is False  # manual runs are not evidence of a schedule
    run_automations(demo, as_of, ["DQ-VALIDATE"], "scheduler")
    assert scheduler_status(demo)["configured"] is True


def test_standalone_runner_cli(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "EE_AS_OF": "2026-12-04",
           "DATABASE_URL_DEMO": f"sqlite:///{(tmp_path / 'cli.db').as_posix()}", "HOME": str(tmp_path)}
    import os

    env = {**os.environ, **env}
    r1 = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_automations.py"), "--mode", "demo", "--json"],
                        capture_output=True, text=True, env=env, timeout=180)
    assert r1.returncode == 0, r1.stderr
    r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_automations.py"), "--mode", "demo", "--json"],
                        capture_output=True, text=True, env=env, timeout=180)
    import json

    assert json.loads(r1.stdout)["notifications_created"] > 0
    assert json.loads(r2.stdout)["notifications_created"] == 0
