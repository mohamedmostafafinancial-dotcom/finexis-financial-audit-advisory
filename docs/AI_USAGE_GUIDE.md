# AI Usage Guide (v1.2.0)

AI drafting is **optional and off by default**. With no key configured the system says "offline" and returns the deterministic rule-based draft, clearly labelled. It never fakes an AI answer.

## Configuration (environment only; keys are never stored in code, database or logs)
`FINEXIS_AI_PROVIDER=openai_compatible`, `FINEXIS_AI_API_KEY`, `FINEXIS_AI_BASE_URL`, `FINEXIS_AI_MODEL`, `FINEXIS_AI_TIMEOUT`, `FINEXIS_AI_MAX_RETRIES`, optional `FINEXIS_AI_PRICE_INPUT_PER_1K` / `FINEXIS_AI_PRICE_OUTPUT_PER_1K` for cost logging.

## Privacy control
Even with a key, data leaves the system only after an administrator enables the setting `ai.external_consent` (via security settings). Without consent the draft is rule-based and the status is `refused`.

## What is sent
Approved datasets only, up to 200 lines per dataset, truncated to 30,000 characters. Nothing from unapproved data.

## Draft kinds (12)
`GET /api/ai/draft-kinds`. Generate with `POST /api/ai/draft {client_id, kind}`. Result fields: `ai_status` (ok, offline, refused, error), `draft_text`, `status` ("DRAFT - requires human review").

## Rules
Output is always a draft for professional review. The audit-report draft never issues an opinion. Each call logs user, kind, status, tokens and cost to `ai_usage`. Provider errors retry with backoff, then fall back honestly (`error`).

## Not validated
No live provider was called during v1.2.0 testing. Provider behaviour was tested against a local stub server only.
