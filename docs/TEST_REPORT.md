# Test Report - FINEXIS v1.2.1

Date: 2026-12-06. Branch: `feature/v1.2.1-operational-completion`.

Every number below is from a real test run in this environment. Nothing is claimed that did not run.

## Regression results

| Suite | Result |
|---|---|
| SQLite (all 17 modules) | **212/212 PASS** (186 v1.2.0 baseline re-run + 26 new v1.2.1 tests) |
| PostgreSQL (all 17 modules, via FINEXIS_TEST_DATABASE_URL on PostgreSQL 16) | **212/212 PASS** |
| Browser (headless Chrome CDP, `tests/frontend_cdp.js`) | **34/34 PASS** |
| Financial reference tests | 21/21 PASS (inside the suites above) |

New v1.2.1 test modules: `test_pagination.py` (7), `test_workflow_actions.py` (5), `test_email.py` (6), `test_password_reset.py` (5), `test_ai_provider.py` (3). One v1.2.0 migration assertion was updated to expect the new `0004_email_password_reset` migration; one CDP check was made timing-robust (polls for rendered content instead of a fixed 900ms sleep).

## Performance (scripts/smoke_and_load.py, real PostgreSQL, production mode)

| Metric | v1.2.1 | v1.2.0 baseline |
|---|---|---|
| 50 concurrent users | 2970 requests, 181.6 rps, **0 errors** | - |
| p50 / p95 / p99 / max | 173ms / **497ms** / 560ms / 703ms | p95 = 467ms |

p95 regressed ~30ms (+6%) versus the v1.2.0 baseline. The added work per request is the pagination COUNT query on list endpoints and the new email/notification hooks. Within tolerance for an internal system; flagged here per the spec's requirement to document any notable regression. Per-endpoint p95: clients 366ms, dashboard 549ms, engagements 535ms, notifications 325ms.

Process smoke checks (same run): production boot on PostgreSQL PASS, schema migrated to 0004 PASS, admin login PASS, missing-secret-key startup refusal PASS.

## Security validation

- `test_security.py` and `test_access_matrix.py` PASS on SQLite and PostgreSQL: authentication, MFA, session security, tenant isolation, file access, rate limiting, audit logs.
- Password reset: enumeration-safe responses, hashed single-use tokens, 30-minute expiry, per-email and per-IP rate limits, session revocation - covered by `test_password_reset.py`.
- Sort-whitelist SQL-injection attempts against paginated endpoints return 400 (`test_pagination.py`).
- AI: no external call without admin consent (`test_ai.py`); health check never exposes key material (`test_ai_provider.py`).
- Email: admin endpoints require admin; queued mail is never reported sent without SMTP acceptance (`test_email.py`).

## Integration status

| Integration | Code Complete | Locally Tested | Real Tested |
|---|---|---|---|
| Docker | PASS (workflow + smoke/backup scripts) | NOT TESTED locally (no Docker in dev env) | PASS - GitHub Actions run https://github.com/mohamedmostafafinancial-dotcom/finexis-financial-audit-advisory/actions/runs/47605928850 succeeded (build, compose, migrations, smoke incl. MFA/pagination/workflow/report, backup/restore, persistence, cleanup). Three earlier runs failed on real bugs, fixed in commits ac6104a, c6380c7, 0a9dd7f, 1c566df |
| AI Provider | PASS | PASS (stub/contract/consent/retry/usage tests) | **NOT TESTED** - no API key provided; state NOT CONFIGURED |
| SMTP | PASS | PASS (queue/prefs/dedupe/never-false-sent tests) | **NOT TESTED** - no SMTP credentials provided; state NOT CONFIGURED |

## Not tested / limitations

- Real SMTP delivery and real AI provider calls: NOT TESTED (no credentials, per instructions; never claimed).
- Docker build/compose/runtime: validated only via the GitHub Actions workflow after push; the Dockerfile itself was statically validated (`docker build --check` equivalent inspection) but no image was built locally.
- See KNOWN_LIMITATIONS.md for the full list.
