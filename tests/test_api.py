import base64, io, json, os, shutil, tempfile, time, unittest, zipfile
from tornado.testing import AsyncHTTPTestCase
from openpyxl import Workbook, load_workbook
from finexis import security as sec
from finexis.config import Settings
from finexis.app import make_app
from finexis.seed import seed
from finexis.db import Tenant, User, Client, Dataset, AuditLog
from finexis.backup import make_backup, restore_backup

PW = "Test-Passw0rd-X9"

def tb_xlsx(balanced=True):
    wb = Workbook(); ws = wb.active; ws.title = "TB"
    ws.append(["Company: fictional"]); ws.append([])
    ws.append(["Account Code", "Account Name", "Debit", "Credit"])
    ws.append(["1010", "Cash at bank", 1000, 0]); ws.append(["2010", "Accounts payable", 0, 400]); ws.append(["3010", "Share capital", 0, 600 if balanced else 500])
    ws.append(["Total", "", 1000, 1000])
    b = io.BytesIO(); wb.save(b); return b.getvalue()

class Base(AsyncHTTPTestCase):
    def get_app(self):
        self.tmp = tempfile.mkdtemp(); os.environ["FINEXIS_REQUIRE_MFA_ROLES"] = ""; os.environ["FINEXIS_ENV"] = "test"
        self.settings = Settings.__new__(Settings); Settings.__init__(self.settings)
        self.settings.env = "test"; self.settings.data_dir = self.tmp; self.settings.doc_dir = os.path.join(self.tmp, "documents_test")
        self.settings.database_url = f"sqlite:///{self.tmp}/t.db"
        if os.environ.get("FINEXIS_TEST_DATABASE_URL"):   # run the suite against PostgreSQL: schema is reset per test
            import sqlalchemy as _sa
            self.settings.database_url = os.environ["FINEXIS_TEST_DATABASE_URL"]
            _e = _sa.create_engine(self.settings.database_url)
            with _e.begin() as _c: _c.execute(_sa.text("DROP SCHEMA public CASCADE")); _c.execute(_sa.text("CREATE SCHEMA public"))
            _e.dispose()
        self.settings.secret_key = "unit-test-secret-key"
        app = make_app(self.settings); self.ctx = app.ctx
        info = seed(self.ctx["Session"], self.settings, PW); self.users = info["users"]
        return app
    def tearDown(self):
        super().tearDown(); shutil.rmtree(self.tmp, ignore_errors=True)
    def api(self, method, path, token=None, body=None, raw=False):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        r = self.fetch(path, method=method, headers=h, body=json.dumps(body) if body is not None else None, allow_nonstandard_methods=True)
        if raw: return r
        try: return r.code, json.loads(r.body)
        except Exception: return r.code, r.body
    def login(self, name, pw=PW, otp=None):
        c, b = self.api("POST", "/api/auth/login", body={"email": f"{name}@demo.finexis.invalid", "password": pw, **({"otp": otp} if otp else {})})
        return b["token"] if c == 200 else (c, b)
    def clients(self, t):
        return self.api("GET", "/api/clients", t)[1]
    def cid(self, t, name):
        return [c for c in self.clients(t) if c["name_en"].startswith(name)][0]["id"]

