"""Business valuation: CAPM, WACC, FCFF/FCFE DCF, multiples, NAV, sensitivity, scenarios."""
from decimal import Decimal
from statistics import median
from .money import D, q2, ZERO, safe_div


def capm(risk_free, beta, erp, size_premium=0, country_premium=0):
    """Cost of equity = rf + beta x ERP + size premium + country risk premium (all as decimals, 0.05 = 5%)."""
    return D(risk_free) + D(beta) * D(erp) + D(size_premium) + D(country_premium)


def wacc(equity_value, debt_value, cost_equity, pre_tax_cost_debt, tax_rate):
    e, d = D(equity_value), D(debt_value)
    v = e + d
    if v <= 0:
        raise ValueError("capital structure values must be positive")
    kd = D(pre_tax_cost_debt) * (1 - D(tax_rate))
    return {"we": e / v, "wd": d / v, "cost_equity": D(cost_equity), "after_tax_cost_debt": kd,
            "wacc": e / v * D(cost_equity) + d / v * kd}


def forecast_fcff(a):
    """a: base_revenue, growth[list per year], ebitda_margin[list or single], da_pct, capex_pct, nwc_pct (of revenue
    change), tax_rate. Returns yearly rows. Years = len(growth) (5 by default)."""
    growth = [D(g) for g in a["growth"]]
    n = len(growth)
    mar = a["ebitda_margin"]
    mar = [D(m) for m in mar] if isinstance(mar, list) else [D(mar)] * n
    rows, rev = [], D(a["base_revenue"])
    for t in range(n):
        prev = rev
        rev = rev * (1 + growth[t])
        ebitda = rev * mar[t]
        da = rev * D(a["da_pct"])
        ebit = ebitda - da
        tax = max(ebit, ZERO) * D(a["tax_rate"])
        capex = rev * D(a["capex_pct"])
        dnwc = (rev - prev) * D(a["nwc_pct"])
        fcff = ebit - tax + da - capex - dnwc
        rows.append({"year": t + 1, "revenue": rev, "ebitda": ebitda, "da": da, "ebit": ebit, "tax": tax,
                     "capex": capex, "delta_nwc": dnwc, "fcff": fcff})
    return rows


def dcf(a):
    """Enterprise value from FCFF. Terminal value by Gordon growth (default) or exit multiple.
    a also needs: wacc, terminal_growth, net_debt, minority_interest, mid_year (bool), terminal_method."""
    w, g = D(a["wacc"]), D(a.get("terminal_growth", 0))
    method = a.get("terminal_method", "gordon")
    rows = forecast_fcff(a)
    mid = bool(a.get("mid_year"))
    pv_sum = ZERO
    for r in rows:
        t = D(r["year"]) - (D("0.5") if mid else 0)
        r["discount_factor"] = 1 / (1 + w) ** t
        r["pv_fcff"] = r["fcff"] * r["discount_factor"]
        pv_sum += r["pv_fcff"]
    last = rows[-1]
    if method == "gordon":
        if w <= g:
            raise ValueError("WACC must be greater than terminal growth")
        tv = last["fcff"] * (1 + g) / (w - g)
    elif method == "exit_multiple":
        tv = last["ebitda"] * D(a["exit_multiple"])
    else:
        raise ValueError("terminal_method must be gordon or exit_multiple")
    n = D(last["year"])
    pv_tv = tv / (1 + w) ** (n - (D("0.5") if (mid and method == "gordon") else 0))
    ev = pv_sum + pv_tv
    equity = ev - D(a.get("net_debt", 0)) - D(a.get("minority_interest", 0))
    return {"method": "FCFF DCF", "forecast": rows, "pv_forecast": pv_sum, "terminal_value": tv, "pv_terminal_value": pv_tv,
            "enterprise_value": ev, "net_debt": D(a.get("net_debt", 0)), "minority_interest": D(a.get("minority_interest", 0)),
            "equity_value": equity, "tv_share_of_ev": safe_div(pv_tv, ev), "assumptions": a}


