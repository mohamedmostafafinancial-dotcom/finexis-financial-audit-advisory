# FINEXIS – Financial Audit & Advisory Intelligence Platform v1.1.0

> v1.2.0 status: branch build, not declared Production Ready. See docs/PRODUCTION_READINESS_REPORT.md and docs/TEST_REPORT.md.

Independent platform for **Mohamed Mostafa Financial Consulting**. It has no code, database or credentials in common with any other project.
All shipped data is fictional and labelled **DEMONSTRATION DATA – FICTIONAL**.

**Read `docs/IMPLEMENTATION_STATUS.md` first.** It lists what is built, what is partial and what is not done. Test results are in `docs/TEST_REPORT.md`.

## What it does
- v1.1.0: client master with search and archive, 11 engagement service categories with auto-numbering, 20-stage audit workflow with gates and segregation of duties, working papers with autosave, optimistic versioning and 2/3-level risk-based review, evidence review/links/Arabic OCR extraction with human verification, 5-method reproducible audit sampling, adjusting entries with misstatement schedules, cash-flow/equity/notes statements, manual trial-balance column mapping, FX engine with sourced dated rates, messages/notifications, practice dashboard, session management.
- 21 navigation sections, Arabic (RTL, default) and English (LTR), currencies SAR / EGP / USD / EUR / AED / GBP.
- 46 calculators across analysis, valuation, due diligence, feasibility, restructuring, cost, FP&A, IFRS, tax/Zakat, risk and audit. Each shows its formula and inputs.
- Trial balance import with sheet/row traceability, validation, duplicate detection. Only approved datasets feed dashboards and reports.
- 13 report types as PDF, DOCX, XLSX with firm branding. A report with no approved data says so and invents nothing.
- Four-eyes approval, RBAC, tenant isolation, MFA (TOTP), encrypted documents, hash-chained audit log, client portal confined to one client, backup and verified restore.
- Rule-based AI assistant. It calls no LLM, cites its inputs and cannot post entries.

## Stack (and honest deviations)
Python 3.10, Tornado API, SQLAlchemy 2, SQLite (tested) and PostgreSQL (tested live, see TEST_REPORT: the built-in backup is SQLite-only), vanilla JS single-page frontend, headless Chrome for PDF.
It does not use FastAPI, React/Next.js, pytest or Playwright. See IMPLEMENTATION_STATUS.

## Quick start (demo)
```bash
pip install -r requirements.txt            # needs Chrome/Chromium for PDF
export FINEXIS_ENV=demo FINEXIS_DATA_DIR=./data FINEXIS_DEMO_PASSWORD='choose-a-long-password-here'
mkdir -p data && python -m scripts.seed_demo   # prints demo users; password is yours or random per run
python -m finexis.app                          # http://localhost:8080
```
Demo users: `admin|partner|manager|senior|consultant|analyst|tax|viewer|client@demo.finexis.invalid` (the `.invalid` domain cannot receive mail). No password is hardcoded.

## Production
```bash
python -m scripts.genkey                    # put the output in FINEXIS_SECRET_KEY
python -m scripts.create_admin              # first administrator
```
Production refuses to start without a secret key, and refuses to seed demo data. See `docs/DEPLOYMENT_GUIDE.md`. Docker files are provided but were **not built or run** in the build environment.

## Tests
```bash
python -m unittest discover -s tests       # 86 tests
scripts/run_frontend_tests.sh              # headless Chrome UI test, needs node 22
```
