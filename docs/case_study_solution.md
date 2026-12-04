# Efficiency Engine — Case Study Solution Report

**Unified Operations Intelligence & Automation Platform** · *Less Administration. More Strategic Decisions.*

Prepared by Shrey Bhatt as a response to the Business Analyst candidate case study *The "Efficiency Engine" Project*.
Independent candidate-built proof of concept — not an official, approved or endorsed Cushman & Wakefield product.

Source labels used below: **CS-xx** = stated in the case study · **ASM** = assumption · **SIM** = synthetic demonstration data · **EXT-xx** = official documentation (see [`source_references.md`](source_references.md)).

---

## 1. Executive summary

See [`executive_summary.md`](executive_summary.md) (179 words; deliverable 3). In short: the #1 bottleneck is fragmented operational information with no standardized intake, which makes the Director the manual gatekeeper of routine information. Two 30-day recommendations: (1) standardize intake and documentation with named data owners; (2) pilot automated action-item tracking, exception-based reporting and a unified Operations Health Dashboard.

## 2. Problem definition

| Symptom | Fact |
|---|---|
| The Director spends 10 hours a week answering routine questions about billing, candidate pipelines and project statuses | CS-01 |
| The $15M budget is tracked via email | CS-02 |
| Three roles are open; candidate data sits in unlinked spreadsheets | CS-03 |
| Five status-update meetings a week because action items are not centrally tracked | CS-04 |
| 60% of administrative inquiries are about vendor setup, billing status and system access | CS-05 |

**Problem statement.** Operational status lives in emails, spreadsheets and people's heads. Anyone who needs it has to ask — usually the Director, or in a meeting. The case study's objective is a "standardized summary" system and a lightweight tracking model that remove the need for ad-hoc status meetings.

## 3. Root-cause analysis

```
Symptom: Director interrupted ~10 h/week; 5 status meetings/week; repeated admin questions
  Why? Status can only be obtained by asking someone.
    Why? Each workflow keeps its data in a different, unlinked place (email, spreadsheets, notes).
      Why? There is no standardized intake — no template, no required fields, no single register.
        Why? No named data owner per workflow, and no agreed definition of "status".
          → Root cause: fragmented information + no standardized intake + no ownership,
            so the Director becomes the integration layer ("information gatekeeper").
```

Consequences: decisions wait for information; the same question is answered many times; meetings collect status instead of making decisions; no reliable way to see what is late or who owns it; spend and hiring risk surface late.

## 4. Workflow triage and automation plan (deliverable 1)

Full plan: [`workflow_automation_plan.md`](workflow_automation_plan.md).

- **Selected workflow:** Meeting Hygiene & Action-Item Management — the most frequent pain (CS-04), lowest data sensitivity, highest reuse (finance approvals and hiring next steps are action items too), and the fastest to deliver with low-code Microsoft 365 tools.
- **Current state:** meeting → manual notes → email → Director chases → another meeting.
- **Future state:** structured update → captured items → owner + due date → validated central record → automated reminders → dashboard → weekly digest → exception-only escalation.
- **Implemented automation rules:** upcoming deadline, overdue, blocker escalation, missing owner/deadline, stale status, weekly unresolved digest, leadership decision queue — idempotent, logged and retried.
- **Low-code production path:** Microsoft Lists/SharePoint (register), Forms or Power Apps (update form), Power Automate scheduled flows (reminders; EXT-13), Teams Workflows (digest posting; Office 365 Connectors were retired in May 2026 — EXT-16), Microsoft Graph (EXT-14/15) for synchronization.
- **Gatekeeping reduction:** status becomes self-serve (dashboard + assistant), reminders go to owners, and only exceptions and decisions reach the Director.

Finance, Recruitment and Administrative Self-Service are integrated as **additional modules** on the same database so the dashboard answers questions across all areas. They are supporting modules; the detailed automation deliverable is the meeting workflow.

## 5. Application architecture

See [`architecture.md`](architecture.md). Data sources → standardized intake → validation → central SQL database → automation rules → KPI calculation and exception detection → dashboard → reports, notifications and decision support. SQLite for the demo; PostgreSQL for persistent multi-user use. Scheduling is done by an external scheduler calling `scripts/run_automations.py`.

## 6. Dashboard wireframe and KPIs (deliverable 2)

See [`dashboard_wireframe.md`](dashboard_wireframe.md).

| KPI | Formula | Leadership question it answers |
|---|---|---|
| Budget Utilization | Approved actual expenditure ÷ approved budget × 100 (fiscal YTD) | Where are we against the $15M, and is it on plan? |
| Hiring Exception Rate | Open requisitions with an overdue or missing next action ÷ open requisitions × 100 | Which roles are stuck, and who owns the next step? |
| On-Time Completion Rate | Items due in the period completed by their deadline ÷ items due in the period × 100 | Are commitments from meetings being kept? |

