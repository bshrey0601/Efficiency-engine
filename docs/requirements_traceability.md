# Requirement Traceability Matrix and Assumptions

## Case-study requirements

| ID | Requirement (source) | Implementation | Verification |
|---|---|---|---|
| R1 | Pick one manual process (Billing, Recruitment or Meetings) and turn it into an automated, self-serve system (p.1, D1) | Meeting & Action-Item Automation; `docs/workflow_automation_plan.md` | `tests/test_meetings.py`, `tests/test_automation.py` |
| R2 | Name the low-code / automation tools (p.1, D1) | Workflow plan §5: Lists, Forms/Power Apps, Power Automate, Teams Workflows, Graph | Documentation review |
| R3 | Explain the reduced gatekeeping burden (p.1, D1) | Workflow plan §6; leadership queue; assistant | Documentation review; demo |
| R4 | Wireframe/schematic of an Operations Health Dashboard (p.2, D2) | `docs/dashboard_wireframe.md`; Executive Command Center | Page tests (AC18) |
| R5 | Top 3 KPIs for health without asking for updates (p.2, D2) | Budget Utilization, Hiring Exception Rate, On-Time Completion Rate | `tests/test_finance.py`, `test_recruitment.py`, `test_meetings.py`, `test_kpis.py` |
| R6 | Explain how the KPIs ensure Decision Hygiene and reliability (p.2, D2) | Dashboard expander; wireframe doc; report §7 | Documentation review |
| R7 | Executive summary ≤ 200 words with #1 bottleneck (p.2, D3) | `docs/executive_summary.md`; Executive Reporting tab | `test_case_study_executive_summary_is_within_200_words` |
| R8 | Two immediate 30-day recommendations on documentation / intake (p.2, D3) | Same; exactly two recommendations | Same test |
| R9 | Standardized summary system replacing manual interruptions (p.1, Problem) | Executive Reporting (7 report types), weekly digest, assistant | `test_ac11`, `test_ac12` |
| R10 | Lightweight tracking model eliminating ad-hoc status meetings (p.1, Objective) | Central action-item register, async check-ins, ACT-WEEKLY | `test_ac7`, `test_ac8` |

## Case-study facts → modules

| Fact | Module | How the gap is closed |
|---|---|---|
| CS-01 10 h/week of routine questions | Assistant, dashboard, reporting | Self-serve answers; ROI baseline |
| CS-02 $15M tracked by email | Finance | Structured records; utilization vs. plan; exception rules |
| CS-03 3 roles, unlinked candidate spreadsheets | Recruitment | Linked requisition ↔ candidate ↔ stage history |
| CS-04 5 status meetings/week | Meetings (primary workflow) | Central register, reminders, digest |
| CS-05 60% of inquiries in three topics | Administrative Self-Service | Knowledge center + standardized tracked requests |

## Master-prompt acceptance criteria → tests

| # | Criterion | Test |
|---|---|---|
| 1 | Adding an authorized expense updates budget utilization | `test_finance.py::test_ac1_*` |
| 2 | Invalid financial records are rejected | `test_finance.py::test_ac2_*` (7 cases) |
| 3 | Duplicate invoices generate an exception | `test_finance.py::test_ac3_*` |
| 4 | Updating a recruitment stage updates the dashboard | `test_recruitment.py::test_ac4_*` |
| 5 | Closing a requisition updates the open-role count | `test_recruitment.py::test_ac5_*` |
| 6 | An overdue action item generates an exception | `test_meetings.py::test_ac6_*` |
| 7 | Completing a task updates the KPI | `test_meetings.py::test_ac7_*` |
| 8 | Running automation creates notification records | `test_automation.py::test_ac8_*` |
| 9 | Repeated runs create no duplicate notifications | `test_automation.py::test_ac9_*`, CLI test |
| 10 | Invalid uploads produce useful validation errors | `test_data_validation.py::test_ac10_*` |
| 11 | Executive summaries reflect the latest records | `test_kpis.py::test_ac11_*` |
| 12 | PDF and Excel exports contain correct information | `test_kpis.py::test_ac12_*` |
| 13 | KPIs are traceable to underlying records | `test_finance.py::test_ac13_*`, `test_kpis.py::test_ac13_*` |
| 14 | Restarts preserve data with persistent storage | `test_kpis.py::test_ac14_*` (SQLite file; PostgreSQL not tested here) |
| 15 | Unauthorized users cannot access restricted records | `test_kpis.py::test_ac15_*`, `test_recruitment.py` scope test |
| 16 | Missing information shows as unavailable | `test_kpis.py::test_ac16_*` |
| 17 | Demo data is distinguished from verified information | `test_kpis.py::test_ac17_*` |
| 18 | Every implemented page and button works | `test_app_pages.py` (16 pages × 6 roles, both modes, button/form interactions); `test_upgrades.py` (Director-experience features) |
| 19 | The app starts using the documented instructions | `test_app_pages.py::test_ac19_*` |
| 20 | Sensitive information is excluded from the public repository | `test_repository_hygiene.py` |

## Assumptions

| # | Assumption | Reason | Effect if wrong |
|---|---|---|---|
| A1 | Budget is an annual, group-level budget for the current calendar fiscal year | Period not stated (CS-02) | Change `fiscal_year_start_month`; KPI period shifts |
| A2 | The three named candidates are not mapped to specific roles | Mapping not supplied (CS-03) | Link them in Recruitment once known |
| A3 | "Status meetings" are status-only and replaceable; decision meetings stay | Case study cites lack of tracking as the cause (CS-04) | Fewer meetings replaced; ROI lower |
| A4 | The Director's 10 h may already include status-meeting time | Not stated (CS-01) | Toggle in ROI calculator avoids double counting either way |
| A5 | Thresholds (limits, reminder windows, KPI bands) are illustrative | No policy supplied | Edit in Settings |
| A6 | No internal SOPs exist in usable form | None supplied (CS-05) | Replace proposed templates with approved SOPs |
| A7 | Microsoft 365 is the enterprise platform for low-code integration | Named in the master prompt as the proposed integration stack | Equivalent tools would be substituted |
