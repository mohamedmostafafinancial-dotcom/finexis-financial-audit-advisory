CREATE TABLE backup_records (
	id VARCHAR(32) NOT NULL, 
	created_at VARCHAR(32), 
	created_by VARCHAR(64), 
	kind VARCHAR(20), 
	dialect VARCHAR(20), 
	path VARCHAR(400), 
	size INTEGER, 
	sha256 VARCHAR(64), 
	encrypted BOOLEAN, 
	status VARCHAR(10), 
	error TEXT, 
	PRIMARY KEY (id)
)

CREATE INDEX ix_backup_records_created_at ON backup_records (created_at)

CREATE TABLE login_attempts (
	id INTEGER NOT NULL, 
	ts VARCHAR(32), 
	email VARCHAR(200), 
	ip VARCHAR(64), 
	success BOOLEAN, 
	tenant_id VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE INDEX ix_login_attempts_email ON login_attempts (email)

CREATE INDEX ix_login_attempts_ip ON login_attempts (ip)

CREATE INDEX ix_login_attempts_ts ON login_attempts (ts)

CREATE TABLE system_settings (
	"key" VARCHAR(60) NOT NULL, 
	value TEXT, 
	updated_by VARCHAR(32), 
	updated_at VARCHAR(32), 
	PRIMARY KEY ("key")
)

CREATE TABLE mfa_recovery_codes (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	code_hash VARCHAR(64) NOT NULL, 
	used BOOLEAN, 
	created_at VARCHAR(32), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

CREATE INDEX ix_mfa_recovery_codes_user_id ON mfa_recovery_codes (user_id)

CREATE TABLE ai_usage (
	id VARCHAR(32) NOT NULL, 
	ts VARCHAR(32), 
	tenant_id VARCHAR(32), 
	user_id VARCHAR(32), 
	provider VARCHAR(40), 
	kind VARCHAR(60), 
	prompt_tokens INTEGER, 
	completion_tokens INTEGER, 
	cost_usd NUMERIC(12, 6), 
	status VARCHAR(20), 
	error TEXT, 
	PRIMARY KEY (id)
)

CREATE INDEX ix_ai_usage_tenant_id ON ai_usage (tenant_id)

CREATE INDEX ix_ai_usage_ts ON ai_usage (ts)

ALTER TABLE engagements ADD COLUMN locked BOOLEAN DEFAULT 0
