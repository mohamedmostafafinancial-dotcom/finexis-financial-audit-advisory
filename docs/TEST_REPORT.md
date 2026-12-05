# FINEXIS v1.2.0 Test Report

Every line below was actually run in the build sandbox (Python 3.10, PostgreSQL 16.2 via pgserver, headless Chrome). Nothing here is assumed.

| Suite | Result |
|---|---|
| SQLite unit/API suite (`python3 -m unittest discover -s tests -p "test_*.py"`) | 186 tests, all OK (104 s) |
| PostgreSQL 16.2, same suite run per module with `FINEXIS_TEST_DATABASE_URL` | test_api 31, test_practice 18, test_practice2 22, test_calcs 5, test_engines 50, test_reference 21, then security/backup/reports/ai/workflow/access (39): all OK, 186 tests, 0 failures |
| Frontend headless Chrome (`scripts/run_frontend_tests.sh`) | 34/34 (includes admin ops card and AI offline draft), Arabic RTL and English LTR |
| Load test on PostgreSQL (`python -m scripts.smoke_and_load 15`) | 0 errors at 10, 25 and 50 concurrent users (table below) |
| Upgrade from a seeded v1.1.0 SQLite DB to 0003 | tables added, row counts identical (users 9, clients 5, engagements 5), second startup idempotent |
| Production boot against PostgreSQL (process level, not Docker) | /api/health and /api/health/ready OK, create_admin OK, login returns mfa_setup_required, boot refused without FINEXIS_SECRET_KEY |

## Areas covered by new tests
Backup/restore on SQLite and PostgreSQL (create, verify, tamper detection, restore, retention, encryption); login lockout, progressive delay, IP limit, admin notice; MFA recovery and disable; password change revokes other sessions; admin password reset; 8-role access matrix and client-portal isolation; backup path confinement; 7 new reports in AR/EN x PDF/DOCX/XLSX; AI offline, consent refused, retry, error fallback, usage and cost logging (local stub server only); workflow reopen/reassign/due date/escalation/checklist/final lock; 21 financial reference tests with independently computed expected values (NPV, IRR, payback, break-even, loan, lease, depreciation, CAPM, WACC, DCF, ECL, VAT, zakat, trial balance, journal rules, FX).

## Real defects found by these tests and fixed
1. PostgreSQL restore through the API hung forever (pg_restore waited on the request's own open transaction).
2. Unauthenticated calls to admin endpoints returned 500.
3. Backup verify/restore accepted any file path.
4. Original container config bound to 127.0.0.1 (unreachable from outside the container).
5. Password change left other sessions alive.

## Not tested
Docker build/run (no Docker daemon in sandbox). A live AI provider. Browser testing beyond headless Chrome. CPU, memory and DB connection metrics during load. External penetration test. Real client data. Restore of a backup taken on a different PostgreSQL major version.

## PERFORMANCE
Single tornado process, PostgreSQL 16.2, seeded demo data (5 clients), mixed read workload (clients, dashboard, engagements, notifications, health, client profile), 15 s per level, same machine for server, DB and load generator:
| Users | Requests | Req/s | p50 | p95 | p99 | Errors |
|---|---|---|---|---|---|---|
| 10 | 3240 | 212 | 29 ms | 84 ms | 97 ms | 0 |
| 25 | 3150 | 205 | 81 ms | 198 ms | 223 ms | 0 |
| 50 | 3000 | 189 | 161 ms | 467 ms | 582 ms | 0 |
These numbers come from a shared sandbox and are not capacity guarantees. No pagination was added; list endpoints return all rows, which is fine at demo size and untested at large size.
