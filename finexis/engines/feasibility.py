"""Feasibility: NPV, IRR, payback, break-even, DSCR, projected statements (balance sheet must balance)."""
from .money import D, q2, ZERO, safe_div


def npv(rate, cashflows):
    """cashflows[0] is at t=0."""
    r = D(rate)
    return sum((D(cf) / (1 + r) ** t for t, cf in enumerate(cashflows)), ZERO)


def irr(cashflows, lo=D("-0.99"), hi=D("10"), tol=D("1e-12")):
    """Bisection IRR. Returns None when there is no sign change (no IRR) rather than inventing one."""
    cfs = [D(c) for c in cashflows]
    if not (any(c < 0 for c in cfs) and any(c > 0 for c in cfs)):
        return None
    f_lo, f_hi = npv(lo, cfs), npv(hi, cfs)
    if f_lo * f_hi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        f = npv(mid, cfs)
        if abs(f) < tol or (hi - lo) < tol:
            return mid
        if f_lo * f < 0:
            hi = mid
        else:
            lo, f_lo = mid, f
    return (lo + hi) / 2


def payback(cashflows, rate=None):
    """Years to recover the investment, interpolated within the year. rate -> discounted payback. None if never."""
    cum = ZERO
    for t, cf in enumerate(cashflows):
        v = D(cf) / (1 + D(rate)) ** t if rate is not None else D(cf)
        prev = cum
        cum += v
        if t > 0 and cum >= 0 > prev:
            return D(t - 1) + (-prev) / v
        if t == 0 and cum >= 0:
            return ZERO
    return None


def breakeven(fixed_costs, price_per_unit, variable_cost_per_unit):
    cm = D(price_per_unit) - D(variable_cost_per_unit)
    if cm <= 0:
        raise ValueError("contribution margin must be positive")
    units = D(fixed_costs) / cm
    return {"contribution_margin_per_unit": cm, "units": units, "revenue": units * D(price_per_unit),
            "margin_of_safety_basis": "compare to planned volume"}


def loan_schedule(principal, annual_rate, years, grace_years=0):
    """Annual annuity after grace period (interest-only in grace). Returns rows with interest, principal, balance."""
    p, r, n, g = D(principal), D(annual_rate), int(years), int(grace_years)
    rows, bal = [], p
    amort_n = n - g
    if amort_n <= 0:
        raise ValueError("grace period must be shorter than the term")
    pmt = (bal * r / (1 - (1 + r) ** (-amort_n))) if r > 0 else bal / amort_n
    for y in range(1, n + 1):
        interest = bal * r
        if y <= g:
            prin = ZERO
        else:
            prin = pmt - interest if y < n else bal
        bal -= prin
        rows.append({"year": y, "interest": interest, "principal": prin, "payment": interest + prin, "closing_balance": bal})
    return rows


