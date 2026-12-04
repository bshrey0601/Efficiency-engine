# Security, Privacy and Enterprise Readiness

This is a proof of concept. It has **not** been security-reviewed, penetration-tested or certified, and no compliance claims are made. The controls below show the intended design and what is implemented today.

## Implemented in the proof of concept

| Control | Implementation |
|---|---|
| Least-privilege roles | `services/authentication.py` maps six roles (Director of Operations, Finance Analyst, Recruitment Specialist, Operations Coordinator, Employee, Administrator) to scopes. |
| Checks in two layers | Pages call `ui.guard()`; every read/write in `database/queries.py` calls `require()` again, so a page bug cannot leak data. Tested in `tests/test_kpis.py::test_ac15…`. |
| SQL injection protection | Parameterized queries only (SQLAlchemy `text()` bind parameters / Core expressions; see EXT-08, EXT-10). The assistant never generates or executes SQL. The few identifiers that are interpolated (table names in data-quality checks) come from fixed in-code maps, never from input. |
| Input validation | `services/validation.py` validates types, allowed values and business rules for forms, imports and the data-access layer alike. |
| Audit trail | Every create/update/import/decision/acknowledgement writes to `audit_logs` in the same transaction. |
| Atomic imports | One transaction per import; failures roll back and are logged as *Failed*. |
| Secret management | `.streamlit/secrets.toml` and `.env` are git-ignored; only `*.example` files are committed. Database URLs are read from secrets or environment variables and are never displayed. |
| Demo/production separation | Separate databases per data mode; synthetic data is tagged `SIM-01` and banner-labelled on every page and in every report. |
| Recruitment privacy | Anonymized candidate IDs; no free-text personal attributes collected; no ranking, scoring or inference; humans make hiring decisions. |
| Safe automation | Notifications go to a local outbox. External delivery is not configured. Note extraction only proposes items for human approval. |
| Export controls | Exports are available only on pages the role can open; finance detail is hidden from roles without `finance.read` (even in reports and the leadership queue). |
| Error handling | Validation errors are shown to the user without stack traces; automation failures are isolated per rule and logged. |

## Not implemented (required before production)

- **Authentication / SSO.** The sidebar role selector is *simulated role switching*, not authentication. Production should use the company identity provider (e.g. Microsoft Entra ID via Streamlit's OIDC support or an authenticating reverse proxy) and map groups to the roles above.
- **Row-level restrictions** (e.g. requesters see only their own requests in the queue) — the data-access layer is ready for this via `admin_requests(requester=…)`.
- **Approved hosting** with network restrictions and HTTPS, a managed PostgreSQL database with encryption at rest, backups and point-in-time recovery.
- **Retention policy** agreed with HR, Finance and Legal/Privacy (suggested starting point: action items and decisions 3 years; administrative requests 2 years; candidate records per HR policy and local law; audit logs per company policy).
- **Integration approvals** for Microsoft Graph permissions, SharePoint Lists, Teams Workflows webhooks and any email relay.
- **Security review** of dependencies and code, plus monitoring and alerting.

## Public portfolio vs. authorized private submission

| | Public portfolio (this repository) | Authorized private submission |
|---|---|---|
| Case-study PDF | Not included (`*.pdf` git-ignored) | Shared directly with the hiring team if appropriate |
| Candidate names | Replaced by `CS-CAND-1..3` | May be shown by placing `private/case_study_candidates.json` (git-ignored) and setting `EE_SHOW_CASE_NAMES=true` |
| Company data | None — synthetic only | None unless explicitly authorized |
| Credentials | None | Provided through secrets, never committed |

`tests/test_repository_hygiene.py` checks that PDFs, databases, secrets and the case-study candidate names are not in the repository.

## Production readiness checklist

1. Company-approved hosting and SSO; roles mapped to directory groups.
2. Managed PostgreSQL (`requirements-postgres.txt`, `DATABASE_URL_*` secrets); automated backups and a tested restore.
3. Alembic migrations in CI before any schema change.
4. External scheduler (cron, Task Scheduler, cloud scheduler or Power Automate) running `scripts/run_automations.py`.
5. Approved notification channel and an adapter passed to `services.notifications.deliver_pending`.
6. Retention and data-classification rules applied.
7. Security review, dependency scanning and monitoring.
8. Process owners approve SOPs to replace the proposed templates.
