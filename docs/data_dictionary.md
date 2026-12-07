# Data Dictionary

Generated from `database/models.py` by `scripts/generate_docs.py`.

## `action_item_history`

Field-level change history and asynchronous check-ins.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| history_id | INTEGER | no | PK |
| action_id | VARCHAR(20) | no | FK → action_items.action_id |
| field | VARCHAR(40) | no |  |
| old_value | TEXT | yes |  |
| new_value | TEXT | yes |  |
| changed_at | DATETIME | no |  |
| changed_by | VARCHAR(120) | yes |  |

## `action_items`

Central action-item register (owner, due date, status, blocker, leadership flag).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| action_id | VARCHAR(20) | no | PK |
| meeting_id | INTEGER | yes | FK → meetings.meeting_id |
| title | VARCHAR(300) | no |  |
| description | TEXT | yes |  |
| owner | VARCHAR(120) | yes |  |
| department_id | INTEGER | yes | FK → departments.department_id |
| priority | VARCHAR(10) | no |  |
| due_date | DATE | yes |  |
| status | VARCHAR(20) | no |  |
| blocker | TEXT | yes |  |
| completed_date | DATE | yes |  |
| requires_leadership | BOOLEAN | no |  |
| created_at | DATETIME | yes |  |
| last_update_at | DATETIME | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |

Checks: `status IN ('Not Started', 'In Progress', 'Blocked', 'Completed', 'Cancelled')`; `priority IN ('High', 'Medium', 'Low')`

Indexes: `ix_action_due`

## `administrative_request_history`

Resolution history per request.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| history_id | INTEGER | no | PK |
| request_id | VARCHAR(30) | no | FK → administrative_requests.request_id |
| status | VARCHAR(30) | no |  |
| note | TEXT | yes |  |
| changed_by | VARCHAR(120) | yes |  |
| changed_at | DATETIME | no |  |

## `administrative_requests`

Self-service requests with tracking ID, owner, status and next action.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| request_id | VARCHAR(30) | no | PK |
| category | VARCHAR(40) | no |  |
| title | VARCHAR(200) | no |  |
| details | TEXT | yes |  |
| requester | VARCHAR(120) | no |  |
| assigned_owner | VARCHAR(160) | yes |  |
| status | VARCHAR(30) | no |  |
| next_action | TEXT | yes |  |
| submitted_at | DATETIME | no |  |
| updated_at | DATETIME | yes |  |
| resolved_at | DATETIME | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |

## `application_settings`

Thresholds and routing (demonstration assumptions).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| key | VARCHAR(80) | no | PK |
| value | TEXT | yes |  |
| value_type | VARCHAR(10) | no |  |
| description | TEXT | yes |  |
| is_assumption | BOOLEAN | no |  |
| updated_at | DATETIME | yes |  |
| updated_by | VARCHAR(120) | yes |  |

## `audit_logs`

Who changed what and when.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| log_id | INTEGER | no | PK |
| logged_at | DATETIME | no |  |
| actor | VARCHAR(120) | yes |  |
| role | VARCHAR(60) | yes |  |
| action | VARCHAR(60) | no |  |
| entity_type | VARCHAR(60) | yes |  |
| entity_id | VARCHAR(60) | yes |  |
| details | TEXT | yes |  |

Indexes: `ix_audit_time`

## `automation_rules`

Rule catalogue (purpose, trigger, intended frequency).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| rule_id | VARCHAR(30) | no | PK |
| name | VARCHAR(120) | no |  |
| module | VARCHAR(40) | no |  |
| purpose | TEXT | yes |  |
| trigger_condition | TEXT | yes |  |
| frequency | VARCHAR(60) | yes |  |
| enabled | BOOLEAN | no |  |

## `automation_runs`

One row per rule per run: status, records, notifications, duplicates suppressed, errors, attempts.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| run_id | INTEGER | no | PK |
| run_group | VARCHAR(40) | no |  |
| rule_id | VARCHAR(30) | no | FK → automation_rules.rule_id |
| started_at | DATETIME | no |  |
| finished_at | DATETIME | yes |  |
| status | VARCHAR(20) | no |  |
| records_processed | INTEGER | no |  |
| notifications_created | INTEGER | no |  |
| duplicates_suppressed | INTEGER | no |  |
| error_message | TEXT | yes |  |
| triggered_by | VARCHAR(40) | no |  |
| attempts | INTEGER | no |  |

## `budget_plan_lines`