class TestAuth(Base):
    def test_login_logout_and_bad_password(self):
        t = self.login("analyst"); self.assertIsInstance(t, str)
        self.assertEqual(self.api("GET", "/api/auth/me", t)[1]["role"], "financial_analyst")
        self.assertEqual(self.api("GET", "/api/clients")[0], 401)
        self.api("POST", "/api/auth/logout", t); self.assertEqual(self.api("GET", "/api/auth/me", t)[0], 401)
        self.assertEqual(self.login("analyst", "wrong-password")[0], 401)

    def test_lockout_after_failures(self):
        for _ in range(5): self.login("viewer", "bad")
        self.assertEqual(self.login("viewer")[0], 423)

    def test_mfa_enrolment_and_login(self):
        t = self.login("partner")
        c, s = self.api("POST", "/api/auth/mfa/setup", t); self.assertEqual(c, 200)
        self.assertEqual(self.api("POST", "/api/auth/mfa/confirm", t, {"otp": "000000"})[0], 400)
        self.assertEqual(self.api("POST", "/api/auth/mfa/confirm", t, {"otp": sec.totp(s["secret"])})[0], 200)
        r = self.login("partner"); self.assertEqual(r[0], 401); self.assertEqual(r[1]["code"], "mfa_required")
        self.assertEqual(self.login("partner", otp="123456")[0], 401)
        self.assertIsInstance(self.login("partner", otp=sec.totp(s["secret"])), str)
        # secret is stored encrypted, never plaintext
        db = self.ctx["Session"](); u = db.query(User).filter_by(email="partner@demo.finexis.invalid").first()
        self.assertNotIn(s["secret"], u.mfa_secret_enc); db.close()

    def test_mfa_required_roles_restrict_session(self):
        self.settings.require_mfa_roles = {"system_admin"}
        t = self.login("admin"); self.assertEqual(self.api("GET", "/api/clients", t)[0], 403)
        self.assertEqual(self.api("GET", "/api/auth/me", t)[0], 200)

    def test_totp_rfc6238_vector(self):
        import base64
        secret = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(sec.totp(secret, 59, digits=8), "94287082")  # RFC 6238 SHA-1 test vector

    def test_password_policy_and_hashing(self):
        with self.assertRaises(ValueError): sec.check_password_policy("short")
        with self.assertRaises(ValueError): sec.check_password_policy("alllowercaseletters1")
        h = sec.hash_password(PW); self.assertTrue(sec.verify_password(PW, h)); self.assertFalse(sec.verify_password(PW + "x", h)); self.assertNotIn(PW, h)

class TestRBAC(Base):
    def test_viewer_cannot_write(self):
        t = self.login("viewer")
        self.assertEqual(self.api("GET", "/api/clients", t)[0], 200)
        self.assertEqual(self.api("POST", "/api/clients", t, {"name_en": "X"})[0], 403)
        self.assertEqual(self.api("POST", "/api/calc/val_dcf", t, {"inputs": {}})[0], 403)
        self.assertEqual(self.api("GET", "/api/auditlog", t)[0], 403)
        self.assertEqual(self.api("GET", "/api/users", t)[0], 403)

    def test_role_matrix(self):
        for role in sec.ROLES:
            if role != "system_admin": self.assertFalse(sec.can(role, "users.manage"), role)
        self.assertTrue(sec.can("system_admin", "anything")); self.assertFalse(sec.can("client_user", "clients.read"))
        self.assertFalse(sec.can("financial_analyst", "clients.write")); self.assertTrue(sec.can("audit_manager", "audit.review"))
        self.assertFalse(sec.can("tax_consultant", "clients.write"))

    def test_denied_attempt_is_logged(self):
        t = self.login("viewer"); self.api("POST", "/api/clients", t, {"name_en": "X"})
        a = self.login("admin"); log = self.api("GET", "/api/auditlog", a)[1]
        self.assertTrue(any(r["action"] == "access_denied" for r in log))

    def test_client_validation(self):
        t = self.login("admin")
        self.assertEqual(self.api("POST", "/api/clients", t, {"name_en": "Bad VAT", "vat_number": "123"})[0], 400)
        c, b = self.api("POST", "/api/clients", t, {"name_en": "Fictional Test Co", "vat_number": "300000000000003"}); self.assertEqual(c, 200)

