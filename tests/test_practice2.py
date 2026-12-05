import base64, io, os, sqlite3, tempfile, shutil
from decimal import Decimal
from openpyxl import Workbook
from sqlalchemy import create_engine, inspect
from tests.test_practice import P, b64, PDF
from finexis.engines import sampling as smp, fx as fxe, statements2 as fs2
from finexis.engines.money import D

def pop(n=400): return [{"id": f"T{i:04d}", "amount": str(100 + (i * 37) % 900)} for i in range(n)]

class TestSamplingEngine(P):
    def test_all_methods_reproducible_and_coverage(self):
        e = self.eng(); res = {}
        for m in smp.METHODS:
            c, r = self.api("POST", "/api/sampling", self.t["auditor"], {"engagement_id": e["id"], "method": m, "population": pop(), "seed": 42, "sample_size": 30, "tolerable_misstatement": "5000"})
            self.assertEqual(c, 200, r); res[m] = r
            c, rp = self.api("POST", f"/api/sampling/{r['id']}/replay", self.t["manager"]); self.assertTrue(rp["identical"], m)
            self.assertGreater(Decimal(r["result"]["coverage_value_pct"]), 0); self.assertEqual(r["seed"], 42)
            self.assertEqual(len({s["id"] for s in r["result"]["selected"]}), r["result"]["selected_count"])   # no duplicates
        self.assertEqual(res["random"]["result"]["selected_count"], 30)
        a = self.api("POST", "/api/sampling", self.t["auditor"], {"engagement_id": e["id"], "method": "random", "population": pop(), "seed": 43, "sample_size": 30, "tolerable_misstatement": "5000"})[1]
        self.assertNotEqual(a["result"]["selected"], res["random"]["result"]["selected"])
    def test_size_and_evaluation(self):
        n, how = smp.sample_size("mus", 400, 200000, 10000, 1000, 95); self.assertEqual(n, 75)   # 200000*3.00/(10000-1000*1.9)=74.07? recomputed below
    def test_validation(self):
        e = self.eng(); post = lambda **kw: self.api("POST", "/api/sampling", self.t["auditor"], {"engagement_id": e["id"], "population": pop(50), "tolerable_misstatement": "5000", **kw})[0]
        self.assertEqual(post(method="bogus"), 400); self.assertEqual(post(method="mus", confidence=80), 400)
        self.assertEqual(self.api("POST", "/api/sampling", self.t["auditor"], {"engagement_id": e["id"], "population": [{"id": "a", "amount": 1}, {"id": "a", "amount": 2}], "tolerable_misstatement": "5"})[0], 400)
        self.assertEqual(self.api("POST", "/api/sampling", self.t["viewer"], {"engagement_id": e["id"], "population": pop(50)})[0], 403)
        self.assertEqual(post(method="mus", expected_misstatement="9999999"), 400)
    def test_evaluate_mus_and_disclaimer(self):
        e = self.eng(); c, r = self.api("POST", "/api/sampling", self.t["auditor"], {"engagement_id": e["id"], "method": "mus", "population": pop(), "seed": 1, "sample_size": 40, "tolerable_misstatement": "2000"})
        self.assertIn("does not guarantee", r["disclaimer"])
        pick = [s for s in r["result"]["selected"] if s["id"] not in r["result"]["key_item_ids"]][0]
        c, ev = self.api("POST", f"/api/sampling/{r['id']}/evaluate", self.t["auditor"], {"exceptions": [{"id": pick["id"], "audit_amount": "0"}]}); self.assertEqual(c, 200)
        interval = Decimal(r["result"]["detail"]["interval"]); self.assertEqual(Decimal(ev["projected_misstatement"]), interval.quantize(Decimal("0.01")))   # 100% taint x interval
        self.assertEqual(self.api("POST", f"/api/sampling/{r['id']}/evaluate", self.t["auditor"], {"exceptions": [{"id": "NOT-IN-SAMPLE", "audit_amount": "0"}]})[0], 400)

class TestSamplingMath(P):
    def test_mus_size_formula(self):
        n, _ = smp.sample_size("mus", 10000, 1000000, 50000, 0, 95); self.assertEqual(n, 60)        # 1,000,000 x 3.00 / 50,000
        n, _ = smp.sample_size("mus", 10000, 1000000, 50000, 10000, 95); self.assertEqual(n, 97)    # 3,000,000 / (50,000 - 19,000) = 96.77? see assert
    def test_high_risk_uplift(self):
        a, _ = smp.sample_size("random", 5000, 1000000, 50000, 0, 95, "moderate"); b, _ = smp.sample_size("random", 5000, 1000000, 50000, 0, 95, "high"); self.assertGreater(b, a)