Time-phased (monthly) budget plan.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| line_id | INTEGER | no | PK |
| budget_id | INTEGER | no | FK → budgets.budget_id |
| period_month | DATE | no |  |
| planned_amount | NUMERIC(14, 2) | no |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |

Unique: (budget_id, period_month)

## `budgets`

Approved budget per fiscal year (group level).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| budget_id | INTEGER | no | PK |
| fiscal_year | INTEGER | no |  |
| department_id | INTEGER | yes | FK → departments.department_id |
| approved_amount | NUMERIC(14, 2) | no |  |
| period_start | DATE | no |  |
| period_end | DATE | no |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| notes | TEXT | yes |  |
| created_at | DATETIME | yes |  |

Checks: `approved_amount > 0`

## `candidate_applications`

Link between a candidate and a requisition, with stage and next action.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| application_id | INTEGER | no | PK |
| candidate_id | VARCHAR(20) | no | FK → candidates.candidate_id |
| req_id | VARCHAR(20) | no | FK → recruitment_requisitions.req_id |
| stage | VARCHAR(40) | no |  |
| status | VARCHAR(20) | no |  |
| recruitment_owner | VARCHAR(120) | yes |  |
| next_action | TEXT | yes |  |
| next_action_due | DATE | yes |  |
| interview_date | DATE | yes |  |
| decision_deadline | DATE | yes |  |
| decision_required | BOOLEAN | no |  |
| last_updated | DATETIME | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |

Checks: `status IN ('Active', 'Closed')`

Unique: (candidate_id, req_id)

## `candidate_stage_history`

Every stage change for audit and cycle-time analysis.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| history_id | INTEGER | no | PK |
| application_id | INTEGER | no | FK → candidate_applications.application_id |
| from_stage | VARCHAR(40) | yes |  |
| to_stage | VARCHAR(40) | no |  |
| changed_at | DATETIME | no |  |
| changed_by | VARCHAR(120) | yes |  |
| note | TEXT | yes |  |

## `candidates`

Candidates (anonymized labels in shared environments).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| candidate_id | VARCHAR(20) | no | PK |
| display_label | VARCHAR(120) | no |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| created_at | DATETIME | yes |  |
| notes | TEXT | yes |  |

## `data_sources`

Provenance registry: one row per source (case-study fact, internal record, official external, simulated).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| source_id | VARCHAR(40) | no | PK |
| title | VARCHAR(300) | no |  |
| category | VARCHAR(40) | no |  |
| reference | TEXT | yes |  |
| location | VARCHAR(200) | yes |  |
| publication_date | VARCHAR(40) | yes |  |
| access_date | DATE | yes |  |
| last_updated | DATETIME | yes |  |
| verification_status | VARCHAR(120) | no |  |
| related_records | TEXT | yes |  |
| quality_notes | TEXT | yes |  |

Checks: `category IN ('case_study', 'internal_record', 'official_external', 'simulated')`

## `decisions`

Decision log and leadership decision queue.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| decision_id | INTEGER | no | PK |
| meeting_id | INTEGER | yes | FK → meetings.meeting_id |
| title | VARCHAR(300) | no |  |
| description | TEXT | yes |  |
| area | VARCHAR(40) | yes |  |
| status | VARCHAR(20) | no |  |
| decision_owner | VARCHAR(120) | yes |  |
| due_date | DATE | yes |  |
| decided_date | DATE | yes |  |
| outcome | TEXT | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| created_at | DATETIME | yes |  |

Checks: `status IN ('Pending', 'Decided', 'Deferred')`

## `departments`

Cost centers / teams used for filtering.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| department_id | INTEGER | no | PK |
| name | VARCHAR(120) | no | unique |

Unique: (name)

## `exception_events`

Append-only history of every Decision Center action, with actor, role and reason.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| event_id | INTEGER | no | PK |
| exception_key | VARCHAR(240) | no | FK → exception_states.exception_key |
| action | VARCHAR(20) | no |  |
| from_status | VARCHAR(20) | yes |  |
| to_status | VARCHAR(20) | no |  |
| assigned_to | VARCHAR(120) | yes |  |
| deferred_until | DATE | yes |  |
| note | TEXT | yes |  |
| actor | VARCHAR(120) | yes |  |
| role | VARCHAR(60) | yes |  |
| created_at | DATETIME | no |  |

## `exception_states`

