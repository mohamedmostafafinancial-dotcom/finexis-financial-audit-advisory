CREATE TABLE audit_log (
	id SERIAL NOT NULL, 
	tenant_id VARCHAR(32), 
	user_id VARCHAR(32), 
	ts VARCHAR(32), 
	action VARCHAR(80), 
	entity_type VARCHAR(40), 
	entity_id VARCHAR(40), 
	detail TEXT, 
	prev_hash VARCHAR(64), 
	hash VARCHAR(64), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_audit_log_tenant_id ON audit_log (tenant_id)

CREATE TABLE tenants (
	id VARCHAR(32) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE TABLE clients (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	name_en VARCHAR(200) NOT NULL, 
	name_ar VARCHAR(200), 
	legal_form VARCHAR(80), 
	cr_number VARCHAR(40), 
	vat_number VARCHAR(20), 
	fiscal_year_end VARCHAR(10), 
	industry VARCHAR(80), 
	contact_name VARCHAR(120), 
	contact_email VARCHAR(200), 
	contact_phone VARCHAR(40), 
	currency VARCHAR(3), 
	is_demo BOOLEAN, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)

CREATE INDEX ix_clients_tenant_id ON clients (tenant_id)

CREATE TABLE users (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	email VARCHAR(200) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	role VARCHAR(40) NOT NULL, 
	client_id VARCHAR(32), 
	password_hash VARCHAR(300) NOT NULL, 
	mfa_secret_enc TEXT, 
	mfa_enabled BOOLEAN, 
	active BOOLEAN, 
	failed_logins INTEGER, 
	locked_until VARCHAR(32), 
	lang VARCHAR(5), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	UNIQUE (email)
)

CREATE TABLE controls (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	ref VARCHAR(20), 
	name VARCHAR(300), 
	risk_ref VARCHAR(20), 
	control_type VARCHAR(30), 
	frequency VARCHAR(20), 
	coso_component VARCHAR(40), 
	owner VARCHAR(120), 
	sample_size INTEGER, 
	exceptions INTEGER, 
	effectiveness VARCHAR(30), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_controls_client_id ON controls (client_id)

CREATE INDEX ix_controls_tenant_id ON controls (tenant_id)

CREATE TABLE datasets (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	kind VARCHAR(30), 
	period_label VARCHAR(40), 
	period_end VARCHAR(10), 
	currency VARCHAR(3), 
	status VARCHAR(20), 
	document_id VARCHAR(32), 
	created_by VARCHAR(32), 
	approved_by VARCHAR(32), 
	validation TEXT, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_datasets_client_id ON datasets (client_id)

CREATE INDEX ix_datasets_tenant_id ON datasets (tenant_id)

CREATE TABLE deliverables (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32), 
	title VARCHAR(300), 
	report_kind VARCHAR(60), 
	lang VARCHAR(5), 
	status VARCHAR(20), 
	files TEXT, 
	created_by VARCHAR(32), 
	approved_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_deliverables_client_id ON deliverables (client_id)

CREATE INDEX ix_deliverables_tenant_id ON deliverables (tenant_id)

CREATE TABLE documents (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32), 
	filename VARCHAR(300), 
	mime VARCHAR(120), 
	size INTEGER, 
	sha256 VARCHAR(64), 
	doc_class VARCHAR(40), 
	storage_path VARCHAR(400), 
	uploaded_by VARCHAR(32), 
	by_client BOOLEAN, 
	request_id VARCHAR(32), 
	extracted_text TEXT, 
	extraction_note VARCHAR(300), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_documents_client_id ON documents (client_id)

CREATE INDEX ix_documents_engagement_id ON documents (engagement_id)

CREATE INDEX ix_documents_sha256 ON documents (sha256)

CREATE INDEX ix_documents_tenant_id ON documents (tenant_id)

CREATE TABLE engagements (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	type VARCHAR(40) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	period_start VARCHAR(10), 
	period_end VARCHAR(10), 
	status VARCHAR(20), 
	risk_level VARCHAR(10), 
	progress INTEGER, 
	due_date VARCHAR(10), 
	team TEXT, 
	acceptance TEXT, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_engagements_client_id ON engagements (client_id)

CREATE INDEX ix_engagements_tenant_id ON engagements (tenant_id)

CREATE TABLE info_requests (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32), 
	title VARCHAR(300), 
	description TEXT, 
	kind VARCHAR(20), 
	status VARCHAR(20), 
	due_date VARCHAR(10), 
	response TEXT, 
	document_id VARCHAR(32), 
	reviewer_note TEXT, 
	created_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_info_requests_client_id ON info_requests (client_id)

CREATE INDEX ix_info_requests_tenant_id ON info_requests (tenant_id)

CREATE TABLE model_runs (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32), 
	kind VARCHAR(60) NOT NULL, 
	name VARCHAR(200), 
	inputs TEXT, 
	outputs TEXT, 
	trace TEXT, 
	status VARCHAR(20), 
	created_by VARCHAR(32), 
	approved_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_model_runs_client_id ON model_runs (client_id)

CREATE INDEX ix_model_runs_kind ON model_runs (kind)

CREATE INDEX ix_model_runs_tenant_id ON model_runs (tenant_id)

CREATE TABLE risks (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	ref VARCHAR(20), 
	title VARCHAR(300), 
	category VARCHAR(60), 
	likelihood INTEGER, 
	impact INTEGER, 
	owner VARCHAR(120), 
	status VARCHAR(20), 
	mitigation TEXT, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_risks_client_id ON risks (client_id)

CREATE INDEX ix_risks_tenant_id ON risks (tenant_id)

CREATE TABLE sessions (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	created_at VARCHAR(32), 
	expires_at VARCHAR(32), 
	mfa_pending BOOLEAN, 
	revoked BOOLEAN, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	UNIQUE (token_hash)
)

CREATE INDEX ix_sessions_user_id ON sessions (user_id)

CREATE TABLE dataset_lines (
	id VARCHAR(32) NOT NULL, 
	dataset_id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	code VARCHAR(40), 
	name VARCHAR(300), 
	debit NUMERIC(24, 4), 
	credit NUMERIC(24, 4), 
	category VARCHAR(40), 
	mapping_confidence VARCHAR(10), 
	source_document_id VARCHAR(32), 
	source_sheet VARCHAR(120), 
	source_row INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(dataset_id) REFERENCES datasets (id)
)

CREATE INDEX ix_dataset_lines_dataset_id ON dataset_lines (dataset_id)

CREATE INDEX ix_dataset_lines_tenant_id ON dataset_lines (tenant_id)

CREATE TABLE findings (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	workpaper_id VARCHAR(32), 
	title VARCHAR(300), 
	severity VARCHAR(10), 
	description TEXT, 
	recommendation TEXT, 
	status VARCHAR(20), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_findings_engagement_id ON findings (engagement_id)

CREATE INDEX ix_findings_tenant_id ON findings (tenant_id)

CREATE TABLE workpapers (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	kind VARCHAR(40), 
	status VARCHAR(20), 
	data TEXT, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_workpapers_engagement_id ON workpapers (engagement_id)

CREATE INDEX ix_workpapers_tenant_id ON workpapers (tenant_id)