class TestTenantIsolation(Base):
    def setUp(self):
        super().setUp()
        db = self.ctx["Session"](); t2 = Tenant(name="Other Firm"); db.add(t2); db.flush()
        db.add(User(tenant_id=t2.id, email="x@other.invalid", name="X", role="system_admin", password_hash=sec.hash_password(PW)))
        self.t2 = t2.id; db.commit(); db.close()
    def other(self):
        return self.api("POST", "/api/auth/login", body={"email": "x@other.invalid", "password": PW})[1]["token"]
    def test_other_tenant_sees_nothing(self):
        a = self.login("admin"); o = self.other()
        cid = self.cid(a, "Alfa")
        self.assertEqual(self.api("GET", "/api/clients", o)[1], [])
        self.assertEqual(self.api("GET", f"/api/clients/{cid}", o)[0], 404)
        self.assertEqual(self.api("PUT", f"/api/clients/{cid}", o, {"name_en": "hacked"})[0], 404)
        self.assertEqual(self.api("GET", "/api/datasets", o)[1], [])
        self.assertEqual(self.api("GET", "/api/models", o)[1], [])
        self.assertEqual(self.api("GET", "/api/documents", o)[1], [])
        self.assertEqual(self.api("POST", "/api/reports", o, {"client_id": cid, "kind": "independent_financial_analysis"})[0], 404)
        self.assertEqual(self.api("POST", "/api/ai/analyze", o, {"client_id": cid})[0], 404)
        self.assertEqual(self.api("GET", "/api/dashboard", o)[1]["kpis"]["total_clients"], 0)
        ds = self.api("GET", "/api/datasets", a)[1][0]["id"]
        self.assertEqual(self.api("GET", f"/api/datasets/{ds}", o)[0], 404)
        self.assertEqual(self.api("POST", f"/api/datasets/{ds}/approve", o)[0], 404)
        self.assertEqual(self.api("GET", "/api/auditlog", o)[1][0]["action"], "login")  # own log only
        self.assertTrue(all(r["tenant_id"] == self.t2 for r in self.api("GET", "/api/auditlog", o)[1]))
    def test_cannot_create_engagement_on_foreign_client(self):
        a = self.login("admin"); o = self.other(); cid = self.cid(a, "Alfa")
        self.assertEqual(self.api("POST", "/api/engagements", o, {"client_id": cid, "type": "audit", "title": "x"})[0], 404)

class TestClientPortalSeparation(Base):
    def setUp(self):
        super().setUp()
        a = self.login("admin"); self.a = a
        self.alfa, self.noor = self.cid(a, "Alfa"), self.cid(a, "Al Noor")
        for name, cid in (("ua", self.alfa), ("ub", self.noor)):
            self.assertEqual(self.api("POST", "/api/users", a, {"email": f"{name}@client.invalid", "name": name, "role": "client_user", "client_id": cid, "password": PW})[0], 200)
    def ct(self, n):
        return self.api("POST", "/api/auth/login", body={"email": f"{n}@client.invalid", "password": PW})[1]["token"]
    def test_client_user_is_confined(self):
        ua, ub = self.ct("ua"), self.ct("ub")
        for p in ("/api/clients", "/api/dashboard", "/api/datasets", "/api/models", "/api/auditlog", "/api/users", "/api/risks", "/api/workpapers"):
            self.assertEqual(self.api("GET", p, ua)[0], 403, p)
        s = self.api("GET", "/api/portal/summary", ua)[1]; self.assertTrue(s["client"]["name_en"].startswith("Alfa"))
        s2 = self.api("GET", "/api/portal/summary", ub)[1]; self.assertTrue(s2["client"]["name_en"].startswith("Al Noor"))
        reqs = self.api("GET", "/api/requests", ua)[1]; self.assertTrue(reqs and all(r["client_id"] == self.alfa for r in reqs))
        self.assertEqual(self.api("GET", "/api/requests", ub)[1], [])
        self.assertEqual(self.api("POST", f"/api/requests/{reqs[0]['id']}/respond", ub, {"response": "x"})[0], 404)
    def test_upload_and_review_flow_and_document_isolation(self):
        ua, ub = self.ct("ua"), self.ct("ub")
        rid = self.api("GET", "/api/requests", ua)[1][0]["id"]
        body = {"filename": "bank_conf.pdf", "content_b64": base64.b64encode(b"%PDF-1.4 fictional confirmation text enough characters here").decode(), "request_id": rid}
        c, d = self.api("POST", "/api/documents", ua, body); self.assertEqual(c, 200)
        self.assertEqual(self.api("POST", f"/api/requests/{rid}/respond", ua, {"response": "attached", "document_id": d["id"]})[1]["status"], "submitted")
        self.assertEqual(self.api("GET", f"/api/documents/{d['id']}/download", ub)[0], 404)
        self.assertEqual(self.api("GET", f"/api/documents/{d['id']}/download", ua, raw=True).body.startswith(b"%PDF"), True)
        s = self.login("senior"); self.assertEqual(self.api("POST", f"/api/requests/{rid}/review", s, {"decision": "needs_more", "note": "signed copy"})[1]["status"], "needs_more")
        # file at rest is encrypted
        db = self.ctx["Session"](); from finexis.db import Document; p = db.get(Document, d["id"]).storage_path; db.close()
        self.assertNotIn(b"%PDF", open(p, "rb").read())
    def test_client_only_sees_approved_deliverables(self):
        m = self.login("consultant"); p = self.login("partner")
        c, dl = self.api("POST", "/api/reports", m, {"client_id": self.alfa, "kind": "independent_financial_analysis", "lang": "en", "formats": ["xlsx"]}); self.assertEqual(c, 200)
        ua = self.ct("ua"); self.assertEqual(self.api("GET", "/api/deliverables", ua)[1], [])
        self.assertEqual(self.api("GET", f"/api/deliverables/{dl['id']}/file/xlsx", ua)[0], 404)
        self.assertEqual(self.api("POST", f"/api/deliverables/{dl['id']}/approve", m)[0], 409)  # preparer cannot approve
        self.assertEqual(self.api("POST", f"/api/deliverables/{dl['id']}/approve", p)[0], 200)
        self.assertEqual(len(self.api("GET", "/api/deliverables", ua)[1]), 1)
        self.assertEqual(self.api("GET", f"/api/deliverables/{dl['id']}/file/xlsx", self.ct("ub"))[0], 404)
        self.assertEqual(self.api("GET", f"/api/deliverables/{dl['id']}/file/xlsx", ua, raw=True).code, 200)

