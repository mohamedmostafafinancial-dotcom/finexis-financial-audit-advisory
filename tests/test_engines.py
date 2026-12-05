import base64, unittest
from decimal import Decimal as Dc
from finexis.engines import accounting as ac, fsa, valuation as val, feasibility as fz, restructuring as rs, cost, fpa, ifrs, tax, risk, qoe, audit
from finexis.engines.money import D, q2, FxTable


def tb():
    return [
        {"code": "1010", "name": "Cash at bank", "debit": "100000", "credit": "0"},
        {"code": "1100", "name": "Accounts receivable", "debit": "200000", "credit": "0"},
        {"code": "1200", "name": "Inventory", "debit": "150000", "credit": "0"},
        {"code": "1500", "name": "Equipment", "debit": "600000", "credit": "0"},
        {"code": "1590", "name": "Accumulated depreciation equipment", "debit": "0", "credit": "100000"},
        {"code": "2010", "name": "Accounts payable", "debit": "0", "credit": "180000"},
        {"code": "2500", "name": "Long term loan", "debit": "0", "credit": "300000"},
        {"code": "3010", "name": "Share capital", "debit": "0", "credit": "300000"},
        {"code": "3020", "name": "Retained earnings", "debit": "0", "credit": "70000"},
        {"code": "4010", "name": "Sales revenue", "debit": "0", "credit": "1000000"},
        {"code": "5010", "name": "Cost of sales", "debit": "600000", "credit": "0"},
        {"code": "6010", "name": "Salaries expense", "debit": "200000", "credit": "0"},
        {"code": "6900", "name": "Depreciation expense", "debit": "50000", "credit": "0"},
        {"code": "7010", "name": "Interest expense", "debit": "20000", "credit": "0"},
        {"code": "8010", "name": "Zakat expense", "debit": "30000", "credit": "0"},
    ]


class TestAccounting(unittest.TestCase):
    def test_trial_balance_balanced(self):
        r = ac.trial_balance(tb())
        self.assertTrue(r["balanced"], r)
        self.assertEqual(r["total_debit"], Dc("1950000.00"))

    def test_trial_balance_detects_difference(self):
        t = tb(); t[0]["debit"] = "100001"
        r = ac.trial_balance(t)
        self.assertFalse(r["balanced"]); self.assertEqual(r["difference"], Dc("1.00"))

    def test_double_entry(self):
        self.assertEqual(ac.validate_journal([{"debit": "100.10"}, {"credit": "100.10"}]), Dc("100.10"))
        with self.assertRaises(ValueError):
            ac.validate_journal([{"debit": "100"}, {"credit": "99.99"}])
        with self.assertRaises(ValueError):
            ac.validate_journal([{"debit": "100", "credit": "100"}, {"credit": "0"}])
        with self.assertRaises(ValueError):
            ac.validate_journal([{"debit": "100"}])

    def test_statements_balance(self):
        s = ac.statements(tb())
        self.assertEqual(s["income"]["net_income"], Dc("100000.00"))  # 1,000,000-600,000-200,000-50,000-20,000-30,000
        self.assertEqual(s["income"]["gross_profit"], Dc("400000.00"))
        self.assertEqual(s["income"]["ebitda"], Dc("200000.00"))
        self.assertEqual(s["balance_sheet"]["total_assets"], Dc("950000.00"))
        self.assertEqual(s["balance_sheet"]["balance_difference"], Dc("0.00"))

    def test_auto_map(self):
        self.assertEqual(ac.auto_map("1010", "Cash at bank"), ("cash", "high"))
        self.assertEqual(ac.auto_map("4999", "Misc"), ("revenue", "low"))
        self.assertEqual(ac.auto_map("x", "الذمم المدينة")[0], "receivables")

    def test_depreciation(self):
        r = ac.depreciation_schedule("100000", "10000", 5)
        self.assertEqual([x["depreciation"] for x in r], [Dc("18000.00")] * 5)
        self.assertEqual(r[-1]["net_book_value"], Dc("10000.00"))
        r2 = ac.depreciation_schedule("100000", "10000", 5, "declining_balance")
        self.assertEqual(r2[0]["depreciation"], Dc("40000.00"))
        self.assertEqual(r2[-1]["net_book_value"], Dc("10000.00"))
        self.assertTrue(all(x["net_book_value"] >= 10000 for x in r2))

    def test_fx(self):
        r = ac.fx_revalue("10000", "3.75", "3.80")
        self.assertEqual(r["difference"], Dc("500.00"))
        self.assertEqual(FxTable().convert("100", "USD", "SAR"), Dc("375.00"))
        with self.assertRaises(ValueError):
            FxTable().convert("1", "XXX", "SAR")

    def test_reconciliation(self):
        r = ac.reconcile("9500", "10000", [{"amount": "700", "effect": "deduct"}, {"amount": "200", "effect": "add"}])
        self.assertTrue(r["reconciled"]); self.assertEqual(r["adjusted_statement_balance"], Dc("9500.00"))


