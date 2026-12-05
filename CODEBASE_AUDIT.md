# Codebase audit (v1.0.0 baseline)
Stack: Python Tornado, SQLAlchemy, SQLite default (PostgreSQL via DATABASE_URL), vanilla JS frontend, 86 unit/API tests passing at baseline (commit 8842e4c).
Kept as is: Tornado, vanilla JS, migration runner, RBAC, tenant isolation, audit log, calculators, report renderers. No framework migration was justified.
Gaps found: no client master, no engagement workflow, no working-paper editor, no evidence review, no sampling, no AJE, no FX, no cash-flow/equity statements, no manual column mapping, generic CRUD only, 16-section nav.
