# Implementation status (v1.0.0)
This file is the honest scope statement. "Done" means built and exercised by a test or a visual check listed in TEST_REPORT.

## Done
- Core: multi-tenant data model, auth, lockout, TOTP MFA, RBAC (9 roles), sessions, encrypted documents, hash-chained audit log, backup and verified restore.
- Trial balance import (xlsx/csv) with sheet/row traceability, validation, duplicate detection, classification, four-eyes approval.
- 46 calculators with bilingual forms and visible formulas: analysis 2, valuation 5, due diligence 4, feasibility 2, restructuring 3, cost 3, FP&A 3, IFRS 9, tax/Zakat 8, risk 4, audit 3.
- Dashboard (KPIs, client and date filters, SVG charts, drill-down from tiles) on approved data only.
- 13 report types in PDF, DOCX, XLSX, Arabic and English, branded. One Arabic PDF was rendered and inspected visually (RTL correct, statement line labels in Arabic after a fix).
- Client portal confined to a single client (API and UI).
- Frontend: 16 sections, AR/EN with dir switching, login with OTP field, calculator form generator, report generation and approval, heatmap, admin tools.
- Saudi tax rates (VAT 5%/15% with the 2020-07-01 change, WHT categories, Zakat 2.5%) carry ZATCA source URLs. Rates were checked against ZATCA pages on 2026-12-05. WHT effective-from dates are approximate; treat rates as configurable data and verify before relying on them.

## Partial
- Workpapers: templates and workflow exist; the UI lists workpapers but has no full editor.
- Audit and advisory UIs for entities (clients, engagements, risks, findings): list views and the heatmap only. Creation is through the API.
- Documents: text extraction and classification are rule based. OCR uses Tesseract with **English data only**, so Arabic scans are not OCR'd.
- Tax: e-invoice QR, XML validation and submission monitoring are local checks. **There is no live ZATCA/Fatoora connection.**
- Multi-currency: labels and formatting only, no FX rate feed.

## Not done / not tested
- **PostgreSQL**: DDL generated, never run against a server. Only SQLite was tested.
- **Docker / docker-compose**: written, never built or run.
- **Stack deviations from the brief**: Tornado instead of FastAPI; vanilla JS instead of React/Next.js/Tailwind; `unittest` instead of pytest; headless Chrome via DevTools instead of Playwright. Installing those was not done in the build environment.
- **AI module** is rule based and calls no LLM.
- No external penetration test, no load test, no SSO, no email delivery, no CSRF or rate limiting beyond login lockout.
- Report visuals: only one Arabic PDF and the DOCX/XLSX structure were checked. The other 12 kinds were generated and parsed in tests but not all viewed.
- Dashboard drill-down goes from KPI tiles to sections; chart bars show tooltips but do not drill.
- Mobile layout was not tested.

## v1.1.0 status (branch, not released)
Done and tested (API): P0 practice management, P1 engines. Not done: frontend rebuild, new report kinds, AI drafts, rate limiting, P2/P3 extras. Details: MISSING_FEATURES.md.


## v1.1.0 (released)
Done and tested end-to-end (API + UI): client management, engagement management, 20-stage audit workflow, working papers (create/edit/autosave/review/approve), evidence upload/review/link, trial balance import with column mapping feeding statements, reproducible sampling, findings with evidence links, controlled adjusting entries, reports from approved data, AR/EN UI, permissions and tenant isolation (126 unit/API tests, 32/32 frontend checks).
Partial: PostgreSQL (works; built-in backup is SQLite-only, pg_dump needed), OCR (accuracy limited, human verification enforced), client portal (staff-side messaging UI; client-side portal unchanged from v1.0.0).
Not in v1.1.0: the 7 new report kinds, AI drafting, login/global rate limiting, extra P2 calculators (standalone WACC/CAPM, precedent transactions, DD exposures, BOQ, standard/recipe costing, annual budget, KPI set), Docker verification.

## v1.2.0
Done: backup adapters, login protection, MFA recovery, password/session hardening, migration 0003, 8 reports, AI layer, workflow actions (API), reference tests, access matrix, hardened container files, admin UI card, load/smoke scripts.
Not done: Docker validation, live AI validation, pagination, workflow buttons in UI, self-service password reset, scheduled escalations. See PRODUCTION_READINESS_REPORT.md.