class TestRatios(unittest.TestCase):
    def setUp(self):
        self.st = ac.statements(tb()); self.r = {x["key"]: x for x in fsa.ratios(self.st, cfo=150000)}

    def test_margins(self):
        self.assertEqual(self.r["gross_margin"]["value"], Dc("40.0000"))
        self.assertEqual(self.r["net_margin"]["value"], Dc("10.0000"))
        self.assertEqual(self.r["ebitda_margin"]["value"], Dc("20.0000"))
        self.assertEqual(self.r["operating_margin"]["value"], Dc("15.0000"))

    def test_liquidity(self):
        # CA 450000, CL 180000
        self.assertEqual(self.r["current_ratio"]["value"], Dc("2.5000"))
        self.assertEqual(self.r["quick_ratio"]["value"], Dc("1.6667"))
        self.assertEqual(self.r["cash_ratio"]["value"], Dc("0.5556"))
        self.assertEqual(self.r["ocf_ratio"]["value"], Dc("0.8333"))

    def test_efficiency_and_leverage(self):
        self.assertEqual(self.r["dso"]["value"], Dc("73.0000"))
        self.assertEqual(self.r["dio"]["value"], Dc("91.2500"))
        self.assertEqual(self.r["dpo"]["value"], Dc("109.5000"))
        self.assertEqual(self.r["ccc"]["value"], Dc("54.7500"))
        # equity = 300000+70000+100000 = 470000
        self.assertEqual(self.r["debt_to_equity"]["value"], Dc("0.6383"))
        self.assertEqual(self.r["interest_coverage"]["value"], Dc("7.5000"))
        self.assertEqual(self.r["debt_to_ebitda"]["value"], Dc("1.5000"))

    def test_missing_input_not_invented(self):
        r = {x["key"]: x for x in fsa.ratios(self.st)}
        self.assertIsNone(r["ocf_ratio"]["value"]); self.assertEqual(r["ocf_ratio"]["status"], "not_computable")

    def test_zero_denominator(self):
        t = [x for x in tb() if x["code"] != "7010"]; t[0]["debit"] = "120000"
        r = {x["key"]: x for x in fsa.ratios(ac.statements(t))}
        self.assertIsNone(r["interest_coverage"]["value"])

    def test_explanations_present(self):
        for x in self.r.values():
            self.assertTrue(x["formula"] and x["name_ar"])

    def test_horizontal_vertical_trend(self):
        h = fsa.horizontal({"revenue": D(1100)}, {"revenue": D(1000)})
        self.assertEqual(h[0]["change_pct"], Dc("10.00"))
        v = fsa.common_size(self.st)["income"]
        self.assertEqual([x for x in v if x["item"] == "gross_profit"][0]["pct_of_base"], Dc("40.00"))
        t = fsa.trend([("2023", D(100)), ("2024", D(120)), ("2025", D(150))])
        self.assertEqual(t[2]["index"], Dc("150.00")); self.assertEqual(t[2]["growth_pct"], Dc("25.00"))

    def test_health(self):
        h = fsa.health_assessment(list(self.r.values()))
        self.assertEqual(h["level"], "strong")


