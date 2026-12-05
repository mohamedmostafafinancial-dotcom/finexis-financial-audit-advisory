# Deployment guide
Requirements: Python 3.10+, Chrome or Chromium (PDF; set `CHROME_BIN` if needed), Noto Naskh Arabic font, optional Tesseract for OCR (English data only unless you install `ara`).
Steps
1. `pip install -r requirements.txt`
2. `python -m scripts.genkey` and set `FINEXIS_SECRET_KEY`; set `FINEXIS_ENV=production`, `DATABASE_URL`, `FINEXIS_DATA_DIR`.
3. `python -m scripts.create_admin`, then `python -m finexis.app` behind a TLS reverse proxy.
4. Back up with `POST /api/backup` (SQLite snapshot plus checksum manifest). Restore verifies checksums.
Docker: `Dockerfile` and `docker-compose.yml` (app + PostgreSQL) are included. **They were not built or run**, and the app has **never been run against PostgreSQL**. Test both in staging first. Keep the secret key safe: losing it makes encrypted documents unreadable.
Never run demo seeding in production (it refuses).
