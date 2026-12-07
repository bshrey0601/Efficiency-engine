# Architecture

## Layers

```mermaid
flowchart TD
    A["Operational data sources<br/>forms · CSV/Excel · meeting notes · (future: Lists, ERP, ATS, Teams)"] --> B["Standardized intake<br/>templates + column mapping<br/>services/validation.py · services/intake.py"]
    B --> C["Validation & cleaning<br/>types · enums · business rules · duplicates · preview + approval"]
    C --> D[("Central SQL database<br/>SQLite (demo) / PostgreSQL (production)<br/>database/models.py")]
    D --> E["Business rules & automation<br/>services/automation.py · notifications.py"]
    D --> F["KPI calculation & exception detection<br/>services/kpi_engine.py"]
    E --> G["Notification outbox<br/>(local; external delivery requires approval)"]
    F --> H["Interactive executive dashboard<br/>Streamlit pages in modules/"]
    F --> I["Reports & decision support<br/>report_generator.py · assistant.py"]
    J["External scheduler<br/>cron · Task Scheduler · cloud · Power Automate"] -->|scripts/run_automations.py| E
```

| Layer | Code | Notes |
|---|---|---|
| Interface | `app.py`, `modules/*.py`, `assets/styles.css` | Streamlit `st.navigation` with 16 pages in 5 sections; role-based landing page. Pages contain no SQL. |
| Access control | `services/authentication.py` | Role → scope matrix. Checked in pages **and** in `database/queries.py`. Roles are simulated in the demo. |
| Data access | `database/queries.py` | Parameterized SQL only (`text()` bind parameters / SQLAlchemy Core). Every write is audited in the same transaction. |
| Business logic | `services/kpi_engine.py`, `services/validation.py`, `services/roi.py`, `services/note_extraction.py` | Pure functions over a connection — unit-testable without the UI. |
| Automation | `services/automation.py`, `services/notifications.py`, `scripts/run_automations.py` | Idempotent rules, per-rule transactions, retries, run log. |
| Reporting | `services/report_generator.py` | One report object → Markdown, PDF (ReportLab), Excel (openpyxl), CSV. |
| Provenance | `services/source_tracking.py`, `data_sources`, `audit_logs` | Four source categories (case-study fact, internal record, official external, simulated). |
| Persistence | `database/models.py`, `database/connection.py` | Same models create SQLite and PostgreSQL schemas. |

## Data modes

Two physically separate databases:

- **Demonstration data** (`data/demo.db` or `DATABASE_URL_DEMO`): case-study facts + synthetic records (source `SIM-01`).
- **Case-study facts only** (`data/factual.db` or `DATABASE_URL_FACTUAL`): only what the case study states, plus anything users enter. Unknowns show as N/A.

## Entity–relationship diagram (core tables)

```mermaid
erDiagram
    data_sources ||--o{ financial_transactions : "source_id"
    data_sources ||--o{ recruitment_requisitions : "source_id"
    data_sources ||--o{ action_items : "source_id"
    budgets ||--o{ budget_plan_lines : has
    budgets ||--o{ financial_transactions : funds
    vendors ||--o{ financial_transactions : bills
    departments ||--o{ financial_transactions : "cost center"
    departments ||--o{ recruitment_requisitions : owns
    recruitment_requisitions ||--o{ candidate_applications : receives
    candidates ||--o{ candidate_applications : submits
    candidate_applications ||--o{ candidate_stage_history : logs
    meetings ||--o{ meeting_notes : has
    meetings ||--o{ action_items : produces
    meetings ||--o{ decisions : records
    action_items ||--o{ action_item_history : logs
    administrative_requests ||--o{ administrative_request_history : logs
    automation_rules ||--o{ automation_runs : executes
    automation_rules ||--o{ notifications : creates
    roles ||--o{ users : grants
```

Full column-level detail: [`data_dictionary.md`](data_dictionary.md). DDL: [`../database/schema.sql`](../database/schema.sql) (generated from the models).

## Key design decisions

1. **Exception-based management.** Every KPI has an exception list behind it; the leadership queue only contains items that need the Director.
2. **No double counting.** Actuals, commitments and forecasts are separate `record_type`s; only *approved actuals* count toward utilization.
3. **N/A over guesses.** Missing numerators or zero denominators return `None` and render as N/A with the reason.
4. **Idempotent automation.** `notifications.dedupe_key` is unique; re-running a rule cannot duplicate a reminder.
5. **All-or-nothing imports.** An import runs in one transaction; a failure rolls back every row and logs a *Failed* import.
6. **Deterministic assistant.** Intent matching → fixed query functions. No generated SQL, no writes, scope-checked.
7. **Honest scheduling.** The app reports a scheduler as active only after the external runner has recorded a run.

## Database migration approach

- The schema is defined once in `database/models.py`. `scripts/initialize_database.py --export-schema` regenerates `schema.sql` for review.
- For production, introduce **Alembic** (SQLAlchemy's migration tool) before the first schema change: generate a baseline revision from the current models, then one reviewed revision per change, applied in CI to a disposable database before production.
- Seed data is only loaded into empty databases; production never receives synthetic records.

## Backup and recovery

- **Demo (SQLite):** *Settings → Data management → Download SQLite backup* (WAL is checkpointed first). Restore by replacing the file.
- **Production (PostgreSQL):** use the managed service's automated backups plus point-in-time recovery (continuous archiving); take logical `pg_dump` exports before migrations; test a restore at least quarterly. See PostgreSQL *Backup and Restore* (EXT-07).
- SQLite is not suitable for many concurrent writers (EXT-06) and a hosted app's local filesystem may not persist — use PostgreSQL for any shared deployment.
