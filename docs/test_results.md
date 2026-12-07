# Test Results

Executed in the build environment on **December 7, 2026** with `EE_AS_OF=2026-12-04` (fixed business date for reproducibility):

- Python 3.13.18 · Streamlit 1.68.0 · SQLAlchemy 2.1.9 · pandas 3.1.2 · Plotly 7.2.0 · openpyxl 3.1.5 · ReportLab 5.0.1 · pytest 9.1.1
- Command: `pytest -q -rA`
- **Result: 135 passed, 0 failed.**

## Not executed here (disclosed)

- **GitHub Actions CI** (`.github/workflows/ci.yml`) runs on every push (Python 3.11 and 3.13). Its first run caught a pandas 3.1 incompatibility (a table column named `select` now clashes with `DataFrame.select`), which was fixed in the second commit. See the repository's Actions tab for the current status.
- **PostgreSQL**: the schema and queries are written to be portable, but no PostgreSQL server was available, so persistence (criterion 14) was verified on a SQLite file only.
- **Streamlit Community Cloud deployment** was done by the repository owner from `main` (efficiency-engine.streamlit.app); it is outside this test environment.
- **External notification delivery** is not implemented; Sent/Failed transitions are tested with a fake sender.
- **Browser rendering** was checked with headless Chromium screenshots (Director Briefing, Decision Center, Finance forecast tab, My Action Items, Impact Tracker; light theme). There are no automated visual-regression tests.
- **Live Streamlit app**: checked on December 7 at https://efficiency-engine.streamlit.app — the Director Briefing loads with the same KPI values as the local build (85.8%, 66.7%, 79.2% for the business date Dec 7). An independent recalculation of the three KPIs from raw records matched the app in 102 of 102 cases (17 business dates × 2 data modes × 3 KPIs); rerun with `python scripts/verify_kpis_independently.py`.

## Passed tests by file

### `tests/test_app_pages.py` (42)

