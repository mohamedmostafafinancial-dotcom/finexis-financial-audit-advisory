# Changelog
## 1.1.0 (2026-12-05)
Added: client master, 11 service categories with numbering, 20-stage workflow with gates and segregation of duties, working papers with autosave, versions and 2/3-level review, evidence review/links/extraction, sampling (5 methods, replay), cash-flow/equity/notes statements, comparisons, AJEs with misstatement schedules, FX engine, messages/notifications, sessions, migration 0002 (SQLite+PostgreSQL scripts).
Changed: garbage .xlsx upload now returns 400 (was 500); roles engagement_partner and auditor added.
See MISSING_FEATURES.md for what is not done.

Frontend: rebuilt to 21 sections with workflow visual, working-paper editor (autosave), evidence, trial balance mapping, sampling, findings/AJE, statements, FX, portal messaging and practice dashboard; mobile CSS. CDP test 32/32.