class TestValuation(unittest.TestCase):
    def test_capm_wacc(self):
        ke = val.capm("0.05", "1.2", "0.06")
        self.assertEqual(ke, Dc("0.122"))
        w = val.wacc(600, 400, ke, "0.07", "0.20")
        # 0.6*0.122 + 0.4*0.07*0.8 = 0.0732+0.0224
        self.assertEqual(w["wacc"], Dc("0.0956"))
        with self.assertRaises(ValueError):
            val.wacc(0, 0, ke, "0.07", "0.2")

    def base(self):
        return {"base_revenue": "1000", "growth": ["0.1"] * 5, "ebitda_margin": "0.2", "da_pct": "0.05", "capex_pct": "0.05",
                "nwc_pct": "0.1", "tax_rate": "0.2", "wacc": "0.1", "terminal_growth": "0.02", "net_debt": "200", "minority_interest": "0"}

    def test_dcf_hand_check(self):
        a = self.base(); r = val.dcf(a)
        y1 = r["forecast"][0]
        self.assertEqual(y1["revenue"], Dc("1100")); self.assertEqual(y1["ebitda"], Dc("220"))
        # EBIT = 220-55=165; tax 33; FCFF = 165-33+55-55-10 = 122
        self.assertEqual(y1["fcff"], Dc("122"))
        pv = sum(x["fcff"] / (Dc("1.1") ** x["year"]) for x in r["forecast"])
        self.assertAlmostEqual(float(r["pv_forecast"]), float(pv), places=9)
        tv = r["forecast"][-1]["fcff"] * Dc("1.02") / Dc("0.08")
        self.assertAlmostEqual(float(r["terminal_value"]), float(tv), places=9)
        self.assertAlmostEqual(float(r["equity_value"]), float(r["enterprise_value"] - 200), places=9)

    def test_gordon_guard(self):
        a = self.base(); a["terminal_growth"] = "0.10"
        with self.assertRaises(ValueError):
            val.dcf(a)

    def test_exit_multiple(self):
        a = self.base(); a["terminal_method"] = "exit_multiple"; a["exit_multiple"] = "8"
        r = val.dcf(a)
        self.assertEqual(r["terminal_value"], r["forecast"][-1]["ebitda"] * 8)

    def test_sensitivity_monotonic(self):
        s = val.sensitivity(self.base())
        mid = s["enterprise_value"][2][2]
        self.assertGreater(s["enterprise_value"][0][2], mid); self.assertLess(s["enterprise_value"][4][2], mid)
        self.assertAlmostEqual(float(mid), float(val.dcf(self.base())["enterprise_value"]), places=8)

    def test_scenarios_order(self):
        sc = val.scenarios(self.base(), {"low": {"ebitda_margin": "0.15"}, "high": {"ebitda_margin": "0.25"}})
        self.assertLess(sc["low"]["enterprise_value"], sc["high"]["enterprise_value"])

    def test_multiples_nav_fcfe(self):
        m = val.multiples_valuation(100, [{"name": "a", "multiple": "6"}, {"name": "b", "multiple": "8"}, {"name": "c", "multiple": "10"}], net_debt=150)
        self.assertEqual(m["enterprise_value"], Dc("800")); self.assertEqual(m["equity_value"], Dc("650"))
        with self.assertRaises(ValueError):
            val.multiples_valuation(100, [])
        n = val.adjusted_nav([{"name": "land", "book_value": 100, "fair_value": 150}], [{"name": "loan", "book_value": 40, "fair_value": 40}])
        self.assertEqual(n["adjusted_nav"], Dc("110")); self.assertEqual(n["revaluation_adjustment"], Dc("50"))
        a = self.base(); a.update({"cost_equity": "0.12", "interest": ["10"] * 5, "net_borrowing": ["0"] * 5})
        self.assertGreater(val.fcfe_dcf(a)["equity_value"], 0)


class TestFeasibility(unittest.TestCase):
    def test_npv_irr_payback(self):
        cf = [-1000, 300, 400, 500, 600]
        self.assertAlmostEqual(float(fz.npv("0.1", cf)), 388.7713, places=3)  # 272.727+330.579+375.657+409.808-1000
        i = fz.irr(cf)
        self.assertAlmostEqual(float(i), 0.2488, places=3)
        self.assertAlmostEqual(float(fz.npv(i, cf)), 0, places=6)
        self.assertAlmostEqual(float(fz.payback(cf)), 2.6, places=6)
        dp = fz.payback(cf, "0.1")
        self.assertTrue(dp > fz.payback(cf))
        self.assertIsNone(fz.payback([-1000, 100]))
        self.assertIsNone(fz.irr([100, 200]))

    def test_breakeven(self):
        b = fz.breakeven(50000, 100, 60)
        self.assertEqual(b["units"], Dc("1250"))

    def project_inputs(self):
        return {"investment": {"land": 1000000, "building": 2000000, "equipment": 1000000, "working_capital": 500000}, "years": 8,
                "revenue_year1": 3000000, "revenue_growth": "0.05", "variable_cost_pct": "0.5", "fixed_costs": 400000, "fixed_cost_growth": "0.03",
                "building_life": 25, "equipment_life": 10, "tax_rate": "0.2", "loan_pct": "0.5", "loan_rate": "0.06", "loan_years": 7, "grace_years": 1,
                "discount_rate": "0.1"}

    def test_projection_balances_and_loan_clears(self):
        r = fz.project(self.project_inputs())
        self.assertLess(r["max_abs_balance_check"], Dc("1e-20"))
        self.assertAlmostEqual(float(r["loan_schedule"][-1]["closing_balance"]), 0, places=8)
        self.assertEqual(r["initial_investment"], Dc("4500000"))
        self.assertIsNotNone(r["irr"]); self.assertIsNotNone(r["min_dscr"])

    def test_loan_schedule_total(self):
        s = fz.loan_schedule(1000, "0.1", 3)
        self.assertAlmostEqual(float(sum(x["principal"] for x in s)), 1000, places=8)
        self.assertAlmostEqual(float(s[0]["payment"]), 402.1148, places=3)

    def test_sensitivity(self):
        out = fz.sensitivity(self.project_inputs(), "revenue_year1")
        self.assertLess(out[0]["npv"], out[2]["npv"]); self.assertLess(out[2]["npv"], out[4]["npv"])
        with self.assertRaises(ValueError):
            fz.sensitivity(self.project_inputs(), "nonsense")