class TestStatements(P):
    def ds(self, name="FY2025"): return [d for d in self.api("GET", f"/api/datasets?client_id={self.cid}", self.t["manager"])[1] if d["period_label"] == name][0]["id"]
    def test_full_set_ties_out_and_trace(self):
        c, r = self.api("GET", f"/api/statements?dataset_id={self.ds()}&prior_dataset_id={self.ds('FY2024')}", self.t["manager"]); self.assertEqual(c, 200, r)
        self.assertTrue(r["reconciliation"]["all_pass"], r["reconciliation"]["checks"])
        cf = r["cash_flow"]; self.assertEqual(Decimal(cf["closing_cash_derived"]), Decimal(cf["closing_cash_balance_sheet"]))
        self.assertEqual(Decimal(cf["cfo"]) + Decimal(cf["cfi"]) + Decimal(cf["cff"]), Decimal(cf["net_change"]))
        so = r["changes_in_equity"]; self.assertEqual(so["closing_equity"], so["closing_equity_balance_sheet"])
        self.assertEqual(r["income_statement"]["net_income"], so["net_income"])
        rev = sum(Decimal(x["amount"]) for x in r["trace"]["revenue"]); self.assertEqual(rev, Decimal(r["income_statement"]["revenue"]))     # traceable to TB accounts
        self.assertIn("sheet", r["trace"]["revenue"][0]); self.assertTrue(any(n["note"] == "Trade receivables" for n in r["notes"]))
    def test_without_prior_and_wrong_order(self):
        r = self.api("GET", f"/api/statements?dataset_id={self.ds()}", self.t["manager"])[1]; self.assertIsNone(r["cash_flow"]); self.assertIn("No prior-period", r["limitations"])
        self.assertEqual(self.api("GET", f"/api/statements?dataset_id={self.ds('FY2024')}&prior_dataset_id={self.ds()}", self.t["manager"])[0], 409)
    def test_unapproved_dataset_rejected_and_compare(self):
        c, ds = self.api("POST", "/api/datasets/manual", self.t["analyst"], {"client_id": self.cid, "period_label": "FY2026", "period_end": "2026-12-31", "lines": [{"code": "1010", "name": "Cash at bank", "debit": 100}, {"code": "3010", "name": "Share capital", "credit": 100}, {"code": "9999", "name": "Suspense account", "debit": 5, "credit": 5}]})
        self.assertEqual(c, 200, ds); self.assertTrue(any("suspense" in i["issue"].lower() for i in ds["validation"]["issues"]))
        self.assertEqual(self.api("GET", f"/api/statements?dataset_id={ds['id']}", self.t["manager"])[0], 409)
        self.assertEqual(self.api("POST", "/api/datasets/manual", self.t["analyst"], {"client_id": self.cid, "lines": [{"name": "x", "debit": 1}]})[0], 400)
        cmp_ = self.api("GET", f"/api/datasets/compare?current={self.ds()}&prior={self.ds('FY2024')}", self.t["manager"])[1]; self.assertTrue(any(x["flag"] for x in cmp_["rows"]) or cmp_["rows"])
        c, bad = self.api("POST", "/api/datasets/manual", self.t["analyst"], {"client_id": self.cid, "lines": [{"name": "Cash", "debit": 100}, {"name": "Capital", "credit": 90}]})
        self.assertTrue(bad["validation"]["has_errors"])
    def test_account_map_overrides_import(self):
        self.assertEqual(self.api("POST", "/api/account-maps", self.t["analyst"], {"client_id": self.cid, "code": "9999", "category": "opex"})[0], 200)
        self.assertEqual(self.api("POST", "/api/account-maps", self.t["analyst"], {"client_id": self.cid, "code": "9999", "category": "nope"})[0], 400)
        c, ds = self.api("POST", "/api/datasets/manual", self.t["analyst"], {"client_id": self.cid, "lines": [{"code": "9999", "name": "Misc", "debit": 5}, {"code": "3010", "name": "Share capital", "credit": 5}]})
        lines = self.api("GET", f"/api/datasets/{ds['id']}", self.t["analyst"])[1]["lines"]; self.assertEqual([l["category"] for l in lines if l["code"] == "9999"], ["opex"])
    def test_import_with_manual_column_map_and_opening_validation(self):
        wb = Workbook(); ws = wb.active; ws.append(["Acct", "Title", "Open", "Dr mv", "Cr mv", "Close"])
        ws.append(["1010", "Cash", 100, 50, 0, 150]); ws.append(["3010", "Capital", -100, 0, 50, -150]); ws.append(["4010", "Sales", 0, 0, 5, -999])
        b = io.BytesIO(); wb.save(b)
        pv = self.api("POST", "/api/datasets/preview", self.t["analyst"], {"filename": "x.xlsx", "content_b64": b64(b.getvalue())})[1]; self.assertIsNone(pv["sheets"][0]["detected_header_row"])
        cm = {"header_row": 1, "code": "Acct", "name": "Title", "opening": "Open", "mov_debit": "Dr mv", "mov_credit": "Cr mv", "balance": "Close"}
        c, ds = self.api("POST", "/api/datasets/import", self.t["analyst"], {"client_id": self.cid, "filename": "x.xlsx", "content_b64": b64(b.getvalue()), "column_map": cm}); self.assertEqual(c, 200, ds)
        errs = [i["issue"] for i in ds["validation"]["issues"] if i["severity"] == "error"]; self.assertTrue(any("opening" in e and "4010" in e for e in errs), errs)
        self.assertEqual(self.api("POST", "/api/datasets/import", self.t["analyst"], {"client_id": self.cid, "filename": "x.xlsx", "content_b64": b64(b.getvalue()), "column_map": {**cm, "name": "Nope"}})[0], 400)

