"""Financial statement analysis: ratios with explanations, horizontal/vertical/common size, trend, health."""
from .money import D, q2, safe_div, ZERO

# Illustrative benchmark ranges (NOT sourced industry data). Users should replace them.
BENCHMARKS = {
    "current_ratio": (D("1.2"), D("2.0")), "quick_ratio": (D("0.8"), D("1.5")),
    "gross_margin": (D("20"), D("45")), "net_margin": (D("5"), D("15")),
    "debt_to_equity": (D("0.5"), D("1.5")), "interest_coverage": (D("3"), D("8")),
}

def _r(key, name_en, name_ar, formula, value, inputs, unit="x", note=None):
    return {"key": key, "name_en": name_en, "name_ar": name_ar, "formula": formula,
            "value": None if value is None else value.quantize(D("0.0001")), "unit": unit, "inputs": {k: q2(v) for k, v in inputs.items()},
            "status": "ok" if value is not None else "not_computable", "note": note}

def ratios(stmts, prior=None, cfo=None, days=365):
    """stmts: output of accounting.statements(). prior: optional prior-period stmts (enables averages).
    cfo: operating cash flow for the period, needed for the operating cash flow ratio.
    When prior is missing, closing balances are used instead of averages and this is stated in the note."""
    i, b = stmts["income"], stmts["balance_sheet"]
    days = D(days)

    def avg(key):
        if prior:
            return (b[key] + prior["balance_sheet"][key]) / 2, "average"
        return b[key], "closing"

    out = []
    rev, ni = i["revenue"], i["net_income"]
    ta, ta_basis = avg("total_assets")
    eq, eq_basis = avg("total_equity")
    debt = b["short_debt"] + b["long_debt"]
    invested = debt + b["total_equity"] - b["cash"]
    out.append(_r("gross_margin", "Gross Profit Margin", "هامش مجمل الربح", "Gross profit / Revenue x 100", safe_div(i["gross_profit"] * 100, rev), {"gross_profit": i["gross_profit"], "revenue": rev}, "%"))
    out.append(_r("operating_margin", "Operating Profit Margin", "هامش الربح التشغيلي", "EBIT / Revenue x 100", safe_div(i["ebit"] * 100, rev), {"ebit": i["ebit"], "revenue": rev}, "%"))
    out.append(_r("ebitda_margin", "EBITDA Margin", "هامش EBITDA", "EBITDA / Revenue x 100", safe_div(i["ebitda"] * 100, rev), {"ebitda": i["ebitda"], "revenue": rev}, "%"))
    out.append(_r("net_margin", "Net Profit Margin", "هامش صافي الربح", "Net income / Revenue x 100", safe_div(ni * 100, rev), {"net_income": ni, "revenue": rev}, "%"))
    out.append(_r("roa", "Return on Assets", "العائد على الأصول", f"Net income / {ta_basis} total assets x 100", safe_div(ni * 100, ta), {"net_income": ni, "total_assets": ta}, "%", f"uses {ta_basis} balance"))
    out.append(_r("roe", "Return on Equity", "العائد على حقوق الملكية", f"Net income / {eq_basis} equity x 100", safe_div(ni * 100, eq), {"net_income": ni, "equity": eq}, "%", f"uses {eq_basis} balance"))
    eff_tax = (safe_div(i["tax"], i["ebt"]) or ZERO) if i["ebt"] > 0 else ZERO
    nopat = i["ebit"] * (1 - eff_tax)
    out.append(_r("roic", "Return on Invested Capital", "العائد على رأس المال المستثمر", "NOPAT / (Debt + Equity - Cash) x 100; NOPAT = EBIT x (1 - effective tax rate)", safe_div(nopat * 100, invested), {"nopat": nopat, "invested_capital": invested}, "%"))
    cl = b["current_liabilities"]
    out.append(_r("current_ratio", "Current Ratio", "نسبة التداول", "Current assets / Current liabilities", safe_div(b["current_assets"], cl), {"current_assets": b["current_assets"], "current_liabilities": cl}))
    out.append(_r("quick_ratio", "Quick Ratio", "النسبة السريعة", "(Cash + Receivables) / Current liabilities", safe_div(b["cash"] + b["receivables"], cl), {"cash": b["cash"], "receivables": b["receivables"], "current_liabilities": cl}))
    out.append(_r("cash_ratio", "Cash Ratio", "نسبة النقد", "Cash / Current liabilities", safe_div(b["cash"], cl), {"cash": b["cash"], "current_liabilities": cl}))
    if cfo is None:
        out.append(_r("ocf_ratio", "Operating Cash Flow Ratio", "نسبة التدفق النقدي التشغيلي", "Operating cash flow / Current liabilities", None, {"current_liabilities": cl}, note="missing input: operating cash flow (cfo)"))
    else:
        out.append(_r("ocf_ratio", "Operating Cash Flow Ratio", "نسبة التدفق النقدي التشغيلي", "Operating cash flow / Current liabilities", safe_div(D(cfo), cl), {"cfo": D(cfo), "current_liabilities": cl}))
    ar, _ = avg("receivables"); inv, _ = avg("inventory"); ap, _ = avg("payables")
    dso = safe_div(ar * days, rev); dio = safe_div(inv * days, i["cogs"]); dpo = safe_div(ap * days, i["cogs"])
    out.append(_r("dso", "Days Sales Outstanding", "فترة التحصيل", "Receivables / Revenue x days", dso, {"receivables": ar, "revenue": rev}, "days"))
    out.append(_r("dio", "Days Inventory Outstanding", "فترة التخزين", "Inventory / COGS x days", dio, {"inventory": inv, "cogs": i["cogs"]}, "days"))
    out.append(_r("dpo", "Days Payables Outstanding", "فترة السداد", "Payables / COGS x days", dpo, {"payables": ap, "cogs": i["cogs"]}, "days"))
    ccc = None if None in (dso, dio, dpo) else dso + dio - dpo
    out.append(_r("ccc", "Cash Conversion Cycle", "دورة التحويل النقدي", "DSO + DIO - DPO", ccc, {}, "days"))
    out.append(_r("asset_turnover", "Asset Turnover", "معدل دوران الأصول", "Revenue / total assets", safe_div(rev, ta), {"revenue": rev, "total_assets": ta}))
    out.append(_r("inventory_turnover", "Inventory Turnover", "معدل دوران المخزون", "COGS / Inventory", safe_div(i["cogs"], inv), {"cogs": i["cogs"], "inventory": inv}))
    out.append(_r("debt_to_equity", "Debt to Equity", "الدين إلى حقوق الملكية", "(Short + Long debt) / Total equity", safe_div(debt, b["total_equity"]), {"debt": debt, "equity": b["total_equity"]}))
    out.append(_r("debt_to_assets", "Debt to Assets", "الدين إلى الأصول", "Debt / Total assets", safe_div(debt, b["total_assets"]), {"debt": debt, "total_assets": b["total_assets"]}))
    out.append(_r("debt_to_ebitda", "Debt to EBITDA", "الدين إلى EBITDA", "Debt / EBITDA", safe_div(debt, i["ebitda"]) if i["ebitda"] > 0 else None, {"debt": debt, "ebitda": i["ebitda"]}, note=None if i["ebitda"] > 0 else "EBITDA is not positive"))
    out.append(_r("interest_coverage", "Interest Coverage", "تغطية الفوائد", "EBIT / Interest expense", safe_div(i["ebit"], i["interest"]), {"ebit": i["ebit"], "interest": i["interest"]}, note=None if i["interest"] != 0 else "no interest expense"))
    return out