class TestRestructuringCostFpa(unittest.TestCase):
    def test_13_week(self):
        rec = [100] * 13; dis = [120] * 13
        f = rs.cash_forecast_13w(500, rec, dis, min_cash=50)
        self.assertEqual(f["ending_cash"], Dc(240)); self.assertEqual(f["funding_gap"], Dc(0))
        f2 = rs.cash_forecast_13w(100, rec, dis, min_cash=50, scenario="base")
        self.assertEqual(f2["lowest_cash"], Dc(-160)); self.assertEqual(f2["funding_gap"], Dc(210))
        self.assertEqual(f2["lowest_week"], 13)
        sc = rs.all_scenarios(100, rec, dis, 50)
        self.assertLess(sc["stress"]["ending_cash"], sc["base"]["ending_cash"]); self.assertGreater(sc["recovery"]["ending_cash"], sc["base"]["ending_cash"])
        with self.assertRaises(ValueError):
            rs.cash_forecast_13w(0, [1] * 12, [1] * 13)

    def test_repayment(self):
        r = rs.repayment_schedule(12000, "0.12", 12)
        self.assertAlmostEqual(float(r["monthly_payment_after_grace"]), 1066.1855, places=3)
        self.assertAlmostEqual(float(r["rows"][-1]["balance"]), 0, places=8)

    def test_action_plan(self):
        p = rs.action_plan(100, [{"name": "a", "amount": 60}, {"name": "b", "amount": 60}])
        self.assertEqual(p["uncovered_gap"], Dc(0)); self.assertEqual(p["actions"][1]["applied"], Dc(40))
        w = rs.working_capital_levers(200, 150, 100, 1000, 600, 60, 60, 90)
        self.assertGreater(w["total_cash_release"], 0)

    def test_bom_variances(self):
        b = cost.bom_cost([{"name": "steel", "qty": 2, "unit_cost": 10, "scrap_pct": 10}], 1, 20, 5, yield_pct=100)
        self.assertEqual(b["material"], Dc("22.0")); self.assertEqual(b["total_cost_per_batch_unit"], Dc("47.0"))
        std = {"material_qty_per_unit": 2, "material_price": 10, "labor_hours_per_unit": 1, "labor_rate": 20, "variable_oh_rate_per_hour": 5, "fixed_overhead_budget": 1000}
        act = {"output_units": 100, "material_qty": 210, "material_price": 11, "labor_hours": 105, "labor_rate": 21, "variable_overhead": 540, "fixed_overhead": 1100}
        v = cost.production_variances(std, act)
        self.assertEqual(v["variances"]["material_price"]["amount"], Dc(210))
        self.assertEqual(v["variances"]["material_usage"]["amount"], Dc(100))
        self.assertEqual(v["variances"]["labor_rate"]["amount"], Dc(105))
        self.assertEqual(v["variances"]["labor_efficiency"]["amount"], Dc(100))
        self.assertTrue(v["check"])

    def test_contract_and_recipe(self):
        c = cost.contract_margin([{"item": "a", "qty": 100, "rate": 50, "cost_rate": 40}], {"material": 3000, "labor": 1500},
                                 [{"ref": "VO1", "revenue": 500, "cost": 300, "approved": True}, {"ref": "VO2", "revenue": 900, "cost": 100, "approved": False}])
        self.assertEqual(c["total_revenue"], Dc(5500)); self.assertEqual(c["unapproved_variations_excluded"], 1)
        self.assertEqual(c["budget_cost"], Dc(4300))
        r = cost.recipe_cost([{"name": "rice", "qty": 10, "unit_cost": 4}, {"name": "meat", "qty": 5, "unit_cost": 40}], 100, waste_pct=10, kitchen_overhead=20)
        self.assertEqual(r["raw_ingredient_cost"], Dc(240)); self.assertEqual(r["total_batch_cost"], Dc(284)); self.assertEqual(r["cost_per_meal"], Dc("2.84"))

    def test_fpa(self):
        v = fpa.variance_rows([{"name": "Sales", "kind": "revenue", "budget": 100, "actual": 90}, {"name": "Rent", "kind": "expense", "budget": 50, "actual": 40}])
        self.assertFalse(v[0]["favourable"]); self.assertTrue(v[1]["favourable"])
        rf = fpa.rolling_forecast([90, 90], [100] * 12)
        self.assertEqual(rf["months"][2]["value"], Dc(90)); self.assertEqual(rf["months"][0]["basis"], "actual")
        m = fpa.three_statement({"opening": {"cash": 100, "receivables": 100, "inventory": 100, "fixed_assets": 300, "payables": 100, "debt": 200, "equity": 300},
                                 "revenue": 1000, "growth": ["0.1", "0.1", "0.1"], "cogs_pct": "0.6", "opex_pct": "0.2", "dep_pct": "0.1", "capex_pct": "0.08",
                                 "dso": 40, "dio": 60, "dpo": 50, "interest_rate": "0.06", "tax_rate": "0.2", "payout_pct": "0.3", "debt_repayment": [40, 40, 40]})
        self.assertLess(m["max_abs_check"], Dc("1e-20"))
        ks = fpa.kpi_status([{"name": "GM", "actual": 95, "target": 100}, {"name": "x", "actual": 50, "target": 100}])
        self.assertEqual([k["status"] for k in ks], ["at_risk", "off_track"])


