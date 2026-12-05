"""Financial due diligence: quality of earnings, concentration, net debt, working capital peg."""
from .money import D, q2, ZERO, safe_div


def quality_of_earnings(reported_ebitda, adjustments):
    """adjustments: [{ref, description, category, amount, source_document, status}] amount is the EBITDA effect
    (+ increases EBITDA). Only status == 'approved' with a source_document counts in normalised EBITDA.
    Others are listed as excluded with the reason."""
    counted, excluded = [], []
    for a in adjustments:
        amt = D(a["amount"])
        if a.get("status") != "approved":
            excluded.append({**a, "amount": amt, "reason": "not approved by reviewer"})
        elif not a.get("source_document"):
            excluded.append({**a, "amount": amt, "reason": "no source document"})
        else:
            counted.append({**a, "amount": amt})
    by_cat = {}
    for a in counted:
        by_cat[a["category"]] = by_cat.get(a["category"], ZERO) + a["amount"]
    total = sum((a["amount"] for a in counted), ZERO)
    rep = D(reported_ebitda)
    return {"reported_ebitda": rep, "approved_adjustments": counted, "excluded_adjustments": excluded, "adjustments_by_category": by_cat,
            "total_adjustments": total, "normalised_ebitda": rep + total, "adjustment_pct_of_reported": safe_div(total * 100, abs(rep))}


def concentration(items, top_n=5):
    """items: [{name, amount}] customers or suppliers. HHI on shares (0..10000)."""
    tot = sum((D(i["amount"]) for i in items), ZERO)
    if tot <= 0:
        raise ValueError("total must be positive")
    rows = sorted(({"name": i["name"], "amount": D(i["amount"]), "share_pct": D(i["amount"]) / tot * 100} for i in items), key=lambda r: -r["amount"])
    hhi = sum((r["share_pct"] ** 2 for r in rows), ZERO)
    top = sum((r["share_pct"] for r in rows[:top_n]), ZERO)
    flag = "high" if rows[0]["share_pct"] >= 20 or hhi >= 2500 else "moderate" if rows[0]["share_pct"] >= 10 or hhi >= 1500 else "low"
    return {"rows": rows, "total": tot, "top_n_share_pct": top, "largest_share_pct": rows[0]["share_pct"], "hhi": hhi, "concentration_risk": flag}


def net_debt(cash, borrowings, debt_like_items=()):
    """debt_like_items: [{name, amount}] e.g. overdue taxes, deferred consideration, end-of-service accruals (as agreed in SPA)."""
    dl = sum((D(i["amount"]) for i in debt_like_items), ZERO)
    return {"borrowings": D(borrowings), "debt_like_items": dl, "cash": D(cash), "net_debt": D(borrowings) + dl - D(cash)}


def working_capital_peg(monthly_nwc, closing_nwc=None):
    """monthly_nwc: list of month-end NWC for the last 12-24 months. Peg = simple average; compares closing."""
    if len(monthly_nwc) < 3:
        raise ValueError("at least 3 months needed for a meaningful peg")
    vals = [D(x) for x in monthly_nwc]
    peg = sum(vals, ZERO) / len(vals)
    res = {"peg": peg, "months": len(vals), "min": min(vals), "max": max(vals)}
    if closing_nwc is not None:
        res["closing_nwc"] = D(closing_nwc); res["price_adjustment"] = D(closing_nwc) - peg
    return res


def red_flags(data):
    """data: dict of simple metrics -> list of red flags with thresholds stated. Every flag is a prompt for inquiry."""
    flags = []
    def add(c, t, d):
        if c:
            flags.append({"flag": t, "detail": d})
    add(D(data.get("adjustments_pct_of_ebitda", 0)) > 15, "Large EBITDA adjustments", ">15% of reported EBITDA")
    add(D(data.get("top_customer_share_pct", 0)) >= 20, "Customer concentration", "largest customer >= 20% of revenue")
    add(D(data.get("dso_change_days", 0)) > 15, "Receivable days rising", "DSO up by more than 15 days")
    add(D(data.get("related_party_pct_of_revenue", 0)) > 10, "Related party revenue", ">10% of revenue")
    add(D(data.get("cash_conversion_pct", 100)) < 70, "Weak cash conversion", "operating cash flow below 70% of EBITDA")
    add(D(data.get("overdue_tax", 0)) > 0, "Overdue tax or zakat", "treat as debt-like item")
    return flags


def risk_matrix(findings):
    """findings: [{title, likelihood, impact, exposure}] -> sorted by score."""
    from .risk import risk_rating
    rows = [{**f, **risk_rating(f["likelihood"], f["impact"])} for f in findings]
    return sorted(rows, key=lambda r: -r["score"])