def horizontal(cur, prev):
    """Line-by-line change between two flat dicts of Decimal."""
    rows = []
    for k, v in cur.items():
        if k not in prev:
            continue
        ch = v - prev[k]
        rows.append({"item": k, "current": q2(v), "previous": q2(prev[k]), "change": q2(ch),
                     "change_pct": None if prev[k] == 0 else (ch / abs(prev[k]) * 100).quantize(D("0.01"))})
    return rows


def vertical(flat, base_key):
    base = flat[base_key]
    return [{"item": k, "amount": q2(v), "pct_of_base": None if base == 0 else (v / base * 100).quantize(D("0.01"))} for k, v in flat.items()]


def common_size(stmts):
    return {"income": vertical(stmts["income"], "revenue"), "balance_sheet": vertical(stmts["balance_sheet"], "total_assets")}


def trend(series, base_index=0):
    """series: ordered [(label, value)] -> index vs base period and period growth."""
    base = series[base_index][1]
    rows, prev = [], None
    for label, v in series:
        rows.append({"period": label, "value": q2(v), "index": None if base == 0 else (v / base * 100).quantize(D("0.01")),
                     "growth_pct": None if prev in (None, 0) else ((v - prev) / abs(prev) * 100).quantize(D("0.01"))})
        prev = v
    return rows


def benchmark_compare(rs):
    out = []
    for r in rs:
        if r["key"] in BENCHMARKS and r["value"] is not None:
            lo, hi = BENCHMARKS[r["key"]]
            v = r["value"]
            lower_is_better = r["key"] == "debt_to_equity"
            if lower_is_better:
                pos = "better" if v < lo else ("within" if v <= hi else "worse")
            else:
                pos = "below" if v < lo else ("within" if v <= hi else "above")
            out.append({"key": r["key"], "value": v, "range_low": lo, "range_high": hi, "position": pos,
                        "note": "illustrative range, replace with sourced industry benchmark"})
    return out


def health_assessment(rs):
    """Rule-based flags. This is a screening aid, not an opinion on going concern."""
    m = {r["key"]: r["value"] for r in rs}
    flags, score = [], 100
    def chk(key, cond, msg, pen):
        nonlocal score
        if m.get(key) is not None and cond(m[key]):
            flags.append({"ratio": key, "message": msg}); score -= pen
    chk("current_ratio", lambda v: v < 1, "Current ratio below 1: current liabilities exceed current assets", 25)
    chk("net_margin", lambda v: v < 0, "Net loss for the period", 25)
    chk("interest_coverage", lambda v: v < 1.5, "Interest coverage below 1.5x", 20)
    chk("debt_to_equity", lambda v: v > 2, "Debt to equity above 2x", 15)
    chk("cash_ratio", lambda v: v < D("0.1"), "Cash covers less than 10% of current liabilities", 10)
    missing = [k for k, v in m.items() if v is None]
    level = "strong" if score >= 85 else "adequate" if score >= 65 else "weak"
    return {"score": max(score, 0), "level": level, "flags": flags, "not_computable": missing,
            "disclaimer": "Screening aid based on ratios only. It is not an audit opinion or a going-concern assessment."}