class TestIfrs(unittest.TestCase):
    def test_catalog_complete(self):
        want = ["IFRS 3", "IFRS 9", "IFRS 15", "IFRS 16", "IAS 2", "IAS 7", "IAS 10", "IAS 12", "IAS 16", "IAS 21", "IAS 36", "IAS 37"]
        self.assertEqual(sorted(ifrs.CATALOG), sorted(want))
        for s in ifrs.CATALOG.values():
            for k in ("requirements", "recognition", "measurement", "journal_templates", "schedules", "disclosure_checklist", "validation_tests"):
                self.assertIn(k, s)

    def test_lease(self):
        r = ifrs.lease_schedule(10000, "0.05", 5)
        self.assertAlmostEqual(float(r["lease_liability_initial"]), 43294.77, places=1)
        self.assertAlmostEqual(float(r["closing_liability_final"]), 0, places=8)
        self.assertAlmostEqual(float(r["total_interest"] + r["lease_liability_initial"]), 50000, places=6)
        a = ifrs.lease_schedule(10000, "0.05", 5, in_advance=True)
        self.assertAlmostEqual(float(a["closing_liability_final"]), 0, places=8)

    def test_ecl_nrv_impair_provision(self):
        e = ifrs.ecl_matrix([{"name": "current", "gross": 1000, "loss_rate": "0.01"}, {"name": "90+", "gross": 200, "loss_rate": "0.4"}])
        self.assertEqual(e["total_allowance"], Dc("90.00"))
        with self.assertRaises(ValueError):
            ifrs.ecl_matrix([{"name": "x", "gross": 1, "loss_rate": "1.5"}])
        n = ifrs.inventory_nrv([{"name": "a", "cost": 100, "estimated_selling_price": 90, "costs_to_complete_and_sell": 10}, {"name": "b", "cost": 50, "estimated_selling_price": 80, "costs_to_complete_and_sell": 5}])
        self.assertEqual(n["total_write_down"], Dc(20))
        i = ifrs.impairment_test(1000, 700, 850); self.assertEqual(i["impairment_loss"], Dc(150))
        self.assertFalse(ifrs.impairment_test(1000, 1200, 800)["impaired"])
        self.assertEqual(ifrs.provision_test(True, "0.6", True, 500)["treatment"], "recognise_provision")
        self.assertEqual(ifrs.provision_test(True, "0.3", True)["treatment"], "disclose_contingent_liability")
        self.assertEqual(ifrs.provision_test(False, "0.9", True)["treatment"], "disclose_contingent_liability")

    def test_revenue_dtl_goodwill_cf(self):
        r = ifrs.revenue_allocation(900, [{"name": "a", "standalone_price": 600}, {"name": "b", "standalone_price": 400}])
        self.assertEqual(r["total_allocated"], Dc("900.00")); self.assertEqual(r["rows"][0]["allocated"], Dc("540.00"))
        r3 = ifrs.revenue_allocation(100, [{"name": "a", "standalone_price": 1}, {"name": "b", "standalone_price": 1}, {"name": "c", "standalone_price": 1}])
        self.assertEqual(r3["total_allocated"], Dc("100.00"))
        d = ifrs.deferred_tax([{"name": "ppe", "carrying_amount": 1000, "tax_base": 800, "kind": "asset"}, {"name": "provision", "carrying_amount": 100, "tax_base": 0, "kind": "liability"}], "0.2")
        self.assertEqual(d["net_deferred_tax_liability"], Dc("20"))
        g = ifrs.goodwill(1000, 100, 0, 900, 300); self.assertEqual(g["goodwill"], Dc(500))
        self.assertEqual(ifrs.goodwill(500, 0, 0, 900, 300)["bargain_purchase_gain"], Dc(100))
        cf = ifrs.cash_flow_indirect(100, 20, 10, 5, 8, 30, 0, 10, 50)
        self.assertEqual(cf["closing_cash"], Dc(123))