- test_ac18_every_page_renders_for_director[demo-director_briefing]
- test_ac18_every_page_renders_for_director[demo-decisions]
- test_ac18_every_page_renders_for_director[demo-my_updates]
- test_ac18_every_page_renders_for_director[demo-impact_tracker]
- test_ac18_every_page_renders_for_director[demo-executive_dashboard]
- test_ac18_every_page_renders_for_director[demo-finance]
- test_ac18_every_page_renders_for_director[demo-recruitment]
- test_ac18_every_page_renders_for_director[demo-meetings]
- test_ac18_every_page_renders_for_director[demo-administration]
- test_ac18_every_page_renders_for_director[demo-data_intake]
- test_ac18_every_page_renders_for_director[demo-assistant]
- test_ac18_every_page_renders_for_director[demo-reporting]
- test_ac18_every_page_renders_for_director[demo-automation_center]
- test_ac18_every_page_renders_for_director[demo-audit_trail]
- test_ac18_every_page_renders_for_director[demo-settings_admin]
- test_ac18_every_page_renders_for_director[demo-about]
- test_ac18_every_page_renders_for_director[factual-director_briefing]
- test_ac18_every_page_renders_for_director[factual-decisions]
- test_ac18_every_page_renders_for_director[factual-my_updates]
- test_ac18_every_page_renders_for_director[factual-impact_tracker]
- test_ac18_every_page_renders_for_director[factual-executive_dashboard]
- test_ac18_every_page_renders_for_director[factual-finance]
- test_ac18_every_page_renders_for_director[factual-recruitment]
- test_ac18_every_page_renders_for_director[factual-meetings]
- test_ac18_every_page_renders_for_director[factual-administration]
- test_ac18_every_page_renders_for_director[factual-data_intake]
- test_ac18_every_page_renders_for_director[factual-assistant]
- test_ac18_every_page_renders_for_director[factual-reporting]
- test_ac18_every_page_renders_for_director[factual-automation_center]
- test_ac18_every_page_renders_for_director[factual-audit_trail]
- test_ac18_every_page_renders_for_director[factual-settings_admin]
- test_ac18_every_page_renders_for_director[factual-about]
- test_ac18_every_page_renders_for_every_role[Finance
- test_ac18_every_page_renders_for_every_role[Recruitment
- test_ac18_every_page_renders_for_every_role[Operations
- test_ac18_every_page_renders_for_every_role[Employee]
- test_ac18_every_page_renders_for_every_role[Administrator]
- test_restricted_page_shows_access_message
- test_run_automation_now_button_creates_outbox_entries
- test_assistant_suggestion_button_answers
- test_finance_form_rejects_invalid_and_accepts_valid
- test_ac19_app_entrypoint_starts

### `tests/test_automation.py` (8)

- test_ac8_run_creates_notifications_for_each_exception_type
- test_ac9_repeated_runs_do_not_duplicate
- test_new_episode_creates_new_reminder
- test_insert_notification_is_idempotent
- test_failing_rule_is_isolated_and_logged
- test_delivery_statuses_and_acknowledgement
- test_scheduler_reported_only_when_scheduler_runs_exist
- test_standalone_runner_cli

### `tests/test_data_validation.py` (7)

- test_ac10_invalid_upload_produces_useful_errors
- test_column_mapping_accepts_aliases
- test_existing_records_are_detected_as_duplicates
- test_commit_imports_valid_rows_and_records_source
- test_failed_import_rolls_back_everything
- test_applications_must_reference_existing_records
- test_validate_frame_warns_but_accepts_tasks_without_owner

### `tests/test_finance.py` (14)

- test_ac1_adding_authorized_expense_updates_budget_utilization
- test_ac1_factual_mode_turns_from_na_to_value_once_actuals_exist
- test_pending_and_commitments_are_not_counted_as_actual
- test_ac2_invalid_financial_records_are_rejected[bad0-greater
- test_ac2_invalid_financial_records_are_rejected[bad1-greater
- test_ac2_invalid_financial_records_are_rejected[bad2-Vendor
- test_ac2_invalid_financial_records_are_rejected[bad3-Invoice
- test_ac2_invalid_financial_records_are_rejected[bad4-not
- test_ac2_invalid_financial_records_are_rejected[bad5-future]
- test_ac2_invalid_financial_records_are_rejected[bad6-not
- test_ac3_duplicate_invoice_generates_exception
- test_seeded_demo_exceptions_cover_every_finance_rule
- test_ac13_budget_kpi_is_traceable_to_records
- test_edit_is_validated_and_audited

### `tests/test_kpis.py` (10)

- test_ac11_report_reflects_latest_records
- test_case_study_executive_summary_is_within_200_words
- test_ac12_pdf_and_excel_exports_contain_correct_information
- test_ac13_every_kpi_is_traceable
- test_ac14_restart_preserves_data
- test_ac15_unauthorized_roles_cannot_read_restricted_records
- test_ac16_missing_information_is_unavailable_not_invented
- test_ac17_demo_data_is_labelled_and_separated
- test_assistant_answers_from_records_with_sources
- test_roi_never_double_counts_director_meeting_time

### `tests/test_meetings.py` (13)

- test_ac6_overdue_action_item_generates_exception
- test_missing_owner_and_deadline_are_detected
- test_ac7_completing_task_updates_on_time_kpi
- test_on_time_kpi_is_na_without_due_items
- test_blocked_requires_blocker_and_status_is_validated
- test_decision_queue_and_outcome
- test_note_extraction_proposes_items_with_owner_and_due_date
- test_due_date_parsing[by
- test_due_date_parsing[due
- test_due_date_parsing[by
- test_due_date_parsing[next
- test_due_date_parsing[by
- test_due_date_parsing[whenever-None]

### `tests/test_recruitment.py` (6)

- test_ac4_stage_update_updates_pipeline_and_history
- test_ac4_fixing_next_actions_lowers_hiring_exception_rate
- test_ac5_closing_requisition_updates_open_role_count
- test_factual_mode_flags_missing_data_without_inventing_links
- test_candidate_must_exist_and_cannot_be_linked_twice
- test_recruitment_writes_need_recruitment_scope

### `tests/test_repository_hygiene.py` (4)

- test_no_case_study_pdf_or_databases_or_secrets_are_tracked
- test_gitignore_covers_sensitive_paths
- test_candidate_names_from_case_study_are_not_in_repository
- test_no_credentials_in_source

### `tests/test_upgrades.py` (31)

- test_snapshots_backfill_are_idempotent_and_give_deltas
- test_deltas_without_history_say_so
- test_decision_items_are_ranked_with_transparent_scores
- test_decision_lifecycle_validation_and_history
- test_only_director_and_admin_can_act
- test_deferred_items_return_when_the_date_passes
- test_resolved_exceptions_stop_automated_reminders
- test_resolving_a_pending_decision_records_it
- test_forecast_methods_and_scenario
- test_forecast_refuses_to_guess_without_history
- test_meeting_necessity_rules
- test_pre_meeting_brief_and_update_requests_are_idempotent
- test_owner_check_in_rules
- test_invoice_lookup_returns_status_only_and_is_logged
- test_deflection_counts_only_answers_without_a_follow_up_request
- test_impact_metrics_separate_measured_logged_and_unmeasured
- test_impact_requires_reporting_scope
- test_briefing_is_a_one_minute_read
- test_briefing_automation_writes_once_per_day
- test_factual_briefing_does_not_invent
- test_demo_data_rolls_forward_but_facts_never_do
- test_assistant_routes_director_questions[What
- test_assistant_routes_director_questions[What
- test_assistant_routes_director_questions[Which
- test_assistant_routes_director_questions[What
- test_assistant_routes_director_questions[Which
- test_assistant_routes_director_questions[How
- test_assistant_routes_director_questions[Which
- test_assistant_routes_director_questions[Which
- test_assistant_routes_director_questions[What
- test_time_saved_answer_labels_projections
