"""Full financial statement set from approved trial balances: income statement, financial position, indirect cash flow, changes in equity,
notes, line-level traceability to trial balance accounts and reconciliation controls between statements."""
from .money import D, q2, ZERO
from . import accounting as ac

SUSPENSE_WORDS = ("suspense", "clearing", "unallocated", "unclassified", "مؤقت", "معلق", "تسوية", "غير مصنف", "حساب وسيط")

def _lines(lines):
    return [{"code": l.get("code"), "name": l.get("name"), "debit": D(l.get("debit")), "credit": D(l.get("credit")), "category": l.get("category") or ac.auto_map(l.get("code"), l.get("name"))[0],
             "source_sheet": l.get("source_sheet"), "source_row": l.get("source_row"), "document": l.get("document")} for l in lines]

def trace(lines):
    """Statement category -> contributing TB accounts with signed amount in the category's normal side, so every figure is traceable."""
    out = {}
    for l in _lines(lines):
        side = ac.CATEGORIES[l["category"]][1]
        amt = (l["debit"] - l["credit"]) if side == "D" else (l["credit"] - l["debit"])
        out.setdefault(l["category"], []).append({"code": l["code"], "name": l["name"], "amount": q2(amt), "sheet": l["source_sheet"], "row": l["source_row"], "document": l.get("document")})
    return out

def suspense_accounts(lines):
    return [{"code": l["code"], "name": l["name"], "net": q2(l["debit"] - l["credit"])} for l in _lines(lines) if any(w in (l["name"] or "").lower() for w in SUSPENSE_WORDS)]

def cash_flow(cur, prior):
    """Indirect method between two balance sheets (cur, prior = ac.statements outputs). Equity movements other than profit are derived and labelled."""
    ci, cb = cur["income"], cur["balance_sheet"]; pb = prior["balance_sheet"]
    d = lambda k: cb[k] - pb[k]
    dep = ci["depreciation"]
    cfo_items = [("net_income", ci["net_income"]), ("depreciation", dep), ("change_receivables", -d("receivables")), ("change_inventory", -d("inventory")),
                 ("change_other_current_assets", -d("other_current_assets")), ("change_payables", d("payables")), ("change_other_current_liabilities", d("other_current_liabilities"))]
    cfo = sum((v for _, v in cfo_items), ZERO)
    capex = -(d("fixed_assets_net") + dep)      # net PPE change + depreciation = additions (negative = outflow); disposals are not identifiable from a TB
    cfi_items = [("capex_and_other_net_ppe_movement", capex), ("change_other_noncurrent_assets", -d("other_noncurrent_assets"))]
    cfi = sum((v for _, v in cfi_items), ZERO)
    eq_other = cb["equity_before_result"] - pb["total_equity"]   # capital injections, dividends, other reserves movements (derived)
    cff_items = [("change_short_debt", d("short_debt")), ("change_long_debt", d("long_debt")), ("change_other_noncurrent_liabilities", d("other_noncurrent_liabilities")),
                 ("equity_movements_other_than_profit_derived", eq_other)]
    cff = sum((v for _, v in cff_items), ZERO)
    net = cfo + cfi + cff
    return {"operating": {k: q2(v) for k, v in cfo_items}, "cfo": q2(cfo), "investing": {k: q2(v) for k, v in cfi_items}, "cfi": q2(cfi),
            "financing": {k: q2(v) for k, v in cff_items}, "cff": q2(cff), "net_change": q2(net), "opening_cash": q2(pb["cash"]), "closing_cash_derived": q2(pb["cash"] + net),
            "closing_cash_balance_sheet": q2(cb["cash"]),
            "notes": ["Disposals, non-cash transactions, interest and tax paid timing cannot be identified from a trial balance; they are included in the movements shown.",
                      "Equity movements other than profit are derived as closing equity before current result less opening total equity."]}

def equity_statement(cur, prior):
    cb, pb = cur["balance_sheet"], prior["balance_sheet"]
    other = cb["equity_before_result"] - pb["total_equity"]
    return {"opening_equity": q2(pb["total_equity"]), "net_income": q2(cur["income"]["net_income"]), "other_movements_derived": q2(other),
            "closing_equity": q2(pb["total_equity"] + cur["income"]["net_income"] + other), "closing_equity_balance_sheet": q2(cb["total_equity"])}

