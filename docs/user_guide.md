# User Guide

A plain-language guide to using the Efficiency Engine day to day. (In this demo you choose your role in the sidebar; in a real deployment it would come from your company login.)

## For the Director of Operations — 60 seconds each morning

1. The app opens on the **Director Briefing**. Read the headline sentence, the three KPI cards (arrow = change since yesterday, line = last 14 days) and the top three priorities.
2. Skim **Since yesterday** and **Next 3 days**. That replaces most status questions.
3. Open the **Decision Center** to act: **Acknowledge** (seen), **Assign** (to a named owner), **Defer** (to a date, with a reason), **Resolve** (with how it was handled) or **Reopen**. Everything is logged under **History**, and automated reminders stop for resolved items and for deferred items until their date.
4. **Finance → Forecast & scenarios** shows where year-end spend is heading under three transparent methods; move the scenario slider to test ±30% future spend.
5. **Meetings → Meeting necessity** shows which recurring status meetings could become asynchronous updates; **Pre-meeting brief** gives an exceptions-only agenda and can request updates from owners who haven't reported.
6. Once a week, log your routine status-checking hours in the **Automation Impact Tracker** so the time saved is measured, not assumed.

### The full dashboard (when you want detail)

1. Open **Executive Command Center**.
2. Read the strip at the top: critical exceptions, decisions waiting for you, overdue tasks.
3. Check the **three KPI cards**:
   - *Budget Utilization* — how much of the budget is spent, and whether that is on plan.
   - *Hiring Exception Rate* — how many open roles have no dated next step.
   - *On-Time Completion Rate* — whether commitments are being kept.
   Click **View source / calculation** on any card to see exactly which records produced the number.
4. Work through **Leadership decisions required** — this list contains only things that need you.
5. Want a printed or emailed summary? **Executive Reporting** → choose a report → **PDF** or **Excel**.
6. Have a quick question? Ask the **Intelligent Operations Assistant** (e.g. "What changed this week?").

You no longer need to ask people for status — if something is missing or late, it shows up here.

## For team members with action items

**Quickest:** open **My Action Items**, pick your name (in a real deployment this comes from your login), choose the item and tap *On track*, *At risk*, *Blocked* (say what's blocking you) or *Done*. Tick "I need a leadership decision" only when you do. That post is your status update — no meeting needed. You can only update items you own.

Coordinators can also use **Meeting & Action-Item Automation → Update progress**:

1. Open **Meeting & Action-Item Automation → Update progress**.
2. Pick your task, change the status, and add a blocker if you are stuck. Saving with no changes records "confirmed on track" — that *is* your status update; no meeting needed.
3. Mark **Requires leadership input** only when you need a decision.
4. You'll receive reminders before a due date, when something is overdue or when an update is stale (in the demo these go to the outbox).

## For meeting organizers

1. **New meeting**: record the objective, notes and any decision.
2. **Extract from notes**: paste notes, click **Extract proposed items**, edit the grid, untick anything wrong, then **Save approved items**. Nothing is saved without your approval.
3. **Decision log**: search past decisions or add one that is waiting for the Director.
4. Keep live meetings for discussion and decisions; status is covered by the weekly digest.

## For Finance

- **Finance & Budget Intelligence → Add record**: choose *Actual*, *Commitment* or *Forecast*. Actuals need a vendor and invoice reference. Only approved actuals count towards utilization.
- **Edit record** to approve, correct or complete an entry. Every change is logged.
- **Outstanding invoices** and **Exceptions** show duplicates, overdue approvals and items above the authorized limit.
- Bulk-load records in the **Unified Data Intake Center**.

## For Recruitment

- **Requisitions**: add a role, set an owner and a dated next action; close it as *Filled* or *Closed*.
- **Add candidate** and **associate** them with a requisition. Use anonymized labels in shared environments.
- **Update candidate stage**: stage, next action and date, interview date, and whether a leadership decision is needed. Every stage change is kept in the history.
- The system never ranks candidates or makes hiring decisions.

## For any employee — Administrative Self-Service

1. **Check a status now**: type an invoice reference to see whether it is awaiting approval, approved or paid (status only — no amounts), or a vendor name to see whether it is set up.
1. **Knowledge center**: search for vendor setup, billing status or system access, and say whether the article answered your question.
2. Not answered? **Submit a request** using the matching form. You'll get a **tracking ID** like `ADM-20261204-021`.
3. **Track a request** with that ID to see the status, the owner, the next action and the history — no need to email anyone.
4. Use **Feedback** to report a missing or wrong answer.

## Loading data — Unified Data Intake Center

1. Choose the dataset and download the **blank template** (CSV or Excel).
2. Fill it in, then **upload** it. Columns are matched automatically; adjust the mapping if needed.
3. Review the **validation report** (row numbers match your spreadsheet), duplicates and the preview.
4. Tick the approval box and **Commit import**. If anything fails, nothing is written.
5. You can also type rows directly in the **Manual entry grid**.

## Automations — Operations Coordinator / Administrator

- **Automation & Workflow Center → Run Automation Now** evaluates every rule and fills the **notification outbox**. Running it again does not create duplicates.
- Acknowledge outbox items once they have been handled.
- For a real schedule, IT runs `scripts/run_automations.py` from an approved scheduler; the page then shows the last scheduled run.

## Data modes

- **Demonstration data** — realistic synthetic records so every feature can be tried. Clearly labelled; not real company information.
- **Case-study facts only** — only what the case study states. Things it did not state show as *N/A* or *unavailable*.
