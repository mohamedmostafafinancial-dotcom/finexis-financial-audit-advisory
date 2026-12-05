# Changelog
## 1.1.0 (2026-12-05)
Added: client master, 11 service categories with numbering, 20-stage workflow with gates and segregation of duties, working papers with autosave, versions and 2/3-level review, evidence review/links/extraction, sampling (5 methods, replay), cash-flow/equity/notes statements, comparisons, AJEs with misstatement schedules, FX engine, messages/notifications, sessions, migration 0002 (SQLite+PostgreSQL scripts).
Changed: garbage .xlsx upload now returns 400 (was 500); roles engagement_partner and auditor added.
See MISSING_FEATURES.md for what is not done.

Frontend: rebuilt to 21 sections with workflow visual, working-paper editor (autosave), evidence, trial balance mapping, sampling, findings/AJE, statements, FX, portal messaging and practice dashboard; mobile CSS. CDP test 32/32.

## 1.2.0 (2026-12-06) production-readiness
Added: PostgreSQL backup/restore adapter (pg_dump/pg_restore), retention, optional encryption, scheduled backups, backup history; login protection (progressive delay, configurable lockout, IP limits, admin notifications, attempt log); MFA recovery codes, regeneration and admin/self disable; migration 0003; 8 new report kinds (AR/EN, PDF/DOCX/XLSX); AI provider layer with consent gate, offline mode, retries, usage and cost log, 12 draft kinds; workflow: reopen with reason, reassign, due-date change, overdue escalation, completion checklist, final engagement lock/unlock; /api/health/ready; Admin UI for backups, security limits, login attempts and AI drafts; load-test and smoke scripts.
Fixed: unauthenticated calls to admin endpoints returned 500 (now 401); container bound to 127.0.0.1 and was unreachable (Dockerfile now sets FINEXIS_HOST=0.0.0.0); backup verify/restore accepted arbitrary paths (now confined to the backup directory).
Changed: Dockerfile runs as non-root, has a healthcheck and PostgreSQL 16 client; compose waits for a healthy database and persists app data.
