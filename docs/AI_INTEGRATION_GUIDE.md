# AI Integration Guide (v1.2.1)

The existing AI provider abstraction is preserved. A real provider is configured entirely through environment variables or GitHub Secrets.

## Settings

```
AI_PROVIDER=          # e.g. openai-compatible provider name
AI_API_KEY=
AI_MODEL=
AI_BASE_URL=
AI_TIMEOUT=60
```

Keys must never appear in source code, README, git commits, logs, the frontend bundle, or the database in plain text. The health check and error paths never include key material.

## Capabilities

Provider selection, model selection, API key configuration, timeout, retry with backoff, structured error handling, token-usage tracking, cost tracking, request logging (`ai_usage` rows), and a provider health check.

## Health check

`GET /api/ai/health` (permission `ai.use`):

- No key configured: `{"configured": false, "state": "NOT CONFIGURED"}` - the rule-based fallback stays available.
- Configured: performs a minimal real completion and reports `ok` or `error` with the exception type (never the key).

## Financial AI controls

The AI never invents figures, documents, audit evidence, or standard references; results are tied to client data sources; facts are separated from assumptions; missing data is shown; no final professional opinion is issued; reports are never auto-approved; no accounting entries are posted; client data is never modified; a human approves all output. External sharing additionally requires the admin consent gate (`ai.external_consent`).

## Validation status

- Unit, stub, and contract tests: `tests/test_ai.py` and `tests/test_ai_provider.py` cover offline behavior, the consent gate, retries, error fallback, usage/cost tracking, and the health endpoint's NOT CONFIGURED contract.
- **Real provider validation: NOT TESTED** - no API key was provided. Per the v1.2.1 spec, stub tests are not claimed as real provider tests. With a key configured, run the 18-step validation list (connection, completion, JSON output, all 12 draft kinds, error handling, timeout, rate limit, disconnection, retry, token usage) and record the results in TEST_REPORT.md.
