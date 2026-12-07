# Efficiency Engine

**Unified Operations Intelligence & Automation Platform** — *Less Administration. More Strategic Decisions.*

A working Streamlit + SQL application built in response to the Business Analyst case study *The "Efficiency Engine" Project*. It turns budget tracking by email, unlinked candidate spreadsheets, untracked action items and repeated admin questions into one self-service system. With it, the Director of Operations reviews exceptions and decisions instead of collecting status.

> **Independent candidate-built proof of concept.** Not an official, approved or endorsed Cushman & Wakefield product. Demonstration records are labelled *"Illustrative demonstration data — not actual Cushman & Wakefield operational information."* The case-study PDF, real company data and the case-study candidate names are **not** in this repository.

**▶ Live tool:** https://efficiency-engine.streamlit.app · **Project page (GitHub Pages):** https://bshrey0601.github.io/Efficiency-engine/

![Director Briefing — the 60-second landing page (synthetic demonstration data)](docs/images/director_briefing.png)

## What it delivers

| Case-study deliverable | Where |
|---|---|
| **1. Workflow Triage & Automation Plan.** Meeting Hygiene & Action Items is automated end to end. | App: *Meeting & Action-Item Automation* + *Automation & Workflow Center* · [docs/workflow_automation_plan.md](docs/workflow_automation_plan.md) |
| **2. Status-Free Operations Health Dashboard** with 3 KPIs and the reasoning for choosing them | App: *Executive Command Center* · [docs/dashboard_wireframe.md](docs/dashboard_wireframe.md) |
| **3. Executive summary** (179 words; the #1 bottleneck and two 30-day recommendations) | App: *Executive Reporting* · [docs/executive_summary.md](docs/executive_summary.md) |

**New (December 2026): the Director experience.** A 60-second *Director Briefing* landing page, a *Decision Center* where leadership items are acknowledged, assigned, deferred or resolved (and automation stops chasing them), year-end budget *forecasts & scenarios*, *meeting-necessity* analysis with pre-meeting briefs and async update requests, owner check-ins in *My Action Items*, live invoice/vendor status lookups, and an *Automation Impact Tracker* that keeps measured results apart from projections. Review and rationale: [docs/critical_review.md](docs/critical_review.md) · [CHANGELOG.md](CHANGELOG.md)

Full report: [docs/case_study_solution.md](docs/case_study_solution.md) · Presentation outline: [docs/presentation.md](docs/presentation.md) · Demo script: [docs/demo_script.md](docs/demo_script.md) · User guide: [docs/user_guide.md](docs/user_guide.md)

**The three KPIs**
- **Budget Utilization** = approved actual expenditure ÷ approved budget, shown against the time-phased plan.
- **Hiring Exception Rate** = open requisitions with an overdue or missing next action ÷ open requisitions.
- **On-Time Completion Rate** = action items due in the period and completed by their deadline ÷ items due in the period.

Each one shows its formula, SQL, records and sources. If its data is missing, it shows **N/A** instead of a guess.

## The 16 pages, in five sections

- **Leadership:** Director Briefing · Executive Command Center · Decision Center
- **Operations:** Finance & Budget Intelligence (incl. Forecast & scenarios) · Recruitment Intelligence · Meeting & Action-Item Automation (incl. Meeting necessity, Pre-meeting brief) · My Action Items
- **Self-service:** Administrative Self-Service (incl. live status lookups) · Intelligent Operations Assistant
- **Data & automation:** Unified Data Intake Center · Automation & Workflow Center · Executive Reporting · Automation Impact Tracker
- **Governance:** Data Sources & Audit Trail · Settings & Administration · About the Project

Directors land on the Director Briefing; roles without leadership scope land on Administrative Self-Service.

**Demo data stays current.** Demonstration records are regenerated for each new business date so deadlines and KPIs stay realistic (the app says when this happens; set `EE_DEMO_ROLLING=false` to turn it off). Case-study-facts data is never regenerated.

**Two data modes** (sidebar):
- **Demonstration data**: synthetic, labelled records that exercise every workflow.
- **Case-study facts only**: just what the case study states. For example, Budget Utilization shows N/A because actual spend was not supplied.

**Six simulated roles** (Director, Finance Analyst, Recruitment Specialist, Operations Coordinator, Employee, Administrator) show role-based access. The checks run in the pages and again in the data-access layer. *Simulated role switching is not authentication.*

## Quick start

Requires Python 3.11+ (tested on 3.13).

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt      # add -r requirements-dev.txt to run tests

# 3–4. Initialize the databases and load synthetic demonstration data
python scripts/initialize_database.py --reset

# 5. Start the app  → http://localhost:8501
streamlit run app.py
```

The app also creates and seeds empty databases automatically on first start.

```bash
# 6. Run the automation rules (what an external scheduler would call)
python scripts/run_automations.py --mode demo

# 7. Run the tests
pip install -r requirements-dev.txt
pytest -q
```

Optional: `EE_AS_OF=2026-12-04` pins the business date for reproducible demos. See [.env.example](.env.example).

## Scheduling (Streamlit is not a scheduler)

`scripts/run_automations.py` is a standalone runner. Call it from cron, Windows Task Scheduler, a cloud scheduler or an approved Power Automate flow:

```cron
0 7 * * 1-5  cd /path/to/efficiency-engine && .venv/bin/python scripts/run_automations.py --mode demo >> logs/automation.log 2>&1
```

Runs are logged with `triggered_by = scheduler`. The app only reports a scheduler as active after it has recorded such a run. GitHub Actions runs the tests (CI); it is not used to schedule jobs on confidential data.

## Deploying

### Push to GitHub
```bash
git init -b main && git add . && git commit -m "Efficiency Engine"
git remote add origin https://github.com/<your-user>/efficiency-engine.git
git push -u origin main
```

### Sanitized demo on Streamlit Community Cloud
1. Sign in at share.streamlit.io with GitHub and choose **Create app**.
2. Select this repository, branch `main`, main file `app.py`. Dependencies come from `requirements.txt`.
3. **Secrets** (*App settings → Secrets*): none are needed for the SQLite demo. For persistence, paste the keys from [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example).
4. Deploy. Note: the app's local filesystem is not durable storage, so the SQLite demo data can reset when the app restarts. That is fine for a demo but not for real use.

### Project page on GitHub Pages
`site/` holds a static project page that embeds the live Streamlit app (`?embed=true`) and summarizes the case study.
`.github/workflows/pages.yml` publishes it on every change to `site/`.
1. **Settings → Pages → Build and deployment → Source: GitHub Actions.** Pages for a private repository needs a paid plan (e.g. GitHub Pro); on GitHub Free the repository must be public.
2. **Actions → Deploy project page → Run workflow** (or push a change to `site/`).
3. The Streamlit app must be **public** to appear inside the page. Streamlit Community Cloud does not support embedding private apps.

### Persistent production database
```bash
pip install -r requirements-postgres.txt
export DATABASE_URL_FACTUAL="postgresql+psycopg://USER:PASSWORD@HOST:5432/efficiency_engine"
python scripts/initialize_database.py --mode factual     # creates tables; loads reference data and the case-study facts only
```
For real deployment, use company-approved hosting, SSO, a managed database with backups, a security review and integration approvals. See [docs/security_and_privacy.md](docs/security_and_privacy.md).

## Repository layout

```
app.py                      Streamlit entry point (st.navigation, 16 pages in 5 sections)
modules/                    UI pages + shared components (no SQL in pages)
database/                   models.py (schema) · connection.py · queries.py (parameterized, role-checked) · seed_demo_data.py · schema.sql
services/                   kpi_engine · automation · notifications · validation · intake · report_generator · assistant
                            · authentication · source_tracking · roi · note_extraction · roadmap · config
                            · briefing · snapshots · decision_center · forecasting · meeting_insights · self_service · impact
scripts/                    initialize_database.py · run_automations.py · generate_docs.py
data/input_templates/       blank CSV templates per dataset
data/synthetic_demo/        example rows + a deliberately invalid file for the validation demo
site/                       static GitHub Pages project page that embeds the live app
docs/                       report, deliverables, architecture, data dictionary, security, roadmap, guides
tests/                      135 tests: the 20 acceptance criteria + the Director-experience upgrades
.github/workflows/ci.yml    CI: install, seed, pytest on Python 3.11 and 3.13
.github/workflows/pages.yml GitHub Pages deployment of site/
```

## Testing

`pytest -q` runs 135 tests: KPIs, validation, exports, idempotent automation, role restrictions, N/A handling, repository hygiene, the Decision Center lifecycle and reminder suppression, forecast math, meeting rules, owner-only check-ins, self-service lookups and deflection, impact bases, rolling demo data, and every page rendered for all six roles in both modes through Streamlit's `AppTest`. Results and limits are in [docs/test_results.md](docs/test_results.md). Traceability from requirements to tests is in [docs/requirements_traceability.md](docs/requirements_traceability.md).

## Technology

Python · Streamlit · SQLAlchemy Core · SQLite / PostgreSQL · pandas · Plotly · openpyxl · ReportLab · pytest · GitHub Actions. The proposed enterprise integration uses Microsoft Lists/SharePoint, Power Automate, Teams Workflows and Microsoft Graph. **None of these are connected in this proof of concept.**

## Limitations

The roles are simulated, notifications only go to a local outbox, and scheduling needs an external scheduler. Hosted SQLite is not durable. Self-service articles are proposed templates, because no official procedures were supplied. Business-impact figures are projections until a pilot measures them; the Impact Tracker labels each figure as measured, logged, projection or not measured. Forecasts are estimates with their formulas shown.

---
Built by **Shrey Bhatt** · MS Business Analytics (FinTech), Washington University in St. Louis, Olin Business School
