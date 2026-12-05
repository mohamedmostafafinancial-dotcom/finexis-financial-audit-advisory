# Docker CI Guide (v1.2.1)

Docker is not available in the development environment, so Docker validation runs on GitHub Actions (free for this public repository) via `.github/workflows/docker-validation.yml`.

## What the workflow does

The spec's seven jobs run as ordered phases inside one GitHub job, because phases 2-7 operate on the containers and named volumes started in phase 2 and GitHub jobs never share Docker state. Splitting them would re-create empty volumes per job and silently invalidate the persistence test.

1. **Docker Build** - validates the Dockerfile (`docker build --check`), validates compose config, builds the app image (backend + frontend bundle), verifies exit codes, and asserts the image runs as the non-root `finexis` user, has a healthcheck, and has no secrets in its layers/history.
2. **Docker Compose** - starts PostgreSQL and the app, waits for the health checks, and verifies service connectivity and the frontend bundle.
3. **Database Migration** - verifies `schema_migrations` (including the v1.2.1 `0004_email_password_reset` tables) and creates the first admin via `scripts/create_admin.py`.
4. **Application Smoke Tests** - `scripts/ci_smoke.py`: login, MFA surface, client creation, engagement creation, working papers, evidence upload, workflow action, report generation, pagination envelope.
5. **Backup & Restore** - `scripts/ci_backup_check.py`: real backup, real restore, verification of records, relationships, and financial balances.
6. **Persistence** - restarts the containers and verifies the database records and uploaded files survive on their volumes.
7. **Cleanup** - collects logs as artifacts, fails the run if any secret leaked into logs, stops services, and prunes resources.

## Secrets

The build needs no secrets. `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL`, and the `SMTP_*` values are read from GitHub Secrets only when present; their absence never fails the build - the app reports those integrations as NOT CONFIGURED. The CI passwords in the workflow are throwaway values for ephemeral containers, marked as such.

## Running it

Push to `feature/v1.2.1-operational-completion` (or run it manually from the Actions tab). The run result is reported in TEST_REPORT.md; Docker is not claimed as tested until a real run passes. Pushing the workflow file requires a token with the `workflow` scope.
