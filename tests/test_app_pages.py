"""Acceptance criteria 18–19: the app starts, every page renders for every role in both modes, and key buttons work."""
from __future__ import annotations

import itertools
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services.authentication import ROLE_NAMES

ROOT = Path(__file__).resolve().parent.parent
MODULES = ["director_briefing", "decisions", "my_updates", "impact_tracker", "executive_dashboard", "finance", "recruitment", "meetings", "administration", "data_intake", "assistant",
           "reporting", "automation_center", "audit_trail", "settings_admin", "about"]

HARNESS = """
import os, sys
sys.path.insert(0, {root!r})
os.environ["DATABASE_URL_DEMO"] = {demo_url!r}
os.environ["DATABASE_URL_FACTUAL"] = {fact_url!r}
import streamlit as st
from modules import shell, ui, {mod}
st.session_state.setdefault("mode", {mode!r})
st.session_state.setdefault("role", {role!r})
ui.load_css()
shell.sidebar_controls()
st.session_state["_ctx"] = shell.build_context()
{mod}.render()
"""


@pytest.fixture(scope="module")
def urls(tmp_path_factory):
    d = tmp_path_factory.mktemp("apptest")
    return (f"sqlite:///{(d / 'demo.db').as_posix()}", f"sqlite:///{(d / 'factual.db').as_posix()}")


def _app(urls, mod, mode="demo", role="Director of Operations") -> AppTest:
    return AppTest.from_string(HARNESS.format(root=str(ROOT), demo_url=urls[0], fact_url=urls[1], mod=mod, mode=mode,
                                              role=role), default_timeout=120)


@pytest.mark.parametrize("mode, mod", list(itertools.product(["demo", "factual"], MODULES)))
def test_ac18_every_page_renders_for_director(urls, mode, mod):
    at = _app(urls, mod, mode).run()
    assert not at.exception, at.exception[0].message if at.exception else ""


@pytest.mark.parametrize("role", [r for r in ROLE_NAMES if r != "Director of Operations"])
def test_ac18_every_page_renders_for_every_role(urls, role):
    for mod in MODULES:
        at = _app(urls, mod, "demo", role).run()
        assert not at.exception, f"{role} / {mod}: {at.exception[0].message if at.exception else ''}"


def test_restricted_page_shows_access_message(urls):
    at = _app(urls, "finance", "demo", "Employee").run()
    assert any("Access restricted" in h.proto.body for h in at.html)


def test_run_automation_now_button_creates_outbox_entries(urls):
    at = _app(urls, "automation_center").run()
    at.button(key="au_run").click().run()
    assert not at.exception
    assert any("new notification" in s.value for s in at.success) or "pending" in at.tabs[0].label


def test_assistant_suggestion_button_answers(urls):
    at = _app(urls, "assistant").run()
    from services.assistant import SUGGESTED

    idx = SUGGESTED.index("Which action items are overdue?")
    at.button(key=f"as_s_{idx}").click().run()
    assert not at.exception
    assert any("overdue" in m.value.lower() for m in at.markdown)


def test_finance_form_rejects_invalid_and_accepts_valid(urls):
    at = _app(urls, "finance", "demo", "Finance Analyst").run()
    at.text_input(key="fin_add_vendor").set_value("")
    at.number_input(key="fin_add_amount").set_value(0.0)
    at.button(key="fin_add_submit").click().run()
    assert any("Not saved" in e.value for e in at.error)
    at.text_input(key="fin_add_vendor").set_value("Form Test Vendor")
    at.number_input(key="fin_add_amount").set_value(2500.0)
    at.text_input(key="fin_add_invoice").set_value("INV-FORM-1")
    at.selectbox(key="fin_add_approval").set_value("Approved")
    at.button(key="fin_add_submit").click().run()
    assert not at.exception
    assert any("Saved TXN-" in s_.value for s_ in at.success)


def test_ac19_app_entrypoint_starts(urls, monkeypatch):
    monkeypatch.setenv("DATABASE_URL_DEMO", urls[0])
    monkeypatch.setenv("DATABASE_URL_FACTUAL", urls[1])
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    assert not at.exception, at.exception[0].message if at.exception else ""
    assert any("Efficiency Engine" in h.proto.body for h in at.html)