class TestImportAndApproval(Base):
    def imp(self, t, cid, data, label="FY2026"):
        return self.api("POST", "/api/datasets/import", t, {"client_id": cid, "filename": "tb.xlsx", "content_b64": base64.b64encode(data).decode(), "period_label": label, "period_end": "2026-12-31"})
    def test_import_trace_validate_approve(self):
        a = self.login("analyst"); m = self.login("manager"); cid = self.cid(a, "Gulf")
        c, ds = self.imp(a, cid, tb_xlsx()); self.assertEqual(c, 200); self.assertEqual(ds["rows"], 3)
        tr = self.api("GET", f"/api/datasets/{ds['id']}/trace", a)[1]
        self.assertEqual([(r["account"], r["sheet"], r["row"]) for r in tr], [("1010", "TB", 4), ("2010", "TB", 5), ("3010", "TB", 6)])  # totals row skipped, source rows kept
        self.assertEqual(self.api("POST", f"/api/datasets/{ds['id']}/approve", a)[0], 403)  # analyst has no approve right
        self.assertEqual(self.api("POST", f"/api/datasets/{ds['id']}/approve", m)[0], 200)
        lid = self.api("GET", "/api/datasets/" + ds["id"], a)[1]["lines"][0]["id"]
        self.assertEqual(self.api("PUT", "/api/datasets/" + ds["id"] + "/lines/" + lid, a, {"category": "cash"})[0], 409)
        c, dup = self.imp(a, cid, tb_xlsx(), "FY2026b")
        self.assertTrue(any("identical" in i["issue"] for i in dup["validation"]["issues"]))
    def test_unbalanced_blocks_approval(self):
        a = self.login("analyst"); m = self.login("manager"); cid = self.cid(a, "Gulf")
        c, ds = self.imp(a, cid, tb_xlsx(False)); self.assertEqual(c, 200); self.assertTrue(ds["validation"]["has_errors"])
        c, b = self.api("POST", f"/api/datasets/{ds['id']}/approve", m); self.assertEqual(c, 409)
        self.assertEqual(self.api("POST", "/api/calc/fsa_ratios", m, {"inputs": {"dataset_id": ds["id"]}})[0], 409)  # unapproved data cannot feed analysis
    def test_four_eyes_for_importer(self):
        m = self.login("manager"); cid = self.cid(m, "Gulf"); c, ds = self.imp(m, cid, tb_xlsx())
        self.assertEqual(self.api("POST", f"/api/datasets/{ds['id']}/approve", m)[0], 409)
    def test_bad_file_types_and_garbage(self):
        a = self.login("analyst"); cid = self.cid(a, "Gulf")
        self.assertEqual(self.api("POST", "/api/documents", a, {"client_id": cid, "filename": "x.exe", "content_b64": "AAAA"})[0], 400)
        self.assertEqual(self.api("POST", "/api/datasets/import", a, {"client_id": cid, "filename": "x.xlsx", "content_b64": base64.b64encode(b"not a zip").decode()})[0], 400)
    def test_analysis_uses_approved_data_and_dashboard(self):
        a = self.login("analyst"); cid = self.cid(a, "Alfa")
        ds = [d for d in self.api("GET", f"/api/datasets?client_id={cid}", a)[1]]
        c, r = self.api("POST", "/api/calc/fsa_ratios", a, {"inputs": {"dataset_id": ds[-1]["id"], "prior_dataset_id": ds[-2]["id"]}}); self.assertEqual(c, 200)
        ratios = {x["key"]: x for x in r["result"]["ratios"]}; self.assertIn("current_ratio", ratios); self.assertTrue(ratios["current_ratio"]["formula"])
        d = self.api("GET", f"/api/dashboard?client_id={cid}", a)[1]
        self.assertEqual([f["period"] for f in d["financial"]], ["2023", "2024", "2025"])
        d2 = self.api("GET", f"/api/dashboard?client_id={cid}&from=2025-01-01", a)[1]; self.assertEqual(len(d2["financial"]), 1)
        self.assertEqual(d["kpis"]["total_clients"], 1); self.assertEqual(self.api("GET", "/api/dashboard", a)[1]["kpis"]["total_clients"], 5)