def project(a):
    """Full projection. Inputs (all Decimal-convertible):
    investment: {land, building, equipment, working_capital}; years; revenue_year1; revenue_growth;
    variable_cost_pct; fixed_costs; fixed_cost_growth; building_life, equipment_life; tax_rate;
    loan_pct (of land+building+equipment), loan_rate, loan_years, grace_years; discount_rate; terminal_multiple(optional).
    Working capital is invested at t0 and released in the final year; land is not depreciated.
    Returns statements, cash flows and metrics; includes a balance sheet whose check must equal zero."""
    inv = {k: D(v) for k, v in a["investment"].items()}
    n = int(a["years"])
    capex = inv.get("land", ZERO) + inv.get("building", ZERO) + inv.get("equipment", ZERO)
    wc = inv.get("working_capital", ZERO)
    loan0 = capex * D(a.get("loan_pct", 0))
    equity0 = capex + wc - loan0
    sched = loan_schedule(loan0, a.get("loan_rate", 0), a.get("loan_years", n), a.get("grace_years", 0)) if loan0 > 0 else \
        [{"year": y, "interest": ZERO, "principal": ZERO, "payment": ZERO, "closing_balance": ZERO} for y in range(1, n + 1)]
    while len(sched) < n:
        sched.append({"year": len(sched) + 1, "interest": ZERO, "principal": ZERO, "payment": ZERO, "closing_balance": ZERO})
    dep_b = inv.get("building", ZERO) / D(a.get("building_life", 25)) if inv.get("building", ZERO) else ZERO
    dep_e = inv.get("equipment", ZERO) / D(a.get("equipment_life", 10)) if inv.get("equipment", ZERO) else ZERO
    tax_rate = D(a.get("tax_rate", 0))
    rows, fcf, cash, retained, loss_cf = [], [-(capex + wc)], equity0 - equity0, ZERO, ZERO
    # opening cash is zero: all equity + loan funds are spent on capex and working capital
    cash = ZERO
    rev = D(a["revenue_year1"]); fixed = D(a["fixed_costs"])
    nbv_b, nbv_e = inv.get("building", ZERO), inv.get("equipment", ZERO)
    for y in range(1, n + 1):
        if y > 1:
            rev *= 1 + D(a.get("revenue_growth", 0)); fixed *= 1 + D(a.get("fixed_cost_growth", 0))
        var = rev * D(a["variable_cost_pct"])
        ebitda = rev - var - fixed
        db = min(dep_b, nbv_b); de = min(dep_e, nbv_e)
        nbv_b -= db; nbv_e -= de
        dep = db + de
        ebit = ebitda - dep
        interest = sched[y - 1]["interest"]
        ebt = ebit - interest
        # simple loss carry-forward (no expiry); Saudi rules differ per taxpayer, user verifies
        taxable = ebt
        if taxable < 0:
            loss_cf += -taxable; taxable = ZERO
        else:
            use = min(loss_cf, taxable); taxable -= use; loss_cf -= use
        tax = taxable * tax_rate
        ni = ebt - tax
        prin = sched[y - 1]["principal"]
        wc_release = wc if y == n else ZERO
        cfo = ni + dep + wc_release
        cff = -prin
        net_cf = cfo + cff
        cash += net_cf
        retained += ni
        loan_bal = sched[y - 1]["closing_balance"]
        wc_bal = wc - wc_release
        assets = cash + inv.get("land", ZERO) + nbv_b + nbv_e + wc_bal
        liab_eq = loan_bal + equity0 + retained
        # unlevered project cash flow for NPV/IRR
        ufcf = ebitda - max((ebit) * tax_rate, ZERO) + wc_release
        fcf.append(ufcf)
        rows.append({"year": y, "revenue": rev, "variable_costs": var, "fixed_costs": fixed, "ebitda": ebitda,
                     "depreciation": dep, "ebit": ebit, "interest": interest, "ebt": ebt, "tax": tax, "net_income": ni,
                     "cfo": cfo, "debt_principal": prin, "net_cash_flow": net_cf, "closing_cash": cash,
                     "total_assets": assets, "loan_balance": loan_bal, "equity": equity0 + retained,
                     "balance_check": assets - liab_eq,
                     "dscr": safe_div(ebitda - tax, sched[y - 1]["payment"]) if sched[y - 1]["payment"] > 0 else None})
    rate = D(a["discount_rate"])
    return {"years": rows, "unlevered_cash_flows": fcf, "loan_schedule": sched,
            "npv": npv(rate, fcf), "irr": irr(fcf), "payback_years": payback(fcf), "discounted_payback_years": payback(fcf, rate),
            "initial_investment": capex + wc, "equity_contribution": equity0, "loan_amount": loan0,
            "min_dscr": min([r["dscr"] for r in rows if r["dscr"] is not None], default=None),
            "max_abs_balance_check": max(abs(r["balance_check"]) for r in rows)}


def sensitivity(a, variable, deltas=("-0.2", "-0.1", "0", "0.1", "0.2")):
    """Re-run project() with one input scaled; returns NPV per delta."""
    out = []
    for d in deltas:
        b = {**a, "investment": dict(a["investment"])}
        if variable in b:
            b[variable] = D(b[variable]) * (1 + D(d))
        elif variable in b["investment"]:
            b["investment"][variable] = D(b["investment"][variable]) * (1 + D(d))
        else:
            raise ValueError(f"unknown variable {variable}")
        r = project(b)
        out.append({"delta": D(d), "npv": r["npv"], "irr": r["irr"]})
    return out
