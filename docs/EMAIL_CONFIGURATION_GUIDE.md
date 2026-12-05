# Email Configuration Guide (v1.2.1)

FINEXIS sends real email over SMTP. No email is ever reported as sent unless an SMTP server accepted it.

## Settings (environment variables or GitHub Secrets - never in code, commits, or .env files committed to git)

```
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
SMTP_FROM_NAME=FINEXIS
SMTP_USE_TLS=true
```

Without these, the email system is in state **NOT CONFIGURED**: messages are queued and retained, nothing is reported as sent, and `GET /api/admin/email/status` says so explicitly.

## Architecture

- **Provider**: a single replaceable SMTP provider (`finexis/emailer.py`). Swapping providers means replacing one function, not the queue.
- **Queue**: every message is a durable `email_queue` row with status `queued` / `sent` / `failed` / `suppressed`.
- **Retry policy**: failed sends retry with exponential backoff (2^n minutes), up to 5 attempts, then `failed` with the last error stored.
- **Duplicate prevention**: an optional `dedupe_key` (unique) suppresses repeat sends of the same event.
- **Notification preferences**: per-user opt-out and locale (Arabic/English) at `GET/PUT /api/notifications/preferences`. Suppressed mail is recorded as `suppressed`, never as sent.
- **Audit log**: `email_sent` / `email_failed` / `email_error` entries in the security audit log.

## Events

Account creation, staff assignment, engagement creation, reviewer assignment, document request, document upload, due-date approach, overdue task, working paper submitted / approved / rejected / returned, review note added, engagement completed, report published to client, password reset, and important security alerts.

## Templates

Professional bilingual templates: Arabic RTL and English LTR, branded "FINEXIS - Mohamed Mostafa Financial Consulting".

## Admin endpoints

- `GET /api/admin/email/status` - configuration state and queue counters.
- `POST /api/admin/email/test` - sends a real test email; 409 when SMTP is not configured.
- `POST /api/admin/email/process` - processes due queue rows (also runs automatically on queue and on a schedule).
- `GET /api/admin/email/queue` - inspects the queue (paginated).

## Validation status

Unit/integration tests cover queueing, preferences, duplicate suppression, and that nothing is ever marked sent without SMTP. **Real SMTP delivery: NOT TESTED** - no SMTP credentials were provided. Configure the variables above and use `POST /api/admin/email/test` to validate against a real account.
