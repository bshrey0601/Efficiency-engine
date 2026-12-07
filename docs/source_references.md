# Source References

Every fact, record and KPI in the application references one of four source categories. The same registry is browsable in the app (Data Sources & Audit Trail).

## A. Case-study facts

Document: *Business Analyst Candidate Case Study: The "Efficiency Engine" Project* — Portfolio Advisory Group (Director of Operations), 2 pages, undated. The PDF itself is **not** stored in this repository. Facts are treated as stated by the case study, not as independently verified corporate statistics.

| ID | Fact | Location |
|---|---|---|
| CS-01 | The Director of Operations spends 10 hours per week answering routine questions about billing, candidate pipelines and project statuses. | Page 1 — Part 1, 'The Problem' |
| CS-02 | The current budget is $15 million; tracking is done via email. | Page 1 — Data Provided, 'Billing/Budgeting' |
| CS-03 | Three roles are open. Candidate data for three named candidates is stored in unlinked spreadsheets. | Page 1 — Data Provided, 'Recruitment Pipeline' |
| CS-04 | The team holds 5 status-update meetings per week because action items are not centrally tracked. | Page 1 — Data Provided, 'Meeting Hygiene' |
| CS-05 | 60% of administrative inquiries concern vendor setup, billing status and system access. | Page 1 — Data Provided, 'Repetitive Tasks' |
| CS-06 | Deliverables: (1) Workflow Triage & Automation Plan, (2) 'Status-Free' Operations Health Dashboard with top 3 KPIs and justification, (3) executive summary of max 200 words with the #1 bottleneck and two 30-day recommendations. | Pages 1–2 — Candidate Deliverables |

Candidate names given in the case study are replaced by anonymized IDs `CS-CAND-1..3` in this public repository.

## B. Verified internal records

None were supplied. Records entered through the app are registered as `MAN-ENTRY` and imports as `IMP-nnnn` (category *internal record*, status *pending verification*) with file name, user and time.

## C. Official external sources (opened and checked on December 04, 2026)

Used only for technical and platform documentation — never as evidence for private budgets, candidates or internal performance.

| ID | Title | URL |
|---|---|---|
| EXT-01 | Streamlit's native app testing framework (AppTest) | https://docs.streamlit.io/develop/concepts/app-testing |
| EXT-02 | st.navigation — Streamlit Docs | https://docs.streamlit.io/develop/api-reference/navigation/st.navigation |
| EXT-03 | Secrets management — Streamlit Docs | https://docs.streamlit.io/develop/concepts/connections/secrets-management |
| EXT-04 | Prep and deploy your app on Community Cloud — Streamlit Docs | https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app |
| EXT-05 | Building and testing Python — GitHub Docs | https://docs.github.com/en/actions/tutorials/build-and-test-code/python |
| EXT-06 | Appropriate Uses For SQLite — sqlite.org | https://www.sqlite.org/whentouse.html |
| EXT-07 | PostgreSQL Documentation — Backup and Restore | https://www.postgresql.org/docs/current/backup.html |
| EXT-08 | sqlite3 — How to use placeholders to bind values in SQL queries (Python docs) | https://docs.python.org/3/library/sqlite3.html |
| EXT-09 | venv — Creation of virtual environments (Python docs) | https://docs.python.org/3/library/venv.html |
| EXT-10 | pandas.read_sql — parameterized queries via params | https://pandas.pydata.org/docs/reference/api/pandas.read_sql.html |
| EXT-11 | Funnel chart in Python — Plotly | https://plotly.com/python/funnel-charts/ |
| EXT-12 | SQLAlchemy Unified Tutorial (2.x) | https://docs.sqlalchemy.org/en/20/tutorial/index.html |
| EXT-13 | Run a cloud flow on a schedule — Power Automate (Microsoft Learn) | https://learn.microsoft.com/en-us/power-automate/run-scheduled-tasks |
| EXT-14 | Microsoft Graph overview (Microsoft Learn) | https://learn.microsoft.com/en-us/graph/overview |
| EXT-15 | List resource type (SharePoint lists) — Microsoft Graph v1.0 | https://learn.microsoft.com/en-us/graph/api/resources/list |
| EXT-16 | Webhooks and connectors — Microsoft Teams (Workflows; Office 365 Connectors retired) | https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/what-are-webhooks-and-connectors |
| EXT-17 | ReportLab User Guide — Introduction | https://docs.reportlab.com/reportlab/userguide/ch1_intro/ |
| EXT-18 | openpyxl documentation | https://openpyxl.readthedocs.io/en/stable/ |

