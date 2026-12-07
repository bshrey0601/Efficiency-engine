"""Efficiency Engine — Unified Operations Intelligence & Automation Platform.

Run:  streamlit run app.py
Independent candidate-built proof of concept; not an official company product.
"""
from __future__ import annotations

import streamlit as st

from services import config

st.set_page_config(page_title=config.APP_NAME, page_icon=":material/insights:", layout="wide",
                   initial_sidebar_state="expanded",
                   menu_items={"About": f"{config.APP_NAME} — {config.SUBTITLE}. {config.DISCLAIMER}"})

from modules import (  # noqa: E402 - set_page_config must run first
    about, administration, assistant, audit_trail, automation_center, data_intake, decisions, director_briefing,
    executive_dashboard, finance, impact_tracker, meetings, my_updates, recruitment, reporting, settings_admin, shell,
    ui,
)
from modules import nav as page_nav  # noqa: E402
from services.authentication import can, Actor  # noqa: E402

# section → (key, render, title, icon, url path)
SECTIONS = {
    "Leadership": [
        ("briefing", director_briefing.render, "Director Briefing", ":material/wb_sunny:", "briefing"),
        ("command", executive_dashboard.render, "Executive Command Center", ":material/space_dashboard:", "command-center"),
        ("decisions", decisions.render, "Decision Center", ":material/gavel:", "decisions"),
    ],
    "Operations": [
        ("finance", finance.render, "Finance & Budget Intelligence", ":material/account_balance:", "finance"),
        ("recruitment", recruitment.render, "Recruitment Intelligence", ":material/groups:", "recruitment"),
        ("meetings", meetings.render, "Meeting & Action-Item Automation", ":material/task_alt:", "meetings"),
        ("my_updates", my_updates.render, "My Action Items", ":material/checklist:", "my-action-items"),
    ],
    "Self-service": [
        ("self_service", administration.render, "Administrative Self-Service", ":material/support_agent:", "self-service"),
        ("assistant", assistant.render, "Intelligent Operations Assistant", ":material/forum:", "assistant"),
    ],
    "Data & automation": [
        ("intake", data_intake.render, "Unified Data Intake Center", ":material/upload_file:", "data-intake"),
        ("automation", automation_center.render, "Automation & Workflow Center", ":material/bolt:", "automation"),
        ("reporting", reporting.render, "Executive Reporting", ":material/summarize:", "reporting"),
        ("impact", impact_tracker.render, "Automation Impact Tracker", ":material/monitoring:", "impact"),
    ],
    "Governance": [
        ("audit", audit_trail.render, "Data Sources & Audit Trail", ":material/fact_check:", "audit-trail"),
        ("settings", settings_admin.render, "Settings & Administration", ":material/settings:", "settings"),
        ("about", about.render, "About the Project", ":material/info:", "about"),
    ],
}


def main() -> None:
    ui.load_css()
    st.logo(str(config.ASSETS_DIR / "logo.svg"), size="large")
    role = st.session_state.get("role", "Director of Operations")
    landing = "briefing" if can(Actor(role, role), "executive") else "self_service"
    pages = {}
    for section, entries in SECTIONS.items():
        pages[section] = []
        for key, fn, title, icon, path in entries:
            page = st.Page(fn, title=title, icon=icon, url_path=path, default=key == landing)
            page_nav.PAGES[key] = page
            pages[section].append(page)
    nav = st.navigation(pages, expanded=True)
    shell.sidebar_controls()
    st.session_state["_ctx"] = shell.build_context()
    shell.sidebar_footer(st.session_state["_ctx"])
    nav.run()


main()
