import base64, json, io
from decimal import Decimal
from openpyxl import Workbook
from tests.test_api import Base, PW, tb_xlsx

def b64(b): return base64.b64encode(b).decode()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"

class P(Base):
    def setUp(self):
        super().setUp()
        self.t = {n: self.login(n) for n in ("admin", "partner", "manager", "senior", "analyst", "consultant", "viewer", "client")}
        # engagement partner and auditor via admin
        for n, r in (("epartner", "engagement_partner"), ("auditor", "auditor"), ("auditor2", "auditor")):
            c, b = self.api("POST", "/api/users", self.t["admin"], {"email": f"{n}@demo.finexis.invalid", "name": n, "role": r, "password": PW}); assert c == 200, b
            self.t[n] = self.login(n)
        self.cid = self.cid_("Alfa")
        c, me = self.api("GET", "/api/users", self.t["admin"]); self.uid = {u["email"].split("@")[0]: u["id"] for u in me}
    def cid_(self, n): return self.cid_by(n)
    def cid_by(self, n): return [c for c in self.clients(self.t["manager"]) if c["name_en"].startswith(n)][0]["id"]
    def eng(self, risk="medium", **kw):
        c, e = self.api("POST", "/api/engagements", self.t["manager"], {"client_id": self.cid, "service_category": "external_audit", "risk_level": risk, "start_date": "2026-01-01", "end_date": "2026-06-30",
                                                                         "contract_value": "50000", "materiality": "100000", "performance_materiality": "75000", **kw})
        self.assertEqual(c, 200, e); return e
    def upload(self, tok, name, data, eid=None, **kw):
        return self.api("POST", "/api/documents", tok, {"client_id": self.cid, "engagement_id": eid, "filename": name, "content_b64": b64(data), **kw})

class TestClients(P):
    def test_crud_search_archive_profile(self):
        c, cl = self.api("POST", "/api/clients", self.t["manager"], {"name_en": "Test Co (fictional)", "country": "SA", "cr_number": "1010999999", "vat_number": "300999999900003", "industry": "retail", "risk_rating": "high",
                                                                    "contacts": [{"name": "A", "email": "a@x.invalid"}], "city": "Jeddah"})
        self.assertEqual(c, 200, cl); self.assertTrue(cl["client_code"].startswith("CL-"))
        self.assertEqual(self.api("POST", "/api/clients", self.t["manager"], {"name_en": "Dup", "cr_number": "1010999999"})[0], 409)
        self.assertEqual(self.api("POST", "/api/clients", self.t["manager"], {"name_en": "Bad", "vat_number": "123"})[0], 400)
        self.assertEqual(self.api("POST", "/api/clients", self.t["manager"], {"name_en": "Bad", "cr_number": "12"})[0], 400)
        self.assertEqual(self.api("POST", "/api/clients", self.t["viewer"], {"name_en": "x"})[0], 403)
        c, r = self.api("GET", "/api/clients?q=jeddah", self.t["manager"]); self.assertEqual([x["id"] for x in r], [cl["id"]])
        self.assertEqual(self.api("GET", "/api/clients?risk=high", self.t["manager"])[1][0]["id"], cl["id"])
        self.assertEqual(self.api("PUT", f"/api/clients/{cl['id']}", self.t["manager"], {"city": "Riyadh"})[1]["city"], "Riyadh")
        p = self.api("GET", f"/api/clients/{cl['id']}/profile", self.t["manager"])[1]
        self.assertTrue(any(h_["action"] == "clients_updated" for h_ in p["history"])); self.assertIn("composite_score", p["risk_profile"])
        self.assertEqual(self.api("POST", f"/api/clients/{cl['id']}/archive", self.t["analyst"])[0], 403)
        self.assertEqual(self.api("POST", f"/api/clients/{cl['id']}/archive", self.t["manager"])[0], 200)
        self.assertNotIn(cl["id"], [x["id"] for x in self.api("GET", "/api/clients", self.t["manager"])[1]])
        self.assertIn(cl["id"], [x["id"] for x in self.api("GET", "/api/clients?archived=1", self.t["manager"])[1]])
    def test_archive_blocked_by_open_engagement(self):
        self.eng(); self.assertEqual(self.api("POST", f"/api/clients/{self.cid}/archive", self.t["manager"])[0], 409)