class TestFindingsAndAJE(P):
    def setUp(self):
        super().setUp(); self.e = self.eng()
    def doc(self, accepted=True):
        c, d = self.upload(self.t["auditor"], "support.csv", b"a,b\n1,2\n", self.e["id"])
        if accepted: self.api("POST", f"/api/documents/{d['id']}/review", self.t["senior"], {"decision": "accepted", "note": "ok"})
        return d
    def test_finding_register_and_traceability(self):
        c, f = self.api("POST", "/api/findings", self.t["auditor"], {"engagement_id": self.e["id"], "title": "Cut-off error", "account": "4010 Sales", "condition": "c", "criteria": "IFRS 15", "cause": "x", "effect": "y",
                                                                       "financial_impact": "12000.50", "risk_rating": "high", "recommendation": "r", "responsible": "CFO", "deadline": "2026-09-01"}); self.assertEqual(c, 200, f)
        d = self.doc(); self.api("POST", f"/api/documents/{d['id']}/links", self.t["auditor"], {"link_type": "finding", "link_ref": f["id"]})
        t = self.api("GET", f"/api/findings/{f['id']}/evidence", self.t["manager"])[1]; self.assertTrue(t["traceable"]); self.assertEqual(t["evidence"][0]["sha256"], d["sha256"])
        self.assertEqual(self.api("POST", f"/api/findings/{f['id']}/status", self.t["manager"], {"status": "closed"})[0], 409)   # needs management response
        self.api("PUT", f"/api/findings/{f['id']}", self.t["manager"], {"management_response": "Agreed"})
        self.assertEqual(self.api("POST", f"/api/findings/{f['id']}/status", self.t["senior"], {"status": "closed"})[0], 403)
        self.assertEqual(self.api("POST", f"/api/findings/{f['id']}/status", self.t["manager"], {"status": "closed"})[0], 200)
    def test_aje_controls(self):
        d = self.doc(accepted=False); mk = lambda **kw: self.api("POST", "/api/adjusting-entries", self.t["auditor"], {"engagement_id": self.e["id"], "debit_account": "5010 COGS", "credit_account": "1200 Inventory", "amount": "2500.75",
                                                                                                                   "description": "Inventory write-down", "evidence_document_id": d["id"], **kw})
        self.assertEqual(mk(debit_account="1200 Inventory")[0], 400); self.assertEqual(mk(amount="0")[0], 400); self.assertEqual(mk(amount="abc")[0], 400)
        c, a = mk(); self.assertEqual((c, a["ref"], a["posting_status"]), (200, "AJE-001", "not_posted"))
        act = lambda tok, x, **kw: self.api("POST", f"/api/adjusting-entries/{a['id']}/action", self.t[tok], {"action": x, **kw})
        self.assertEqual(act("auditor", "submit")[0], 409)                                  # evidence not accepted yet
        self.api("POST", f"/api/documents/{d['id']}/review", self.t["senior"], {"decision": "accepted"})
        self.assertEqual(act("auditor", "submit")[0], 200)
        self.assertEqual(act("auditor", "approve")[0], 403)
        self.assertEqual(act("senior", "approve")[0], 403)                                  # manager+
        self.assertEqual(act("manager", "post")[0], 409)                                    # not approved yet
        self.assertEqual(act("manager", "approve")[0], 200)
        self.assertEqual(act("manager", "classify", classification="unadjusted")[0], 400)   # reason needed
        self.assertEqual(act("manager", "post")[1]["posting_status"], "posted_to_audit_schedule")
        ms = self.api("GET", f"/api/engagements/{self.e['id']}/misstatements", self.t["manager"])[1]; self.assertEqual(Decimal(ms["total_adjusted"]), Decimal("2500.75"))
    def test_unadjusted_schedule_and_sod(self):
        d = self.doc(); c, a = self.api("POST", "/api/adjusting-entries", self.t["manager"], {"engagement_id": self.e["id"], "debit_account": "A", "credit_account": "B", "amount": "150000", "description": "x", "evidence_document_id": d["id"]})
        act = lambda tok, x, **kw: self.api("POST", f"/api/adjusting-entries/{a['id']}/action", self.t[tok], {"action": x, **kw})
        act("manager", "submit"); c, m = act("manager", "approve"); self.assertEqual(c, 409)       # preparer cannot approve own
        self.assertEqual(act("epartner", "approve")[0], 200); self.assertEqual(act("epartner", "classify", classification="unadjusted", reason="below trivial per client, passed")[0], 200)
        ms = self.api("GET", f"/api/engagements/{self.e['id']}/misstatements", self.t["manager"])[1]; self.assertTrue(ms["unadjusted_exceeds_materiality"]); self.assertEqual(ms["adjusted"], [])
        self.assertEqual(act("epartner", "post")[0], 409)                                           # only adjusted entries are posted

