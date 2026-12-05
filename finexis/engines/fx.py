"""Exchange-rate engine: dated rates with a recorded source, direct / inverse / bridged lookup, realized and unrealized differences, IAS 21 translation."""
from .money import D, q2, ZERO

CURRENCIES = ("SAR", "EGP", "USD", "EUR", "AED", "GBP")
BRIDGES = ("USD", "SAR", "EUR")

class RateMissing(ValueError):
    pass

def _find(rates, date, base, quote):
    c = [r for r in rates if r["base"] == base and r["quote"] == quote and r["rate_date"] <= date]
    return max(c, key=lambda r: r["rate_date"]) if c else None

def lookup(rates, date, src, dst, _visited=None):
    """rates: [{rate_date, base, quote, rate, source}] (1 base = rate quote). Uses the latest rate on or before date.
    Never invents a rate: raises RateMissing. _visited guards the bridge recursion against cycles."""
    visited = _visited if _visited is not None else set()
    if (src, dst) in visited:
        raise RateMissing(f"cyclic bridge path through {src}/{dst}")
    visited = visited | {(src, dst)}
    if src == dst:
        return {"rate": D(1), "source": "identity", "effective_date": date, "path": [src]}
    r = _find(rates, date, src, dst)
    if r:
        return {"rate": D(r["rate"]), "source": r["source"], "effective_date": r["rate_date"], "path": [src, dst]}
    r = _find(rates, date, dst, src)
    if r:
        return {"rate": D(1) / D(r["rate"]), "source": r["source"] + " (inverse)", "effective_date": r["rate_date"], "path": [src, dst]}
    for b in BRIDGES:
        if b in (src, dst):
            continue
        try:
            a = lookup(rates, date, src, b, visited); c = lookup(rates, date, b, dst, visited)
        except RateMissing:
            continue
        return {"rate": a["rate"] * c["rate"], "source": f"{a['source']} x {c['source']}", "effective_date": min(a["effective_date"], c["effective_date"]), "path": [src, b, dst]}
    raise RateMissing(f"no {src}/{dst} rate on or before {date}: load a dated rate with its source")

def convert(rates, amount, date, src, dst):
    r = lookup(rates, date, src, dst)
    return {"amount": q2(D(amount) * r["rate"]), **{k: (str(v) if k == "rate" else v) for k, v in r.items()}}

def realized(foreign_amount, booking_rate, settlement_rate, direction="receivable"):
    """Settled monetary item. Receivable: gain if settlement rate > booking rate. Payable: gain if settlement rate < booking rate."""
    a, b, s = D(foreign_amount), D(booking_rate), D(settlement_rate)
    diff = a * (s - b)
    gain = diff if direction == "receivable" else -diff
    return {"booked": q2(a * b), "settled": q2(a * s), "gain_loss": q2(gain), "type": "gain" if gain > 0 else ("loss" if gain < 0 else "none"), "ias": "IAS 21.28 (exchange differences recognised in profit or loss)"}

def unrealized(foreign_amount, booking_rate, closing_rate, direction="receivable"):
    a, b, c = D(foreign_amount), D(booking_rate), D(closing_rate)
    diff = a * (c - b)
    gain = diff if direction == "receivable" else -diff
    return {"booked": q2(a * b), "closing": q2(a * c), "gain_loss": q2(gain), "type": "gain" if gain > 0 else ("loss" if gain < 0 else "none"), "ias": "IAS 21.23 (monetary items retranslated at closing rate)"}

def translate_tb(lines, closing_rate, average_rate, historical_equity_rate):
    """IAS 21 presentation-currency translation of a (balanced) trial balance: assets and liabilities at closing rate, income and expenses at the
    average rate, equity at historical rate; the balancing difference is the cumulative translation adjustment (OCI)."""
    from .accounting import CATEGORIES, auto_map
    cr, ar, hr = D(closing_rate), D(average_rate), D(historical_equity_rate)
    out, td, tc = [], ZERO, ZERO
    for l in lines:
        cat = l.get("category") or auto_map(l.get("code"), l.get("name"))[0]
        st = CATEGORIES[cat][0]
        rate = ar if st == "IS" else (hr if cat == "equity" else cr)
        dr, c_ = D(l["debit"]) * rate, D(l["credit"]) * rate
        td += dr; tc += c_
        out.append({"code": l.get("code"), "name": l.get("name"), "category": cat, "rate": str(rate), "debit": q2(dr), "credit": q2(c_)})
    cta = td - tc   # positive: debit excess -> credit CTA needed
    return {"lines": out, "total_debit_before_cta": q2(td), "total_credit_before_cta": q2(tc), "cta": q2(abs(cta)),
            "cta_side": "credit" if cta > 0 else "debit", "balanced_after_cta": True,
            "rates": {"closing": str(cr), "average": str(ar), "historical_equity": str(hr)}}