class TestEngagements(P):
    def test_create_validate_number_and_stages(self):
        e = self.eng(); self.assertRegex(e["number"], r"^ENG-2026-\d{3}$"); self.assertEqual(e["type"], "audit")
        w = self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]; self.assertEqual(w["total"], 20); self.assertEqual(w["current_stage"], 1)
        for bad in ({"service_category": "nope"}, {"end_date": "2025-01-01"}, {"performance_materiality": "999999"}, {"contract_value": "-1"}, {"partner_id": self.uid["analyst"]}):
            c, _ = self.api("POST", "/api/engagements", self.t["manager"], {"client_id": self.cid, "service_category": "external_audit", "start_date": "2026-01-01", "materiality": "100", **bad}); self.assertEqual(c, 400, bad)
        c, ia = self.api("POST", "/api/engagements", self.t["manager"], {"client_id": self.cid, "service_category": "cost_consulting"}); self.assertEqual(c, 200)
        self.assertEqual(self.api("GET", f"/api/engagements/{ia['id']}/workflow", self.t["manager"])[1]["total"], 0)
        self.assertEqual(len(self.api("GET", "/api/service-categories", self.t["manager"])[1]), 11)
    def test_foreign_client_rejected(self):
        # other tenant isolation covered in TestTenantIsolation; here a client_user cannot create engagements
        self.assertEqual(self.api("POST", "/api/engagements", self.t["client"], {"client_id": self.cid, "service_category": "external_audit"})[0], 403)

class TestWorkflow(P):
    def stage(self, e, n): return self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]["stages"][n - 1]
    def act(self, sid, tok, a, reason=None): return self.api("POST", f"/api/stages/{sid}/action", tok, {"action": a, **({"reason": reason} if reason else {})})
    def test_sequential_gates_sod_and_history(self):
        e = self.eng(); s1, s2 = self.stage(e, 1), self.stage(e, 2)
        self.assertEqual(self.act(s2["id"], self.t["auditor"], "start")[0], 409)          # previous not approved
        self.assertEqual(self.act(s1["id"], self.t["auditor"], "start")[0], 200)
        self.assertEqual(self.act(s1["id"], self.t["auditor"], "submit")[0], 200)
        self.assertEqual(self.act(s1["id"], self.t["auditor"], "approve")[0], 403)        # auditor lacks audit.review
        self.assertEqual(self.act(s1["id"], self.t["senior"], "return")[0], 400)          # reason required
        self.assertEqual(self.act(s1["id"], self.t["senior"], "return", "needs more")[1]["status"], "returned")
        self.act(s1["id"], self.t["auditor"], "start"); self.act(s1["id"], self.t["auditor"], "submit")
        r = self.act(s1["id"], self.t["senior"], "approve"); self.assertEqual(r[1]["status"], "approved")
        self.assertEqual([a["action"] for a in r[1]["approval_history"]], ["start", "submit", "return", "start", "submit", "approve"])
        # stage 2 gate: independence flag
        self.act(s2["id"], self.t["auditor"], "start"); c, m = self.act(s2["id"], self.t["auditor"], "submit"); self.assertEqual(c, 409); self.assertIn("independence", m["error"])
        self.api("PUT", f"/api/engagements/{e['id']}", self.t["manager"], {"acceptance": {"independence_assessed": True}})
        self.assertEqual(self.act(s2["id"], self.t["auditor"], "submit")[0], 200)
        self.assertEqual(self.act(s2["id"], self.t["senior"], "approve")[0], 200)
        w = self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]; self.assertEqual(w["approved"], 2); self.assertEqual(w["current_stage"], 3); self.assertEqual(w["completion_pct"], 10)
    def test_assignee_cannot_approve_own_stage(self):
        e = self.eng(); s1 = self.stage(e, 1)
        self.act(s1["id"], self.t["senior"], "start"); self.act(s1["id"], self.t["senior"], "submit")
        c, m = self.act(s1["id"], self.t["senior"], "approve"); self.assertEqual(c, 409); self.assertIn("separation", m["error"])
    def test_cannot_complete_engagement_early(self):
        e = self.eng(); self.assertEqual(self.api("PUT", f"/api/engagements/{e['id']}", self.t["manager"], {"status": "completed"})[0], 409)
    def test_overdue_flag(self):
        e = self.eng(); s1 = self.stage(e, 1)
        self.api("PUT", f"/api/stages/{s1['id']}", self.t["manager"], {"due_date": "2020-01-01", "assigned_user_id": self.uid["auditor"], "reviewer_id": self.uid["senior"]})
        w = self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]; self.assertEqual(w["overdue_count"], 1)
        self.assertEqual(self.api("PUT", f"/api/stages/{s1['id']}", self.t["manager"], {"assigned_user_id": self.uid["senior"]})[0], 400)  # same as reviewer

