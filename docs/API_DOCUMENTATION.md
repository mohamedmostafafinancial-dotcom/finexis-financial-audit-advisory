# API
JSON over HTTP. Auth: `POST /api/auth/login {email,password,otp?}` returns a bearer token; send `Authorization: Bearer <token>`. Errors: `{"error": "...", "code"?}`. 401 unauthenticated, 403 no permission, 404 not found or other tenant, 409 workflow conflict, 423 locked.

| Area | Endpoints |
|---|---|
| Auth | POST /api/auth/login, GET /api/auth/me, POST /api/auth/logout, POST /api/auth/mfa/setup, POST /api/auth/mfa/confirm, POST /api/auth/password |
| Users | GET, POST /api/users |
| Entities | GET, POST /api/{clients,engagements,risks,controls,findings,requests}; PUT /api/{clients,engagements,risks,controls,findings}/{id}; GET /api/{clients,engagements}/{id}; GET /api/risks/heatmap; POST /api/controls/{id}/test |
| Documents | POST, GET /api/documents; GET /api/documents/{id}/download |
| Datasets | POST /api/datasets/import; GET /api/datasets[/{id}]; PUT /api/datasets/{id}/lines/{line}; POST /api/datasets/{id}/approve; GET /api/datasets/{id}/trace |
| Audit | GET /api/workpaper-templates; POST, GET /api/workpapers; PUT /api/workpapers/{id}; POST /api/workpapers/{id}/advance; GET /api/engagements/{id}/completion |
| Calculators | GET /api/calc; GET /api/calc/{key}/schema; POST /api/calc/{key}; POST, GET /api/models; GET /api/models/{id}; POST /api/models/{id}/approve; GET /api/ifrs; GET /api/tax/rates |
| Dashboard | GET /api/dashboard?client_id&from&to |
| AI | GET /api/ai/kinds; POST /api/ai/analyze |
| Reports | GET /api/report-kinds; POST /api/reports; GET /api/deliverables; POST /api/deliverables/{id}/approve; GET /api/deliverables/{id}/file/{pdf|docx|xlsx} |
| Portal | GET /api/portal/summary; POST /api/requests/{id}/respond; POST /api/requests/{id}/review |
| Admin | GET /api/auditlog, GET /api/auditlog/verify, POST /api/backup, GET /api/health |
The live list is `finexis/app.py` (`@route` decorators). Files are sent as base64 in JSON. There is no OpenAPI document.


## v1.1.0 endpoints
Clients: search/archive/restore/profile. Service categories. Engagements: category create, archive, stages/init, workflow. Stages: update, action (start/submit/approve/return). Comments and review notes, approvals. Working papers: CRUD with autosave (base_version, 409 on conflict), versions, action (submit/review/return/reject/reopen). Evidence: documents preview/review/links/versions/extract, fields verify. Datasets: preview, manual entry, account-maps, apply-maps. Statements: GET /api/statements, datasets/compare. Sampling: size, run, list, get, replay, evaluate. Findings status. Adjusting entries: create, list, action (submit/approve/reject/classify/post), misstatements. FX: rates, convert, calc. Messages, notifications, portal queries. Auth sessions list and revoke. GET /api/practice/dashboard (9 KPIs).

## v1.2.0 additions
| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | /api/health/ready | public | DB + schema readiness |
| POST | /api/backup | admin, managing partner | run backup |
| GET | /api/backups | admin, managing partner | history |
| POST | /api/backups/verify | admin, managing partner | verify archive in backup dir |
| POST | /api/backups/restore | system admin | restore archive |
| GET/PUT | /api/admin/security-settings | system admin | login-protection limits, ai.external_consent |
| GET | /api/admin/login-attempts | system admin | attempt log |
| GET | /api/ai/status, /api/ai/draft-kinds | ai.use | provider state, kinds |
| POST | /api/ai/draft | ai.use | create draft {client_id, kind} |
| GET | /api/engagements/{id}/checklist | engagements.read | completion checklist (never an opinion) |
| POST | /api/engagements/{id}/reopen | manager, partner | reopen completed engagement, reason >= 10 chars |
| POST | /api/engagements/{id}/reassign | manager, partner | partner/manager/reviewer, reason required |
| POST | /api/engagements/{id}/due-date | manager, partner | change due date, reason required |
| POST | /api/engagements/{id}/lock, /unlock | partner / managing partner | final lock; unlock needs reason |
| POST | /api/workflow/escalations/run | manager, partner | overdue notifications (once per user per day) |
Also: MFA recovery-code regeneration and disable endpoints under /api/auth/mfa/. 20 report kinds (7 new) are listed by GET /api/report-kinds.
