# Changelog

## 2026-12-07 — Director experience

Based on the review in [docs/critical_review.md](docs/critical_review.md).

### Added
- **Director Briefing** (new landing page for leadership roles): headline sentence, three KPI cards with change vs. yesterday and a 14-day sparkline, top-3 priorities, since-yesterday and next-3-days lists, blocked items, financial outlook. Measured at about a 60-second read. Downloadable as Markdown; rule `RPT-DAILY` writes it to the outbox once per business date.
- **Decision Center**: leadership items ranked by a published rule (severity + urgency + impact), each with what happened, why it matters, impact, owner, what to consider and decide-by date. Directors and Administrators can acknowledge, assign, defer (with a reason and date) or resolve (with a note); every action is kept in a history. Automated reminders stop for resolved items and for deferred items until their date. Resolving a pending decision records it in the decision log.
- **KPI history**: daily snapshots (`kpi_snapshots`); earlier days are back-filled from dated records and labelled *recomputed*. Rule `OPS-SNAPSHOT`.
- **Finance → Forecast & scenarios**: run-rate, plan and obligations-floor projections (plus forecast records when present) with formulas, assumptions and a ±30% scenario. Requires three complete months of approved actuals; otherwise says the projection is unavailable.
- **Meetings → Meeting necessity** (rule-based verdict per recurring meeting) and **Pre-meeting brief** (exceptions-only agenda, download, request async updates from owners without a recent update — once per owner per day).
- **My Action Items**: owners post On track / At risk / Blocked / Done updates on their own items only.
- **Self-Service → Check a status now**: invoice status and vendor setup lookups from live records (status only, no amounts); knowledge articles ask whether they answered the question. Deflection = answered and no request in the same category within 24 hours.
- **Automation Impact Tracker**: each metric labelled Measured, Logged, Projection or Not measured; weekly logging of the Director's status-checking hours.
- **Assistant**: answers "What should I focus on today?", "What changed since yesterday?", "What is falling behind?", "What is waiting for my approval?", "Which status meetings could be replaced?", "Which processes take the most admin time?", "How much time could this save?" (projections labelled).
- Grouped navigation in five sections; role-based landing page.
- 39 new tests (`tests/test_upgrades.py`); 135 tests in total.

### Changed
- **Demonstration data rolls forward**: regenerated for each new business date so deadlines and KPIs stay realistic; the app says when this happens. `EE_DEMO_ROLLING=false` turns it off. Case-study-facts data is never regenerated.
- Existing databases receive new automation rules and settings automatically on start (`upgrade_reference`).
- `update_action_item` now delegates to an internal `_update_action_item`; owner check-ins verify ownership before using it.

### Fixed
- Date columns named `*_until`, `first_seen` and `week_start` are now parsed as dates by the query layer.

### Not changed (on purpose)
- No KPI formula, validation rule or case-study figure was changed.
- Notification delivery and scheduling remain simulated; roles remain simulated (not authentication).