class TestWorkingPapers(P):
    def mk(self, e, **kw):
        c, w = self.api("POST", "/api/working-papers", self.t["auditor"], {"engagement_id": e["id"], "ref_letter": "C", "opening": "1000", "debit": "500", "credit": "200", **kw}); self.assertEqual(c, 200, w); return w
    def prep(self, w, tok="auditor"):
        self.api("PUT", f"/api/working-papers/{w['id']}", self.t[tok], {"base_version": w["version"], "conclusion": "No exceptions", "evidence_refs": ["Bank conf 1"]})
    def test_editor_closing_versions_conflict(self):
        e = self.eng(); w = self.mk(e); self.assertEqual(w["number"], "C-1"); self.assertEqual(Decimal(w["closing"]), Decimal("1300"))
        self.assertIn("bank", w["procedures"].lower()); self.assertEqual(w["version"], 1)
        c, w2 = self.api("PUT", f"/api/working-papers/{w['id']}", self.t["auditor"], {"base_version": 1, "debit": "700", "objectives": "x"}); self.assertEqual(c, 200); self.assertEqual(w2["version"], 2); self.assertEqual(Decimal(w2["closing"]), Decimal("1500"))
        c, w3 = self.api("PUT", f"/api/working-papers/{w['id']}", self.t["auditor"], {"base_version": 1, "debit": "1"}); self.assertEqual(c, 409); self.assertEqual(w3["code"], "version_conflict")
        self.assertEqual(self.api("PUT", f"/api/working-papers/{w['id']}", self.t["auditor"], {"base_version": 2, "debit": "700"})[1]["version"], 2)   # no change, no new version
        vs = self.api("GET", f"/api/working-papers/{w['id']}/versions", self.t["auditor"])[1]; self.assertEqual([v["version"] for v in vs], [1, 2]); self.assertIn("debit", vs[1]["changed_fields"])
        self.assertEqual(self.api("PUT", f"/api/working-papers/{w['id']}", self.t["auditor"], {"debit": "abc"})[0], 400)
        self.assertEqual(self.api("PUT", f"/api/working-papers/{w['id']}", self.t["viewer"], {"debit": "1"})[0], 403)
        self.assertEqual(self.api("GET", f"/api/working-papers/{w['id']}", self.t["client"])[0], 403)
    def test_review_levels_sod_lock_reopen(self):
        e = self.eng(); w = self.mk(e); wid = w["id"]; act = lambda tok, a, r=None: self.api("POST", f"/api/working-papers/{wid}/action", self.t[tok], {"action": a, **({"reason": r} if r else {})})
        self.assertEqual(act("auditor", "submit")[0], 409)                               # no conclusion/evidence yet
        self.prep(w); c, r = act("auditor", "submit"); self.assertEqual(c, 200); self.assertEqual(r["status"], "submitted"); self.assertEqual(r["required_levels"], [1, 2])
        self.assertEqual(self.api("PUT", f"/api/working-papers/{wid}", self.t["auditor"], {"conclusion": "changed"})[0], 409)   # locked
        self.assertEqual(act("auditor", "review")[0], 403)
    def test_review_chain(self):
        e = self.eng(); w = self.mk(e); wid = w["id"]; act = lambda tok, a, r=None: self.api("POST", f"/api/working-papers/{wid}/action", self.t[tok], {"action": a, **({"reason": r} if r else {})})
        self.prep(w); act("auditor", "submit")
        c, r = act("senior", "review"); self.assertEqual((c, r["status"], r["next_review_level"]), (200, "in_review", 2))
        c, m = act("senior", "review"); self.assertEqual(c, 403)                         # level 2 needs manager
        c, r = act("manager", "review"); self.assertEqual((c, r["status"], r["locked"]), (200, "approved", True))
        self.assertEqual(self.api("PUT", f"/api/working-papers/{wid}", self.t["auditor"], {"conclusion": "x"})[0], 409)
        self.assertEqual(act("senior", "reopen", "because of new evidence")[0], 403)     # manager+ only
        self.assertEqual(act("manager", "reopen", "short")[0], 400)
        c, r = act("manager", "reopen", "new bank confirmation received"); self.assertEqual((c, r["status"], r["version"]), (200, "returned", 3))
        h = self.api("GET", f"/api/approvals?entity_type=working_paper&entity_id={wid}", self.t["manager"])[1]
        self.assertEqual([x["action"] for x in h], ["submit", "review", "review", "reopen"]); self.assertTrue(all(x["user"] for x in h))
    def test_high_risk_needs_partner_and_distinct_reviewers(self):
        e = self.eng(risk="high"); w = self.mk(e); wid = w["id"]; act = lambda tok, a, r=None: self.api("POST", f"/api/working-papers/{wid}/action", self.t[tok], {"action": a, **({"reason": r} if r else {})})
        self.prep(w); self.assertEqual(act("auditor", "submit")[1]["required_levels"], [1, 2, 3])
        act("senior", "review"); act("manager", "review")
        c, m = act("manager", "review"); self.assertIn(c, (409, 403))
        c, r = act("epartner", "review"); self.assertEqual((c, r["status"]), (200, "approved"))
    def test_preparer_cannot_review_and_return_needs_reason_and_notes_block(self):
        e = self.eng(); w = self.mk(e); wid = w["id"]; act = lambda tok, a, r=None: self.api("POST", f"/api/working-papers/{wid}/action", self.t[tok], {"action": a, **({"reason": r} if r else {})})
        self.api("PUT", f"/api/working-papers/{wid}", self.t["senior"], {"base_version": 1, "conclusion": "ok", "evidence_refs": ["x"]}); act("senior", "submit")   # senior is preparer
        c, m = act("senior", "review"); self.assertEqual(c, 409); self.assertIn("separation", m["error"])
        self.assertEqual(act("manager", "return")[0], 400)
        c, n = self.api("POST", "/api/comments", self.t["manager"], {"entity_type": "working_paper", "entity_id": wid, "kind": "review_note", "body": "explain variance"}); self.assertEqual(c, 200)
        c, m = act("manager", "review"); self.assertEqual(c, 409)                        # unresolved note blocks (also level 1 needs senior..)
        self.assertEqual(act("manager", "return", "see note")[1]["status"], "returned")
        self.assertEqual(self.api("POST", f"/api/comments/{n['id']}/resolve", self.t["manager"])[0], 409)      # raiser cannot resolve
        self.assertEqual(self.api("POST", f"/api/comments/{n['id']}/resolve", self.t["senior"])[0], 200)