def notes(cur_lines, cur=None):
    """Notes: one schedule per significant caption with the contributing accounts."""
    tr = trace(cur_lines); out = []
    titles = {"cash": "Cash and cash equivalents", "receivables": "Trade receivables", "inventory": "Inventories", "fixed_assets": "Property, plant and equipment (net of accumulated depreciation)",
              "payables": "Trade payables", "short_debt": "Short-term borrowings", "long_debt": "Long-term borrowings", "equity": "Equity", "revenue": "Revenue", "cogs": "Cost of sales",
              "opex": "Operating expenses", "tax": "Zakat and income tax"}
    for cat, title in titles.items():
        if cat in tr:
            out.append({"note": title, "category": cat, "total": q2(sum((x["amount"] for x in tr[cat]), ZERO)), "accounts": tr[cat]})
    out.append({"note": "Basis of preparation", "text": "Prepared from the approved trial balance. Policies, IFRS disclosures (IAS 1, IFRS 7, IFRS 15, IFRS 16 and others) and related-party and commitments disclosures must be completed from client information; they are not generated."})
    return out

def reconcile(cur_lines, cur, prior=None, cf=None, soce=None):
    checks = []
    def chk(name, a, b, note=""):
        checks.append({"check": name, "a": q2(a), "b": q2(b), "difference": q2(a - b), "pass": q2(a) == q2(b), "note": note})
    tb = ac.trial_balance(_lines(cur_lines))
    chk("Trial balance debits equal credits", tb["total_debit"], tb["total_credit"])
    chk("Total assets equal total liabilities and equity", cur["balance_sheet"]["total_assets"], cur["balance_sheet"]["total_liabilities_and_equity"])
    if cf:
        chk("Cash flow closing cash equals balance sheet cash", cf["closing_cash_derived"], cf["closing_cash_balance_sheet"], "Failure means prior-period data is inconsistent with current-period data")
    if soce:
        chk("Changes in equity closing equals balance sheet equity", soce["closing_equity"], soce["closing_equity_balance_sheet"])
        chk("Net income in equity statement equals income statement", soce["net_income"], cur["income"]["net_income"])
    unmapped = [l for l in cur_lines if (l.get("mapping_confidence") == "low")]
    return {"checks": checks, "all_pass": all(c["pass"] for c in checks), "suspense_accounts": suspense_accounts(cur_lines),
            "low_confidence_mappings": [{"code": l.get("code"), "name": l.get("name")} for l in unmapped]}

def compare(cur_lines, prior_lines, threshold_pct=D(20)):
    """Comparative analysis by account and by category with movement flags."""
    def by_code(lines):
        m = {}
        for l in _lines(lines):
            m[l["code"] or l["name"]] = (l["name"], l["debit"] - l["credit"])
        return m
    c, p = by_code(cur_lines), by_code(prior_lines)
    rows = []
    for k in sorted(set(c) | set(p)):
        cv, pv = (c.get(k) or (None, ZERO))[1], (p.get(k) or (None, ZERO))[1]
        pct = None if pv == 0 else (cv - pv) / abs(pv) * 100
        rows.append({"account": k, "name": (c.get(k) or p.get(k))[0], "current": q2(cv), "prior": q2(pv), "change": q2(cv - pv), "change_pct": None if pct is None else q2(pct),
                     "flag": "new" if k not in p else ("dropped" if k not in c else ("large movement" if pct is not None and abs(pct) >= D(threshold_pct) else ""))})
    return rows

def full_set(cur_lines, prior_lines=None):
    cur = ac.statements(_lines(cur_lines))
    prior = ac.statements(_lines(prior_lines)) if prior_lines else None
    cf = cash_flow(cur, prior) if prior else None
    soce = equity_statement(cur, prior) if prior else None
    return {"income_statement": cur["income"], "financial_position": cur["balance_sheet"], "cash_flow": cf, "changes_in_equity": soce, "notes": notes(cur_lines),
            "trace": trace(cur_lines), "reconciliation": reconcile(cur_lines, cur, prior, cf, soce),
            "limitations": None if prior else "No prior-period approved trial balance selected: cash flow and changes in equity are not produced."}
