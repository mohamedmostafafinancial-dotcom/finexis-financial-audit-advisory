# Password Reset Guide (v1.2.1)

Self-service password recovery. The new password is never emailed; only a single-use reset link is.

## User journey

1. "Forgot password" on the login screen.
2. Enter the account email.
3. The response is always the same generic message - it never reveals whether the account exists.
4. A recovery token is generated and the reset link is emailed (queued when SMTP is not configured).
5. The link opens the reset form (`/#reset=<token>`).
6. The token is validated (exists, unused, unexpired).
7. The user enters a new password, which must pass the password policy.
8. The token is invalidated (single use).
9. All existing sessions for the account are revoked.
10. `password_reset_requested` and `password_reset_completed` are written to the security audit log.

## Security properties

- **Cryptographically secure token**: `secrets.token_urlsafe(32)`.
- **Hashed storage**: only the SHA-256 hash is stored; the raw token exists only in the email link.
- **Short expiration**: 30 minutes.
- **Single use**: requesting a new link invalidates all previous tokens for the account.
- **Rate limiting**: max 3 requests per email per hour and 10 per IP per hour; 429 beyond that. Unknown-account requests still count toward the IP limit.
- **Account enumeration protection**: identical response for known, unknown, and malformed addresses.
- **Session revocation**: every session row for the user is deleted on reset; the response reports how many.

## Endpoints

- `POST /api/auth/password/forgot` `{email, base_url?}` - always returns the generic message.
- `POST /api/auth/password/reset` `{token, new_password}` - 400 for invalid/expired/reused tokens or weak passwords.

## Tests

`tests/test_password_reset.py`: generic-response behavior, full reset flow with session revocation, old password rejection, token reuse, bogus tokens, per-email rate limiting, and one-active-token-per-user.