## 7. Decision Hygiene

Decision Hygiene means decisions are made from current, sourced and complete information, at the right level. The three KPIs provide financial visibility, recruitment accountability and execution reliability. Each is traceable to its records and SQL, shows N/A instead of guessing, is paired with an exception list, and sits next to a data-quality panel so stale or incomplete data is visible before it misleads a decision. The leadership queue keeps only items that need the Director.

## 8. What the prototype demonstrates

| Capability | Where |
|---|---|
| Exception-based executive dashboard with KPI lineage | Executive Command Center |
| Separate actual / commitment / forecast records, duplicate-invoice and limit checks | Finance & Budget Intelligence |
| Linked requisitions, candidates and stage history; no automated ranking or hiring decisions | Recruitment Intelligence |
| End-to-end meeting workflow, notes extraction with human approval, decision log | Meeting & Action-Item Automation |
| Searchable knowledge center; tracked requests with owner, status and history | Administrative Self-Service |
| Templates, mapping, validation report, preview, approval, all-or-nothing import | Unified Data Intake Center |
| Deterministic Q&A with sources and role checks | Intelligent Operations Assistant |
| PDF / Excel / CSV / Markdown reports; ROI projections; 30-day roadmap | Executive Reporting |
| Rule catalogue, Run Automation Now, outbox, run log | Automation & Workflow Center |
| Four-category source registry, audit log, record provenance | Data Sources & Audit Trail |

Two data modes keep facts and simulation apart: **Case-study facts only** shows Budget Utilization and On-Time Completion as N/A (actuals and action items were not supplied) and flags all three open requisitions because no next actions were recorded. **Demonstration data** fills every workflow with labelled synthetic records.

## 9. Security and data governance

See [`security_and_privacy.md`](security_and_privacy.md). Highlights: role scopes enforced in pages and in the data-access layer; parameterized SQL; audit log on every write; secrets outside the repository; anonymized candidate IDs; no case-study PDF or real data in the public repository; demonstration and production separated; external delivery and integrations disabled until approved. Roles are simulated in the demo — production requires SSO.

## 10. Business impact scenarios (projections)

Interactive in *Executive Reporting → Business impact*. Baselines: 10 Director hours/week (CS-01) and 5 status meetings/week (CS-04). Everything else is an adjustable assumption (hourly costs, meetings replaced, attendees, costs).

| Scenario | Reduction in status checking | Meetings replaced | Hours recovered / year | Capacity value / year | First-year ROI | Payback |
|---|---|---|---|---|---|---|
| Conservative | 30% | 2 × 30 min, 5 attendees | ≈ 322 | ≈ $25.3K | ≈ 10% | ≈ 10.4 months |
| Moderate | 50% | 3 × 45 min, 6 attendees | ≈ 748 | ≈ $53.8K | ≈ 183% | ≈ 3.1 months |
| Optimistic | 70% | 4 × 45 min, 7 attendees | ≈ 1,150 | ≈ $81.0K | ≈ 406% | ≈ 1.6 months |

Assumptions: 46 working weeks; Director $110/h and team $55/h fully loaded (illustrative); software $3K/year; implementation $10–15K; maintenance $3–5K/year. The Director's own seat in replaced meetings is removed so the same hour is not counted twice. Recovered time is **capacity, not guaranteed cash savings**, and no savings are claimed before a measured pilot.

## 11. Thirty-day implementation roadmap

See [`implementation_roadmap.md`](implementation_roadmap.md). Week 1 discovery and standardization (workflows, data owners, templates, KPI definitions, security, baselines) → Week 2 system development → Week 3 automation and controlled pilot → Week 4 training, SOPs, measurement against baseline and the meeting-cadence decision. Approvals needed before production are listed there.

## 12. Limitations

- Case-study facts are not independently verified; no internal records, procedures or systems were supplied.
- Roles are simulated; there is no SSO in this proof of concept.
- Notifications are written to a local outbox; no external delivery is configured.
- Scheduling requires an external scheduler; Streamlit does not provide one.
- Hosted SQLite is not durable; use PostgreSQL for persistence.
- All benefits are projections until measured.

## 13. Official references

See [`source_references.md`](source_references.md) for the full registry with access dates. Technical documentation consulted includes Streamlit (testing, navigation, secrets, Community Cloud), GitHub Actions (Python), SQLite (appropriate uses), PostgreSQL (backup and restore), Python (`sqlite3` placeholders, `venv`), pandas (`read_sql` parameters), Plotly (funnel charts), SQLAlchemy (unified tutorial), Microsoft Learn (Power Automate scheduled flows, Microsoft Graph, SharePoint list resource, Teams webhooks and Workflows), ReportLab and openpyxl.
