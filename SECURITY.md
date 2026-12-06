# Security
- Passwords: scrypt with per-user salt, policy check (length, mix). Lockout after 5 failed logins for 15 minutes.
- MFA: TOTP (RFC 6238). Roles in `FINEXIS_REQUIRE_MFA_ROLES` get a limited session until MFA is set up.
- Sessions: random tokens stored hashed, expiry set by configuration, revoked on logout.
- RBAC: permission matrix in `security.py`. Admin has all. `client_user` has only `portal.access` and sees only their client.
- Tenant isolation: every query is tenant scoped; foreign ids return 404.
- Documents and MFA secrets are encrypted with Fernet using `FINEXIS_SECRET_KEY`. Production will not start without it.
- Audit log: append-only, each row hashes the previous row. `GET /api/auditlog/verify` detects edits and deletions in the middle of the chain. It cannot detect truncation of the newest rows.
- Secrets: none in the repository. Demo passwords come from the environment or are random per seed.
- Not done: rate limiting beyond login lockout, CSRF tokens (bearer-token API, no cookies), TLS termination (use a reverse proxy), external penetration test, SSO.

## v1.2.1 additions
- Password reset: tokens are `secrets.token_urlsafe(32)`, stored as SHA-256 hashes only, single use, 30-minute expiry; requesting a new token invalidates previous ones; all sessions are revoked on reset; responses never reveal whether an account exists; rate limited to 3/email/hour and 10/IP/hour. The new password is never emailed.
- Email: SMTP credentials come only from environment/secrets; the queue records full delivery state and never reports "sent" without SMTP acceptance; admin email endpoints are admin-only.
- AI: the API key is read from the environment and never logged or returned by any endpoint, including the health check and error paths; external sharing requires the admin consent gate.
- Pagination: `sort_by` is whitelisted per endpoint; unknown values are rejected with 400 and never reach SQL.
- CI: the Docker workflow fails if any configured secret appears in collected logs; container runs as the non-root `finexis` user.
