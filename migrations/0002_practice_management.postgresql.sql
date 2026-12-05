CREATE TABLE engagement_stages (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	seq INTEGER NOT NULL, 
	key VARCHAR(40) NOT NULL, 
	status VARCHAR(20), 
	assigned_user_id VARCHAR(32), 
	reviewer_id VARCHAR(32), 
	due_date VARCHAR(10), 
	documents TEXT, 
	updated_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_engagement_stages_engagement_id ON engagement_stages (engagement_id)

CREATE INDEX ix_engagement_stages_tenant_id ON engagement_stages (tenant_id)

CREATE TABLE working_papers (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	ref_letter VARCHAR(2) NOT NULL, 
	number VARCHAR(20), 
	title VARCHAR(300), 
	status VARCHAR(20), 
	locked BOOLEAN, 
	version INTEGER, 
	account_ref VARCHAR(120), 
	opening NUMERIC(24, 4), 
	debit NUMERIC(24, 4), 
	credit NUMERIC(24, 4), 
	closing NUMERIC(24, 4), 
	objectives TEXT, 
	risk_assessment TEXT, 
	procedures TEXT, 
	sample_details TEXT, 
	evidence_refs TEXT, 
	findings_text TEXT, 
	conclusion TEXT, 
	preparer_id VARCHAR(32), 
	reviewer_id VARCHAR(32), 
	approval_level INTEGER, 
	required_levels TEXT, 
	created_at VARCHAR(32), 
	updated_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_working_papers_engagement_id ON working_papers (engagement_id)

CREATE INDEX ix_working_papers_number ON working_papers (number)

CREATE INDEX ix_working_papers_tenant_id ON working_papers (tenant_id)

CREATE TABLE working_paper_versions (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	wp_id VARCHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	snapshot TEXT, 
	saved_by VARCHAR(32), 
	saved_at VARCHAR(32), 
	note VARCHAR(200), 
	PRIMARY KEY (id), 
	FOREIGN KEY(wp_id) REFERENCES working_papers (id)
)

CREATE INDEX ix_working_paper_versions_tenant_id ON working_paper_versions (tenant_id)

CREATE INDEX ix_working_paper_versions_wp_id ON working_paper_versions (wp_id)

CREATE TABLE comments (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	entity_type VARCHAR(30) NOT NULL, 
	entity_id VARCHAR(32) NOT NULL, 
	kind VARCHAR(20), 
	user_id VARCHAR(32), 
	body TEXT, 
	resolved BOOLEAN, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_comments_entity_id ON comments (entity_id)

CREATE INDEX ix_comments_entity_type ON comments (entity_type)

CREATE INDEX ix_comments_tenant_id ON comments (tenant_id)

CREATE TABLE approval_events (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	entity_type VARCHAR(30) NOT NULL, 
	entity_id VARCHAR(32) NOT NULL, 
	action VARCHAR(20) NOT NULL, 
	level INTEGER, 
	user_id VARCHAR(32), 
	user_role VARCHAR(40), 
	reason TEXT, 
	version INTEGER, 
	ts VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_approval_events_entity_id ON approval_events (entity_id)

CREATE INDEX ix_approval_events_entity_type ON approval_events (entity_type)

CREATE INDEX ix_approval_events_tenant_id ON approval_events (tenant_id)

CREATE TABLE evidence_links (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	document_id VARCHAR(32) NOT NULL, 
	link_type VARCHAR(20) NOT NULL, 
	link_ref VARCHAR(120) NOT NULL, 
	note VARCHAR(300), 
	created_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(document_id) REFERENCES documents (id)
)

CREATE INDEX ix_evidence_links_document_id ON evidence_links (document_id)

CREATE INDEX ix_evidence_links_tenant_id ON evidence_links (tenant_id)

CREATE TABLE extracted_fields (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	document_id VARCHAR(32) NOT NULL, 
	field VARCHAR(40), 
	value TEXT, 
	confidence INTEGER, 
	page INTEGER, 
	status VARCHAR(12), 
	verified_value TEXT, 
	verified_by VARCHAR(32), 
	verified_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(document_id) REFERENCES documents (id)
)

CREATE INDEX ix_extracted_fields_document_id ON extracted_fields (document_id)

CREATE INDEX ix_extracted_fields_tenant_id ON extracted_fields (tenant_id)

CREATE TABLE sampling_runs (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	name VARCHAR(200), 
	method VARCHAR(20), 
	seed INTEGER, 
	params TEXT, 
	population TEXT, 
	population_hash VARCHAR(64), 
	result TEXT, 
	evaluation TEXT, 
	created_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_sampling_runs_engagement_id ON sampling_runs (engagement_id)

CREATE INDEX ix_sampling_runs_tenant_id ON sampling_runs (tenant_id)

CREATE TABLE adjusting_entries (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32) NOT NULL, 
	ref VARCHAR(20), 
	description TEXT, 
	debit_account VARCHAR(120), 
	credit_account VARCHAR(120), 
	amount NUMERIC(24, 4), 
	evidence_document_id VARCHAR(32), 
	finding_id VARCHAR(32), 
	status VARCHAR(20), 
	classification VARCHAR(20), 
	posting_status VARCHAR(24), 
	created_by VARCHAR(32), 
	approved_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id)
)

CREATE INDEX ix_adjusting_entries_engagement_id ON adjusting_entries (engagement_id)

CREATE INDEX ix_adjusting_entries_tenant_id ON adjusting_entries (tenant_id)

CREATE TABLE account_maps (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	fs_caption VARCHAR(200), 
	created_by VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_account_maps_client_id ON account_maps (client_id)

CREATE INDEX ix_account_maps_tenant_id ON account_maps (tenant_id)

CREATE TABLE fx_rates (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	rate_date VARCHAR(10) NOT NULL, 
	base VARCHAR(3) NOT NULL, 
	quote VARCHAR(3) NOT NULL, 
	rate NUMERIC(24, 8) NOT NULL, 
	source VARCHAR(200) NOT NULL, 
	created_by VARCHAR(32), 
	created_at VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_fx_rates_rate_date ON fx_rates (rate_date)

CREATE INDEX ix_fx_rates_tenant_id ON fx_rates (tenant_id)

CREATE TABLE messages (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	client_id VARCHAR(32) NOT NULL, 
	engagement_id VARCHAR(32), 
	sender_id VARCHAR(32), 
	sender_role VARCHAR(40), 
	body TEXT, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id)
)

CREATE INDEX ix_messages_client_id ON messages (client_id)

CREATE INDEX ix_messages_tenant_id ON messages (tenant_id)

CREATE TABLE notifications (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32), 
	client_id VARCHAR(32), 
	text VARCHAR(400), 
	read BOOLEAN, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_notifications_tenant_id ON notifications (tenant_id)

CREATE INDEX ix_notifications_user_id ON notifications (user_id)

ALTER TABLE clients ADD COLUMN client_code VARCHAR(20)

ALTER TABLE clients ADD COLUMN country VARCHAR(60)

ALTER TABLE clients ADD COLUMN city VARCHAR(80)

ALTER TABLE clients ADD COLUMN zakat_number VARCHAR(30)

ALTER TABLE clients ADD COLUMN accounting_framework VARCHAR(60)

ALTER TABLE clients ADD COLUMN accounting_software VARCHAR(80)

ALTER TABLE clients ADD COLUMN address TEXT

ALTER TABLE clients ADD COLUMN ownership_structure TEXT

ALTER TABLE clients ADD COLUMN related_parties TEXT

ALTER TABLE clients ADD COLUMN previous_auditor VARCHAR(200)

ALTER TABLE clients ADD COLUMN risk_rating VARCHAR(10) DEFAULT 'medium'

ALTER TABLE clients ADD COLUMN contacts TEXT

ALTER TABLE clients ADD COLUMN archived BOOLEAN DEFAULT FALSE

CREATE INDEX ix_clients_client_code ON clients (client_code)

ALTER TABLE engagements ADD COLUMN number VARCHAR(30)

ALTER TABLE engagements ADD COLUMN service_category VARCHAR(40)

ALTER TABLE engagements ADD COLUMN partner_id VARCHAR(32)

ALTER TABLE engagements ADD COLUMN manager_id VARCHAR(32)

ALTER TABLE engagements ADD COLUMN start_date VARCHAR(10)

ALTER TABLE engagements ADD COLUMN end_date VARCHAR(10)

ALTER TABLE engagements ADD COLUMN scope TEXT

ALTER TABLE engagements ADD COLUMN contract_value NUMERIC(24, 4)

ALTER TABLE engagements ADD COLUMN materiality NUMERIC(24, 4)

ALTER TABLE engagements ADD COLUMN performance_materiality NUMERIC(24, 4)

ALTER TABLE engagements ADD COLUMN deliverables TEXT

ALTER TABLE engagements ADD COLUMN deadlines TEXT

ALTER TABLE engagements ADD COLUMN archived BOOLEAN DEFAULT FALSE

CREATE INDEX ix_engagements_number ON engagements (number)

ALTER TABLE dataset_lines ADD COLUMN opening NUMERIC(24, 4)

ALTER TABLE dataset_lines ADD COLUMN mov_debit NUMERIC(24, 4)

ALTER TABLE dataset_lines ADD COLUMN mov_credit NUMERIC(24, 4)

ALTER TABLE documents ADD COLUMN review_status VARCHAR(20) DEFAULT 'pending'

ALTER TABLE documents ADD COLUMN review_note TEXT

ALTER TABLE documents ADD COLUMN reviewed_by VARCHAR(32)

ALTER TABLE documents ADD COLUMN reviewed_at VARCHAR(32)

ALTER TABLE documents ADD COLUMN version INTEGER DEFAULT 1

ALTER TABLE documents ADD COLUMN version_of VARCHAR(32)

ALTER TABLE documents ADD COLUMN page_count INTEGER

ALTER TABLE documents ADD COLUMN ocr_lang VARCHAR(20)

CREATE INDEX ix_documents_version_of ON documents (version_of)

ALTER TABLE findings ADD COLUMN ref VARCHAR(20)

ALTER TABLE findings ADD COLUMN account VARCHAR(120)

ALTER TABLE findings ADD COLUMN condition TEXT

ALTER TABLE findings ADD COLUMN criteria TEXT

ALTER TABLE findings ADD COLUMN cause TEXT

ALTER TABLE findings ADD COLUMN effect TEXT

ALTER TABLE findings ADD COLUMN financial_impact NUMERIC(24, 4)

ALTER TABLE findings ADD COLUMN risk_rating VARCHAR(10)

ALTER TABLE findings ADD COLUMN management_response TEXT

ALTER TABLE findings ADD COLUMN responsible VARCHAR(120)

ALTER TABLE findings ADD COLUMN deadline VARCHAR(10)
