# Database schema
Tables: tenants, users, sessions, clients, engagements, datasets, dataset_lines, documents, info_requests, workpapers, controls, risks, findings, model_runs, deliverables, audit_log, schema_migrations.
Authoritative DDL: `migrations/0001_initial.sqlite.sql` and `migrations/0001_initial.postgresql.sql`, generated from the models by `scripts/make_migrations.py`. `finexis/migrate.py` applies pending files and records them in `schema_migrations`.
Notes
- Every business table has `tenant_id`. `users.client_id` pins client users.
- `dataset_lines` keep source sheet, source row and original values for traceability.
- `documents` store encrypted file bytes on disk, SHA-256 for duplicate detection.
- `audit_log` rows carry `prev_hash` and `hash` (hash chain). See SECURITY_POLICY.
- Status: SQLite applied and tested. The PostgreSQL file is generated but was **never run against a PostgreSQL server**.


## v1.1.0 additions (migration 0002)
engagement_stages (seq, key, status, assigned/reviewer, gates), working_papers (ref_letter, number, version, locked, approval_level, required_levels), working_paper_versions (snapshot per save), comments (review notes, resolved), approval_events, evidence_links (document <-> workpaper/finding/adjusting_entry), extracted_fields (OCR, verified_by), sampling_runs (params, population, population_hash, seed, result, evaluation), adjusting_entries (status, classification, posting_status, evidence_document_id), account_maps, fx_rates (base, quote, rate, rate_date, source), messages, notifications. New columns on clients (client_code, archive), engagements (service_category, number, materiality, performance_materiality, contract_value, archive), dataset_lines, documents (version, doc_class, review_status), findings (status workflow fields).

## v1.2.0 (migration 0003_production_readiness, SQLite and PostgreSQL scripts)
New tables: `backup_records`, `login_attempts`, `system_settings`, `mfa_recovery_codes`, `ai_usage`. New column: `engagements.locked` (default false). Existing rows are untouched; verified by upgrading a seeded v1.1.0 database (counts identical) and by re-running startup (idempotent).
