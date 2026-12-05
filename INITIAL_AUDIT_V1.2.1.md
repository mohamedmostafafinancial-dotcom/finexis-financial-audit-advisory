# INITIAL AUDIT — FINEXIS v1.2.1

Date: 2026-12-06. Base branch: `feature/v1.2.0-production-readiness` (commit `69d1941`). Target branch: `feature/v1.2.1-operational-completion`.

This audit was performed **before any code change**, as required. It covers the full repository: all backend modules, all API endpoints, authentication/authorization, the frontend, Docker configuration, the AI provider layer and the email infrastructure (which does not exist yet).

## 1. Verified baseline (re-run in this environment, SQLite)

| Baseline item | v1.2.0 claim | Re-run result |
|---|---|---|
| Unit/API tests (SQLite) | 186/186 | **186/186 PASS** (2026-12-06, Python 3.10, `python3 -m unittest discover -s tests`) |
| PostgreSQL tests | 186/186 | re-run planned after changes (pgserver) |
| Browser tests | 34/34 | re-run planned after changes |
| Load test | 50 users, 0 errors, p95 467ms | re-run planned after changes |

## 2. Existing features (verified in code)

- Multi-tenant data model (tenant_id scoping everywhere), migrations 0001–0003 for SQLite and PostgreSQL.
- Auth: scrypt password hashing, password policy, sessions with expiry, TOTP MFA + single-use recovery codes, login protection (progressive delay, account lockout, IP throttling), password change with session revocation, admin password reset.
- RBAC: 11 roles with permission sets; access-matrix tests.
- Clients, engagements, risks, controls, findings, document requests (CRUD + validation); client archive/restore; 20-stage audit workflow engine with gates, separation of duties, approval events, comments/review notes; working papers with versioning and autosave; evidence upload (encrypted at rest), review, links; trial balance import (xlsx/csv) with validation and four-eyes approval; statements engine; sampling engine (5 methods, reproducible); adjusting entries; FX rates; messages; notifications (in-app); reports (13 kinds, PDF/DOCX/XLSX, AR/EN); dashboards; hash-chained audit log with verification; backup/restore (SQLite + pg_dump/pg_restore adapters); AI provider abstraction (OpenAI-compatible) with consent gate, retry, timeout, usage/cost logging, rule-based fallback always labelled as such; admin UI (backups, security limits, login attempts, AI drafts).
- Frontend: 21 sections, Arabic RTL default + English LTR, login + OTP, dashboards, calculators, workflow chevron view with start/submit/approve/return buttons, working paper editor, admin card.

## 3. Incomplete features (exist partially)

1. **Workflow UI**: backend supports stage `start/submit/approve/return` and engagement `reopen/lock/unlock/reassign/due-date/escalations`. The UI only exposes start/submit/approve/return buttons in a chevron view. Missing in UI: reject, reassign (assignee/reviewer editing), mark completed, reopen, escalate, cancel. Missing as actions: stage `reject`, stage `reopen`, stage `escalate`, engagement `complete` and `cancel` (engagement completion currently only inferred from stage approval; no explicit guarded "mark completed" action).
2. **AI provider**: abstraction exists (provider interface, config, timeout, retry, usage/cost logging, consent gate, guardrails, rule-based fallback). Missing: provider health-check endpoint, structured-JSON output mode, contract tests, real-provider validation (needs an API key — not available).
3. **Pagination**: none. All list endpoints return full result sets (e.g. `GET /api/clients` returns every row; audit log caps at 200 rows with no paging).
4. **Email**: no email infrastructure at all. Notifications are in-app only (`Notification` model). No SMTP provider, no queue, no templates, no preferences.
5. **Self-service password reset**: does not exist (admin reset and authenticated password change exist).
6. **Docker**: Dockerfile + compose written (hardened: non-root, healthcheck, pinned PG16 client). Never built or run — no Docker in the build environment. No CI workflow yet.

## 4. Missing features (to build in v1.2.1)