class TestEvidence(P):
    def test_upload_types_magic_dupe_version_review_links(self):
        e = self.eng(); t = self.t["auditor"]
        c, d = self.upload(t, "bank.pdf", PDF, e["id"]); self.assertEqual(c, 200, d)
        self.assertEqual(self.upload(t, "evil.pdf", b"MZ not a pdf", e["id"])[0], 400)
        self.assertEqual(self.upload(t, "x.exe", b"abc", e["id"])[0], 400)
        c, d2 = self.upload(t, "bank_copy.pdf", PDF, e["id"]); self.assertEqual(d2["duplicate_of"], d["id"])
        c, v2 = self.upload(t, "bank_v2.pdf", PDF + b" ", e["id"], version_of=d["id"]); self.assertEqual(v2["version"], 2)
        self.assertEqual([x["version"] for x in self.api("GET", f"/api/documents/{v2['id']}/versions", t)[1]], [1, 2])
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/review", t, {"decision": "accepted"})[0], 403)       # no evidence.review
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/review", self.t["senior"], {"decision": "rejected"})[0], 400)
        r = self.api("POST", f"/api/documents/{d['id']}/review", self.t["senior"], {"decision": "accepted", "note": "ok"}); self.assertEqual(r[1]["review_status"], "accepted")
        c, w = self.api("POST", "/api/working-papers", t, {"engagement_id": e["id"], "ref_letter": "C"})
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/links", t, {"link_type": "workpaper", "link_ref": w["id"]})[0], 200)
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/links", t, {"link_type": "workpaper", "link_ref": w["id"]})[0], 409)
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/links", t, {"link_type": "account", "link_ref": "1010"})[0], 200)
        self.assertEqual(self.api("GET", f"/api/working-papers/{w['id']}", t)[1]["attachments"][0]["document_id"], d["id"])
        self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/links", t, {"link_type": "bogus", "link_ref": "1"})[0], 400)
        s = self.api("GET", "/api/evidence?q=bank", t)[1]; self.assertGreaterEqual(len(s), 2)
    def test_uploader_cannot_accept_own(self):
        c, d = self.upload(self.t["senior"], "a.csv", b"a,b\n1,2\n"); self.assertEqual(self.api("POST", f"/api/documents/{d['id']}/review", self.t["senior"], {"decision": "accepted"})[0], 409)
    def test_extraction_requires_human_verification(self):
        txt = "Tax Invoice\nInvoice No: INV-2026-001\nSupplier: Fictional Supplies Co\nVAT No 300111222200003\nCR No: 1010123456\nDate 2026-03-05\nTotal 1,150.00\nVAT 150.00\n"
        c, d = self.upload(self.t["auditor"], "inv.csv", txt.encode()); self.assertEqual(c, 200)
        r = self.api("POST", f"/api/documents/{d['id']}/extract", self.t["auditor"])[1]; self.assertGreater(r["count"], 5)
        fs = self.api("GET", f"/api/documents/{d['id']}/fields", self.t["auditor"])[1]; got = {f["field"]: f["value"] for f in fs}
        self.assertEqual(got["document_number"], "INV-2026-001"); self.assertEqual(got["vat_number"], "300111222200003"); self.assertEqual(got["amount"], "1150.00"); self.assertEqual(got["tax_amount"], "150.00")
        self.assertEqual(self.api("GET", f"/api/documents/{d['id']}/fields?usable=1", self.t["auditor"])[1], [])        # nothing usable before verification
        f = [x for x in fs if x["field"] == "amount"][0]
        self.assertEqual(self.api("POST", f"/api/fields/{f['id']}/verify", self.t["auditor"], {"decision": "verified", "value": "abc"})[0], 400)
        self.api("POST", f"/api/fields/{f['id']}/verify", self.t["auditor"], {"decision": "verified", "value": "1150.00"})
        self.assertEqual([x["field"] for x in self.api("GET", f"/api/documents/{d['id']}/fields?usable=1", self.t["auditor"])[1]], ["amount"])
    def test_arabic_digits_extraction(self):
        from finexis import docs
        out = docs.extract_fields("رقم الفاتورة: INV-77\nالإجمالي: ١٢٣٤٫٥٠\nالمورد: شركة الأفق")
        v = {o["field"]: o["value"] for o in out}; self.assertEqual(v["amount"], "1234.50"); self.assertEqual(v["supplier_name"], "شركة الأفق")
    def test_preview(self):
        c, d = self.upload(self.t["auditor"], "t.csv", b"hello,world\n"); p = self.api("GET", f"/api/documents/{d['id']}/preview", self.t["auditor"])[1]; self.assertEqual(p["kind"], "text")
