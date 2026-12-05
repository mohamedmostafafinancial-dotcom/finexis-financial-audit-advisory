"""Internal control and risk: 5x5 scoring, heatmap, control testing, SoD, fraud indicators, approval matrix."""
import math
from collections import Counter
from datetime import date
from .money import D, q2, ZERO


def risk_rating(likelihood, impact):
    l, i = int(likelihood), int(impact)
    if not (1 <= l <= 5 and 1 <= i <= 5):
        raise ValueError("likelihood and impact must be 1..5")
    s = l * i
    return {"score": s, "rating": "critical" if s >= 20 else "high" if s >= 12 else "medium" if s >= 6 else "low"}


def heatmap(risks):
    grid = [[[] for _ in range(5)] for _ in range(5)]  # [likelihood-1][impact-1]
    for r in risks:
        grid[int(r["likelihood"]) - 1][int(r["impact"]) - 1].append(r.get("ref") or r.get("title"))
    return {"cells": [{"likelihood": l + 1, "impact": i + 1, "count": len(grid[l][i]), "risks": grid[l][i], **risk_rating(l + 1, i + 1)}
                      for l in range(5) for i in range(5)]}


def residual_risk(inherent_score, control_effectiveness):
    """control_effectiveness: effective | partially_effective | ineffective | untested."""
    f = {"effective": D("0.3"), "partially_effective": D("0.6"), "ineffective": D(1), "untested": D(1)}
    if control_effectiveness not in f:
        raise ValueError("unknown effectiveness")
    return {"inherent": inherent_score, "residual": (D(inherent_score) * f[control_effectiveness]).quantize(D("0.1")), "factor": f[control_effectiveness]}


def control_test_result(sample_size, exceptions, tolerable_exceptions=0):
    n, e = int(sample_size), int(exceptions)
    if n <= 0 or e < 0 or e > n:
        raise ValueError("invalid sample or exceptions")
    rate = D(e) / D(n)
    conclusion = "effective" if e <= int(tolerable_exceptions) else "ineffective"
    return {"sample_size": n, "exceptions": e, "deviation_rate": rate, "conclusion": conclusion,
            "note": "Sample conclusion only; evaluate deficiency severity with professional judgment"}


SOD_CONFLICTS = [("create_vendor", "approve_payment"), ("create_vendor", "post_payment"), ("post_journal", "approve_journal"),
                 ("create_purchase_order", "approve_purchase_order"), ("receive_goods", "approve_invoice"),
                 ("initiate_payment", "approve_payment"), ("manage_payroll", "approve_payroll"), ("custody_cash", "record_cash")]

def sod_check(user_permissions, conflicts=SOD_CONFLICTS):
    """user_permissions: {user: [permission,...]} -> conflicts found."""
    out = []
    for u, perms in user_permissions.items():
        ps = set(perms)
        for a, b in conflicts:
            if a in ps and b in ps:
                out.append({"user": u, "conflict": [a, b], "severity": "high"})
    return out


def approval_required(amount, matrix):
    """matrix: [{up_to, approver}] ascending, last up_to may be null for unlimited."""
    a = D(amount)
    for row in matrix:
        if row.get("up_to") is None or a <= D(row["up_to"]):
            return row["approver"]
    raise ValueError("matrix has no unlimited tier")


BENFORD = {d: math.log10(1 + 1 / d) for d in range(1, 10)}

def fraud_indicators(entries):
    """entries: [{id, date, amount, user, description}]. Returns indicator hits for human follow-up, never conclusions."""
    hits = []
    amts = [abs(D(e["amount"])) for e in entries if D(e["amount"]) != 0]
    seen = Counter((str(e["amount"]), e.get("user"), e.get("date")) for e in entries)
    for e in entries:
        a = abs(D(e["amount"]))
        d = date.fromisoformat(e["date"]) if e.get("date") else None
        if a >= 1000 and a % 1000 == 0:
            hits.append({"id": e["id"], "indicator": "round amount", "detail": str(a)})
        if d and d.weekday() in (4, 5):  # Friday/Saturday weekend in Saudi Arabia
            hits.append({"id": e["id"], "indicator": "posted on weekend (Fri/Sat)", "detail": e["date"]})
        if seen[(str(e["amount"]), e.get("user"), e.get("date"))] > 1:
            hits.append({"id": e["id"], "indicator": "possible duplicate (same amount, user, date)", "detail": str(e["amount"])})
    benford = None
    if len(amts) >= 50:
        c = Counter(int(str(a.normalize()).lstrip("0.")[0]) for a in amts if str(a.normalize()).lstrip("0.")[:1].isdigit())
        n = sum(c.values())
        mad = sum(abs(c.get(d, 0) / n - BENFORD[d]) for d in range(1, 10)) / 9
        benford = {"n": n, "mad": mad, "assessment": "close conformity" if mad < 0.006 else "acceptable" if mad < 0.012 else "marginal" if mad < 0.015 else "nonconformity, investigate"}
    return {"hits": hits, "benford": benford, "note": "Indicators only. Each hit needs human follow-up and supporting evidence."}