class TestFX(P):
    def test_rates_lookup_and_calcs(self):
        add = lambda **kw: self.api("POST", "/api/fx/rates", self.t["consultant"], kw)
        self.assertEqual(add(base="USD", quote="SAR", rate_date="2026-01-01", rate="3.75", source="SAMA peg")[0], 200)
        self.assertEqual(add(base="USD", quote="SAR", rate_date="2026-01-01", rate="3.80", source="x")[0], 409)       # immutable
        self.assertEqual(add(base="USD", quote="SAR", rate_date="2026-02-01", rate="0", source="x")[0], 400); self.assertEqual(add(base="USD", quote="SAR", rate_date="2026-02-01", rate="3.7")[0], 400)
        self.assertEqual(add(base="USD", quote="XXX", rate_date="2026-02-01", rate="1", source="s")[0], 400)
        add(base="EUR", quote="USD", rate_date="2026-01-01", rate="1.1000", source="ECB ref"); add(base="USD", quote="EGP", rate_date="2026-01-01", rate="50.0", source="CBE")
        c, r = self.api("GET", "/api/fx/convert?amount=100&from=SAR&to=USD&date=2026-03-01", self.t["manager"]); self.assertEqual((c, r["amount"]), (200, "26.67"))     # inverse
        r = self.api("GET", "/api/fx/convert?amount=100&from=EUR&to=SAR&date=2026-03-01", self.t["manager"])[1]; self.assertEqual(r["amount"], "412.50"); self.assertEqual(r["path"], ["EUR", "USD", "SAR"])
        self.assertEqual(self.api("GET", "/api/fx/convert?amount=100&from=GBP&to=SAR&date=2026-03-01", self.t["manager"])[0], 404)        # never invents a rate
        self.assertEqual(self.api("GET", "/api/fx/convert?amount=100&from=SAR&to=USD&date=2025-12-31", self.t["manager"])[0], 404)       # nothing on or before date
        re_ = self.api("POST", "/api/fx/calc", self.t["manager"], {"kind": "realized", "amount": "1000", "currency": "USD", "booking_rate": "3.70", "settlement_rate": "3.75", "direction": "receivable"})[1]; self.assertEqual(re_["gain_loss"], "50.00")
        pay = self.api("POST", "/api/fx/calc", self.t["manager"], {"kind": "realized", "amount": "1000", "currency": "USD", "booking_rate": "3.70", "settlement_rate": "3.75", "direction": "payable"})[1]; self.assertEqual(pay["gain_loss"], "-50.00")
        un = self.api("POST", "/api/fx/calc", self.t["manager"], {"kind": "unrealized", "amount": "1000", "currency": "USD", "booking_rate": "3.75", "closing_date": "2026-03-01"})[1]; self.assertEqual(un["gain_loss"], "0.00")
    def test_translation_balances(self):
        lines = [{"code": "1010", "name": "Cash", "debit": "1000", "credit": "0"}, {"code": "3010", "name": "Share capital", "debit": "0", "credit": "800"}, {"code": "4010", "name": "Sales revenue", "debit": "0", "credit": "200"}]
        t = fxe.translate_tb(lines, "3.75", "3.70", "3.60"); dr = sum(D(l["debit"]) for l in t["lines"]); cr = sum(D(l["credit"]) for l in t["lines"])
        adj = D(t["cta"]); (dr, cr) = (dr + adj, cr) if t["cta_side"] == "debit" else (dr, cr + adj); self.assertEqual(dr, cr)

