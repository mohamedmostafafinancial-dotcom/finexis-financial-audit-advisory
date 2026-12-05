# FINEXIS v1.2.0 - Initial codebase audit (before any change)

Audited: v1.1.0 at commit aabe552 (master). Scope per master prompt section 2.

## Completed functions (verified by reading code + running 126/126 SQLite tests)
- Auth: scrypt password hashing, 12-char policy, TOTP MFA, 8h sessions with revoke, simple lockout (5 fails -> 15 min, hardcoded).
- RBAC: 11 roles, permission sets, four-eyes approvals, tenant isolation in every query helper, client_user hard scope.
- Audit log: hash-chained, verify endpoint.
- Practice: client master, 11 service categories, 20-stage workflow, working papers w/ autosave + versions + risk-based 2/3-level review, evidence review + links + extraction, 5 sampling methods w/ replay, TB import w/ manual mapping + account maps, statements (IS/BS/CF/equity/notes/comparison), findings workflow, adjusting entries w/ misstatement schedule, FX engine, messages, notifications, practice dashboard.
- 46 calculators across 10 sections. 13 report kinds (PDF/DOCX/XLSX, AR/EN). Deterministic rule-based analysis module (no LLM calls). SQLite backup/restore w/ SHA-256 manifest. Versioned migrations (0001, 0002, per dialect).

## Incomplete / known problems
1. Backup service raises on PostgreSQL (SQLite-only snapshot). 2 of 126 tests fail on PG for this reason. No backup history records, no retention policy, no scheduling, no encryption option, no PG restore.
2. Login protection: fixed thresholds, no progressive delay, no IP-based limiting, no attempt log table, no admin notification on lockout, limits not configurable.
3. MFA: no recovery codes. Disable-MFA endpoint missing. Device management = session list only.
4. Reports: 7 professional kinds missing (completion memo, audit report draft, internal control assessment, working capital, cash flow & liquidity, tax & zakat, evidence & sampling).
5. AI: no provider interface, no key management, no usage/cost tracking; only 8 rule-based kinds (12 required).
6. Docker: Dockerfile + compose exist but never built or run; app runs as root; no health checks; compose has no healthcheck/dependency condition, no network isolation; tesseract Arabic data not installed.
7. Performance: never measured. List endpoints return all rows (no pagination). Dashboard aggregates in Python.
8. Reference (known-answer) financial accuracy tests: none.
9. Workflow: no overdue/escalation notifications, no reopen-with-reason, no reassign-reviewer endpoint, no due-date-change audit, no final engagement locking, completion check is workpaper-only (no findings/misstatements).
10. PG tests: 124/126 (2 backup failures above).

## Security risks
- No security notification to admins on repeated failures. - No recovery path if MFA device lost. - Backup files unencrypted on disk. - App container runs as root.

## Performance weak points
- Unbounded .all() on list endpoints (clients, engagements, documents, audit log is limited). - Dashboard/_periods_for loads all approved dataset lines per request.

## Functions needing retest after v1.2.0
Backup/restore both dialects; login flow (delay/lockout); MFA lifecycle; all 8 roles' access matrix; the 7 new reports' figures vs approved data; migration 0001->0003 upgrade path with data; Docker build/run (if a Docker host is reachable); load test 10/25/50 users.

## Rules honored during v1.2.0 work
No function deleted; no mocks as features; Decimal for money; no static figures in reports; DB stays compatible via migration 0003 (additive only); no "production ready" claim without acceptance criteria; tests are really executed and honestly reported.
