"""Calculator registry. Each calculator = form schema (bilingual) + runner over the Decimal engines.
Runners are pure: they receive validated JSON inputs and (for dataset-based ones) a context with DB access."""
from decimal import Decimal
from .glossary import G
from .engines import (accounting as ac, fsa, valuation as val, feasibility as fz, restructuring as rs, cost, fpa, ifrs, tax, risk, qoe, audit)
from .engines.money import D, q2, ZERO

def jsonable(o):
    if isinstance(o, Decimal):
        s = format(o.quantize(Decimal("0.000001")), "f")
        return s.rstrip("0").rstrip(".") if "." in s else s
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    return o

def F(key, typ="number", default=None, options=None, columns=None, label=None):
    en, ar = label or G.get(key, (key.replace("_", " ").title(), None))
    return {"key": key, "type": typ, "default": default, "options": options, "columns": columns, "label_en": en, "label_ar": ar}

REG = {}
def calc(key, section, title_en, title_ar, fields, desc_en="", desc_ar="", needs_dataset=False):
    def deco(fn):
        REG[key] = {"key": key, "section": section, "title_en": title_en, "title_ar": title_ar, "fields": fields,
                    "desc_en": desc_en, "desc_ar": desc_ar, "needs_dataset": needs_dataset, "run": fn}
        return fn
    return deco

def lst(v, n=None):
    out = [D(x) for x in (v if isinstance(v, list) else [x for x in str(v).split(",") if x.strip()])]
    if n is not None and len(out) != n:
        raise ValueError(f"expected {n} values, got {len(out)}")
    return out

def pct_list(v):
    return [str(x) for x in lst(v)]

SECTORS = {
    "manufacturing": {"building_life": 25, "equipment_life": 10, "variable_cost_pct": "0.62", "loan_pct": "0.5"},
    "contracting": {"building_life": 20, "equipment_life": 6, "variable_cost_pct": "0.78", "loan_pct": "0.3"},
    "trading": {"building_life": 25, "equipment_life": 8, "variable_cost_pct": "0.82", "loan_pct": "0.4"},
    "logistics": {"building_life": 25, "equipment_life": 7, "variable_cost_pct": "0.65", "loan_pct": "0.5"},
    "hospitality": {"building_life": 30, "equipment_life": 8, "variable_cost_pct": "0.35", "loan_pct": "0.55"},
    "tourism": {"building_life": 25, "equipment_life": 8, "variable_cost_pct": "0.45", "loan_pct": "0.5"},
    "catering": {"building_life": 20, "equipment_life": 7, "variable_cost_pct": "0.55", "loan_pct": "0.4"},
    "real_estate": {"building_life": 40, "equipment_life": 10, "variable_cost_pct": "0.25", "loan_pct": "0.6"},
}