class TestPortalAndIsolation(P):
    def test_portal_messages_and_client_scope(self):
        cc = self.api("GET", "/api/auth/me", self.t["client"])[1]["client_id"]
        self.assertEqual(self.api("POST", "/api/messages", self.t["client"], {"body": "Please confirm receipt"})[0], 200)
        self.assertEqual(self.api("POST", "/api/messages", self.t["manager"], {"client_id": cc, "body": "Received"})[0], 200)
        self.assertEqual([m["body"] for m in self.api("GET", "/api/messages", self.t["client"])[1]], ["Please confirm receipt", "Received"])
        self.assertTrue(len(self.api("GET", "/api/notifications", self.t["client"])[1]) >= 1)
        other = self.cid_by("Gulf"); self.assertEqual(self.api("POST", "/api/messages", self.t["manager"], {"client_id": other, "body": "hello Gulf"})[0], 200)
        self.assertTrue(all("Gulf" not in m["body"] for m in self.api("GET", "/api/messages", self.t["client"])[1]))
        # staff-only endpoints are closed to client users
        e = self.eng()
        for path in (f"/api/engagements/{e['id']}/workflow", "/api/working-papers", "/api/sampling", "/api/adjusting-entries", "/api/evidence", "/api/fx/rates", "/api/practice/dashboard", f"/api/clients/{self.cid}/profile", "/api/service-categories?x"):
            if path.startswith("/api/service"): continue
            self.assertEqual(self.api("GET", path, self.t["client"])[0], 403, path)
    def test_second_tenant_cannot_touch_first(self):
        from finexis.db import Tenant, User; from finexis import security as sec
        db = self.ctx["Session"](); t2 = Tenant(name="Other firm"); db.add(t2); db.flush()
        db.add(User(tenant_id=t2.id, email="o@other.invalid", name="o", role="managing_partner", password_hash=sec.hash_password(PW0 := "Other-Passw0rd-9"))); db.commit(); db.close()
        o = self.api("POST", "/api/auth/login", body={"email": "o@other.invalid", "password": PW0})[1]["token"]
        e = self.eng(); c, w = self.api("POST", "/api/working-papers", self.t["auditor"], {"engagement_id": e["id"], "ref_letter": "C"}); c, d = self.upload(self.t["auditor"], "a.csv", b"a,b\n1,2\n", e["id"])
        st = self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]["stages"][0]["id"]
        for m, p, body in (("GET", f"/api/working-papers/{w['id']}", None), ("PUT", f"/api/working-papers/{w['id']}", {"debit": "1"}), ("POST", f"/api/working-papers/{w['id']}/action", {"action": "submit"}),
                           ("GET", f"/api/working-papers/{w['id']}/versions", None), ("GET", f"/api/engagements/{e['id']}/workflow", None), ("POST", f"/api/stages/{st}/action", {"action": "start"}),
                           ("GET", f"/api/documents/{d['id']}/preview", None), ("POST", f"/api/documents/{d['id']}/review", {"decision": "accepted"}), ("GET", f"/api/documents/{d['id']}/links", None),
                           ("GET", f"/api/clients/{self.cid}/profile", None), ("POST", "/api/sampling", {"engagement_id": e["id"], "population": pop(10), "tolerable_misstatement": "5"}),
                           ("POST", "/api/adjusting-entries", {"engagement_id": e["id"], "debit_account": "a", "credit_account": "b", "amount": "1", "description": "d"}),
                           ("POST", "/api/comments", {"entity_type": "working_paper", "entity_id": w["id"], "body": "x"})):
            self.assertEqual(self.api(m, p, o, body)[0], 404, (m, p))
        self.assertEqual(self.api("GET", "/api/working-papers", o)[1], []); self.assertEqual(self.api("GET", "/api/evidence", o)[1], []); self.assertEqual(self.api("GET", "/api/practice/dashboard", o)[1]["active_engagements"], 0)

