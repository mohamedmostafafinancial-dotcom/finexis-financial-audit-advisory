# Known Limitations - FINEXIS v1.2.1

Everything not implemented or not verified, stated plainly.

## Not tested (no credentials / no Docker in the dev environment)

1. **Real SMTP delivery: NOT TESTED.** The email system is complete (queue, retries, dedupe, preferences, templates, admin endpoints) and covered by tests that prove nothing is ever reported sent without SMTP acceptance, but no real SMTP credentials were provided, so no message was ever delivered to a real mailbox. Configure `SMTP_*` and use `POST /api/admin/email/test`.
2. **Real AI provider: NOT TESTED.** The provider layer (key config, timeout, retries, usage/cost logging, health check, consent gate) is complete and stub/contract-tested, but no API key was provided, so no real provider call was ever made. Stub tests are not claimed as provider tests.
3. **Docker: PASS on GitHub Actions (https://github.com/mohamedmostafafinancial-dotcom/finexis-financial-audit-advisory/actions/runs/47605928850); NOT TESTED locally.** Docker is unavailable in the development environment. Validation runs via `.github/workflows/docker-validation.yml` on GitHub Actions after push; the real run result is recorded in `docs/TEST_REPORT.md`. Until that run passes, Docker remains unvalidated.

## By design / known constraints

4. p95 latency regressed ~6% versus v1.2.0 (467ms -> 497ms at 50 concurrent users) due to pagination COUNT queries and email hooks. Documented in TEST_REPORT.md.
5. The audit-log integrity check detects edits and deletions in the middle of the chain, not truncation of the newest rows.
6. Password reset requires SMTP to deliver the link; without it the token email waits in the queue (admins can inspect the queue). No password is ever sent by email.
7. Rate limiting covers login and password reset; there is no general API rate limiter. Use a reverse proxy for that and for TLS termination.
8. AI output is always a draft requiring human approval; it never posts entries, never modifies client data, and is clearly labelled rule-based when no provider is configured.
9. Load testing used demo-scale data. Very large tenants (millions of rows) were not benchmarked; pagination bounds memory per request but COUNT queries on unfiltered huge tables still scan.
10. No external penetration test has been performed; security validation is the automated test suite plus code review.
11. Browser tests run in headless Chrome only; no cross-browser matrix.
