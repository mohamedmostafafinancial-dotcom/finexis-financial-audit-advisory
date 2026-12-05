# Security policy
- Passwords: scrypt with per-user salt, policy check (length, mix). Lockout after 5 failed logins for 15 minutes.
- MFA: TOTP (RFC 6238). Roles in `FINEXIS_REQUIRE_MFA_ROLES` get a limited session until MFA is set up.
- Sessions: random tokens stored hashed, expiry set by configuration, revoked on logout.
- RBAC: permission matrix in `security.py`. Admin has all. `client_user` has only `portal.access` and sees only their client.
- Tenant isolation: every query is tenant scoped; foreign ids return 404.
- Documents and MFA secrets are encrypted with Fernet using `FINEXIS_SECRET_KEY`. Production will not start without it.
- Audit log: append-only, each row hashes the previous row. `GET /api/auditlog/verify` detects edits and deletions in the middle of the chain. It cannot detect truncation of the newest rows.
- Secrets: none in the repository. Demo passwords come from the environment or are random per seed.
- Not done: rate limiting beyond login lockout, CSRF tokens (bearer-token API, no cookies), TLS termination (use a reverse proxy), external penetration test, SSO.

## v1.2.0 hardening
- Login: progressive delay after failures, lockout (checked before delay), per-IP and per-user limits, all editable by the system admin; every attempt logged; admins notified on lockout.
- MFA: recovery codes (hashed), regeneration needs password, disable needs password (self) or admin.
- Admin endpoints return 401 when unauthenticated and 403 plus an `access_denied` audit entry when the role is insufficient.
- Backups: path confinement, optional encryption, history. Restore is system admin only.
- AI: key from environment only; external sharing off until an admin consents; approved data only.
- Final lock on completed engagements; unlock needs managing partner/admin and a written reason.
- Audit log: hash-chained; covers document upload/download, report generation/download, backups, AI drafts, workflow actions.
Known limits: see PRODUCTION_READINESS_REPORT.md.
