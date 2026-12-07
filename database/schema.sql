-- Efficiency Engine schema (generated from database/models.py — do not edit by hand).
-- Dialect: SQLite. The same models create the PostgreSQL schema via SQLAlchemy.

CREATE TABLE application_settings (
	"key" VARCHAR(80) NOT NULL, 
	value TEXT, 
	value_type VARCHAR(10) NOT NULL, 
	description TEXT, 
	is_assumption BOOLEAN NOT NULL, 
	updated_at DATETIME, 
	updated_by VARCHAR(120), 
	PRIMARY KEY ("key")
);

CREATE TABLE audit_logs (
	log_id INTEGER NOT NULL, 
	logged_at DATETIME NOT NULL, 
	actor VARCHAR(120), 
	role VARCHAR(60), 
	action VARCHAR(60) NOT NULL, 
	entity_type VARCHAR(60), 
	entity_id VARCHAR(60), 
	details TEXT, 
	PRIMARY KEY (log_id)
);

CREATE INDEX ix_audit_time ON audit_logs (logged_at);

CREATE TABLE automation_rules (
	rule_id VARCHAR(30) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	module VARCHAR(40) NOT NULL, 
	purpose TEXT, 
	trigger_condition TEXT, 
	frequency VARCHAR(60), 
	enabled BOOLEAN NOT NULL, 
	PRIMARY KEY (rule_id)
);

CREATE TABLE data_sources (
	source_id VARCHAR(40) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	reference TEXT, 
	location VARCHAR(200), 
	publication_date VARCHAR(40), 
	access_date DATE, 
	last_updated DATETIME, 
	verification_status VARCHAR(120) NOT NULL, 
	related_records TEXT, 
	quality_notes TEXT, 
	PRIMARY KEY (source_id), 
	CONSTRAINT ck_source_category CHECK (category IN ('case_study', 'internal_record', 'official_external', 'simulated'))
);

CREATE TABLE departments (
	department_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	PRIMARY KEY (department_id), 
	UNIQUE (name)
);

CREATE TABLE exception_states (
	exception_key VARCHAR(240) NOT NULL, 
	title VARCHAR(300), 
	area VARCHAR(40), 
	first_seen DATE NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	assigned_to VARCHAR(120), 
	deferred_until DATE, 
	note TEXT, 
	updated_at DATETIME, 
	updated_by VARCHAR(120), 
	resolved_at DATETIME, 
	PRIMARY KEY (exception_key), 
	CONSTRAINT ck_exc_status CHECK (status IN ('Open', 'Acknowledged', 'Assigned', 'Deferred', 'Resolved'))
);

CREATE TABLE kpi_snapshots (
	snapshot_id INTEGER NOT NULL, 
	snapshot_date DATE NOT NULL, 
	kpi_key VARCHAR(20) NOT NULL, 
	value NUMERIC(9, 3), 
	numerator NUMERIC(16, 2), 
	denominator NUMERIC(16, 2), 
	status VARCHAR(20), 
	basis VARCHAR(30) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (snapshot_id), 
	CONSTRAINT uq_snapshot_day_kpi UNIQUE (snapshot_date, kpi_key)
);

CREATE TABLE roles (
	role_id INTEGER NOT NULL, 
	role_name VARCHAR(64) NOT NULL, 
	description TEXT, 
	PRIMARY KEY (role_id), 
	UNIQUE (role_name)
);

CREATE TABLE self_service_events (
	event_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	actor VARCHAR(120), 
	channel VARCHAR(40) NOT NULL, 
	category VARCHAR(40), 
	outcome VARCHAR(20) NOT NULL, 
	reference VARCHAR(120), 
	PRIMARY KEY (event_id)
);

CREATE TABLE time_logs (
	log_id INTEGER NOT NULL, 
	week_start DATE NOT NULL, 
	measure VARCHAR(60) NOT NULL, 
	value NUMERIC(8, 2) NOT NULL, 
	note TEXT, 
	entered_by VARCHAR(120), 
	entered_at DATETIME NOT NULL, 
	PRIMARY KEY (log_id), 
	CONSTRAINT uq_time_log_week_measure UNIQUE (week_start, measure), 
	CONSTRAINT ck_time_log_nonneg CHECK (value >= 0)
);