def _lines(ctx, dataset_id):
    ds, lines = ctx.dataset(dataset_id)
    return ds, [{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in lines]

# ------------------------------------------------------------------ financial analysis
@calc("fsa_ratios", "analysis", "Ratio analysis & financial health", "تحليل النسب والصحة المالية",
      [F("dataset_id", "dataset"), F("prior_dataset_id", "dataset", ""), F("cfo", "number", ""), F("days", "number", 365)],
      "Reads an APPROVED trial balance. Every ratio shows its formula and inputs.", "يقرأ ميزان مراجعة معتمدا. كل نسبة تعرض معادلتها ومدخلاتها.", needs_dataset=True)
def _fsa(i, ctx):
    ds, lines = _lines(ctx, i["dataset_id"])
    st = ac.statements(lines)
    prior = None
    if i.get("prior_dataset_id"):
        _, pl = _lines(ctx, i["prior_dataset_id"]); prior = ac.statements(pl)
    cfo = i.get("cfo") if i.get("cfo") not in (None, "") else None
    rs_ = fsa.ratios(st, prior, cfo, i.get("days") or 365)
    out = {"source": {"dataset": ds.id, "period": ds.period_label, "status": ds.status}, "statements": st, "ratios": rs_,
           "common_size": fsa.common_size(st), "benchmarks": fsa.benchmark_compare(rs_), "health": fsa.health_assessment(rs_)}
    if prior:
        out["horizontal_income"] = fsa.horizontal(st["income"], prior["income"]); out["horizontal_balance_sheet"] = fsa.horizontal(st["balance_sheet"], prior["balance_sheet"])
    return out

@calc("fsa_trend", "analysis", "Trend analysis (multi-period)", "تحليل الاتجاه (عدة فترات)",
      [F("dataset_id", "dataset_multi")], "Select several approved periods of one client.", "اختر عدة فترات معتمدة لعميل واحد.", needs_dataset=True)
def _trend(i, ctx):
    ids = i["dataset_id"] if isinstance(i["dataset_id"], list) else [i["dataset_id"]]
    pts = []
    for did in ids:
        ds, lines = _lines(ctx, did); pts.append((ds.period_end or ds.period_label, ac.statements(lines)))
    pts.sort(key=lambda p: p[0])
    out = {}
    for key in ("revenue", "gross_profit", "ebitda", "net_income"):
        out[key] = fsa.trend([(p[0], p[1]["income"][key]) for p in pts])
    out["total_assets"] = fsa.trend([(p[0], p[1]["balance_sheet"]["total_assets"]) for p in pts])
    return {"trend": out, "_charts": [{"type": "line", "title": "Revenue", "x": [p[0] for p in pts], "series": {"Revenue": [p[1]["income"]["revenue"] for p in pts], "Net income": [p[1]["income"]["net_income"] for p in pts]}}]}

# ------------------------------------------------------------------ due diligence
ADJ_COLS = [("ref", "text"), ("description", "text"), ("category", "text"), ("amount", "number"), ("source_document", "text"), ("status", "text")]
@calc("dd_qoe", "dd", "Quality of earnings", "جودة الأرباح",
      [F("reported_ebitda", "number", 1200000), F("adjustments", "table", [
          {"ref": "A1", "description": "Owner personal vehicle expenses", "category": "owner", "amount": 60000, "source_document": "GL extract acct 6420", "status": "approved"},
          {"ref": "A2", "description": "One-off legal settlement", "category": "non_recurring", "amount": 150000, "source_document": "Settlement letter", "status": "approved"},
          {"ref": "A3", "description": "Proposed run-rate rent saving", "category": "pro_forma", "amount": 80000, "source_document": "", "status": "proposed"}], columns=ADJ_COLS)],
      "Only reviewer-approved adjustments with a source document are counted.", "تحتسب فقط التسويات المعتمدة من المراجع والمدعومة بمستند.")
def _qoe(i, ctx):
    return qoe.quality_of_earnings(i["reported_ebitda"], i["adjustments"])

@calc("dd_concentration", "dd", "Customer / supplier concentration", "تركز العملاء والموردين",
      [F("items", "table", [{"name": "Customer A", "amount": 4000000}, {"name": "Customer B", "amount": 2500000}, {"name": "Customer C", "amount": 1500000}, {"name": "Others", "amount": 2000000}], columns=[("name", "text"), ("amount", "number")]), F("top_n", "number", 3)])
def _conc(i, ctx):
    return qoe.concentration(i["items"], int(i.get("top_n") or 5))

@calc("dd_netdebt_wc", "dd", "Net debt & working capital peg", "صافي الدين وحد رأس المال العامل",
      [F("cash", "number", 800000), F("borrowings", "number", 3000000), F("debt_like_items", "table", [{"name": "Overdue zakat", "amount": 120000}, {"name": "End-of-service accrual", "amount": 400000}], columns=[("name", "text"), ("amount", "number")]),
       F("monthly_nwc", "list", [1800000, 1850000, 1900000, 2000000, 1950000, 1900000, 2050000, 2100000, 2000000, 1950000, 2100000, 2150000]), F("closing_nwc", "number", 2300000)])
def _nd(i, ctx):
    return {"net_debt": qoe.net_debt(i["cash"], i["borrowings"], i["debt_like_items"]), "working_capital_peg": qoe.working_capital_peg(lst(i["monthly_nwc"]), i.get("closing_nwc"))}

@calc("dd_redflags", "dd", "Red flag report & risk matrix", "تقرير المؤشرات الحمراء ومصفوفة المخاطر",
      [F("flag_data", "table", [{"metric": "adjustments_pct_of_ebitda", "value": 22}, {"metric": "top_customer_share_pct", "value": 31}, {"metric": "dso_change_days", "value": 9}, {"metric": "cash_conversion_pct", "value": 64}], columns=[("metric", "text"), ("value", "number")])])
def _rf(i, ctx):
    data = {r["metric"]: r["value"] for r in i["flag_data"]}
    flags = qoe.red_flags(data)
    return {"red_flags": flags, "risk_matrix": qoe.risk_matrix([{"title": f["flag"], "likelihood": 4, "impact": 3, "detail": f["detail"]} for f in flags]) if flags else [],
            "note": "Each flag is a prompt for inquiry and requires reviewer assessment."}

# ------------------------------------------------------------------ valuation
VAL_DEFAULTS = lambda: [F("base_revenue", "number", 10000000), F("growth", "list", ["0.12", "0.10", "0.09", "0.08", "0.06"]), F("ebitda_margin", "number", "0.22"),
    F("da_pct", "number", "0.04"), F("capex_pct", "number", "0.05"), F("nwc_pct", "number", "0.12"), F("tax_rate", "number", "0.20"),
    F("risk_free", "number", "0.055"), F("beta", "number", "1.1"), F("erp", "number", "0.06"), F("size_premium", "number", "0.02"), F("country_premium", "number", "0.01"),
    F("equity_weight_value", "number", 70), F("debt_weight_value", "number", 30), F("pre_tax_cost_debt", "number", "0.07"), F("terminal_growth", "number", "0.025"),
    F("terminal_method", "select", "gordon", options=["gordon", "exit_multiple"]), F("exit_multiple", "number", 7), F("mid_year", "select", "no", options=["no", "yes"]),
    F("net_debt", "number", 3000000), F("minority_interest", "number", 0), F("shares", "number", "")]

@calc("val_dcf", "valuation", "DCF valuation (FCFF) with WACC, sensitivity & scenarios", "التقييم بالتدفقات النقدية المخصومة مع الحساسية والسيناريوهات", VAL_DEFAULTS(),
      "Change any assumption and recalculate. CAPM and WACC build-up is shown. Inputs are fictional until you replace them.", "غيّر أي افتراض وأعد الحساب. يظهر بناء CAPM وWACC.")
def _dcf(i, ctx):
    ke = val.capm(i["risk_free"], i["beta"], i["erp"], i.get("size_premium") or 0, i.get("country_premium") or 0)
    w = val.wacc(i["equity_weight_value"], i["debt_weight_value"], ke, i["pre_tax_cost_debt"], i["tax_rate"])
    a = {"base_revenue": i["base_revenue"], "growth": pct_list(i["growth"]), "ebitda_margin": i["ebitda_margin"], "da_pct": i["da_pct"], "capex_pct": i["capex_pct"],
         "nwc_pct": i["nwc_pct"], "tax_rate": i["tax_rate"], "wacc": w["wacc"], "terminal_growth": i["terminal_growth"], "terminal_method": i["terminal_method"],
         "exit_multiple": i.get("exit_multiple") or 0, "mid_year": i.get("mid_year") == "yes", "net_debt": i["net_debt"], "minority_interest": i.get("minority_interest") or 0}
    r = val.dcf(a)
    m = D(i["ebitda_margin"])
    sc = val.scenarios(a, {"downside": {"ebitda_margin": m - D("0.03")}, "base": {}, "upside": {"ebitda_margin": m + D("0.03")}})
    out = {"cost_of_equity": ke, "wacc_build": w, "dcf": {k: v for k, v in r.items() if k != "assumptions"}, "sensitivity": val.sensitivity(a), "scenarios": sc,
           "summary": {"enterprise_value": r["enterprise_value"], "equity_value": r["equity_value"], "terminal_value_share_of_ev": r["tv_share_of_ev"]},
           "methodology": "FCFF = EBIT x (1 - t) + D&A - CAPEX - change in NWC. Terminal value by selected method. EV = PV(FCFF) + PV(TV). Equity = EV - net debt - minority interest.",
           "_charts": [{"type": "bar", "title": "FCFF forecast", "x": [f"Y{x['year']}" for x in r["forecast"]], "series": {"FCFF": [x["fcff"] for x in r["forecast"]]}}]}
    if i.get("shares") not in (None, "", 0, "0"):
        out["summary"]["value_per_share"] = r["equity_value"] / D(i["shares"])
    return out

@calc("val_fcfe", "valuation", "FCFE valuation (equity)", "التقييم بالتدفقات النقدية لحقوق الملكية",
      [F("base_revenue", "number", 10000000), F("growth", "list", ["0.12", "0.10", "0.09", "0.08", "0.06"]), F("ebitda_margin", "number", "0.22"), F("da_pct", "number", "0.04"),
       F("capex_pct", "number", "0.05"), F("nwc_pct", "number", "0.12"), F("tax_rate", "number", "0.20"),
       F("cost_equity", "number", "0.14", label=("Cost of equity", "تكلفة حقوق الملكية")), F("terminal_growth", "number", "0.025"),
       F("interest", "list", [210000, 190000, 170000, 150000, 130000], label=("Interest expense by year", "مصروف الفائدة سنويا")),
       F("net_borrowing", "list", [0, -300000, -300000, -300000, -300000], label=("Net borrowing by year", "صافي الاقتراض سنويا"))])
def _fcfe(i, ctx):
    a = dict(i); a["growth"] = pct_list(i["growth"]); a["interest"] = lst(i["interest"]); a["net_borrowing"] = lst(i["net_borrowing"])
    r = val.fcfe_dcf(a)
    return {"fcfe": r, "summary": {"equity_value": r["equity_value"]}}

PEER_COLS = [("name", "text"), ("multiple", "number"), ("source", "text")]
@calc("val_multiples", "valuation", "Comparable companies / precedent transactions", "الشركات المقارنة والصفقات السابقة",
      [F("metric_value", "number", 2200000), F("multiple_kind", "select", "EV/EBITDA", options=["EV/EBITDA", "EV/Revenue", "P/E"]),
       F("peers", "table", [{"name": "Peer 1 (fictional)", "multiple": 6.5, "source": "illustrative"}, {"name": "Peer 2 (fictional)", "multiple": 7.8, "source": "illustrative"}, {"name": "Peer 3 (fictional)", "multiple": 8.4, "source": "illustrative"}], columns=PEER_COLS),
       F("net_debt", "number", 3000000), F("minority_interest", "number", 0)],
      "Multiples must come from sources you document. The sample peers are fictional.", "يجب أن تأتي المضاعفات من مصادر موثقة. الشركات النموذجية وهمية.")
def _mult(i, ctx):
    r = val.multiples_valuation(i["metric_value"], i["peers"], i["net_debt"], i.get("minority_interest") or 0, i["multiple_kind"])
    missing = [p["name"] for p in i["peers"] if not p.get("source")]
    r["warnings"] = [f"no source recorded for: {', '.join(missing)}"] if missing else []
    return r

@calc("val_nav", "valuation", "Adjusted net asset value", "صافي الأصول المعدل",
      [F("assets", "table", [{"name": "Land", "book_value": 2000000, "fair_value": 3200000}, {"name": "Plant", "book_value": 4000000, "fair_value": 4300000}, {"name": "Inventory", "book_value": 1500000, "fair_value": 1400000}], columns=[("name", "text"), ("book_value", "number"), ("fair_value", "number")]),
       F("liabilities", "table", [{"name": "Loans", "book_value": 3000000, "fair_value": 3000000}, {"name": "Payables", "book_value": 1200000, "fair_value": 1200000}], columns=[("name", "text"), ("book_value", "number"), ("fair_value", "number")])])
def _nav(i, ctx):
    return val.adjusted_nav(i["assets"], i["liabilities"])

@calc("val_earnings_multiple", "valuation", "Earnings multiple", "مضاعف الأرباح",
      [F("earnings", "number", 2200000), F("multiple", "number", 7), F("net_debt", "number", 3000000)])
def _em(i, ctx):
    return val.earnings_multiple(i["earnings"], i["multiple"], i["net_debt"])

# ------------------------------------------------------------------ feasibility
@calc("feas_project", "feasibility", "Feasibility study (NPV, IRR, payback, DSCR, statements)", "دراسة الجدوى (صافي القيمة الحالية، معدل العائد، الاسترداد، تغطية الدين)",
      [F("sector", "select", "manufacturing", options=list(SECTORS)), F("land", "number", 1000000), F("building", "number", 3000000), F("equipment", "number", 4000000), F("working_capital", "number", 1000000),
       F("years", "number", 10), F("revenue_year1", "number", 6000000), F("revenue_growth", "number", "0.06"), F("variable_cost_pct", "number", "0.62"), F("fixed_costs", "number", 900000), F("fixed_cost_growth", "number", "0.03"),
       F("building_life", "number", 25), F("equipment_life", "number", 10), F("tax_rate", "number", "0.20"), F("loan_pct", "number", "0.5"), F("loan_rate", "number", "0.065"), F("loan_years", "number", 7), F("grace_years", "number", 1),
       F("discount_rate", "number", "0.11"), F("sens_variable", "select", "revenue_year1", options=["revenue_year1", "variable_cost_pct", "fixed_costs", "equipment"])],
      "Projected income statement, cash flow and balance sheet; the balance sheet check must be zero.", "قائمة دخل وتدفقات وميزانية متوقعة؛ يجب أن يكون فرق الميزانية صفرا.")
def _feas(i, ctx):
    a = {"investment": {"land": i["land"], "building": i["building"], "equipment": i["equipment"], "working_capital": i["working_capital"]}, "years": int(i["years"]),
         **{k: i[k] for k in ("revenue_year1", "revenue_growth", "variable_cost_pct", "fixed_costs", "fixed_cost_growth", "building_life", "equipment_life", "tax_rate", "loan_pct", "loan_rate", "loan_years", "grace_years", "discount_rate")}}
    r = fz.project(a)
    sv = i.get("sens_variable") or "revenue_year1"
    sens = fz.sensitivity(a, sv)
    be = None
    first = r["years"][0]
    if first["revenue"] > 0:
        # break-even revenue in year 1: fixed + depreciation + interest over contribution margin ratio
        cm = 1 - D(i["variable_cost_pct"])
        be = (first["fixed_costs"] + first["depreciation"] + first["interest"]) / cm if cm > 0 else None
    return {"summary": {"npv": r["npv"], "irr": r["irr"], "payback_years": r["payback_years"], "discounted_payback_years": r["discounted_payback_years"],
                        "min_dscr": r["min_dscr"], "initial_investment": r["initial_investment"], "equity_contribution": r["equity_contribution"],
                        "break_even_revenue_year1": be, "balance_sheet_max_difference": r["max_abs_balance_check"]},
            "projection": r["years"], "loan_schedule": r["loan_schedule"], "unlevered_cash_flows": r["unlevered_cash_flows"],
            "sensitivity": {"variable": sv, "rows": sens}, "sector": i["sector"],
            "_charts": [{"type": "bar", "title": "Net income", "x": [f"Y{y['year']}" for y in r["years"]], "series": {"Net income": [y["net_income"] for y in r["years"]], "EBITDA": [y["ebitda"] for y in r["years"]]}}]}

@calc("feas_breakeven", "feasibility", "Break-even analysis", "تحليل نقطة التعادل",
      [F("fixed_costs", "number", 900000), F("price_per_unit", "number", 120), F("variable_cost_per_unit", "number", 75), F("planned_units", "number", 30000)])
def _be(i, ctx):
    b = fz.breakeven(i["fixed_costs"], i["price_per_unit"], i["variable_cost_per_unit"])
    b["margin_of_safety_pct"] = (D(i["planned_units"]) - b["units"]) / D(i["planned_units"]) * 100
    return b

# ------------------------------------------------------------------ restructuring
@calc("rest_13w", "restructuring", "13-week cash flow forecast (base / recovery / stress)", "توقع التدفق النقدي لـ 13 أسبوعا",
      [F("opening_cash", "number", 400000), F("receipts", "list", [300000, 280000, 260000, 320000, 300000, 250000, 270000, 310000, 290000, 260000, 280000, 300000, 330000]),
       F("disbursements", "list", [340000, 330000, 310000, 360000, 320000, 300000, 330000, 350000, 330000, 310000, 320000, 340000, 360000]), F("min_cash", "number", 150000)])
def _13w(i, ctx):
    sc = rs.all_scenarios(i["opening_cash"], lst(i["receipts"], 13), lst(i["disbursements"], 13), i["min_cash"])
    return {"scenarios": {k: {x: y for x, y in v.items() if x != "weeks"} for k, v in sc.items()}, "weeks": {k: v["weeks"] for k, v in sc.items()},
            "funding_gap_report": {k: {"funding_gap": v["funding_gap"], "lowest_cash": v["lowest_cash"], "lowest_week": v["lowest_week"]} for k, v in sc.items()},
            "scenario_multipliers": {k: v for k, v in rs.SCENARIOS.items()},
            "_charts": [{"type": "line", "title": "Closing cash by scenario", "x": [f"W{n}" for n in range(1, 14)], "series": {k: [w["closing"] for w in v["weeks"]] for k, v in sc.items()}}]}

@calc("rest_debt", "restructuring", "Debt repayment schedule", "جدول سداد الدين",
      [F("principal", "number", 5000000), F("annual_rate", "number", "0.07"), F("months", "number", 48), F("grace_months", "number", 6)])
def _debt(i, ctx):
    return rs.repayment_schedule(i["principal"], i["annual_rate"], int(i["months"]), int(i.get("grace_months") or 0))

@calc("rest_wc", "restructuring", "Working capital optimisation & liquidity plan", "تحسين رأس المال العامل وخطة السيولة",
      [F("receivables", "number", 3000000), F("inventory", "number", 2500000), F("payables", "number", 1800000), F("revenue", "number", 18000000), F("cogs", "number", 13000000),
       F("dso_target", "number", 60), F("dio_target", "number", 60), F("dpo_target", "number", 75), F("gap", "number", 900000),
       F("levers", "table", [{"name": "Collect overdue receivables", "amount": 400000, "owner": "Finance Manager", "due": "2027-02-01"}, {"name": "Reduce slow stock", "amount": 350000, "owner": "Operations", "due": "2027-03-01"}, {"name": "Extend supplier terms", "amount": 300000, "owner": "Procurement", "due": "2027-03-15"}],
                      columns=[("name", "text"), ("amount", "number"), ("owner", "text"), ("due", "text")])])
def _wc(i, ctx):
    lev = rs.working_capital_levers(i["receivables"], i["inventory"], i["payables"], i["revenue"], i["cogs"], i["dso_target"], i["dio_target"], i["dpo_target"])
    return {"working_capital_levers": lev, "action_tracker": rs.action_plan(i["gap"], i["levers"])}

# ------------------------------------------------------------------ cost
COMP_COLS = [("name", "text"), ("qty", "number"), ("unit_cost", "number"), ("scrap_pct", "number")]
@calc("cost_manufacturing", "cost", "Manufacturing: BOM cost & production variances", "التصنيع: تكلفة قائمة المواد وانحرافات الإنتاج",
      [F("components", "table", [{"name": "Steel sheet kg", "qty": 12, "unit_cost": 3.4, "scrap_pct": 5}, {"name": "Fasteners set", "qty": 1, "unit_cost": 6.5, "scrap_pct": 0}], columns=COMP_COLS),
       F("labor_hours", "number", 1.5), F("labor_rate", "number", 28), F("overhead_rate_per_hour", "number", 18), F("machine_hours", "number", 0.8), F("machine_rate", "number", 40), F("yield_pct", "number", 97),
       F("std", "json", {"material_qty_per_unit": 12, "material_price": 3.4, "labor_hours_per_unit": 1.5, "labor_rate": 28, "variable_oh_rate_per_hour": 9, "fixed_overhead_budget": 15000}),
       F("actual", "json", {"output_units": 1000, "material_qty": 12400, "material_price": 3.55, "labor_hours": 1580, "labor_rate": 28.6, "variable_overhead": 14800, "fixed_overhead": 15600})])
def _mfg(i, ctx):
    return {"bom": cost.bom_cost(i["components"], i["labor_hours"], i["labor_rate"], i["overhead_rate_per_hour"], i["machine_hours"], i["machine_rate"], i["yield_pct"]), "variances": cost.production_variances(i["std"], i["actual"])}

@calc("cost_contracting", "cost", "Contracting: BOQ, project margin & variation orders", "المقاولات: جدول الكميات وهامش المشروع وأوامر التغيير",
      [F("boq", "table", [{"item": "Excavation m3", "qty": 5000, "rate": 38, "cost_rate": 29}, {"item": "Concrete m3", "qty": 2200, "rate": 410, "cost_rate": 335}, {"item": "Rebar ton", "qty": 260, "rate": 3300, "cost_rate": 2850}], columns=[("item", "text"), ("qty", "number"), ("rate", "number"), ("cost_rate", "number")]),
       F("actual_costs", "table", [{"name": "Materials", "amount": 1450000}, {"name": "Labor", "amount": 420000}, {"name": "Equipment", "amount": 210000}, {"name": "Subcontractors", "amount": 280000}], columns=[("name", "text"), ("amount", "number")]),
       F("variation_orders", "table", [{"ref": "VO-1", "revenue": 150000, "cost": 118000, "approved": True}, {"ref": "VO-2", "revenue": 90000, "cost": 70000, "approved": False}], columns=[("ref", "text"), ("revenue", "number"), ("cost", "number"), ("approved", "bool")])])
def _contract(i, ctx):
    return cost.contract_margin(i["boq"], {r["name"]: r["amount"] for r in i["actual_costs"]}, i["variation_orders"])

@calc("cost_catering", "cost", "Catering: recipe costing, cost per meal / person", "الإعاشة: تكلفة الوصفة والوجبة والفرد",
      [F("ingredients", "table", [{"name": "Rice kg", "qty": 40, "unit_cost": 5.2}, {"name": "Chicken kg", "qty": 60, "unit_cost": 14.5}, {"name": "Vegetables kg", "qty": 25, "unit_cost": 4.1}], columns=[("name", "text"), ("qty", "number"), ("unit_cost", "number")]),
       F("portions", "number", 300), F("waste_pct", "number", 6), F("kitchen_overhead", "number", 350), F("storage", "number", 90), F("distribution", "number", 160), F("persons_per_portion", "number", 1)])
def _cat(i, ctx):
    return cost.recipe_cost(i["ingredients"], i["portions"], i["waste_pct"], i["kitchen_overhead"], i["storage"], i["distribution"], i["persons_per_portion"])

# ------------------------------------------------------------------ FP&A
@calc("fpa_variance", "fpa", "Actual vs budget variance & KPIs", "الفعلي مقابل الموازنة والمؤشرات",
      [F("lines", "table", [{"name": "Revenue", "kind": "revenue", "budget": 1500000, "actual": 1420000}, {"name": "Cost of sales", "kind": "expense", "budget": 900000, "actual": 905000}, {"name": "Salaries", "kind": "expense", "budget": 300000, "actual": 288000}, {"name": "Marketing", "kind": "expense", "budget": 60000, "actual": 79000}], columns=[("name", "text"), ("kind", "text"), ("budget", "number"), ("actual", "number")]),
       F("kpis", "table", [{"name": "Gross margin %", "actual": 36.3, "target": 40, "higher_is_better": True}, {"name": "DSO days", "actual": 68, "target": 60, "higher_is_better": False}], columns=[("name", "text"), ("actual", "number"), ("target", "number"), ("higher_is_better", "bool")])])
def _var(i, ctx):
    rows = fpa.variance_rows(i["lines"])
    return {"variance": rows, "kpis": fpa.kpi_status(i["kpis"]), "_charts": [{"type": "bar", "title": "Budget vs actual", "x": [r["name"] for r in rows], "series": {"Budget": [r["budget"] for r in rows], "Actual": [r["actual"] for r in rows]}}]}

@calc("fpa_rolling", "fpa", "Rolling forecast", "التوقع المتجدد",
      [F("actuals", "list", [118000, 121000, 119500]), F("budget", "list", [120000] * 12)])
def _roll(i, ctx):
    return fpa.rolling_forecast(lst(i["actuals"]), lst(i["budget"], 12))

@calc("fpa_three_statement", "fpa", "Three-statement financial model", "النموذج المالي ذو القوائم الثلاث",
      [F("opening", "json", {"cash": 500000, "receivables": 900000, "inventory": 700000, "fixed_assets": 2500000, "payables": 650000, "debt": 1500000, "equity": 2450000}),
       F("revenue", "number", 6000000), F("growth", "list", ["0.10", "0.08", "0.07", "0.06", "0.05"]), F("cogs_pct", "number", "0.62"), F("opex_pct", "number", "0.18"), F("dep_pct", "number", "0.08"),
       F("capex_pct", "number", "0.05"), F("dso", "number", 55), F("dio", "number", 60), F("dpo", "number", 55), F("interest_rate", "number", "0.065"), F("tax_rate", "number", "0.20"), F("payout_pct", "number", "0.30"),
       F("debt_repayment", "list", [250000] * 5)])
def _3s(i, ctx):
    a = dict(i); a["growth"] = pct_list(i["growth"]); a["debt_repayment"] = lst(i["debt_repayment"])
    r = fpa.three_statement(a)
    return {"model": r["years"], "balance_check_max_abs": r["max_abs_check"]}

# ------------------------------------------------------------------ IFRS
@calc("ifrs_lease", "ifrs", "IFRS 16 lease schedule", "جدول عقد الإيجار IFRS 16",
      [F("payment", "number", 120000), F("rate", "number", "0.06"), F("periods", "number", 5), F("in_advance", "select", "no", options=["no", "yes"]), F("initial_direct_costs", "number", 5000), F("prepayments", "number", 0), F("incentives", "number", 0)])
def _lease(i, ctx):
    return ifrs.lease_schedule(i["payment"], i["rate"], int(i["periods"]), i["in_advance"] == "yes", i["initial_direct_costs"], i["prepayments"], i["incentives"])

@calc("ifrs_ecl", "ifrs", "IFRS 9 expected credit loss matrix", "مصفوفة الخسائر الائتمانية المتوقعة IFRS 9",
      [F("buckets", "table", [{"name": "Current", "gross": 1200000, "loss_rate": 0.01}, {"name": "1-30", "gross": 400000, "loss_rate": 0.03}, {"name": "31-90", "gross": 220000, "loss_rate": 0.12}, {"name": "90+", "gross": 180000, "loss_rate": 0.45}], columns=[("name", "text"), ("gross", "number"), ("loss_rate", "number")])])
def _ecl(i, ctx):
    return ifrs.ecl_matrix(i["buckets"])

@calc("ifrs_nrv", "ifrs", "IAS 2 inventory NRV test", "اختبار صافي القيمة القابلة للتحقق IAS 2",
      [F("items", "table", [{"name": "Item A", "cost": 100000, "estimated_selling_price": 90000, "costs_to_complete_and_sell": 8000}, {"name": "Item B", "cost": 60000, "estimated_selling_price": 95000, "costs_to_complete_and_sell": 5000}], columns=[("name", "text"), ("cost", "number"), ("estimated_selling_price", "number"), ("costs_to_complete_and_sell", "number")])])
def _nrv(i, ctx):
    return ifrs.inventory_nrv(i["items"])

@calc("ifrs_impairment", "ifrs", "IAS 36 impairment test", "اختبار اضمحلال القيمة IAS 36",
      [F("carrying_amount", "number", 5000000), F("fair_value_less_costs", "number", 4200000), F("value_in_use", "number", 4600000)])
def _imp(i, ctx):
    return ifrs.impairment_test(i["carrying_amount"], i["fair_value_less_costs"], i["value_in_use"])

@calc("ifrs_provision", "ifrs", "IAS 37 provision test", "اختبار المخصصات IAS 37",
      [F("present_obligation", "select", "yes", options=["yes", "no"]), F("probability", "number", "0.65"), F("reliable_estimate", "select", "yes", options=["yes", "no"]), F("amount", "number", 250000)])
def _prov(i, ctx):
    return ifrs.provision_test(i["present_obligation"] == "yes", i["probability"], i["reliable_estimate"] == "yes", i["amount"])

@calc("ifrs_revenue", "ifrs", "IFRS 15 transaction price allocation", "توزيع سعر المعاملة IFRS 15",
      [F("transaction_price", "number", 900000), F("obligations", "table", [{"name": "Equipment", "standalone_price": 700000}, {"name": "Installation", "standalone_price": 150000}, {"name": "Maintenance 2y", "standalone_price": 250000}], columns=[("name", "text"), ("standalone_price", "number")])])
def _rev(i, ctx):
    return ifrs.revenue_allocation(i["transaction_price"], i["obligations"])

@calc("ifrs_deferred_tax", "ifrs", "IAS 12 deferred tax", "الضريبة المؤجلة IAS 12",
      [F("items", "table", [{"name": "PPE", "carrying_amount": 3000000, "tax_base": 2400000, "kind": "asset"}, {"name": "Provision", "carrying_amount": 250000, "tax_base": 0, "kind": "liability"}], columns=[("name", "text"), ("carrying_amount", "number"), ("tax_base", "number"), ("kind", "text")]), F("tax_rate", "number", "0.20")])
def _dt(i, ctx):
    return ifrs.deferred_tax(i["items"], i["tax_rate"])

@calc("ifrs_goodwill", "ifrs", "IFRS 3 goodwill", "الشهرة IFRS 3",
      [F("consideration", "number", 9000000), F("nci", "number", 500000), F("previously_held", "number", 0), F("identifiable_assets", "number", 11000000), F("identifiable_liabilities", "number", 4000000)])
def _gw(i, ctx):
    return ifrs.goodwill(i["consideration"], i["nci"], i["previously_held"], i["identifiable_assets"], i["identifiable_liabilities"])

@calc("ifrs_depreciation", "ifrs", "IAS 16 depreciation", "إهلاك الأصول IAS 16",
      [F("cost", "number", 1000000), F("salvage", "number", 100000), F("life_years", "number", 8), F("method", "select", "straight_line", options=["straight_line", "declining_balance"])])
def _dep(i, ctx):
    return {"schedule": ac.depreciation_schedule(i["cost"], i["salvage"], int(i["life_years"]), i["method"])}

# ------------------------------------------------------------------ tax
DOC_COLS = [("id", "text"), ("date", "text"), ("net", "number"), ("vat", "number"), ("vat_rate_class", "text")]
@calc("tax_vat_recon", "tax", "VAT reconciliation & exception detection", "مطابقة ضريبة القيمة المضافة وكشف الاستثناءات",
      [F("sales", "table", [{"id": "S-1001", "date": "2026-03-04", "net": 100000, "vat": 15000, "vat_rate_class": "standard"}, {"id": "S-1002", "date": "2026-03-09", "net": 50000, "vat": 7000, "vat_rate_class": "standard"}, {"id": "S-1003", "date": "2026-03-20", "net": 40000, "vat": 0, "vat_rate_class": "zero"}], columns=DOC_COLS),
       F("purchases", "table", [{"id": "P-2001", "date": "2026-03-06", "net": 60000, "vat": 9000, "vat_rate_class": "standard"}, {"id": "P-2002", "date": "2026-03-18", "net": 20000, "vat": 3000, "vat_rate_class": "standard"}], columns=DOC_COLS),
       F("return_output_vat", "number", 22000), F("return_input_vat", "number", 12000), F("gl_output", "number", 22000), F("gl_input", "number", 12000)],
      "Compare activity for the period with the filed return and GL activity, not cumulative closing balances.", "قارن حركة الفترة بالإقرار المقدم وحركة الأستاذ وليس الأرصدة التراكمية.")
def _vat(i, ctx):
    r = tax.vat_reconciliation(i["sales"], i["purchases"], {"output_vat": i["return_output_vat"], "input_vat": i["return_input_vat"]}, i["gl_output"], i["gl_input"])
    r["rates"] = {"vat_standard": tax.RATES["vat_standard"]}; r["verification"] = tax.RATES_VERIFICATION
    return r

@calc("tax_invoice_review", "tax", "Tax invoice review", "مراجعة الفاتورة الضريبية",
      [F("seller_name", "text", "Gulf Trading (fictional)"), F("seller_vat", "text", "300000000000003"), F("date", "text", "2026-03-04"), F("invoice_number", "text", "INV-1001"), F("net", "number", 1000), F("vat", "number", 150), F("total", "number", 1150)])
def _inv(i, ctx):
    f = tax.review_tax_invoice(i)
    return {"findings": f, "result": "no exceptions found" if not f else "exceptions found"}

@calc("tax_zakat", "tax", "Zakat base analysis", "تحليل الوعاء الزكوي",
      [F("equity", "number", 8000000), F("opening_provisions", "number", 300000), F("noncurrent_liabilities", "number", 2500000), F("adjusted_net_profit", "number", 1200000),
       F("deductions", "json", {"net_fixed_assets": 6200000, "long_term_investments": 400000}), F("additions", "json", {"other": 0}), F("days_in_fiscal_year", "number", 365), F("on_date", "text", "2026-12-31")],
      "Simplified base per the zakat implementing regulation. Not an official determination.", "وعاء مبسط وفق اللائحة التنفيذية لجباية الزكاة. ليس تحديدا رسميا.")
def _zk(i, ctx):
    return tax.zakat(i)

@calc("tax_zakat_recon", "tax", "Zakat reconciliation", "مطابقة الزكاة",
      [F("computed", "number", 22500), F("assessed", "number", 24100)])
def _zr(i, ctx):
    return tax.zakat_reconciliation(i["computed"], i["assessed"])

@calc("tax_wht", "tax", "Withholding tax analysis", "تحليل ضريبة الاستقطاع",
      [F("payment_amount", "number", 100000), F("payment_type", "select", "technical_consulting", options=list(tax.WHT_MAP)), F("date", "text", "2026-05-01"), F("vendor_resident", "select", "no", options=["no", "yes"]), F("grossed_up", "select", "no", options=["no", "yes"]), F("treaty_rate", "number", "")],
      "Rates are configurable with effective dates and ZATCA source links.", "المعدلات قابلة للضبط مع تواريخ السريان ومصادر هيئة الزكاة.")
def _wht(i, ctx):
    r = tax.wht(i["payment_amount"], i["payment_type"], i["date"], i["vendor_resident"] == "yes", i["grossed_up"] == "yes", i.get("treaty_rate") if i.get("treaty_rate") not in (None, "") else None)
    r["verification"] = tax.RATES_VERIFICATION
    return r

@calc("tax_qr", "tax", "ZATCA QR validation", "التحقق من رمز QR لهيئة الزكاة",
      [F("qr", "text", ""), F("total", "number", ""), F("vat_total", "number", "")], "Paste the base64 QR text from an invoice (tags 1-5).", "الصق نص QR بصيغة base64.")
def _qr(i, ctx):
    return tax.qr_validate(i["qr"], i.get("total") or None, i.get("vat_total") or None)

@calc("tax_xml", "tax", "ZATCA XML structure validation", "التحقق من بنية XML للفاتورة",
      [F("xml", "text", "")], "Core structural checks only; use the official ZATCA SDK for certification.", "فحوصات بنيوية أساسية؛ استخدم حزمة هيئة الزكاة للاعتماد الرسمي.")
def _xml(i, ctx):
    return tax.xml_validate(i["xml"])

@calc("tax_submission", "tax", "E-invoice submission monitoring", "متابعة إرسال الفواتير الإلكترونية",
      [F("invoices", "table", [{"id": "INV-1", "status": "cleared", "hours_pending": 0}, {"id": "INV-2", "status": "rejected", "hours_pending": 0}, {"id": "INV-3", "status": "pending", "hours_pending": 31}], columns=[("id", "text"), ("status", "text"), ("hours_pending", "number")])])
def _sub(i, ctx):
    return {**tax.submission_monitor(i["invoices"]), "compliance_checklist": tax.COMPLIANCE_CHECKLIST}

# ------------------------------------------------------------------ risk & control, audit
@calc("risk_sod", "risk", "Segregation of duties check", "فحص الفصل بين المهام",
      [F("user_permissions", "json", {"Ahmed": ["create_vendor", "approve_payment"], "Sara": ["post_journal"], "Omar": ["initiate_payment", "approve_payment", "custody_cash"]})])
def _sod(i, ctx):
    return {"conflicts": risk.sod_check(i["user_permissions"]), "rules": [list(x) for x in risk.SOD_CONFLICTS]}

@calc("risk_fraud", "risk", "Fraud risk indicators on journal entries", "مؤشرات مخاطر الاحتيال في القيود",
      [F("entries", "table", [{"id": "JE-1", "date": "2026-03-06", "amount": 50000, "user": "Ahmed", "description": "Adjustment"}, {"id": "JE-2", "date": "2026-03-03", "amount": 1234.5, "user": "Sara", "description": "Accrual"}, {"id": "JE-3", "date": "2026-03-03", "amount": 1234.5, "user": "Sara", "description": "Accrual"}], columns=[("id", "text"), ("date", "text"), ("amount", "number"), ("user", "text"), ("description", "text")])])
def _fraud(i, ctx):
    return risk.fraud_indicators(i["entries"])

@calc("risk_approval", "risk", "Approval matrix lookup", "مصفوفة صلاحيات الاعتماد",
      [F("amount_check", "number", 75000), F("matrix", "table", [{"up_to": 10000, "approver": "Department manager"}, {"up_to": 100000, "approver": "Finance Manager"}, {"up_to": "", "approver": "Managing Partner / Board"}], columns=[("up_to", "number"), ("approver", "text")])])
def _appr(i, ctx):
    m = [{"up_to": (None if r["up_to"] in ("", None) else r["up_to"]), "approver": r["approver"]} for r in i["matrix"]]
    return {"approver": risk.approval_required(i["amount_check"], m)}

@calc("risk_control_test", "risk", "Control test result", "نتيجة اختبار الرقابة",
      [F("sample_size", "number", 25), F("exceptions", "number", 1), F("tolerable_exceptions", "number", 0)])
def _ct(i, ctx):
    return risk.control_test_result(i["sample_size"], i["exceptions"], i["tolerable_exceptions"])

@calc("audit_materiality", "audit", "Materiality & performance materiality", "الأهمية النسبية والأهمية الأدائية",
      [F("benchmark", "select", "revenue", options=list(audit.BENCHMARKS)), F("base_amount", "number", 25000000), F("pct", "number", ""), F("performance_pct", "number", "0.75")],
      "Percentages are starting points. The engagement team sets final values with professional judgment.", "النسب نقطة بداية ويحدد فريق الارتباط القيم النهائية بالحكم المهني.")
def _mat(i, ctx):
    return audit.materiality(i["benchmark"], i["base_amount"], i.get("pct") if i.get("pct") not in (None, "") else None, D(i["performance_pct"]))

@calc("audit_sample", "audit", "Monetary unit sample selection", "اختيار عينة بالوحدة النقدية",
      [F("population", "table", [{"id": f"INV-{n}", "amount": 1000 + (n * 937) % 9000} for n in range(1, 41)], columns=[("id", "text"), ("amount", "number")]), F("sample_size", "number", 10), F("seed", "number", 42), F("high_value_threshold", "number", 9000)])
def _smp(i, ctx):
    return audit.monetary_unit_sample(i["population"], int(i["sample_size"]), int(i["seed"]), i.get("high_value_threshold") if i.get("high_value_threshold") not in (None, "") else None)

@calc("audit_reconciliation", "audit", "Account reconciliation test", "اختبار تسوية حساب",
      [F("book_balance", "number", 1250000), F("statement_balance", "number", 1310000), F("outstanding_items", "table", [{"description": "Cheques issued not presented", "amount": 85000, "effect": "deduct"}, {"description": "Deposit in transit", "amount": 25000, "effect": "add"}], columns=[("description", "text"), ("amount", "number"), ("effect", "text")])])
def _rec(i, ctx):
    return ac.reconcile(i["book_balance"], i["statement_balance"], i["outstanding_items"])


def schema(key):
    c = REG[key]
    return {k: v for k, v in c.items() if k != "run"}

def catalog():
    return [{k: v for k, v in c.items() if k not in ("run", "fields")} for c in REG.values()]

def run(key, inputs, ctx=None):
    if key not in REG:
        raise KeyError(key)
    c = REG[key]
    res = c["run"](inputs, ctx)
    charts = res.pop("_charts", []) if isinstance(res, dict) else []
    return {"result": jsonable(res), "charts": jsonable(charts),
            "trace": {"calculator": key, "engine_version": "1.0.0", "inputs": inputs, "decimal_arithmetic": True}}
