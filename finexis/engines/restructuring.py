"""Turnaround: 13-week cash forecast with scenarios, funding gap, debt repayment schedule."""
from .money import D, q2, ZERO, safe_div

SCENARIOS = {  # multipliers applied to the user's base weekly receipts / disbursements
    "base": {"receipts": D(1), "disbursements": D(1)},
    "recovery": {"receipts": D("1.08"), "disbursements": D("0.95")},
    "stress": {"receipts": D("0.85"), "disbursements": D("1.05")},
}


def cash_forecast_13w(opening_cash, receipts, disbursements, min_cash=0, scenario="base", multipliers=None):
    """receipts/disbursements: 13 weekly amounts each (positive numbers). Raises if not 13 weeks."""
    if len(receipts) != 13 or len(disbursements) != 13:
        raise ValueError("13-week forecast needs exactly 13 weekly values for receipts and disbursements")
    m = multipliers or SCENARIOS[scenario]
    cash, rows, mc = D(opening_cash), [], D(min_cash)
    lowest, lowest_week, gap = None, None, ZERO
    for w in range(13):
        rec = D(receipts[w]) * m["receipts"]; dis = D(disbursements[w]) * m["disbursements"]
        open_ = cash; cash = cash + rec - dis
        rows.append({"week": w + 1, "opening": open_, "receipts": rec, "disbursements": dis, "net": rec - dis, "closing": cash,
                     "shortfall_vs_min": max(mc - cash, ZERO)})
        if lowest is None or cash < lowest:
            lowest, lowest_week = cash, w + 1
    gap = max(mc - lowest, ZERO)
    return {"scenario": scenario, "weeks": rows, "lowest_cash": lowest, "lowest_week": lowest_week,
            "funding_gap": gap, "minimum_cash": mc, "ending_cash": cash}


def all_scenarios(opening_cash, receipts, disbursements, min_cash=0):
    return {s: cash_forecast_13w(opening_cash, receipts, disbursements, min_cash, s) for s in SCENARIOS}


def repayment_schedule(principal, annual_rate, months, grace_months=0):
    p, r, n, g = D(principal), D(annual_rate) / 12, int(months), int(grace_months)
    if n <= g:
        raise ValueError("grace must be shorter than the term")
    am = n - g
    pmt = p * r / (1 - (1 + r) ** (-am)) if r > 0 else p / am
    rows, bal = [], p
    for m in range(1, n + 1):
        i = bal * r
        pr = ZERO if m <= g else (pmt - i if m < n else bal)
        bal -= pr
        rows.append({"month": m, "interest": i, "principal": pr, "payment": i + pr, "balance": bal})
    return {"rows": rows, "monthly_payment_after_grace": pmt, "total_interest": sum((x["interest"] for x in rows), ZERO)}


def liquidity_assessment(current_assets, inventory, current_liabilities, cash, monthly_burn):
    ca, inv, cl = D(current_assets), D(inventory), D(current_liabilities)
    return {"current_ratio": safe_div(ca, cl), "quick_ratio": safe_div(ca - inv, cl),
            "working_capital": ca - cl, "runway_months": safe_div(cash, monthly_burn) if D(monthly_burn) > 0 else None}


def working_capital_levers(receivables, inventory, payables, revenue, cogs, dso_target, dio_target, dpo_target, days=365):
    """Cash released if DSO/DIO fall to target and DPO rises to target."""
    days = D(days)
    ar_t = D(revenue) * D(dso_target) / days; inv_t = D(cogs) * D(dio_target) / days; ap_t = D(cogs) * D(dpo_target) / days
    return {"receivables_release": D(receivables) - ar_t, "inventory_release": D(inventory) - inv_t,
            "payables_extension": ap_t - D(payables),
            "total_cash_release": (D(receivables) - ar_t) + (D(inventory) - inv_t) + (ap_t - D(payables))}


def action_plan(gap, levers):
    """Which levers cover the gap, in the user's priority order. levers: [{name, amount, owner, due}]"""
    remaining, rows = D(gap), []
    for lv in levers:
        use = min(D(lv["amount"]), max(remaining, ZERO))
        remaining -= use
        rows.append({**lv, "applied": use, "remaining_gap": max(remaining, ZERO), "status": lv.get("status", "open")})
    return {"actions": rows, "uncovered_gap": max(remaining, ZERO)}
