CREATE TABLE email_queue (
	id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32), 
	user_id VARCHAR(32), 
	event VARCHAR(60), 
	template VARCHAR(60), 
	locale VARCHAR(5), 
	to_email VARCHAR(200) NOT NULL, 
	to_name VARCHAR(200), 
	subject VARCHAR(300), 
	body_html TEXT, 
	body_text TEXT, 
	dedupe_key VARCHAR(120), 
	status VARCHAR(20), 
	attempts INTEGER, 
	max_attempts INTEGER, 
	last_error TEXT, 
	next_retry_at VARCHAR(32), 
	created_at VARCHAR(32), 
	sent_at VARCHAR(32), 
	PRIMARY KEY (id)
)

CREATE UNIQUE INDEX uq_email_queue_dedupe ON email_queue (dedupe_key)

CREATE INDEX ix_email_queue_status ON email_queue (status, next_retry_at)

CREATE TABLE notification_preferences (
	user_id VARCHAR(32) NOT NULL, 
	tenant_id VARCHAR(32), 
	email_enabled BOOLEAN, 
	events TEXT, 
	locale VARCHAR(5), 
	updated_at VARCHAR(32), 
	PRIMARY KEY (user_id)
)

CREATE TABLE password_reset_tokens (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	created_at VARCHAR(32), 
	expires_at VARCHAR(32), 
	used BOOLEAN, 
	used_at VARCHAR(32), 
	ip VARCHAR(64), 
	PRIMARY KEY (id), 
	UNIQUE (token_hash)
)

CREATE INDEX ix_prt_user ON password_reset_tokens (user_id)
