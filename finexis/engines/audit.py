"""External audit support: materiality, sampling, working paper templates, review workflow.
This module never produces an audit opinion."""
import random
from .money import D, q2, ZERO

BENCHMARKS = {"revenue": (D("0.005"), D("0.01")), "profit_before_tax": (D("0.05"), D("0.05")), "total_assets": (D("0.005"), D("0.01")),
              "equity": (D("0.01"), D("0.02")), "total_expenses": (D("0.005"), D("0.01"))}

def materiality(benchmark, base_amount, pct=None, performance_pct=D("0.75")):
    """Overall materiality = base x pct (default: midpoint of the stated range). Performance materiality as pct of overall
    (50% to 75% by risk). Percentages are common starting points; the auditor sets final values with judgment."""
    if benchmark not in BENCHMARKS:
        raise ValueError(f"benchmark must be one of {sorted(BENCHMARKS)}")
    lo, hi = BENCHMARKS[benchmark]
    p = D(pct) if pct is not None else (lo + hi) / 2
    pm = D(performance_pct)
    if not (D("0.5") <= pm <= D("0.75")):
        raise ValueError("performance materiality percentage must be between 50% and 75%")
    overall = D(base_amount) * p
    return {"benchmark": benchmark, "base": D(base_amount), "pct_used": p, "range": [lo, hi], "overall_materiality": overall,
            "performance_materiality": overall * pm, "clearly_trivial": overall * D("0.05"),
            "judgment_required": True, "outside_range": not (lo <= p <= hi)}


def monetary_unit_sample(population, sample_size, seed=1, high_value_threshold=None):
    """population: [{id, amount}]. Items >= threshold are selected 100%. Remaining by systematic MUS with a seeded random start."""
    items = [{"id": p["id"], "amount": D(p["amount"])} for p in population if D(p["amount"]) > 0]
    thr = D(high_value_threshold) if high_value_threshold is not None else None
    key = [i for i in items if thr is not None and i["amount"] >= thr]
    rest = [i for i in items if i not in key]
    total = sum((i["amount"] for i in rest), ZERO)
    n = max(int(sample_size) - len(key), 0)
    picked = []
    if n and total > 0:
        interval = total / n
        rnd = random.Random(seed)
        start = D(str(rnd.random())) * interval
        targets = [start + interval * k for k in range(n)]
        cum, ti = ZERO, 0
        for it in rest:
            cum += it["amount"]
            hit = False
            while ti < len(targets) and targets[ti] <= cum:
                hit = True; ti += 1
            if hit:
                picked.append(it)
    return {"population_total": sum((i["amount"] for i in items), ZERO), "key_items": key, "sampled_items": picked,
            "sampling_interval": (total / n) if n and total > 0 else None, "seed": seed,
            "note": "Seed recorded so the selection is reproducible and reviewable"}


TEMPLATES = {
    "cash_bank": ("Cash and Bank", "النقد والبنوك", "Existence and completeness of cash", ["Obtain bank confirmations", "Agree balances to bank reconciliations", "Test reconciling items to subsequent clearing"]),
    "receivables": ("Accounts Receivable", "الذمم المدينة", "Existence and valuation of receivables", ["Send confirmations", "Test subsequent receipts", "Review ageing and ECL"]),
    "payables": ("Accounts Payable", "الذمم الدائنة", "Completeness of liabilities", ["Reconcile supplier statements", "Search for unrecorded liabilities", "Cut-off testing"]),
    "inventory": ("Inventory", "المخزون", "Existence and valuation of inventory", ["Attend count", "Test costing", "Test NRV"]),
    "fixed_assets": ("Fixed Assets", "الأصول الثابتة", "Existence, ownership and depreciation", ["Vouch additions", "Recalculate depreciation", "Inspect assets"]),
    "revenue": ("Revenue", "الإيرادات", "Occurrence, cut-off and accuracy of revenue", ["Test sample to invoice and delivery", "Cut-off testing", "Analytical review"]),
    "expenses": ("Expenses", "المصروفات", "Occurrence and classification of expenses", ["Vouch sample to supplier invoice", "Test accruals", "Analytical review"]),
    "payroll": ("Payroll", "الرواتب", "Accuracy and existence of payroll", ["Agree to payroll register", "Test starters and leavers", "Check GOSI and end-of-service accruals"]),
    "loans": ("Loans", "القروض", "Completeness and terms of borrowings", ["Confirm with lenders", "Recalculate interest", "Check covenant compliance"]),
    "equity": ("Equity", "حقوق الملكية", "Accuracy of equity movements", ["Agree capital to commercial registration", "Test dividends and reserves"]),
    "related_parties": ("Related Parties", "الأطراف ذات العلاقة", "Completeness of related party disclosures", ["Obtain management list", "Review transactions", "Check disclosure"]),
    "tax_accounts": ("Tax Accounts", "حسابات الضرائب", "Accuracy of VAT, zakat and tax balances", ["Reconcile VAT returns", "Recompute zakat", "Review assessments"]),
}

FIELDS = ["account_balance", "audit_objective", "audit_procedure", "evidence", "sample_selection", "test_results", "exceptions", "conclusion", "preparer", "reviewer", "review_date"]

def new_workpaper(kind, account_balance):
    if kind not in TEMPLATES:
        raise ValueError(f"unknown template {kind}")
    en, ar, obj, procs = TEMPLATES[kind]
    return {"kind": kind, "title_en": en, "title_ar": ar, "account_balance": str(D(account_balance)), "audit_objective": obj,
            "audit_procedure": "\n".join(procs), "evidence": [], "sample_selection": None, "test_results": "", "exceptions": [],
            "conclusion": "", "preparer": None, "reviewer": None, "review_date": None, "status": "draft"}


TRANSITIONS = {"draft": {"prepared"}, "prepared": {"reviewed", "draft"}, "reviewed": {"approved", "draft"}, "approved": set()}

def advance(wp, to_status, user, today):
    """Review workflow: preparer signs off to 'prepared'; a DIFFERENT user reviews; only evidence-backed papers pass."""
    cur = wp["status"]
    if to_status not in TRANSITIONS[cur]:
        raise ValueError(f"cannot move from {cur} to {to_status}")
    if to_status == "prepared":
        missing = [k for k in ("test_results", "conclusion") if not wp.get(k)]
        if missing:
            raise ValueError(f"cannot mark prepared without: {', '.join(missing)}")
        if not wp.get("evidence"):
            raise ValueError("cannot mark prepared without evidence")
        wp["preparer"] = user
    if to_status in ("reviewed", "approved"):
        if user == wp.get("preparer"):
            raise ValueError("reviewer must be different from preparer")
        wp["reviewer"] = user; wp["review_date"] = today
        if to_status == "reviewed" and any(e.get("status") == "open" for e in wp.get("exceptions", [])):
            raise ValueError("open exceptions must be resolved or carried to findings before review sign-off")
    wp["status"] = to_status
    return wp


def completion_check(workpapers):
    """Engagement-level gate for the completion report. Never states an opinion."""
    open_ = [w for w in workpapers if w["status"] != "approved"]
    return {"total": len(workpapers), "approved": len(workpapers) - len(open_), "open": [{"kind": w["kind"], "status": w["status"]} for w in open_],
            "ready_for_completion_report": not open_ and bool(workpapers),
            "opinion": "NOT GENERATED. An audit opinion requires completed procedures, evidence and the signing partner's professional judgment."}
