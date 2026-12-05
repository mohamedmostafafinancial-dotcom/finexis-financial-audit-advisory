# Project architecture
Layers: `finexis/engines/*` (pure Decimal calculation, no I/O) -> `finexis/calcs.py` (46 calculators with bilingual field schemas) -> `finexis/app.py` (Tornado, regex router, 53 routes) -> `frontend/` (vanilla JS SPA).
Supporting modules: `db.py` models, `security.py`, `docs.py` (import, extraction, OCR, classification), `ai.py`, `reports.py`, `backup.py`, `migrate.py`, `seed.py`.

Rules that shape the design
- **One source of truth for numbers.** Dashboards, calculators and reports read approved trial-balance datasets. Saved models are recomputed server side so stored output always matches stored inputs.
- **Money is `Decimal`**, stored as text-backed `Money` type. No floats in engines.
- **Every request is tenant scoped** (`h.q()` filters by tenant). Client users are additionally pinned to one client.
- **Approvals are four-eyes**: the importer or preparer cannot approve their own dataset, model or deliverable.
- **No invented data.** Missing inputs produce empty results or explicit warnings.
- Frontend builds the DOM with `textContent` only (no `innerHTML`), so stored text cannot inject script.