CREATE TABLE administrative_requests (
	request_id VARCHAR(30) NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	details TEXT, 
	requester VARCHAR(120) NOT NULL, 
	assigned_owner VARCHAR(160), 
	status VARCHAR(30) NOT NULL, 
	next_action TEXT, 
	submitted_at DATETIME NOT NULL, 
	updated_at DATETIME, 
	resolved_at DATETIME, 
	source_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (request_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE automation_runs (
	run_id INTEGER NOT NULL, 
	run_group VARCHAR(40) NOT NULL, 
	rule_id VARCHAR(30) NOT NULL, 
	started_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	status VARCHAR(20) NOT NULL, 
	records_processed INTEGER NOT NULL, 
	notifications_created INTEGER NOT NULL, 
	duplicates_suppressed INTEGER NOT NULL, 
	error_message TEXT, 
	triggered_by VARCHAR(40) NOT NULL, 
	attempts INTEGER NOT NULL, 
	PRIMARY KEY (run_id), 
	FOREIGN KEY(rule_id) REFERENCES automation_rules (rule_id)
);

CREATE TABLE budgets (
	budget_id INTEGER NOT NULL, 
	fiscal_year INTEGER NOT NULL, 
	department_id INTEGER, 
	approved_amount NUMERIC(14, 2) NOT NULL, 
	period_start DATE NOT NULL, 
	period_end DATE NOT NULL, 
	source_id VARCHAR(40) NOT NULL, 
	notes TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (budget_id), 
	CONSTRAINT ck_budget_positive CHECK (approved_amount > 0), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE candidates (
	candidate_id VARCHAR(20) NOT NULL, 
	display_label VARCHAR(120) NOT NULL, 
	source_id VARCHAR(40) NOT NULL, 
	created_at DATETIME, 
	notes TEXT, 
	PRIMARY KEY (candidate_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE exception_events (
	event_id INTEGER NOT NULL, 
	exception_key VARCHAR(240) NOT NULL, 
	action VARCHAR(20) NOT NULL, 
	from_status VARCHAR(20), 
	to_status VARCHAR(20) NOT NULL, 
	assigned_to VARCHAR(120), 
	deferred_until DATE, 
	note TEXT, 
	actor VARCHAR(120), 
	role VARCHAR(60), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (event_id), 
	FOREIGN KEY(exception_key) REFERENCES exception_states (exception_key)
);

CREATE TABLE import_history (
	import_id INTEGER NOT NULL, 
	entity VARCHAR(60) NOT NULL, 
	filename VARCHAR(260), 
	uploaded_by VARCHAR(120), 
	uploaded_at DATETIME NOT NULL, 
	rows_total INTEGER NOT NULL, 
	rows_valid INTEGER NOT NULL, 
	rows_rejected INTEGER NOT NULL, 
	rows_duplicate INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	source_id VARCHAR(40), 
	error_summary TEXT, 
	PRIMARY KEY (import_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE knowledge_articles (
	article_id INTEGER NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	article_type VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	body TEXT NOT NULL, 
	process_owner VARCHAR(160), 
	escalation_path TEXT, 
	revision_date DATE, 
	source_link TEXT, 
	approval_status VARCHAR(120) NOT NULL, 
	source_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (article_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE meetings (
	meeting_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	meeting_type VARCHAR(40) NOT NULL, 
	meeting_date DATE NOT NULL, 
	objective TEXT, 
	organizer VARCHAR(120), 
	duration_minutes INTEGER, 
	attendee_count INTEGER, 
	department_id INTEGER, 
	requires_discussion BOOLEAN NOT NULL, 
	source_id VARCHAR(40) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (meeting_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE notifications (
	notification_id INTEGER NOT NULL, 
	rule_id VARCHAR(30) NOT NULL, 
	dedupe_key VARCHAR(240) NOT NULL, 
	entity_type VARCHAR(60), 
	entity_id VARCHAR(60), 
	recipient VARCHAR(160), 
	channel VARCHAR(40) NOT NULL, 
	subject VARCHAR(300) NOT NULL, 
	body TEXT, 
	severity VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME, 
	acknowledged_by VARCHAR(120), 
	PRIMARY KEY (notification_id), 
	CONSTRAINT ck_notification_status CHECK (status IN ('Pending', 'Sent', 'Failed', 'Acknowledged')), 
	FOREIGN KEY(rule_id) REFERENCES automation_rules (rule_id), 
	UNIQUE (dedupe_key)
);

CREATE TABLE recruitment_requisitions (
	req_id VARCHAR(20) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	department_id INTEGER, 
	recruitment_owner VARCHAR(120), 
	hiring_manager VARCHAR(120), 
	status VARCHAR(20) NOT NULL, 
	opened_date DATE, 
	target_fill_date DATE, 
	next_action TEXT, 
	next_action_due DATE, 
	last_updated DATETIME, 
	closed_date DATE, 
	source_id VARCHAR(40) NOT NULL, 
	notes TEXT, 
	PRIMARY KEY (req_id), 
	CONSTRAINT ck_req_status CHECK (status IN ('Open', 'On Hold', 'Filled', 'Closed')), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE users (
	user_id INTEGER NOT NULL, 
	display_name VARCHAR(120) NOT NULL, 
	email VARCHAR(200), 
	role_id INTEGER NOT NULL, 
	department_id INTEGER, 
	is_simulated BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(role_id) REFERENCES roles (role_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE TABLE vendors (
	vendor_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	owner VARCHAR(120), 
	source_id VARCHAR(40), 
	created_at DATETIME, 
	PRIMARY KEY (vendor_id), 
	UNIQUE (name), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE action_items (
	action_id VARCHAR(20) NOT NULL, 
	meeting_id INTEGER, 
	title VARCHAR(300) NOT NULL, 
	description TEXT, 
	owner VARCHAR(120), 
	department_id INTEGER, 
	priority VARCHAR(10) NOT NULL, 
	due_date DATE, 
	status VARCHAR(20) NOT NULL, 
	blocker TEXT, 
	completed_date DATE, 
	requires_leadership BOOLEAN NOT NULL, 
	created_at DATETIME, 
	last_update_at DATETIME, 
	source_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (action_id), 
	CONSTRAINT ck_action_status CHECK (status IN ('Not Started', 'In Progress', 'Blocked', 'Completed', 'Cancelled')), 
	CONSTRAINT ck_action_priority CHECK (priority IN ('High', 'Medium', 'Low')), 
	FOREIGN KEY(meeting_id) REFERENCES meetings (meeting_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE INDEX ix_action_due ON action_items (due_date);

CREATE TABLE administrative_request_history (
	history_id INTEGER NOT NULL, 
	request_id VARCHAR(30) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	note TEXT, 
	changed_by VARCHAR(120), 
	changed_at DATETIME NOT NULL, 
	PRIMARY KEY (history_id), 
	FOREIGN KEY(request_id) REFERENCES administrative_requests (request_id)
);

CREATE TABLE budget_plan_lines (
	line_id INTEGER NOT NULL, 
	budget_id INTEGER NOT NULL, 
	period_month DATE NOT NULL, 
	planned_amount NUMERIC(14, 2) NOT NULL, 
	source_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (line_id), 
	CONSTRAINT uq_plan_month UNIQUE (budget_id, period_month), 
	FOREIGN KEY(budget_id) REFERENCES budgets (budget_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE candidate_applications (
	application_id INTEGER NOT NULL, 
	candidate_id VARCHAR(20) NOT NULL, 
	req_id VARCHAR(20) NOT NULL, 
	stage VARCHAR(40) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	recruitment_owner VARCHAR(120), 
	next_action TEXT, 
	next_action_due DATE, 
	interview_date DATE, 
	decision_deadline DATE, 
	decision_required BOOLEAN NOT NULL, 
	last_updated DATETIME, 
	source_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (application_id), 
	CONSTRAINT uq_candidate_req UNIQUE (candidate_id, req_id), 
	CONSTRAINT ck_app_status CHECK (status IN ('Active', 'Closed')), 
	FOREIGN KEY(candidate_id) REFERENCES candidates (candidate_id), 
	FOREIGN KEY(req_id) REFERENCES recruitment_requisitions (req_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE decisions (
	decision_id INTEGER NOT NULL, 
	meeting_id INTEGER, 
	title VARCHAR(300) NOT NULL, 
	description TEXT, 
	area VARCHAR(40), 
	status VARCHAR(20) NOT NULL, 
	decision_owner VARCHAR(120), 
	due_date DATE, 
	decided_date DATE, 
	outcome TEXT, 
	source_id VARCHAR(40) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (decision_id), 
	CONSTRAINT ck_decision_status CHECK (status IN ('Pending', 'Decided', 'Deferred')), 
	FOREIGN KEY(meeting_id) REFERENCES meetings (meeting_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE TABLE financial_transactions (
	txn_id VARCHAR(40) NOT NULL, 
	budget_id INTEGER, 
	department_id INTEGER, 
	category VARCHAR(80) NOT NULL, 
	vendor_id INTEGER, 
	description TEXT, 
	amount NUMERIC(14, 2) NOT NULL, 
	txn_date DATE NOT NULL, 
	invoice_ref VARCHAR(80), 
	payment_status VARCHAR(40) NOT NULL, 
	approval_status VARCHAR(40) NOT NULL, 
	record_type VARCHAR(20) NOT NULL, 
	owner VARCHAR(120), 
	approval_requested_date DATE, 
	source_id VARCHAR(40) NOT NULL, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (txn_id), 
	CONSTRAINT ck_txn_amount_positive CHECK (amount > 0), 
	CONSTRAINT ck_txn_record_type CHECK (record_type IN ('Actual', 'Commitment', 'Forecast')), 
	CONSTRAINT ck_txn_approval CHECK (approval_status IN ('Pending', 'Approved', 'Rejected')), 
	FOREIGN KEY(budget_id) REFERENCES budgets (budget_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	FOREIGN KEY(vendor_id) REFERENCES vendors (vendor_id), 
	FOREIGN KEY(source_id) REFERENCES data_sources (source_id)
);

CREATE INDEX ix_txn_vendor_invoice ON financial_transactions (vendor_id, invoice_ref);

CREATE INDEX ix_txn_date ON financial_transactions (txn_date);

CREATE TABLE meeting_notes (
	note_id INTEGER NOT NULL, 
	meeting_id INTEGER NOT NULL, 
	note_text TEXT NOT NULL, 
	created_by VARCHAR(120), 
	created_at DATETIME, 
	PRIMARY KEY (note_id), 
	FOREIGN KEY(meeting_id) REFERENCES meetings (meeting_id)
);

CREATE TABLE action_item_history (
	history_id INTEGER NOT NULL, 
	action_id VARCHAR(20) NOT NULL, 
	field VARCHAR(40) NOT NULL, 
	old_value TEXT, 
	new_value TEXT, 
	changed_at DATETIME NOT NULL, 
	changed_by VARCHAR(120), 
	PRIMARY KEY (history_id), 
	FOREIGN KEY(action_id) REFERENCES action_items (action_id)
);

CREATE TABLE candidate_stage_history (
	history_id INTEGER NOT NULL, 
	application_id INTEGER NOT NULL, 
	from_stage VARCHAR(40), 
	to_stage VARCHAR(40) NOT NULL, 
	changed_at DATETIME NOT NULL, 
	changed_by VARCHAR(120), 
	note TEXT, 
	PRIMARY KEY (history_id), 
	FOREIGN KEY(application_id) REFERENCES candidate_applications (application_id)
);