class TestAuditWorkflow(Base):
    def test_workpaper_lifecycle_via_api(self):
        s = self.login("senior"); m = self.login("manager"); a = self.login("analyst")
        eng = [e for e in self.api("GET", "/api/engagements", s)[1] if e["type"] == "audit"][0]
        c, w = self.api("POST", "/api/workpapers", s, {"engagement_id": eng["id"], "kind": "payables", "account_balance": "123456.78"}); self.assertEqual(c, 200)
        wid = w["id"]
        self.assertEqual(self.api("POST", f"/api/workpapers/{wid}/advance", s, {"to": "prepared"})[0], 400)  # no evidence yet
        self.api("PUT", f"/api/workpapers/{wid}", s, {"test_results": "reconciled", "conclusion": "ok", "evidence": [{"doc": "stmt.pdf"}]})
        self.assertEqual(self.api("POST", f"/api/workpapers/{wid}/advance", s, {"to": "prepared"})[0], 200)
        self.assertEqual(self.api("POST", f"/api/workpapers/{wid}/advance", s, {"to": "reviewed"})[0], 400)  # same person
        self.assertEqual(self.api("POST", f"/api/workpapers/{wid}/advance", a, {"to": "reviewed"})[0], 403)  # analyst cannot review
        self.assertEqual(self.api("POST", f"/api/workpapers/{wid}/advance", m, {"to": "reviewed"})[0], 200)
        self.assertEqual(self.api("PUT", f"/api/workpapers/{wid}", s, {"conclusion": "changed"})[0], 409)  # locked after review
        comp = self.api("GET", f"/api/engagements/{eng['id']}/completion", s)[1]; self.assertFalse(comp["ready_for_completion_report"]); self.assertIn("NOT GENERATED", comp["opinion"])
    def test_models_server_recompute_and_four_eyes(self):
        c = self.login("consultant"); p = self.login("partner"); cid = self.cid(c, "Gulf")
        inp = {f["key"]: f["default"] for f in self.api("GET", "/api/calc/val_dcf/schema", c)[1]["fields"]}
        code, m = self.api("POST", "/api/models", c, {"client_id": cid, "kind": "val_dcf", "inputs": inp, "outputs": {"result": {"summary": {"enterprise_value": "999999999"}}}})
        self.assertEqual(code, 200); self.assertNotEqual(m["outputs"]["result"]["summary"]["enterprise_value"], "999999999")  # client-supplied outputs ignored
        self.assertEqual(self.api("POST", f"/api/models/{m['id']}/approve", c)[0], 409)
        self.assertEqual(self.api("POST", f"/api/models/{m['id']}/approve", p)[1]["status"], "approved")
    def test_ai_requires_approved_data_and_cannot_post(self):
        a = self.login("analyst"); cid = self.cid(a, "Alfa")
        r = self.api("POST", "/api/ai/analyze", a, {"client_id": cid, "kind": "explain_statements"})[1]
        self.assertFalse(r["can_post_entries"]); self.assertIn("DRAFT", r["status"]); self.assertTrue(r["findings"])
        for f in r["findings"]: self.assertTrue(f["citations"]); self.assertEqual(f["basis"], "actual")
        self.assertTrue(r["missing_information"])
        nid = self.api("POST", "/api/clients", self.login("admin"), {"name_en": "Empty Fictional Co"})[1]["id"]
        e = self.api("POST", "/api/ai/analyze", a, {"client_id": nid})[1]; self.assertEqual(e["findings"], []); self.assertIn("No approved", e["missing_information"][0])
        self.assertEqual(self.api("POST", "/api/ai/analyze", a, {"client_id": cid, "kind": "post_journal"})[0], 400)

