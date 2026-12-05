# Pagination Guide (v1.2.1)

FINEXIS paginates at the database level (SQL `COUNT` + `LIMIT`/`OFFSET`). Records are never pulled into Python or the browser to be sliced.

## Request contract

Add query parameters to any list endpoint. Pagination activates only when `page` or `page_size` is present; without them the endpoint returns its legacy bare array (backwards compatibility).

| Parameter | Default | Rules |
|---|---|---|
| `page` | 1 | integer >= 1; a page beyond the last page is a 400 |
| `page_size` | 25 | 1..200 |
| `sort_by` | endpoint default | must be one of the endpoint's whitelisted public sort names; anything else is a 400 and is never interpolated into SQL |
| `order` | asc | `asc` or `desc` |
| `q` | - | case-insensitive search across the endpoint's whitelisted text columns |

## Response envelope

```json
{"items": [...], "page": 1, "page_size": 25, "total_records": 137, "total_pages": 6, "has_next": true, "has_prev": false}
```

## Paginated sections

Clients, Engagements, Working Papers, Audit Evidence, Trial Balance lines, Audit Samples, Findings, Adjusting Entries, Reports/Deliverables, Activity Logs (audit log), Security Logs, Notifications, Document Requests, Client Queries, and the admin Email Queue.

## Frontend

`pagedTable()` in `frontend/app.js` renders the controls (page size, prev/next, total count, search box, sortable column headers) and re-requests the current page on every control change. Each page is a separate API request; the browser never holds the full dataset.

## Error behavior

- `page`/`page_size` non-integer or out of range: 400 with a descriptive message.
- `page` beyond the last page (when records exist): 400. An empty result set returns page 1 with zero items.
- Unknown `sort_by`: 400 listing the allowed names. This is the SQL-injection guard: only whitelisted column objects ever reach `ORDER BY`.

## Tests

`tests/test_pagination.py` covers the envelope contract, legacy mode, invalid page numbers, parameter validation, sort-whitelist injection attempts, and search, against both SQLite and PostgreSQL (via `FINEXIS_TEST_DATABASE_URL`).
