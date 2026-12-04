"""Module 12 — About the Project (scope, traceability, limitations)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from modules import ui
from modules.shell import context
from services import config

TRACE = [
    ("D1", "Workflow Triage & Automation Plan — one workflow, low-code tools, reduced gatekeeping",
     "Meeting & Action-Item Automation (primary workflow); Automation & Workflow Center", "docs/workflow_automation_plan.md"),
    ("D2", "Status-Free Operations Health Dashboard — wireframe, top 3 KPIs, why these three",
     "Executive Command Center (KPI cards, lineage, Decision Hygiene panel)", "docs/dashboard_wireframe.md"),
    ("D3", "Executive summary ≤ 200 words — #1 bottleneck + two 30-day recommendations",
     "Executive Reporting → Case-study executive summary", "docs/executive_summary.md"),
    ("F1", "Budget tracked by email ($15M)", "Finance & Budget Intelligence; Data Intake (financial records)", "CS-02"),
    ("F2", "Three open roles; candidate data in unlinked spreadsheets", "Recruitment Intelligence", "CS-03"),
    ("F3", "Five status meetings per week; action items not centrally tracked", "Meeting & Action-Item Automation", "CS-04"),
    ("F4", "60% of admin inquiries: vendor setup, billing status, system access", "Administrative Self-Service", "CS-05"),
    ("F5", "Director spends 10 h/week answering routine questions",
     "Operations Assistant; Executive Reporting (ROI uses it as a baseline)", "CS-01"),
]


def render() -> None:
    ctx = context()
    ui.page_header("About the Project", f"{config.APP_NAME} — {config.SUBTITLE}", ctx)
    st.html(f"<div class='ee-banner'><b>Independent proof of concept.</b> {config.DISCLAIMER} Built by {config.AUTHOR} "
            "as a candidate response to a Business Analyst case study.</div>")
    st.markdown(f"""
**Objective.** Turn fragmented operational information into one reliable, self-service system so the Director of
Operations spends less time collecting routine updates and more time making decisions — *{config.TAGLINE}*

**Primary automated workflow.** The case study asks for one workflow to be automated in detail. This build selects
**Meeting Hygiene & Action-Item Management** and implements it end to end (capture → owners and deadlines →
validation → reminders → dashboard → weekly digest → exception-only escalation). Finance, Recruitment and
Administrative Support are integrated as additional modules on the same database so the dashboard can answer
questions across all four areas — they are supporting modules, not the primary deliverable.

**How to read the data.** Use the sidebar to switch between **Demonstration data** (synthetic records labelled
"{config.DEMO_LABEL}") and **Case-study facts only** (nothing beyond what the case study states).
""")
    st.markdown("#### Requirement traceability")
    st.dataframe(pd.DataFrame(TRACE, columns=["id", "case-study requirement or fact", "where it is addressed", "reference"]),
                 hide_index=True, key="ab_trace")
    st.markdown("#### Case-study facts used")
    st.dataframe(pd.DataFrame(config.CASE_FACTS)[["source_id", "fact", "location"]], hide_index=True, key="ab_facts")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("""#### Technology
- Python · Streamlit · SQLAlchemy Core · SQLite (demo) / PostgreSQL (production option)
- pandas · Plotly · openpyxl · ReportLab · pytest · GitHub Actions (CI)
- Proposed enterprise integration: Power Automate, SharePoint Lists, Teams Workflows, Microsoft Graph
""")
    with c2:
        st.markdown("""#### Known limitations
- Roles are simulated — no SSO in this proof of concept.
- Notifications go to a local outbox; no email or Teams delivery is configured.
- Scheduling requires an external scheduler; none runs inside Streamlit.
- SQLite on a hosted demo is not durable storage; use PostgreSQL for persistence.
- No official internal procedures were supplied; self-service templates are proposals.
- Benefits are projections until measured in a pilot.
""")
    st.caption("Source code, documentation and tests: see the repository README.")