class TestAuditLogAndBackup(Base):
    def test_hash_chain_detects_tampering(self):
        a = self.login("admin"); self.api("POST", "/api/clients", a, {"name_en": "Chain Test"})
        v = self.api("GET", "/api/auditlog/verify", a)[1]; self.assertTrue(v["valid"]); self.assertGreater(v["checked"], 1)
        db = self.ctx["Session"](); r = db.query(AuditLog).filter(AuditLog.action == "clients_created").first(); r.action = "something_else"; db.commit(); db.close()
        self.assertFalse(self.api("GET", "/api/auditlog/verify", a)[1]["valid"])
    def test_backup_restore_roundtrip(self):
        out = make_backup(self.settings); self.assertTrue(os.path.exists(out))
        if self.settings.database_url.startswith("sqlite"):
            os.remove(f"{self.tmp}/t.db"); n = restore_backup(self.settings, out); self.assertGreaterEqual(n, 1)
            import sqlite3; self.assertEqual(sqlite3.connect(f"{self.tmp}/t.db").execute("select count(*) from clients").fetchone()[0], 5)
        else:
            import sqlalchemy as _sa
            e = _sa.create_engine(self.settings.database_url)
            with e.begin() as c: c.execute(_sa.text("DROP SCHEMA public CASCADE")); c.execute(_sa.text("CREATE SCHEMA public"))
            e.dispose()
            n = restore_backup(self.settings, out); self.assertGreaterEqual(n, 1)
            e2 = _sa.create_engine(self.settings.database_url)
            with e2.connect() as c: self.assertEqual(c.execute(_sa.text("select count(*) from clients")).scalar(), 5)
            e2.dispose()
    def test_backup_tamper_detected(self):
        import tarfile, shutil as sh
        dbfile = "database.sqlite" if self.settings.database_url.startswith("sqlite") else "database.dump"
        out = make_backup(self.settings); d = tempfile.mkdtemp(); tarfile.open(out).extractall(d, filter="data")
        open(os.path.join(d, dbfile), "ab").write(b"x")
        bad = os.path.join(d, "bad.tar.gz")
        with tarfile.open(bad, "w:gz") as t:
            for f in (dbfile, "manifest.json"): t.add(os.path.join(d, f), f)
        with self.assertRaises(RuntimeError): restore_backup(self.settings, bad)
        sh.rmtree(d)
    def test_migrations_idempotent(self):
        from finexis.migrate import migrate, pending
        self.assertEqual(pending(self.ctx["engine"]), []); self.assertEqual(migrate(self.ctx["engine"]), [])
    def test_security_headers_and_error_hygiene(self):
        r = self.fetch("/api/health"); self.assertEqual(r.headers["X-Frame-Options"], "DENY"); self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        r = self.fetch("/api/nope", headers={"Authorization": "Bearer x"}); self.assertEqual(r.code, 404)
        r = self.fetch("/api/clients", method="POST", body="{bad", headers={"Authorization": "Bearer " + self.login("admin")}); self.assertEqual(r.code, 400)