class TestTax(unittest.TestCase):
    def test_vat_dated_rates(self):
        self.assertEqual(tax.vat_amount(1000, "2026-05-01")["vat"], Dc("150.00"))
        self.assertEqual(tax.vat_amount(1000, "2019-05-01")["vat"], Dc("50.00"))
        self.assertEqual(tax.vat_amount(1000, "2020-06-30")["rate"], Dc("0.05")); self.assertEqual(tax.vat_amount(1000, "2020-07-01")["rate"], Dc("0.15"))
        with self.assertRaises(ValueError):
            tax.rate_on("vat_standard", "2010-01-01")

    def test_vat_reconciliation(self):
        sales = [{"id": "S1", "date": "2026-03-01", "net": 1000, "vat": 150}, {"id": "S2", "date": "2026-03-02", "net": 1000, "vat": 140}]
        purch = [{"id": "P1", "date": "2026-03-03", "net": 400, "vat": 60}, {"id": "P2", "date": "2026-03-04", "net": 100, "vat": 0, "vat_rate_class": "zero"}]
        r = tax.vat_reconciliation(sales, purch, return_filed={"output_vat": 290, "input_vat": 60}, gl_output=290, gl_input=60)
        self.assertEqual(r["output_vat"], Dc("290.00")); self.assertEqual(r["net_vat_payable"], Dc("230.00"))
        self.assertEqual(len(r["exceptions"]), 1); self.assertEqual(r["exceptions"][0]["id"], "S2")
        self.assertEqual(r["vs_return"]["output_diff"], Dc("0.00"))

    def test_invoice_review(self):
        ok = {"seller_name": "A", "seller_vat": "300000000000003", "date": "2026-03-01", "invoice_number": "1", "net": 100, "vat": 15, "total": 115}
        self.assertEqual(tax.review_tax_invoice(ok), [])
        bad = dict(ok, seller_vat="123", vat=10, total=120)
        self.assertEqual(len(tax.review_tax_invoice(bad)), 3)

    def test_zakat(self):
        a = {"equity": 1000000, "noncurrent_liabilities": 200000, "adjusted_net_profit": 100000, "deductions": {"net_fixed_assets": 600000}, "days_in_fiscal_year": 354, "on_date": "2026-01-01"}
        z = tax.zakat(a)
        self.assertEqual(z["zakat_base_before_floor"], Dc("700000.00")); self.assertEqual(z["zakat_due"], Dc("17500.00"))
        a2 = dict(a, deductions={"net_fixed_assets": 1300000})
        z2 = tax.zakat(a2); self.assertTrue(z2["floor_applied"]); self.assertEqual(z2["zakat_due"], Dc("2500.00"))
        z3 = tax.zakat(dict(a, days_in_fiscal_year=365)); self.assertEqual(z3["zakat_due"], q2(Dc("700000") * Dc("0.025") * Dc(365) / Dc(354)))
        self.assertEqual(tax.zakat_reconciliation(17500, 18000)["difference"], Dc("500.00"))

    def test_wht(self):
        r = tax.wht(10000, "management_fees", "2026-05-01"); self.assertEqual(r["wht"], Dc("2000.00"))
        self.assertEqual(tax.wht(10000, "royalties", "2026-05-01")["wht"], Dc("1500.00"))
        self.assertEqual(tax.wht(10000, "technical_consulting", "2026-05-01")["wht"], Dc("500.00"))
        self.assertEqual(tax.wht(10000, "other", "2026-05-01")["rate"], Dc("0.15"))
        g = tax.wht(9500, "technical_consulting", "2026-05-01", grossed_up=True)
        self.assertEqual(g["gross_payment"], Dc("10000.00")); self.assertEqual(g["wht"], Dc("500.00"))
        self.assertFalse(tax.wht(10000, "royalties", "2026-05-01", vendor_resident=True)["applies"])
        self.assertEqual(tax.wht(10000, "royalties", "2026-05-01", treaty_rate="0.10")["rate_basis"], "treaty (user supplied)")
        with self.assertRaises(ValueError):
            tax.wht(1, "bogus", "2026-05-01")

    def test_rates_have_sources(self):
        for k, rows in tax.RATES.items():
            for r in rows:
                self.assertTrue(r["source"].startswith("https://zatca.gov.sa/")); self.assertTrue(r["effective_from"])

    def test_qr(self):
        q = tax.qr_encode("Fictional Co", "300000000000003", "2026-03-01T10:00:00Z", "115.00", "15.00")
        v = tax.qr_validate(q, 115, 15); self.assertTrue(v["valid"], v)
        self.assertFalse(tax.qr_validate(q, 116, 15)["valid"])
        self.assertFalse(tax.qr_validate("!!!")["valid"])
        trunc = base64.b64encode(base64.b64decode(q)[:10]).decode()
        self.assertFalse(tax.qr_validate(trunc)["valid"])

    def test_xml(self):
        x = """<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cbc:ID>INV-1</cbc:ID><cbc:UUID>u</cbc:UUID><cbc:IssueDate>2026-03-01</cbc:IssueDate><cbc:InvoiceTypeCode>388</cbc:InvoiceTypeCode><cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>
<cac:AccountingSupplierParty><cac:Party><cac:PartyTaxScheme><cbc:CompanyID>300000000000003</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingSupplierParty>
<cac:TaxTotal><cbc:TaxAmount>15.00</cbc:TaxAmount></cac:TaxTotal><cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount>100.00</cbc:TaxExclusiveAmount><cbc:TaxInclusiveAmount>115.00</cbc:TaxInclusiveAmount></cac:LegalMonetaryTotal></Invoice>"""
        self.assertTrue(tax.xml_validate(x)["valid"], tax.xml_validate(x))
        self.assertFalse(tax.xml_validate(x.replace("115.00", "116.00"))["valid"])
        self.assertFalse(tax.xml_validate("<a>")["valid"])
        self.assertIn("missing seller VAT number", tax.xml_validate(x.replace("300000000000003", "").replace("<cbc:CompanyID></cbc:CompanyID>", ""))["issues"])
        s = tax.submission_monitor([{"id": 1, "status": "cleared"}, {"id": 2, "status": "rejected"}, {"id": 3, "status": "pending", "hours_pending": 30}])
        self.assertEqual(len(s["exceptions"]), 2)


