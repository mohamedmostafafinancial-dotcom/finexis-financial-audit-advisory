# Deployment guide
Requirements: Python 3.10+, Chrome or Chromium (PDF; set `CHROME_BIN` if needed), Noto Naskh Arabic font, optional Tesseract for OCR (English data only unless you install `ara`).
Steps
1. `pip install -r requirements.txt`
2. `python -m scripts.genkey` and set `FINEXIS_SECRET_KEY`; set `FINEXIS_ENV=production`, `DATABASE_URL`, `FINEXIS_DATA_DIR`.
3. `python -m scripts.create_admin`, then `python -m finexis.app` behind a TLS reverse proxy.
4. Back up with `POST /api/backup` (SQLite snapshot plus checksum manifest). Restore verifies checksums.
Docker: `Dockerfile` and `docker-compose.yml` (app + PostgreSQL) are included. **They were not built or run**, and the app has **never been run against PostgreSQL**. Test both in staging first. Keep the secret key safe: losing it makes encrypted documents unreadable.
Never run demo seeding in production (it refuses).

## v1.2.0 container deployment
1. `cp .env.example .env`; set `FINEXIS_SECRET_KEY` (`python -m scripts.genkey`), `DB_PASSWORD` and the same password inside `DATABASE_URL`. 2. `docker compose up -d --build`. 3. Wait for `db` healthy, then the app healthcheck (`/api/health/ready`). 4. Create the first admin: `docker compose exec app python -m scripts.create_admin` with `FINEXIS_ADMIN_EMAIL` and `FINEXIS_ADMIN_PASSWORD` set. 5. Put a TLS reverse proxy in front and set `FINEXIS_SECURE_COOKIES=1`.
The app container runs as a non-root user; data volumes: `pgdata`, `appdata`. Back up both (see BACKUP_RESTORE_GUIDE.md).
**Docker validation status:** the Dockerfile and compose file were NOT built or run in the v1.2.0 build environment (no Docker daemon available). Only the equivalent process-level boot against PostgreSQL was run (`python -m scripts.smoke_and_load`). Run `docker compose up --build` once on a Docker host before relying on it.