Decision Center register: lifecycle state (Open, Acknowledged, Assigned, Deferred, Resolved) of each leadership item, keyed like the notification dedupe key.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| exception_key | VARCHAR(240) | no | PK |
| title | VARCHAR(300) | yes |  |
| area | VARCHAR(40) | yes |  |
| first_seen | DATE | no |  |
| status | VARCHAR(20) | no |  |
| assigned_to | VARCHAR(120) | yes |  |
| deferred_until | DATE | yes |  |
| note | TEXT | yes |  |
| updated_at | DATETIME | yes |  |
| updated_by | VARCHAR(120) | yes |  |
| resolved_at | DATETIME | yes |  |

Checks: `status IN ('Open', 'Acknowledged', 'Assigned', 'Deferred', 'Resolved')`

## `financial_transactions`

Actual expenditure, commitments (POs) and forecasts — kept separate to prevent double counting.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| txn_id | VARCHAR(40) | no | PK |
| budget_id | INTEGER | yes | FK → budgets.budget_id |
| department_id | INTEGER | yes | FK → departments.department_id |
| category | VARCHAR(80) | no |  |
| vendor_id | INTEGER | yes | FK → vendors.vendor_id |
| description | TEXT | yes |  |
| amount | NUMERIC(14, 2) | no |  |
| txn_date | DATE | no |  |
| invoice_ref | VARCHAR(80) | yes |  |
| payment_status | VARCHAR(40) | no |  |
| approval_status | VARCHAR(40) | no |  |
| record_type | VARCHAR(20) | no |  |
| owner | VARCHAR(120) | yes |  |
| approval_requested_date | DATE | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| created_at | DATETIME | yes |  |
| updated_at | DATETIME | yes |  |

Checks: `approval_status IN ('Pending', 'Approved', 'Rejected')`; `amount > 0`; `record_type IN ('Actual', 'Commitment', 'Forecast')`

Indexes: `ix_txn_date`; `ix_txn_vendor_invoice`

## `import_history`

Every import attempt with counts and outcome.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| import_id | INTEGER | no | PK |
| entity | VARCHAR(60) | no |  |
| filename | VARCHAR(260) | yes |  |
| uploaded_by | VARCHAR(120) | yes |  |
| uploaded_at | DATETIME | no |  |
| rows_total | INTEGER | no |  |
| rows_valid | INTEGER | no |  |
| rows_rejected | INTEGER | no |  |
| rows_duplicate | INTEGER | no |  |
| status | VARCHAR(20) | no |  |
| source_id | VARCHAR(40) | yes | FK → data_sources.source_id |
| error_summary | TEXT | yes |  |

## `knowledge_articles`

FAQs, proposed SOP templates and escalation paths.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| article_id | INTEGER | no | PK |
| category | VARCHAR(40) | no |  |
| article_type | VARCHAR(40) | no |  |
| title | VARCHAR(200) | no |  |
| body | TEXT | no |  |
| process_owner | VARCHAR(160) | yes |  |
| escalation_path | TEXT | yes |  |
| revision_date | DATE | yes |  |
| source_link | TEXT | yes |  |
| approval_status | VARCHAR(120) | no |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |

## `kpi_snapshots`

One row per KPI per day. Today's row is 'live'; earlier days back-filled from dated records are 'recomputed'. Powers 'vs. yesterday' deltas and sparklines.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| snapshot_id | INTEGER | no | PK |
| snapshot_date | DATE | no |  |
| kpi_key | VARCHAR(20) | no |  |
| value | NUMERIC(9, 3) | yes |  |
| numerator | NUMERIC(16, 2) | yes |  |
| denominator | NUMERIC(16, 2) | yes |  |
| status | VARCHAR(20) | yes |  |
| basis | VARCHAR(30) | no |  |
| created_at | DATETIME | no |  |

Unique: (snapshot_date, kpi_key)

## `meeting_notes`

Notes captured for a meeting.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| note_id | INTEGER | no | PK |
| meeting_id | INTEGER | no | FK → meetings.meeting_id |
| note_text | TEXT | no |  |
| created_by | VARCHAR(120) | yes |  |
| created_at | DATETIME | yes |  |

## `meetings`

Meetings with objective and whether they need live discussion.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| meeting_id | INTEGER | no | PK |
| title | VARCHAR(200) | no |  |
| meeting_type | VARCHAR(40) | no |  |
| meeting_date | DATE | no |  |
| objective | TEXT | yes |  |
| organizer | VARCHAR(120) | yes |  |
| duration_minutes | INTEGER | yes |  |
| attendee_count | INTEGER | yes |  |
| department_id | INTEGER | yes | FK → departments.department_id |
| requires_discussion | BOOLEAN | no |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| created_at | DATETIME | yes |  |

