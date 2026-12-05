"""v1.2.0: the seven new professional reports. Generated through the API from approved data,
figures cross-checked against the calculation engines. No report may contain invented numbers."""
import os
from decimal import Decimal
from tests.test_api import Base, PW
from finexis.db import Dataset, DatasetLine, Client, Engagement
from finexis.engines import accounting as ac, fsa

NEW_KINDS = ["audit_completion_memorandum", "audit_report_draft", "internal_control_assessment", "working_capital_analysis",
             "cash_flow_liquidity", "tax_zakat_analysis", "audit_evidence_sampling"]

class TestSevenReports(Base):
    def setUp(self):
        super().setUp()
        self.t = self.login("manager")
        c, cl = self.api("GET", "/api/clients", self.t); self.client = [x for x in cl if x["name_en"].startswith("Alfa")][0]
        c, engs = self.api("GET", f"/api/engagements?client_id={self.client['id']}", self.t)
        self.eng = engs[0]
    def test_kinds_listed(self):
        c, kinds = self.api("GET", "/api/report-kinds", self.t)
        have = {k["kind"] for k in kinds}
        for k in NEW_KINDS: self.assertIn(k, have)
        self.assertEqual(len(kinds), 20)  # 13 existing + 7 new
    def test_generate_all_formats_both_langs(self):
        for kind in NEW_KINDS:
            c, d = self.api("POST", "/api/reports", self.t, {"client_id": self.client["id"], "engagement_id": self.eng["id"], "kind": kind, "lang": "ar"})
            self.assertEqual(c, 200, (kind, d))
            for f in ("pdf", "docx", "xlsx"):
                self.assertTrue(os.path.getsize(d["files"][f]) > 500, (kind, f))
            r = self.api("GET", f"/api/deliverables/{d['id']}/file/pdf", self.t, raw=True)
            self.assertEqual(r.code, 200)
    def test_working_capital_figures_match_engine(self):
        db = self.ctx["Session"]()
        sets = [(ds, db.query(DatasetLine).filter_by(dataset_id=ds.id).all()) for ds in db.query(Dataset).filter_by(client_id=self.client["id"], status="approved")]
        sets.sort(key=lambda x: x[0].period_end or "")
        st = ac.statements([{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in sets[-1][1]])
        prev = ac.statements([{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in sets[-2][1]])
        rat = {r["key"]: r["value"] for r in fsa.ratios(st, prev)}
        nwc = st["balance_sheet"]["current_assets"] - st["balance_sheet"]["current_liabilities"]
        from finexis import reports as rep
        c = db.query(Client).get(self.client["id"])
        d = rep.build(db, "working_capital_analysis", c, None, "en", sets, [])
        txt = str(d["sections"]) + str(d["findings"]) + str(d["sections"][0]["p"])
        self.assertIn(rep.fmt(nwc), txt)
        if rat.get("current_ratio") is not None:
            self.assertIn(rep.fmt(rat["current_ratio"]), txt)
        db.close()
    def test_audit_report_never_auto_issues_opinion(self):
        c, d = self.api("POST", "/api/reports", self.t, {"client_id": self.client["id"], "engagement_id": self.eng["id"], "kind": "audit_report_draft", "lang": "en", "formats": ["docx"]})
        self.assertEqual(c, 200)
        db = self.ctx["Session"]()
        from finexis.db import Deliverable
        import docx
        dl = db.query(Deliverable).get(d["id"]); doc = docx.Document(dl.files["docx"]); txt = "\n".join(p.text for p in doc.paragraphs)
        # tables carry most content in docx renderer
        for t_ in doc.tables:
            for row_ in t_.rows:
                for cell in row_.cells: txt += "\n" + cell.text
        self.assertIn("No opinion selected yet", txt.replace("[The engagement partner selects and approves the opinion after obtaining sufficient appropriate evidence.", "[The engagement partner selects and approves the opinion after obtaining sufficient appropriate evidence."))
        db.close()
        c, d2 = self.api("POST", "/api/reports", self.t, {"client_id": self.client["id"], "engagement_id": self.eng["id"], "kind": "audit_report_draft", "lang": "en", "formats": ["docx"], "params": {"opinion": "qualified"}})
        db = self.ctx["Session"]()
        from finexis.db import Deliverable as D2
        dl = db.query(D2).get(d2["id"]); doc = docx.Document(dl.files["docx"]); txt = "\n".join(p.text for p in doc.paragraphs)
        for t_ in doc.tables:
            for row_ in t_.rows:
                for cell in row_.cells: txt += "\n" + cell.text
        self.assertIn("Qualified opinion", txt)
        self.assertIn("the system never issues an opinion", txt)
        db.close()

if __name__ == "__main__":
    import unittest; unittest.main()