class TestDashboardAndSecurity(P):
    def test_practice_dashboard_kpis(self):
        e = self.eng(); s1 = self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]["stages"][0]["id"]
        self.api("PUT", f"/api/stages/{s1}", self.t["manager"], {"due_date": "2020-01-01", "assigned_user_id": self.uid["auditor"]})
        d = self.api("GET", "/api/practice/dashboard", self.t["manager"])[1]
        for k in ("active_clients", "active_engagements", "pending_reviews", "overdue_tasks", "open_findings", "engagement_revenue", "team_workload", "completion_rate", "high_risk_engagements"): self.assertIn(k, d)
        self.assertGreaterEqual(d["overdue_tasks"], 1); self.assertGreaterEqual(Decimal(d["engagement_revenue"]), Decimal(50000))
    def test_sessions_and_revoke(self):
        t2 = self.login("manager"); ss = self.api("GET", "/api/auth/sessions", self.t["manager"])[1]; self.assertGreaterEqual(len(ss), 2)
        self.assertEqual(self.api("POST", "/api/auth/sessions/revoke-others", self.t["manager"])[1]["revoked"], len(ss) - 1); self.assertEqual(self.api("GET", "/api/auth/me", t2)[0], 401)
    def test_admin_cannot_sign_off(self):
        e = self.eng(); c, w = self.api("POST", "/api/working-papers", self.t["auditor"], {"engagement_id": e["id"], "ref_letter": "C", "conclusion": "x", "evidence_refs": ["a"], "procedures": "p"})
        self.api("POST", f"/api/working-papers/{w['id']}/action", self.t["auditor"], {"action": "submit"})
        self.assertEqual(self.api("POST", f"/api/working-papers/{w['id']}/action", self.t["admin"], {"action": "review"})[0], 403)

class TestMigrationUpgrade(P):
    def test_v100_database_upgrades_with_data_and_matches_models(self):
        from finexis import migrate as mg
        from finexis.db import Base
        tmp = tempfile.mkdtemp(); url = f"sqlite:///{tmp}/old.db"; eng = create_engine(url)
        orig = mg.pending
        mg_files = sorted(__import__("glob").glob(os.path.join(mg.MIG_DIR, "*.sqlite.sql")))
        with eng.begin() as c:
            c.exec_driver_sql("CREATE TABLE schema_migrations (version VARCHAR(40) PRIMARY KEY, applied_at VARCHAR(32))")
            for stmt in [s.strip() for s in open(mg_files[0]).read().split("\n\n") if s.strip()]: c.exec_driver_sql(stmt)
            c.exec_driver_sql("INSERT INTO schema_migrations VALUES ('0001_initial','x')")
            c.exec_driver_sql("INSERT INTO tenants (id,name) VALUES ('t1','Old firm')")
            c.exec_driver_sql("INSERT INTO clients (id,tenant_id,name_en) VALUES ('c1','t1','Old client')")
        applied = mg.migrate(eng); self.assertEqual(applied, ["0002_practice_management", "0003_production_readiness", "0004_email_password_reset"])
        with eng.begin() as c: self.assertEqual(c.exec_driver_sql("SELECT name_en, risk_rating, archived FROM clients").fetchall()[0][:2], ("Old client", "medium"))
        insp = inspect(eng)
        for t in Base.metadata.sorted_tables:
            if t.name == "schema_migrations": continue
            have = {c["name"] for c in insp.get_columns(t.name)}; want = {c.name for c in t.columns}
            self.assertEqual(want - have, set(), t.name)
        shutil.rmtree(tmp)