class TestReports(Base):
    def gen(self, kind, lang, fmts):
        m = self.login("consultant"); cid = self.cid(m, "Alfa" if kind in ("independent_financial_analysis", "audit_management") else "Gulf")
        eng = [e for e in self.api("GET", "/api/engagements", m)[1] if e["client_id"] == cid]
        c, d = self.api("POST", "/api/reports", m, {"client_id": cid, "kind": kind, "lang": lang, "formats": fmts, "engagement_id": eng[0]["id"] if eng else None}); self.assertEqual(c, 200, d)
        return m, d
    def file(self, t, d, fmt):
        r = self.api("GET", f"/api/deliverables/{d['id']}/file/{fmt}", t, raw=True); self.assertEqual(r.code, 200); return r.body
    def test_all_13_kinds_generate_xlsx_docx(self):
        m = self.login("consultant"); kinds = [k["kind"] for k in self.api("GET", "/api/report-kinds", m)[1]]; self.assertEqual(len(kinds), 13)
        for k in kinds:
            for lang in ("en", "ar"):
                cid = self.cid(m, "Alfa"); c, d = self.api("POST", "/api/reports", m, {"client_id": cid, "kind": k, "lang": lang, "formats": ["docx", "xlsx"]}); self.assertEqual(c, 200, (k, d))
                wb = load_workbook(io.BytesIO(self.file(m, d, "xlsx"))); self.assertTrue(wb.sheetnames); self.assertEqual(wb["Summary"].sheet_view.rightToLeft, lang == "ar")
                self.assertTrue(zipfile.ZipFile(io.BytesIO(self.file(m, d, "docx"))).testzip() is None)
    def test_pdf_en_and_ar(self):
        for lang in ("en", "ar"):
            m, d = self.gen("independent_financial_analysis", lang, ["pdf"])
            pdf = self.file(m, d, "pdf"); self.assertTrue(pdf.startswith(b"%PDF")); path = os.path.join(self.tmp, f"r_{lang}.pdf"); open(path, "wb").write(pdf)
            import subprocess; txt = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout
            self.assertIn("Mohamed Mostafa Financial Consulting" if lang == "en" else "محمد", txt) if lang == "en" else self.assertTrue("محمد" in txt or "التحليل" in txt)
            self.assertIn("DEMONSTRATION DATA" if lang == "en" else "بيانات تجريبية", txt)
            from pypdf import PdfReader; self.assertGreaterEqual(len(PdfReader(path).pages), 4)
    def test_report_without_data_does_not_invent(self):
        a = self.login("admin"); nid = self.api("POST", "/api/clients", a, {"name_en": "Empty Fictional Co"})[1]["id"]
        c, d = self.api("POST", "/api/reports", a, {"client_id": nid, "kind": "business_valuation", "lang": "en", "formats": ["xlsx"]}); wb = load_workbook(io.BytesIO(self.file(a, d, "xlsx")))
        text = " ".join(str(c.value) for r in wb["Summary"].iter_rows() for c in r if c.value)
        self.assertIn("No saved", text) if "No saved" in text else self.assertIn("not enough approved data", text)
        c, d = self.api("POST", "/api/reports", a, {"client_id": nid, "kind": "independent_financial_analysis", "lang": "en", "formats": ["xlsx"]}); wb = load_workbook(io.BytesIO(self.file(a, d, "xlsx")))
        self.assertTrue(any("not enough approved data" in str(c.value) for r in wb["Summary"].iter_rows() for c in r))

if __name__ == "__main__":
    unittest.main()
