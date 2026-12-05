# Test report
Run on 2026-12-05 in the build environment (Python 3.10, SQLite, headless Chrome). These are the actual results.

| Suite | Command | Result |
|---|---|---|
| Engines (money, accounting, FSA, valuation, feasibility, restructuring, cost, FP&A, IFRS, tax, risk, QoE, audit) | `python -m unittest tests.test_engines` | 50 passed |
| Calculators (every field has an Arabic label, every calculator runs on its defaults, feasibility balance sheet balances) | `tests.test_calcs` | 5 passed |
| API: auth/MFA/lockout, RBAC, tenant isolation, client-portal separation, import and four-eyes approval, audit workflow, audit log and backup, reports | `tests.test_api` | 31 passed |
| **Backend total** | `python -m unittest discover -s tests` | **86 passed, 0 failed** |
| Frontend (headless Chrome over DevTools) | `scripts/run_frontend_tests.sh` | **27 passed, 0 failed** |

Frontend checks: demo banner, Arabic RTL default, wrong-password error, 16 nav sections, 8 KPI tiles, SVG charts, every section renders without an error box, a calculator runs and shows its trace, switch to English gives LTR, 25-cell risk heatmap, no uncaught JS exceptions, client user sees only the portal (no navigation).

Bugs found by these tests and fixed before release: f-string syntax in the test file, a report translation helper argument clash (all reports returned 500), documents saved without an id (uploads returned 500), "Total" rows imported as accounts when the label sat in the code column, dashboard start page key mismatch, a blank login after language persistence in the test profile.

Visual inspection (screenshots in `docs/screenshots/`): login, dashboard AR and EN, valuation form AR, risk heatmap EN, Arabic PDF cover and statements pages. Arabic text, RTL layout and numbers displayed correctly. The Arabic cover is a navy block inside a white page, not full bleed.

Not covered: PostgreSQL, Docker, other 12 report kinds visually, Arabic OCR, mobile layout, load, penetration testing. `test_api` includes one expected `BadZipFile` log line from the deliberate garbage-xlsx import test, which must return an error and does.

## v1.1.0 branch results (real runs, Dec 2026)
- SQLite: `python3 -m unittest discover -s tests` -> 126 tests, OK (baseline v1.0.0 was 86; tests/test_api.py garbage-.xlsx case now expects 400 instead of 500).
- PostgreSQL 14 (pgserver, schema reset per test, `FINEXIS_TEST_DATABASE_URL`): 126 tests, 124 pass, 2 errors. Both are test_backup_* : built-in backup supports SQLite only (use pg_dump). Not a data defect, but unresolved for PostgreSQL.
- Not run: Docker build (Docker unavailable), frontend CDP test for the new UI (UI not rebuilt), load/concurrency tests, production deployment tests.


## v1.1.0 final results (Dec 5, 2026, real runs)
- Unit/API (SQLite): `python3 -m unittest discover -s tests` -> 126 tests, OK.
- Frontend (headless Chrome CDP, scripts/run_frontend_tests.sh): 32/32 checks pass, including 21 nav sections, AR-RTL default, EN-LTR switch, calculator trace, risk heatmap, client portal confinement, no uncaught JS exceptions.
- PostgreSQL 14 (pgserver, schema reset per test): 126 run, 124 pass, 2 errors: test_backup_restore_roundtrip and test_backup_tamper_detected. The built-in backup is SQLite-only; PostgreSQL needs pg_dump. Known limitation, not fixed in v1.1.0.
- Not run: Docker build (Docker unavailable in the test environment), load tests, production deployment tests. No production-readiness claim is made.
