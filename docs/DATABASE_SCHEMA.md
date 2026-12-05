# Database schema
Tables: tenants, users, sessions, clients, engagements, datasets, dataset_lines, documents, info_requests, workpapers, controls, risks, findings, model_runs, deliverables, audit_log, schema_migrations.
Authoritative DDL: `migrations/0001_initial.sqlite.sql` and `migrations/0001_initial.postgresql.sql`, generated from the models by `scripts/make_migrations.py`. `finexis/migrate.py` applies pending files and records them in `schema_migrations`.
Notes
- Every business table has `tenant_id`. `users.client_id` pins client users.
- `dataset_lines` keep source sheet, source row and original values for traceability.
- `documents` store encrypted file bytes on disk, SHA-256 for duplicate detection.
- `audit_log` rows carry `prev_hash` and `hash` (hash chain). See SECURITY_POLICY.
- Status: SQLite applied and tested. The PostgreSQL file is generated but was **never run against a PostgreSQL server**.