## `notifications`

Local outbox; unique dedupe_key makes automation idempotent.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| notification_id | INTEGER | no | PK |
| rule_id | VARCHAR(30) | no | FK → automation_rules.rule_id |
| dedupe_key | VARCHAR(240) | no | unique |
| entity_type | VARCHAR(60) | yes |  |
| entity_id | VARCHAR(60) | yes |  |
| recipient | VARCHAR(160) | yes |  |
| channel | VARCHAR(40) | no |  |
| subject | VARCHAR(300) | no |  |
| body | TEXT | yes |  |
| severity | VARCHAR(20) | no |  |
| status | VARCHAR(20) | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | yes |  |
| acknowledged_by | VARCHAR(120) | yes |  |

Checks: `status IN ('Pending', 'Sent', 'Failed', 'Acknowledged')`

Unique: (dedupe_key)

## `recruitment_requisitions`

Open and closed roles with owner and dated next action.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| req_id | VARCHAR(20) | no | PK |
| title | VARCHAR(200) | no |  |
| department_id | INTEGER | yes | FK → departments.department_id |
| recruitment_owner | VARCHAR(120) | yes |  |
| hiring_manager | VARCHAR(120) | yes |  |
| status | VARCHAR(20) | no |  |
| opened_date | DATE | yes |  |
| target_fill_date | DATE | yes |  |
| next_action | TEXT | yes |  |
| next_action_due | DATE | yes |  |
| last_updated | DATETIME | yes |  |
| closed_date | DATE | yes |  |
| source_id | VARCHAR(40) | no | FK → data_sources.source_id |
| notes | TEXT | yes |  |

Checks: `status IN ('Open', 'On Hold', 'Filled', 'Closed')`

## `roles`

Role catalogue for role-based access control.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| role_id | INTEGER | no | PK |
| role_name | VARCHAR(64) | no | unique |
| description | TEXT | yes |  |

Unique: (role_name)

## `self_service_events`

Self-service lookups and knowledge-article feedback, used for the deflection rate.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| event_id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| actor | VARCHAR(120) | yes |  |
| channel | VARCHAR(40) | no |  |
| category | VARCHAR(40) | yes |  |
| outcome | VARCHAR(20) | no |  |
| reference | VARCHAR(120) | yes |  |

## `time_logs`

Weekly values a person enters (for example the Director's routine status-checking hours) so impact is measured, not assumed.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| log_id | INTEGER | no | PK |
| week_start | DATE | no |  |
| measure | VARCHAR(60) | no |  |
| value | NUMERIC(8, 2) | no |  |
| note | TEXT | yes |  |
| entered_by | VARCHAR(120) | yes |  |
| entered_at | DATETIME | no |  |

Checks: `value >= 0`

Unique: (week_start, measure)

## `users`

Users mapped to roles (simulated in the demo).

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| user_id | INTEGER | no | PK |
| display_name | VARCHAR(120) | no |  |
| email | VARCHAR(200) | yes |  |
| role_id | INTEGER | no | FK → roles.role_id |
| department_id | INTEGER | yes | FK → departments.department_id |
| is_simulated | BOOLEAN | no |  |
| is_active | BOOLEAN | no |  |

## `vendors`

Vendor master.

| Column | Type | Null | Key / constraint |
|---|---|---|---|
| vendor_id | INTEGER | no | PK |
| name | VARCHAR(200) | no | unique |
| status | VARCHAR(40) | no |  |
| owner | VARCHAR(120) | yes |  |
| source_id | VARCHAR(40) | yes | FK → data_sources.source_id |
| created_at | DATETIME | yes |  |

Unique: (name)

## Controlled vocabularies

- Record types: Actual, Commitment, Forecast
- Expense categories: Professional Services, Technology & Software, Facilities, Recruitment & Staffing, Travel & Events, Training & Development, Marketing & Research
- Hiring stages (proposed, not company policy): Application Received, Screening, First Interview, Panel Interview, Final Interview, Offer Pending, Offer Accepted, Hired, Withdrawn, Closed
- Task statuses: Not Started, In Progress, Blocked, Completed, Cancelled
- Admin request categories: Vendor Setup, Billing Status, System Access, Other
- Notification statuses: Pending, Sent, Failed, Acknowledged