- Database-level pagination + sorting + filtering + search on: clients, engagements, working papers, evidence/documents, trial balance (datasets + lines), sampling runs, findings, adjusting entries, reports/deliverables, activity logs (audit log), security logs (login attempts), notifications, document requests, client queries/messages — plus frontend controls (page size, prev/next, totals, search, sort, loading and empty states, RTL-aware).
- Workflow dashboard in the UI: current/completed/pending/overdue stages, responsible user, assigned reviewer, due date, approval status, review comments, activity history; all workflow buttons wired to the real API with backend-enforced permissions.
- Email notification system: swappable SMTP provider (env config), queue with retry policy and delivery status (queued/sent/failed/suppressed), duplicate prevention, per-user notification preferences, email audit log, AR/EN RTL/LTR branded templates, hooks for the 17 required events.
- Self-service password reset: secure token (hashed storage, short expiry, single use), generic anti-enumeration response, rate limiting, session revocation, security audit log entries, UI flow.
- GitHub Actions workflow `.github/workflows/docker-validation.yml`: build, compose, migration, smoke, backup/restore, persistence, cleanup jobs.
- New tests: pagination, workflow actions/permissions, email queue/delivery (local real SMTP socket), password reset lifecycle, AI provider contract/failure handling, Docker CI (via Actions), regression, performance re-run.

## 5. Technical risks

- **Pagination vs. legacy behaviour**: existing tests and frontend expect bare arrays from list endpoints. Mitigation: endpoints keep the legacy array response unless `page`/`page_size` (or `paginate=1`) is passed; the paginated envelope is additive.
- **Sorting whitelist**: sortable columns must be whitelisted per endpoint (no arbitrary column names from the client into SQL).
- **Email failure isolation**: email sending must never break a business request. All sends go through the queue; send attempts are best-effort with status tracking. Without SMTP settings the queue stays `queued` and status reports `NOT CONFIGURED`.
- **Token security**: password-reset tokens hashed (SHA-256), 30-minute expiry, single use, generic responses, rate limited per email and per IP.
- **AI privacy**: external consent gate already exists; contract tests must assert guardrails and data minimization. No key available → real validation stays `NOT TESTED`.
- **Docker validation depends on GitHub Actions**: pushing `.github/workflows/*.yml` needs a token with the `workflow` scope; the run result is outside the local environment's control and will be reported honestly.
- **Load/performance regression**: pagination changes hot list endpoints; the load test will be re-run and compared with the 467 ms p95 baseline.

## 6. Database changes (migration 0004)

- `email_queue`: id, tenant_id, event, template, locale, to_email, to_name, subject, body_html, body_text, dedupe_key (unique), status (queued|sent|failed|suppressed), attempts, max_attempts, last_error, next_retry_at, created_at, sent_at.
- `notification_preferences`: user_id (PK), tenant_id, email_enabled, events (JSON), locale, updated_at.
- `password_reset_tokens`: id, user_id, token_hash (unique), created_at, expires_at, used, used_at, ip.
- Indexes on queue(status, next_retry_at), tokens(expires_at).

## 7. Testing plan

1. Keep the 186-test baseline green after every change (SQLite; PostgreSQL via pgserver).
2. Browser tests re-run (34/34) plus new checks for pagination controls and workflow buttons.
3. Load test re-run (10/25/50 users) vs the 467 ms p95 baseline.
4. Docker validation exclusively through GitHub Actions; real run result reported; failures fixed and re-run.
5. Honest integration table: PASS / FAIL / NOT CONFIGURED / NOT TESTED / BLOCKED per integration.

## 8. Environment facts

- No Docker daemon in this environment → Docker build/runtime cannot be validated locally.
- No SMTP credentials and no AI API key provided → real integrations stay `NOT TESTED` (per instructions, never invented and never requested in chat).
- Python 3.10, Node 22, headless Chrome available locally; `pgserver` wheel available for the PostgreSQL run.
