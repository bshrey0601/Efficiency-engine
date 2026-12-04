# Deliverable 2 — "Status-Free" Operations Health Dashboard

The wireframe below is implemented as the **Executive Command Center** page. Screenshot: `docs/images/command_center.png` (synthetic demonstration data).

## Wireframe

*Values shown are example values from the synthetic demonstration data; they change as records change.*

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│ [logo] Efficiency Engine · Less Administration. More Strategic Decisions.  Date · Period │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ Data-mode banner: Demonstration data (labelled synthetic) | Case-study facts only        │
├────────────┬────────────┬────────────┬────────────┬────────────┬────────────────────────┤
│ 8 Critical │ 8 Decisions│ 20 Warnings│ 2 Overdue  │ 0 Outbox   │ 89% Data completeness  │
├────────────┴────────────┴─┬──────────┴────────────┴─┬──────────┴────────────────────────┤
│ BUDGET UTILIZATION        │ HIRING EXCEPTION RATE    │ ON-TIME COMPLETION RATE           │
│ 85.0%  ████████████▏│     │ 66.7%  ███████░░░        │ 87.5%  ████████▊░                  │
│ $12.75M of $15.00M        │ 2 of 3 open reqs flagged │ 21 of 24 due items on time        │
│ ● On track (vs plan)      │ ● Action required        │ ● Needs attention                 │
│ [View source/calculation] │ [View source/calc]       │ [View source/calculation]         │
├───────────────────────────┴──────────────┬───────────┴───────────────────────────────────┤
│ LEADERSHIP DECISIONS REQUIRED (8)        │ AUTOMATICALLY GENERATED INSIGHTS              │
│ ● Overdue  Approve $318.5K engagement    │ ● Budget: 85% used, 93% of year elapsed…      │
│ ● Hiring decision: CAND-005 · due Dec 05 │ ● Recruitment: 2 of 3 roles need next action  │
│ ● Pending: replace 3 status meetings…    │ ● Execution: 87.5% on time; 2 overdue…        │
├──────────────────────────────────────────┴───────────────────────────────────────────────┤
│ Tabs: Finance | Recruitment | Action items | Weekly trends | Data quality | Supporting   │
│  Finance: budget bullet (actual / commitments / uncommitted, plan-to-date marker),      │
│           cumulative actual vs plan line, top financial exceptions                       │
│  Recruitment: funnel by stage, open requisitions with exception flag                    │
│  Action items: status distribution, exceptions (overdue, blocked, stale, missing owner) │
│  Weekly trends: created vs completed vs overdue; what changed in the last 7 days        │
│  Data quality: completeness and freshness per dataset                                   │
│  Supporting measures (kept separate): status meetings vs baseline 5, admin top-3 share  │
└──────────────────────────────────────────────────────────────────────────────────────────┘
Sidebar: navigation · data mode · simulated role · reporting period · department · business date
```

## The three KPIs

| KPI | Formula | Why it was chosen |
|---|---|---|
| **Budget Utilization** | Approved actual expenditure (fiscal YTD) ÷ approved budget × 100 | Answers "where are we against the $15M?" (CS-02) without an email thread. Shown with the time-phased plan, because a high % late in the year can be exactly on plan. Commitments and forecasts are reported separately — no double counting. |
| **Hiring Exception Rate** | Open requisitions with an overdue or missing next action ÷ open requisitions × 100 | Turns "how is hiring going?" (CS-03) into a list of the specific roles that are stuck and who owns the next step. A requisition is an exception if its own next action, or any active candidate's next action, is missing or overdue. |
| **On-Time Completion Rate** | Action items due in the period and completed by their deadline ÷ items due in the period × 100 | Measures whether meeting commitments are kept (CS-04). If it is reliable, most status meetings are unnecessary. The period ends today, so items due later are not counted yet. |

N/A is shown whenever the denominator is zero or required data has not been supplied (for example, actual expenditure in case-study-facts mode).

## How the three KPIs ensure Decision Hygiene and operational reliability

*Decision Hygiene* = decisions made from current, sourced, complete information, at the right level.

- **Coverage.** Financial visibility, recruitment accountability and execution reliability — the three topics the Director is asked about (CS-01).
- **Traceability.** Every card has a *View source / calculation* panel: formula, numerator, denominator, parameterized SQL, the underlying records and their source IDs.
- **Honesty about gaps.** Missing data shows as N/A or as a flagged exception, never as an estimate.
- **Exception-based.** Each KPI is paired with the exception list behind it, so leadership acts on specific records rather than reviewing everything.
- **Reliability.** KPIs recalculate on every page load from stored records; a data-quality panel shows completeness and freshness, so a stale dataset is visible before it misleads a decision.

Status bands (e.g. on-time ≥ 90% "on track") and thresholds are demonstration assumptions (ASM-01), editable by an Administrator.