def fcfe_dcf(a):
    """FCFE = FCFF - after-tax interest + net borrowing. a: fcff rows come from forecast, plus interest[list],
    net_borrowing[list], cost_equity, terminal_growth."""
    rows = forecast_fcff(a)
    ke, g = D(a["cost_equity"]), D(a.get("terminal_growth", 0))
    if ke <= g:
        raise ValueError("cost of equity must be greater than terminal growth")
    tax = D(a["tax_rate"])
    pv = ZERO
    for t, r in enumerate(rows):
        interest = D(a["interest"][t]); nb = D(a["net_borrowing"][t])
        r["fcfe"] = r["fcff"] - interest * (1 - tax) + nb
        r["pv_fcfe"] = r["fcfe"] / (1 + ke) ** (t + 1)
        pv += r["pv_fcfe"]
    tv = rows[-1]["fcfe"] * (1 + g) / (ke - g)
    pv_tv = tv / (1 + ke) ** len(rows)
    return {"method": "FCFE DCF", "forecast": rows, "pv_forecast": pv, "terminal_value": tv, "pv_terminal_value": pv_tv,
            "equity_value": pv + pv_tv}


def multiples_valuation(metric_value, peers, net_debt=0, minority=0, multiple_kind="EV/EBITDA", use="median"):
    """Comparable companies or precedent transactions. peers: [{name, multiple}] (each must be sourced by the user)."""
    ms = [D(p["multiple"]) for p in peers if D(p["multiple"]) > 0]
    if not ms:
        raise ValueError("at least one positive peer multiple is required")
    ms_sorted = sorted(ms)
    chosen = D(median(ms_sorted)) if use == "median" else sum(ms_sorted) / len(ms_sorted)
    ev = D(metric_value) * chosen
    return {"multiple_kind": multiple_kind, "peer_count": len(ms), "low": ms_sorted[0], "high": ms_sorted[-1],
            "selected_multiple": chosen, "enterprise_value": ev,
            "equity_value": ev - D(net_debt) - D(minority) if multiple_kind.startswith("EV") else ev,
            "enterprise_value_range": [D(metric_value) * ms_sorted[0], D(metric_value) * ms_sorted[-1]]}


def adjusted_nav(items, liabilities):
    """items: [{name, book_value, fair_value}], liabilities: same shape. Adjusted NAV = sum FV assets - sum FV liabilities."""
    a_fv = sum((D(i["fair_value"]) for i in items), ZERO); a_bv = sum((D(i["book_value"]) for i in items), ZERO)
    l_fv = sum((D(i["fair_value"]) for i in liabilities), ZERO); l_bv = sum((D(i["book_value"]) for i in liabilities), ZERO)
    return {"book_nav": a_bv - l_bv, "adjusted_nav": a_fv - l_fv, "revaluation_adjustment": (a_fv - a_bv) - (l_fv - l_bv),
            "assets_fair_value": a_fv, "liabilities_fair_value": l_fv}


def earnings_multiple(earnings, multiple, net_debt=0):
    ev = D(earnings) * D(multiple)
    return {"enterprise_value": ev, "equity_value": ev - D(net_debt)}


def sensitivity(a, wacc_deltas=("-0.01", "-0.005", "0", "0.005", "0.01"), g_deltas=("-0.01", "-0.005", "0", "0.005", "0.01")):
    """Grid of enterprise value by WACC and terminal growth. Skips cells where WACC <= g."""
    grid = []
    for dw in wacc_deltas:
        row = []
        for dg in g_deltas:
            b = dict(a); b["wacc"] = D(a["wacc"]) + D(dw); b["terminal_growth"] = D(a.get("terminal_growth", 0)) + D(dg)
            try:
                row.append(dcf(b)["enterprise_value"])
            except ValueError:
                row.append(None)
        grid.append(row)
    return {"wacc": [D(a["wacc"]) + D(x) for x in wacc_deltas],
            "terminal_growth": [D(a.get("terminal_growth", 0)) + D(x) for x in g_deltas], "enterprise_value": grid}


def scenarios(a, cases):
    """cases: {name: {overrides...}} merged over base a. Returns EV and equity per case."""
    out = {}
    for name, ov in cases.items():
        b = dict(a); b.update(ov)
        r = dcf(b)
        out[name] = {"enterprise_value": r["enterprise_value"], "equity_value": r["equity_value"]}
    return out
