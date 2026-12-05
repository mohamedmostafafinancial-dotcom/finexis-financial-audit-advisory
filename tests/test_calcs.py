import unittest
from finexis import calcs
from finexis.glossary import G


class Ctx:
    def dataset(self, did):
        from tests.test_engines import tb
        from types import SimpleNamespace as N
        lines = [N(code=l["code"], name=l["name"], debit=__import__("decimal").Decimal(l["debit"]), credit=__import__("decimal").Decimal(l["credit"]), category=None) for l in tb()]
        from finexis.engines import accounting as ac
        for l in lines:
            l.category = ac.auto_map(l.code, l.name)[0]
        return N(id=did, period_label="FY2025", status="approved", period_end="2025-12-31"), lines


class TestCalcRegistry(unittest.TestCase):
    def test_every_field_has_arabic_label_and_every_calc_title(self):
        for k, c in calcs.REG.items():
            self.assertTrue(c["title_ar"], k)
            for f in c["fields"]:
                self.assertTrue(f["label_ar"], f"{k}.{f['key']} has no Arabic label")
                self.assertTrue(f["label_en"])

    def test_every_calc_runs_with_its_defaults(self):
        ctx = Ctx(); n = 0
        for k, c in calcs.REG.items():
            inp = {f["key"]: f["default"] for f in c["fields"]}
            if c["needs_dataset"]:
                inp["dataset_id"] = ["a", "b"] if k == "fsa_trend" else "a"
            if k in ("tax_qr", "tax_xml"):
                continue
            out = calcs.run(k, inp, ctx)
            self.assertIn("result", out); self.assertTrue(out["trace"]["decimal_arithmetic"], k); n += 1
        self.assertGreaterEqual(n, 40)

    def test_feasibility_default_balances(self):
        c = calcs.REG["feas_project"]; inp = {f["key"]: f["default"] for f in c["fields"]}
        r = calcs.run("feas_project", inp)["result"]
        self.assertEqual(float(r["summary"]["balance_sheet_max_difference"]), 0.0)

    def test_dcf_changes_with_assumptions(self):
        c = calcs.REG["val_dcf"]; inp = {f["key"]: f["default"] for f in c["fields"]}
        a = calcs.run("val_dcf", inp)["result"]["summary"]["enterprise_value"]
        inp["ebitda_margin"] = "0.30"
        b = calcs.run("val_dcf", inp)["result"]["summary"]["enterprise_value"]
        self.assertGreater(float(b), float(a))

    def test_13w_needs_13_values(self):
        c = calcs.REG["rest_13w"]; inp = {f["key"]: f["default"] for f in c["fields"]}; inp["receipts"] = [1, 2]
        with self.assertRaises(ValueError):
            calcs.run("rest_13w", inp)

if __name__ == "__main__":
    unittest.main()
