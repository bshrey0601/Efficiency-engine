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
    about, administration, assistant, audit_trail, automation_center, data_intake, executive_dashboard, finance,
    meetings, recruitment, reporting, settings_admin, shell, ui,
)

PAGES = [
    (executive_dashboard.render, "Executive Command Center", ":material/space_dashboard:", "command-center", True),
    (finance.render, "Finance & Budget Intelligence", ":material/account_balance:", "finance", False),
    (recruitment.render, "Recruitment Intelligence", ":material/groups:", "recruitment", False),
    (meetings.render, "Meeting & Action-Item Automation", ":material/task_alt:", "meetings", False),
    (administration.render, "Administrative Self-Service", ":material/support_agent:", "self-service", False),
    (data_intake.render, "Unified Data Intake Center", ":material/upload_file:", "data-intake", False),
    (assistant.render, "Intelligent Operations Assistant", ":material/forum:", "assistant", False),
    (reporting.render, "Executive Reporting", ":material/summarize:", "reporting", False),
    (automation_center.render, "Automation & Workflow Center", ":material/bolt:", "automation", False),
    (audit_trail.render, "Data Sources & Audit Trail", ":material/fact_check:", "audit-trail", False),
    (settings_admin.render, "Settings & Administration", ":material/settings:", "settings", False),
    (about.render, "About the Project", ":material/info:", "about", False),
]


def main() -> None:
    ui.load_css()
    st.logo(str(config.ASSETS_DIR / "logo.svg"), size="large")
    nav = st.navigation([st.Page(fn, title=title, icon=icon, url_path=path, default=default)
                         for fn, title, icon, path, default in PAGES])
    shell.sidebar_controls()
    st.session_state["_ctx"] = shell.build_context()
    shell.sidebar_footer(st.session_state["_ctx"])
    nav.run()


main()