class TestRiskQoeAudit(unittest.TestCase):
    def test_risk(self):
        self.assertEqual(risk.risk_rating(5, 5)["rating"], "critical"); self.assertEqual(risk.risk_rating(2, 2)["rating"], "low")
        with self.assertRaises(ValueError):
            risk.risk_rating(6, 1)
        h = risk.heatmap([{"ref": "R1", "likelihood": 3, "impact": 4}]); self.assertEqual(sum(c["count"] for c in h["cells"]), 1); self.assertEqual(len(h["cells"]), 25)
        self.assertEqual(risk.residual_risk(20, "effective")["residual"], Dc("6.0"))
        self.assertEqual(risk.control_test_result(25, 2, 1)["conclusion"], "ineffective")
        self.assertEqual(len(risk.sod_check({"u1": ["create_vendor", "approve_payment"], "u2": ["create_vendor"]})), 1)
        m = [{"up_to": 10000, "approver": "manager"}, {"up_to": 100000, "approver": "cfo"}, {"up_to": None, "approver": "board"}]
        self.assertEqual(risk.approval_required(50000, m), "cfo"); self.assertEqual(risk.approval_required(10**7, m), "board")
        fi = risk.fraud_indicators([{"id": 1, "date": "2026-03-06", "amount": 5000, "user": "a"}, {"id": 2, "date": "2026-03-02", "amount": 123.45, "user": "a"}, {"id": 3, "date": "2026-03-02", "amount": 123.45, "user": "a"}])
        kinds = {h["indicator"].split(" (")[0] for h in fi["hits"]}
        self.assertTrue({"round amount", "posted on weekend", "possible duplicate"} <= kinds)

    def test_qoe(self):
        adj = [{"ref": "A1", "category": "owner", "amount": 100, "source_document": "doc1", "status": "approved"},
               {"ref": "A2", "category": "non-recurring", "amount": 500, "source_document": "doc2", "status": "proposed"},
               {"ref": "A3", "category": "owner", "amount": -50, "source_document": "", "status": "approved"},
               {"ref": "A4", "category": "non-recurring", "amount": -30, "source_document": "d4", "status": "approved"}]
        r = qoe.quality_of_earnings(1000, adj)
        self.assertEqual(r["normalised_ebitda"], Dc(1070)); self.assertEqual(len(r["excluded_adjustments"]), 2)
        c = qoe.concentration([{"name": "a", "amount": 600}, {"name": "b", "amount": 400}])
        self.assertEqual(c["hhi"], Dc(5200)); self.assertEqual(c["concentration_risk"], "high")
        self.assertEqual(qoe.net_debt(100, 500, [{"name": "tax", "amount": 50}])["net_debt"], Dc(450))
        p = qoe.working_capital_peg([100, 110, 120], 150); self.assertEqual(p["peg"], Dc(110)); self.assertEqual(p["price_adjustment"], Dc(40))
        with self.assertRaises(ValueError):
            qoe.working_capital_peg([1, 2])
        self.assertTrue(qoe.red_flags({"top_customer_share_pct": 30}))
        self.assertEqual(qoe.risk_matrix([{"title": "a", "likelihood": 1, "impact": 1}, {"title": "b", "likelihood": 5, "impact": 5}])[0]["title"], "b")

    def test_audit(self):
        m = audit.materiality("revenue", 10000000)
        self.assertEqual(m["overall_materiality"], Dc("75000.0000")); self.assertEqual(m["performance_materiality"], Dc("56250.000000"))
        with self.assertRaises(ValueError):
            audit.materiality("revenue", 1, performance_pct="0.9")
        self.assertTrue(audit.materiality("revenue", 1000, pct="0.05")["outside_range"])
        pop = [{"id": i, "amount": 100 + i} for i in range(200)]
        s1 = audit.monetary_unit_sample(pop, 20, seed=7); s2 = audit.monetary_unit_sample(pop, 20, seed=7)
        self.assertEqual([x["id"] for x in s1["sampled_items"]], [x["id"] for x in s2["sampled_items"]])
        self.assertTrue(15 <= len(s1["sampled_items"]) <= 20)
        self.assertEqual(len(audit.monetary_unit_sample(pop, 5, high_value_threshold=290)["key_items"]), 10)

    def test_workpaper_workflow(self):
        wp = audit.new_workpaper("cash_bank", "100000")
        for f in audit.FIELDS:
            self.assertIn(f, wp)
        with self.assertRaises(ValueError):
            audit.advance(wp, "reviewed", "bob", "2026-03-01")
        with self.assertRaises(ValueError):
            audit.advance(wp, "prepared", "alice", "2026-03-01")  # nothing filled
        wp.update(test_results="agreed", conclusion="no exceptions", evidence=[{"doc": "bank_conf.pdf"}])
        audit.advance(wp, "prepared", "alice", "2026-03-01")
        with self.assertRaises(ValueError):
            audit.advance(wp, "reviewed", "alice", "2026-03-02")  # same person
        wp["exceptions"] = [{"status": "open"}]
        with self.assertRaises(ValueError):
            audit.advance(wp, "reviewed", "bob", "2026-03-02")
        wp["exceptions"] = []
        audit.advance(wp, "reviewed", "bob", "2026-03-02"); audit.advance(wp, "approved", "bob", "2026-03-03")
        self.assertEqual(wp["review_date"], "2026-03-03")
        c = audit.completion_check([wp]); self.assertTrue(c["ready_for_completion_report"]); self.assertIn("NOT GENERATED", c["opinion"])
        self.assertFalse(audit.completion_check([wp, audit.new_workpaper("revenue", 1)])["ready_for_completion_report"])
        self.assertEqual(len(audit.TEMPLATES), 12)


if __name__ == "__main__":
    unittest.main()
