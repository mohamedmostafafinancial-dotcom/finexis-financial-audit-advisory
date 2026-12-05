"""Double entry, trial balance, account mapping, statements, depreciation, FX."""
from decimal import Decimal
from .money import D, q2, ZERO, safe_div

# category -> (statement, normal side)
CATEGORIES = {
    "cash": ("BS", "D"), "receivables": ("BS", "D"), "inventory": ("BS", "D"),
    "other_current_assets": ("BS", "D"), "fixed_assets": ("BS", "D"), "other_noncurrent_assets": ("BS", "D"),
    "payables": ("BS", "C"), "short_debt": ("BS", "C"), "other_current_liabilities": ("BS", "C"),
    "long_debt": ("BS", "C"), "other_noncurrent_liabilities": ("BS", "C"), "equity": ("BS", "C"),
    "revenue": ("IS", "C"), "other_income": ("IS", "C"), "cogs": ("IS", "D"), "opex": ("IS", "D"),
    "depreciation": ("IS", "D"), "interest": ("IS", "D"), "tax": ("IS", "D"),
}

KEYWORDS = [
    ("fixed_assets", ["accumulated depreciation", "مجمع إهلاك", "مجمع اهلاك"]),
    ("cash", ["cash", "bank", "نقد", "بنك", "صندوق"]),
    ("receivables", ["receivable", "debtors", "عملاء", "مدينون", "الذمم المدينة", "ذمم مدينة"]),
    ("inventory", ["inventory", "stock", "مخزون", "بضاعة"]),
    ("depreciation", ["depreciation expense", "depreciation", "إهلاك", "اهلاك"]),
    ("fixed_assets", ["fixed asset", "property", "equipment", "plant", "vehicle", "accumulated", "أصول ثابتة", "معدات", "مباني"]),
    ("payables", ["payable", "suppliers", "creditors", "موردون", "دائنون", "الذمم الدائنة", "ذمم دائنة"]),
    ("short_debt", ["short-term loan", "short term loan", "overdraft", "current portion", "قرض قصير"]),
    ("long_debt", ["long-term loan", "long term loan", "term loan", "قرض طويل", "lease liabilit"]),
    ("equity", ["capital", "retained", "reserve", "equity", "رأس المال", "أرباح مبقاة", "احتياطي"]),
    ("cogs", ["cost of", "cogs", "direct material", "direct labor", "تكلفة المبيعات", "تكلفة"]),
    ("revenue", ["revenue", "sales", "إيراد", "مبيعات"]),
    ("interest", ["interest", "finance cost", "فوائد", "تمويل"]),
    ("tax", ["zakat", "income tax", "زكاة", "ضريبة دخل"]),
    ("other_income", ["other income", "gain", "إيرادات أخرى"]),
    ("opex", ["salar", "rent", "expense", "admin", "marketing", "utilities", "مصروف", "رواتب", "إيجار"]),
]


def auto_map(code, name):
    """Return (category, confidence). Name keywords first, then first digit of the code.
    Confidence 'low' rows must be reviewed by a human."""
    n = (name or "").lower()
    for cat, kws in KEYWORDS:
        if any(k in n for k in kws):
            return cat, "high"
    c = str(code or "").strip()
    first = c[:1]
    by_digit = {"1": "other_current_assets", "2": "other_current_liabilities", "3": "equity",
                "4": "revenue", "5": "cogs", "6": "opex", "7": "other_income", "8": "tax"}
    if first in by_digit:
        return by_digit[first], "low"
    return "other_current_assets", "low"


def validate_journal(lines):
    """lines: [{account, debit, credit}] -> raises ValueError unless balanced and valid."""
    if len(lines) < 2:
        raise ValueError("a journal needs at least two lines")
    td = tc = ZERO
    for ln in lines:
        d, c = D(ln.get("debit")), D(ln.get("credit"))
        if d < 0 or c < 0:
            raise ValueError("negative amounts are not allowed; use the opposite side")
        if d > 0 and c > 0:
            raise ValueError("a line cannot have both debit and credit")
        td += d
        tc += c
    if q2(td) != q2(tc):
        raise ValueError(f"journal not balanced: debit {q2(td)} credit {q2(tc)}")
    if td == 0:
        raise ValueError("journal has zero value")
    return q2(td)


def trial_balance(lines):
    td = sum((D(l.get("debit")) for l in lines), ZERO)
    tc = sum((D(l.get("credit")) for l in lines), ZERO)
    return {"total_debit": q2(td), "total_credit": q2(tc), "difference": q2(td - tc), "balanced": q2(td) == q2(tc)}


