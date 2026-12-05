"""FP&A: budget vs actual, rolling forecast, KPI status, simple three-statement model."""
from .money import D, q2, ZERO, safe_div


def variance_rows(lines):
    """lines: [{name, kind: revenue|expense, budget, actual}] -> variance with favourable/unfavourable."""
    rows = []
    for l in lines:
        b, a = D(l["budget"]), D(l["actual"])
        var = a - b
        fav = (var >= 0) if l["kind"] == "revenue" else (var <= 0)
        rows.append({"name": l["name"], "kind": l["kind"], "budget": b, "actual": a, "variance": var,
                     "variance_pct": safe_div(var * 100, abs(b)), "favourable": fav if var != 0 else None})
    return rows


def rolling_forecast(actuals, budget, horizon_months=12):
    """Replace elapsed months with actuals and keep remaining budget scaled by the YTD run-rate ratio."""
    n = len(actuals)
    if n > len(budget):
        raise ValueError("more actual months than budget months")
    ytd_a = sum((D(x) for x in actuals), ZERO); ytd_b = sum((D(x) for x in budget[:n]), ZERO)
    ratio = safe_div(ytd_a, ytd_b) or D(1)
    fc = [D(x) for x in actuals] + [D(x) * ratio for x in budget[n:horizon_months]]
    return {"run_rate_ratio": ratio, "months": [{"month": i + 1, "value": v, "basis": "actual" if i < n else "forecast"} for i, v in enumerate(fc)],
            "full_year": sum(fc, ZERO)}


def kpi_status(kpis):
    out = []
    for k in kpis:
        v, t = D(k["actual"]), D(k["target"])
        higher = k.get("higher_is_better", True)
        ratio = safe_div(v, t)
        ok = (v >= t) if higher else (v <= t)
        near = ratio is not None and (ratio >= D("0.9") if higher else ratio <= D("1.1"))
        out.append({**{kk: vv for kk, vv in k.items()}, "status": "on_track" if ok else "at_risk" if near else "off_track"})
    return out


def three_statement(a):
    """Annual model. Inputs: opening balance sheet {cash, receivables, inventory, fixed_assets, payables, debt, equity},
    revenue, growth[list], cogs_pct, opex_pct, dep_pct (of opening fixed assets), capex_pct (of revenue), dso, dio, dpo,
    interest_rate, tax_rate, payout_pct, debt_repayment[list]. Cash is the plug via the cash flow statement; the
    balance check must be zero."""
    ob = {k: D(v) for k, v in a["opening"].items()}
    assert ob["cash"] + ob["receivables"] + ob["inventory"] + ob["fixed_assets"] - ob["payables"] - ob["debt"] - ob["equity"] == 0, "opening balance sheet does not balance"
    rev = D(a["revenue"]); cash, ar, inv, fa, ap, debt, eq = ob["cash"], ob["receivables"], ob["inventory"], ob["fixed_assets"], ob["payables"], ob["debt"], ob["equity"]
    out = []
    for t, g in enumerate(a["growth"]):
        rev = rev * (1 + D(g))
        cogs = rev * D(a["cogs_pct"]); opex = rev * D(a["opex_pct"])
        dep = fa * D(a["dep_pct"]); interest = debt * D(a["interest_rate"])
        ebt = rev - cogs - opex - dep - interest
        tax = max(ebt, ZERO) * D(a["tax_rate"]); ni = ebt - tax
        div = max(ni, ZERO) * D(a.get("payout_pct", 0))
        capex = rev * D(a["capex_pct"])
        ar2 = rev * D(a["dso"]) / 365; inv2 = cogs * D(a["dio"]) / 365; ap2 = cogs * D(a["dpo"]) / 365
        repay = min(D(a["debt_repayment"][t]) if t < len(a["debt_repayment"]) else ZERO, debt)
        cfo = ni + dep - (ar2 - ar) - (inv2 - inv) + (ap2 - ap)
        cfi = -capex; cff = -repay - div
        cash2 = cash + cfo + cfi + cff
        fa2 = fa + capex - dep; debt2 = debt - repay; eq2 = eq + ni - div
        assets = cash2 + ar2 + inv2 + fa2
        out.append({"year": t + 1, "income": {"revenue": rev, "cogs": cogs, "opex": opex, "depreciation": dep, "interest": interest, "ebt": ebt, "tax": tax, "net_income": ni},
                    "cash_flow": {"cfo": cfo, "cfi": cfi, "cff": cff, "net_change": cfo + cfi + cff, "closing_cash": cash2},
                    "balance_sheet": {"cash": cash2, "receivables": ar2, "inventory": inv2, "fixed_assets": fa2, "total_assets": assets,
                                      "payables": ap2, "debt": debt2, "equity": eq2, "check": assets - (ap2 + debt2 + eq2)}})
        cash, ar, inv, fa, ap, debt, eq = cash2, ar2, inv2, fa2, ap2, debt2, eq2
    return {"years": out, "max_abs_check": max(abs(y["balance_sheet"]["check"]) for y in out)}
