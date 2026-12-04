# Presentation — Six Slides

Speaker-ready outline. Each slide lists the on-screen content and what to say. Visuals refer to the live app (synthetic demonstration data, clearly labelled).

---

## Slide 1 — The Business Problem

**On screen**
- Director spends **10 hours/week** answering routine questions (CS-01)
- **$15M** budget tracked by email (CS-02)
- **3 open roles**; candidate data in unlinked spreadsheets (CS-03)
- **5 status meetings/week**; action items not tracked (CS-04)
- **60%** of admin inquiries: vendor setup, billing status, system access (CS-05)

**Say:** "Each of these looks like a separate problem. They are one problem showing up in four places."

---

## Slide 2 — Root Cause and Operational Impact

**On screen**
- Root cause: **fragmented information + no standardized intake + no data ownership**
- Result: the Director is the department's **manual information gatekeeper**
- Impact: decisions wait for information · the same question is answered many times · meetings collect status instead of making decisions · late spend and hiring risks surface late

**Say:** "Status can only be obtained by asking someone — so everyone asks the Director."

---

## Slide 3 — The Efficiency Engine Solution

**On screen**
- One central record per workflow → validation → automation rules → KPIs → exceptions only
- **Primary automated workflow: Meeting Hygiene & Action Items** (most frequent, least sensitive, reused by finance and hiring)
- Supporting modules: Finance · Recruitment · Administrative Self-Service · Data Intake · Assistant · Reporting
- Three KPIs: **Budget Utilization · Hiring Exception Rate · On-Time Completion Rate**

**Say:** "Every number is traceable to its records, and missing data shows as N/A — never guessed."

---

## Slide 4 — Live Application and Dashboard

**Demo (2 minutes — see `demo_script.md`)**
1. Executive Command Center: KPI cards → *View source / calculation*
2. Leadership decisions required
3. Switch to *Case-study facts only* → N/A where data wasn't supplied
4. Update an action item → KPI recalculates

---

## Slide 5 — Automation and Strategic Value

**On screen**
- Reminders go to **owners**; only exceptions reach leadership
- Weekly unresolved digest replaces status meetings
- Idempotent, logged, retried — **Run Automation Now** twice → 0 duplicates
- Projection (moderate scenario, assumptions adjustable): ≈ **16 hours/week** of capacity across the Director and team — *to be measured in the pilot, not assumed*
- Production path: Microsoft Lists · Power Automate · Teams Workflows · Graph (after approval)

**Say:** "The goal is not fewer meetings for their own sake — it's that the Director's time goes to decisions."

---

## Slide 6 — Thirty-Day Implementation Roadmap

| Week | Focus | Milestone |
|---|---|---|
| 1 | Discovery & standardization: workflows, data owners, templates, KPI definitions, security, baselines | Templates and KPI definitions signed off |
| 2 | Build: database, meeting workflow, finance and recruitment visibility, dashboard | Dashboard v1 in test |
| 3 | Automate & pilot: reminders, notification tests, source validation, user testing | UAT sign-off |
| 4 | Adopt & evaluate: training, SOPs, measure status-checking time vs. 10 h baseline, decide meeting cadence | Go/no-go recommendation |

**Ask:** approval to start Week 1 and named data owners for each workflow.