def signed_balances(lines):
    """Aggregate TB lines to category totals, positive in the category's normal side."""
    out = {k: ZERO for k in CATEGORIES}
    for l in lines:
        cat = l.get("category") or auto_map(l.get("code"), l.get("name"))[0]
        if cat not in CATEGORIES:
            raise ValueError(f"unknown category {cat}")
        net = D(l.get("debit")) - D(l.get("credit"))
        out[cat] += net if CATEGORIES[cat][1] == "D" else -net
    return out


def statements(lines):
    """Build income statement and balance sheet from a mapped trial balance.
    Accumulated depreciation is expected to be mapped inside fixed_assets (credit balance)."""
    b = signed_balances(lines)
    revenue = b["revenue"]
    gross = revenue - b["cogs"]
    ebitda = gross - b["opex"]
    ebit = ebitda - b["depreciation"] + b["other_income"]
    ebt = ebit - b["interest"]
    net = ebt - b["tax"]
    ca = b["cash"] + b["receivables"] + b["inventory"] + b["other_current_assets"]
    nca = b["fixed_assets"] + b["other_noncurrent_assets"]
    cl = b["payables"] + b["short_debt"] + b["other_current_liabilities"]
    ncl = b["long_debt"] + b["other_noncurrent_liabilities"]
    equity_total = b["equity"] + net  # current-year result closes to equity when the TB is pre-closing
    income = {"revenue": revenue, "cogs": b["cogs"], "gross_profit": gross, "opex": b["opex"], "ebitda": ebitda,
              "depreciation": b["depreciation"], "other_income": b["other_income"], "ebit": ebit,
              "interest": b["interest"], "ebt": ebt, "tax": b["tax"], "net_income": net}
    bs = {"cash": b["cash"], "receivables": b["receivables"], "inventory": b["inventory"],
          "other_current_assets": b["other_current_assets"], "current_assets": ca,
          "fixed_assets_net": b["fixed_assets"], "other_noncurrent_assets": b["other_noncurrent_assets"],
          "noncurrent_assets": nca, "total_assets": ca + nca,
          "payables": b["payables"], "short_debt": b["short_debt"],
          "other_current_liabilities": b["other_current_liabilities"], "current_liabilities": cl,
          "long_debt": b["long_debt"], "other_noncurrent_liabilities": b["other_noncurrent_liabilities"],
          "noncurrent_liabilities": ncl, "total_liabilities": cl + ncl,
          "equity_before_result": b["equity"], "current_result": net, "total_equity": equity_total,
          "total_liabilities_and_equity": cl + ncl + equity_total}
    bs["balance_difference"] = bs["total_assets"] - bs["total_liabilities_and_equity"]
    return {"income": {k: q2(v) for k, v in income.items()}, "balance_sheet": {k: q2(v) for k, v in bs.items()}}


def depreciation_schedule(cost, salvage, life_years, method="straight_line", rate=None):
    """Annual depreciation. Declining balance never goes below salvage."""
    cost, salvage = D(cost), D(salvage)
    life = int(life_years)
    if life <= 0 or salvage > cost:
        raise ValueError("invalid life or salvage")
    rows, nbv = [], cost
    if method == "straight_line":
        annual = (cost - salvage) / life
        for y in range(1, life + 1):
            dep = annual if y < life else nbv - salvage
            nbv -= dep
            rows.append({"year": y, "depreciation": q2(dep), "net_book_value": q2(nbv)})
    elif method == "declining_balance":
        r = D(rate) if rate is not None else (2 / D(life))
        for y in range(1, life + 1):
            dep = nbv * r
            if nbv - dep < salvage or y == life:
                dep = nbv - salvage
            nbv -= dep
            rows.append({"year": y, "depreciation": q2(dep), "net_book_value": q2(nbv)})
    else:
        raise ValueError("method must be straight_line or declining_balance")
    return rows


def fx_revalue(foreign_amount, booked_rate, closing_rate):
    """Unrealised FX difference on a monetary item, in functional currency (IAS 21 style)."""
    a = D(foreign_amount)
    return {"booked": q2(a * D(booked_rate)), "closing": q2(a * D(closing_rate)),
            "difference": q2(a * (D(closing_rate) - D(booked_rate)))}


def reconcile(book_balance, statement_balance, outstanding_items):
    """Bank-style reconciliation. outstanding_items: [{description, amount, effect}] where effect
    is 'add' or 'deduct' applied to the statement balance."""
    adj = D(statement_balance)
    for it in outstanding_items:
        adj += D(it["amount"]) if it.get("effect") == "add" else -D(it["amount"])
    return {"adjusted_statement_balance": q2(adj), "book_balance": q2(book_balance),
            "unreconciled_difference": q2(adj - D(book_balance)), "reconciled": q2(adj) == q2(book_balance)}