## D. Simulated data and assumptions

- **SIM-01** — synthetic demonstration data (`database/seed_demo_data.py`, random seed 42, dated relative to the seeding date). Label: *Illustrative demonstration data — not actual Cushman & Wakefield operational information.*
- **ASM-01** — demonstration thresholds, calendar fiscal year and KPI status bands (editable in Settings).
- **KB-TPL** — proposed knowledge-center templates. No internal procedures were supplied.

### Assumptions register

| Assumption | Why | Where to change |
|---|---|---|
| `finance.single_txn_limit` = 250000 | Single transaction amount above which approval escalation is required (USD). | Settings & Administration |
| `finance.pending_approval_days` = 5 | Days a pending approval may wait before it is flagged as overdue. | Settings & Administration |
| `finance.plan_tolerance_pct` = 5 | Allowed % by which actual spend may exceed the time-phased plan before an exception. | Settings & Administration |
| `recruitment.stale_days` = 10 | Days without an update before a requisition or candidate is treated as stale. | Settings & Administration |
| `recruitment.decision_window_days` = 3 | Days before a decision deadline at which leadership is alerted. | Settings & Administration |
| `recruitment.interview_window_days` = 7 | Look-ahead window for upcoming interviews. | Settings & Administration |
| `actions.upcoming_days` = 3 | Days before a due date at which an owner reminder is prepared. | Settings & Administration |
| `actions.stale_days` = 7 | Days without a status update before an open task is treated as stale. | Settings & Administration |
| `fiscal_year_start_month` = 1 | First month of the fiscal year. The case study does not state the fiscal calendar. | Settings & Administration |
| `director.display_name` =  | Optional name used in the briefing greeting. Leave blank for shared or public deployments. | Settings & Administration |
| `routing.Vendor Setup` = Vendor Management (process owner to be confirmed) | Default owner for vendor setup requests. | Settings & Administration |
| `routing.Billing Status` = Finance Operations (process owner to be confirmed) | Default owner for billing status requests. | Settings & Administration |
| `routing.System Access` = IT Service Desk (process owner to be confirmed) | Default owner for system access requests. | Settings & Administration |
| `routing.Other` = Operations Coordinator (process owner to be confirmed) | Default owner for other requests. | Settings & Administration |
| Calendar fiscal year | Fiscal period not stated in the case study | `fiscal_year_start_month` |
| KPI status bands: on-time ≥ 90% on track, ≥ 75% needs attention; hiring exceptions 0% on track, ≤ 34% needs attention | Demonstration only | `services/kpi_engine.py` |
| ROI hourly costs, software, implementation and maintenance costs | Illustrative; adjustable in the app | Executive Reporting → ROI |

## Automation rules

| Rule | Name | Trigger |
|---|---|---|
| FIN-DUP | Duplicate invoice check | Same vendor and invoice reference on more than one record |
| FIN-LIMIT | Authorized limit check | Single transaction amount > finance.single_txn_limit |
| FIN-PHASE | Spend vs. time-phased plan | Approved actual spend to date > plan to date × (1 + tolerance) |
| FIN-APPROVAL | Overdue approvals | Approval pending longer than finance.pending_approval_days |
| FIN-DQ | Financial data quality | Missing vendor, invoice reference or owner on an actual expense |
| REC-FOLLOWUP | Candidate follow-up check | Next action missing or past due |
| REC-DECISION | Pending hiring decisions | Decision required and deadline within recruitment.decision_window_days |
| REC-INTERVIEW | Upcoming interviews | Interview within recruitment.interview_window_days |
| REC-STALE | Requisition hygiene | No update in recruitment.stale_days or no recruitment owner |
| ACT-UPCOMING | Upcoming deadline reminder | Open task due within actions.upcoming_days |
| ACT-OVERDUE | Overdue task notification | Open task past its due date |
| ACT-BLOCKED | Blocker escalation | Task status = Blocked |
| ACT-MISSING | Missing owner / deadline | Open task without owner or due date |
| ACT-STALE | Stale status reminder | No status update in actions.stale_days |
| ACT-WEEKLY | Weekly unresolved summary | Once per ISO week |
| LEAD-QUEUE | Leadership decision queue | Pending decisions, leadership-flagged tasks and hiring decisions |
| DQ-VALIDATE | Data-quality validation | Required fields missing in any operational table |
| RPT-WEEKLY | Weekly executive summary | Once per ISO week |
| RPT-DAILY | Director morning briefing | Once per business date |
| OPS-SNAPSHOT | Daily operations snapshot | Once per business date |
