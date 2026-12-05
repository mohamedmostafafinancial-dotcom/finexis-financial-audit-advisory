# Backup and Restore Guide (v1.2.0)

## What a backup contains
One archive (`.tar.gz`, or `.enc` when encryption is on) holding: the database, the `documents_*` folder, generated reports, and a SHA-256 manifest. Archives are written to `<FINEXIS_DATA_DIR>/backups/`.

| Database | Method |
|---|---|
| SQLite | consistent online snapshot (sqlite3 backup API) |
| PostgreSQL | `pg_dump -Fc`; restore with `pg_restore --clean --if-exists` |

PostgreSQL needs `pg_dump` and `pg_restore` of the **same major version as the server** (the Dockerfile installs client 16 for `postgres:16`). If several clients exist, set `FINEXIS_PG_BIN_DIR` or let FINEXIS pick the matching one.

## Settings
`FINEXIS_BACKUP_KEEP` (default 10, older archives pruned), `FINEXIS_BACKUP_ENCRYPT=1` (encrypt at rest with the app key), `FINEXIS_BACKUP_INTERVAL_HOURS` (0 = scheduled backups off), `FINEXIS_PG_BIN_DIR`.

## API (system admin or managing partner; restore is system admin only)
- `POST /api/backup` run now. `GET /api/backups` history. `POST /api/backups/verify {path}` check manifest and checksums. `POST /api/backups/restore {path}`.
- Only archives inside `<data_dir>/backups` can be verified or restored.
- Every run, success or failure, is stored in `backup_records` and the audit log. The Admin screen shows the history.

## Restore procedure
1. Stop traffic to the app. 2. Take a fresh backup of the current state. 3. `POST /api/backups/verify` on the archive to restore. 4. `POST /api/backups/restore`. 5. Restart the app (migrations run at start). 6. Run `GET /api/auditlog/verify` and spot-check data.
A restore replaces current data. Keep the encryption key (`FINEXIS_SECRET_KEY`): encrypted archives cannot be restored without it.

## Off-site copy
FINEXIS does not copy archives off the server. Copy `<data_dir>/backups` to separate storage on a schedule you control, and test a restore on a spare environment at least quarterly.
