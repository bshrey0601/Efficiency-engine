# Deliverable 1 — Workflow Triage & Automation Plan

> Independent candidate-built proof of concept. Facts are cited as CS-xx (see `source_references.md`); everything else is labelled as an assumption or proposal.

## 1. Triage: which workflow first?

The case study offers three manual processes. Each was assessed against the same criteria. Ratings are the analyst's judgement from the case-study facts, not measured data.

| Criterion | Billing / budgeting | Recruitment pipeline | **Meeting hygiene** |
|---|---|---|---|
| Frequency of the pain | Ad hoc questions; tracking via email (CS-02) | Three open roles (CS-03) | **5 status meetings every week (CS-04)** |
| Who it consumes | Director + Finance | Director + recruiters | **Director + every attendee** |
| Cross-workflow reach | Finance only | Recruitment only | **High — finance approvals and hiring next steps are themselves action items** |
| Data sensitivity (approval effort) | High (financial) | High (candidate data) | **Low** |
| Low-code feasibility in Microsoft 365 | Medium (needs ERP/finance data) | Medium (needs ATS/HR data) | **High (Lists + Power Automate + Teams)** |
| Time to visible value | Weeks | Weeks | **Days** |

**Decision: automate Meeting Hygiene & Action-Item Management end to end.** It is the most frequent, the least sensitive, and it creates the accountability layer (owner + due date + status) that the finance and recruitment workflows reuse. Finance, Recruitment and Administrative Support are built as *additional modules* on the same database so the dashboard covers all areas, but the detailed automation deliverable is the meeting workflow.

## 2. Current state (from the case study)

```
Meeting held → notes taken manually → action items sent by email → Director chases updates → another status meeting is booked
```

Root cause: action items are not centrally tracked (CS-04), so the only way to learn status is to ask — in a meeting or by interrupting the Director (CS-01).

## 3. Future state (implemented in the app: *Meeting & Action-Item Automation*)

```
Structured update or meeting notes submitted
  → action items captured (form, notes extraction with human approval, or bulk import)
  → owners and deadlines assigned (missing ones are flagged, not guessed)
  → validated and stored centrally (one table, full change history, audit log)
  → automated reminders (due soon, overdue, stale, blocked) to the owner — not the Director
  → dashboard updates automatically (On-Time Completion Rate KPI)
  → weekly unresolved-items digest generated
  → only exceptions (blocked, overdue, leadership-flagged, pending decisions) escalated to leadership
```

Meetings that need discussion or a decision are kept (e.g. a weekly decision review). Status-only meetings are what the asynchronous update replaces.

## 4. Automation rules (implemented)

| Rule | Trigger | Recipient | Replaces |
|---|---|---|---|
| ACT-UPCOMING | Open task due within *n* days (default 3) | Task owner | "Don't forget…" emails |
| ACT-OVERDUE | Open task past due date | Task owner (critical items also surface on the dashboard) | Director chasing updates |
| ACT-BLOCKED | Status = Blocked | Director if leadership-flagged, otherwise owner | Discovering blockers in the next meeting |
| ACT-MISSING | No owner or no due date | Operations Coordinator | Tasks that belong to no one |
| ACT-STALE | No update for *n* days (default 7) | Task owner | Round-robin "any updates?" |
| ACT-WEEKLY | Once per ISO week | Director | Status meetings |
| LEAD-QUEUE | Pending decisions, escalated tasks, hiring decisions, approvals above limit | Director | Ad-hoc escalation by email |

Properties: idempotent (deterministic dedupe key per rule / record / exception / episode date), isolated (one failing rule does not stop the others), retried on transient database errors, and fully logged (`automation_runs`). Thresholds are editable assumptions in Settings.

## 5. Low-code tools — proposed production path

The Streamlit app is the working prototype. For production inside a Microsoft 365 environment, the same design maps to approved low-code tools (none are connected in this proof of concept):

| Need | Proposed tool | How |
|---|---|---|
| Central action-item register | **Microsoft Lists / SharePoint list** | Columns mirror `action_items` (owner, due date, status, blocker, leadership flag) |
| Structured asynchronous update | **Microsoft Forms** or a **Power Apps** form | Owners update status in under a minute; no meeting |
| Reminders and digest | **Power Automate** scheduled cloud flow (Recurrence trigger) | Same rules as ACT-*; dedupe by writing the notification key back to the list |
| Team notifications | **Teams Workflows** ("When a Teams webhook request is received") | Office 365 Connectors were retired in May 2026, so Workflows is the supported route |
| Dashboard | This app on approved hosting, or Power BI if that is the firm standard | Reads the same list or database |
| Programmatic access | **Microsoft Graph** (SharePoint `list` resource) | Sync between Lists and the analytics database with least-privilege permissions |

## 6. How this reduces the Director's gatekeeping burden

1. **Status becomes self-serve.** Anyone can see who owns what and what is late on the dashboard or by asking the Operations Assistant — without asking the Director.
2. **Owners are reminded directly.** Reminders go to the accountable owner; the Director sees only exceptions.
3. **Meetings change purpose.** The weekly digest covers status; live time is spent on blocked items and decisions.
4. **Decisions are queued, not scattered.** The leadership queue lists every pending decision with its due date and source.
5. **The effect is measured, not assumed.** Baseline (10 h/week, 5 meetings/week) is compared with pilot measurements in Week 4.

## 7. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Owners do not update tasks | Stale-status reminder; 30-second update form; Director reviews only exceptions |
| Reminder fatigue | Dedupe keys, owner-first routing, weekly digest instead of many messages |
| Over-automation of judgement | Notes extraction only *proposes* items; humans approve; no automated hiring or financial decisions |
| Unapproved data flows | Local outbox by default; external delivery only with approved credentials and configuration |
