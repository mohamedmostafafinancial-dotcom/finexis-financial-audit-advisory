"""AI-assisted analysis. IMPORTANT: this build uses deterministic, rule-based analysis of authorised (approved) data.
No external language model is called, so nothing leaves the system and nothing can be invented. Every statement cites
source records, separates actuals from forecasts, lists missing information and requires human approval.
The module has no ability to post journals or approve anything."""
from decimal import Decimal
from .engines import accounting as ac, fsa, ifrs as _ifrs
from .engines.money import D, q2, safe_div

KINDS = ["explain_statements", "variance", "risk_identification", "unusual_items", "liquidity_alerts", "cost_optimisation", "cash_flow", "management_report_draft"]

# v1.2.0: the 12 supported AI draft types, each mapped to a deterministic rule-based fallback used when the
# AI provider is offline or external sharing is disabled. Fallback content is always labelled rule-based.
DRAFT_KINDS = ["audit_findings_draft", "management_letter", "financial_statement_analysis", "audit_completion_memo",
               "due_diligence_summary", "quality_of_earnings", "financial_risk_assessment", "cash_flow_analysis",
               "working_capital_analysis", "ifrs_compliance_observations", "tax_zakat_observations", "internal_control_recommendations"]
_DRAFT_SOURCES = {
    "audit_findings_draft": ["risk_identification", "unusual_items"],
    "management_letter": ["management_report_draft"],
    "financial_statement_analysis": ["explain_statements"],
    "audit_completion_memo": ["management_report_draft", "variance"],
    "due_diligence_summary": ["explain_statements", "risk_identification"],
    "quality_of_earnings": ["variance", "unusual_items"],
    "financial_risk_assessment": ["risk_identification", "liquidity_alerts"],
    "cash_flow_analysis": ["cash_flow"],
    "working_capital_analysis": ["liquidity_alerts"],
    "ifrs_compliance_observations": [],
    "tax_zakat_observations": [],
    "internal_control_recommendations": ["risk_identification"],
}

def draft_fallback(kind, datasets, extra=None):
    """Deterministic draft for one of DRAFT_KINDS, built only from approved data and system records."""
    if kind not in DRAFT_KINDS:
        raise ValueError(f"kind must be one of {DRAFT_KINDS}")
    findings, missing = [], []
    for src in _DRAFT_SOURCES[kind]:
        out = analyze(src, datasets)
        findings += out["findings"]; missing += out["missing_information"]
    if kind == "ifrs_compliance_observations":
        from .engines import ifrs
        missing.append("Observations are checklist prompts, not conclusions: each item needs evidence before it becomes a finding.")
        checklist = [{"standard": s["code"], "items": s["disclosure_checklist"][:3]} for s in list(ifrs.CATALOG.values())[:6]]
        return {"kind": kind, "method": "rule-based", "status": "DRAFT - requires human review and approval before any use",
                "can_post_entries": False, "findings": [], "checklist_prompts": checklist, "missing_information": missing}
    if kind == "tax_zakat_observations":
        from .engines import tax
        return {"kind": kind, "method": "rule-based", "status": "DRAFT - requires human review and approval before any use",
                "can_post_entries": False, "findings": [], "compliance_checklist": tax.COMPLIANCE_CHECKLIST,
                "rate_verification": tax.RATES_VERIFICATION,
                "missing_information": ["Saved tax calculations per engagement are needed for numeric observations."] + missing}
    return {"kind": kind, "method": "rule-based", "status": "DRAFT - requires human review and approval before any use",
            "can_post_entries": False, "findings": findings, "missing_information": sorted(set(missing))}

def _periods(db_datasets):
    out = []
    for ds, lines in db_datasets:
        ll = [{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in lines]
        out.append({"dataset": ds, "lines": ll, "st": ac.statements(ll)})
    out.sort(key=lambda p: p["dataset"].period_end or "")
    return out

def _cite(p, cats):
    codes = [l["code"] or l["name"] for l in p["lines"] if l["category"] in cats]
    return {"dataset_id": p["dataset"].id, "period": p["dataset"].period_label, "status": p["dataset"].status, "accounts": codes[:8]}

def _f(kind, en, ar, cites, basis="actual", assumptions=None, severity="info"):
    return {"type": kind, "statement_en": en, "statement_ar": ar, "basis": basis, "citations": cites, "assumptions": assumptions or [], "severity": severity}

def analyze(kind, datasets):
    """datasets: [(Dataset, [DatasetLine])] APPROVED only."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    ps = _periods(datasets)
    base = {"kind": kind, "status": "DRAFT - requires human review and approval before any use", "method": "rule-based analysis of approved trial balances (no generative model)",
            "can_post_entries": False, "findings": [], "missing_information": []}
    if not ps:
        base["missing_information"].append("No approved trial balance for this client. Import and approve data first.")
        return base
    cur, prev = ps[-1], (ps[-2] if len(ps) > 1 else None)
    ci, cb = cur["st"]["income"], cur["st"]["balance_sheet"]
    rat = {r["key"]: r for r in fsa.ratios(cur["st"], prev["st"] if prev else None)}
    F = base["findings"]
    if not prev:
        base["missing_information"].append("Only one approved period: no comparison or trend can be stated.")
    base["missing_information"].append("No budget or forecast data is used here; all statements are about actual recorded balances.")
    def chg(a, b):
        return None if b == 0 else (a - b) / abs(b) * 100
    if kind in ("explain_statements", "management_report_draft", "variance"):
        F.append(_f("actual", f"{cur['dataset'].period_label}: revenue {q2(ci['revenue'])}, gross profit {q2(ci['gross_profit'])}, EBITDA {q2(ci['ebitda'])}, net income {q2(ci['net_income'])} (from approved trial balance).",
                    f"{cur['dataset'].period_label}: الإيراد {q2(ci['revenue'])}، مجمل الربح {q2(ci['gross_profit'])}، EBITDA {q2(ci['ebitda'])}، صافي الدخل {q2(ci['net_income'])} (من ميزان مراجعة معتمد).", [_cite(cur, ["revenue", "cogs", "opex"])]))
        if prev:
            for key, en, ar in (("revenue", "Revenue", "الإيراد"), ("gross_profit", "Gross profit", "مجمل الربح"), ("net_income", "Net income", "صافي الدخل"), ("opex", "Operating expenses", "المصروفات التشغيلية")):
                c = chg(ci[key], prev["st"]["income"][key])
                if c is not None:
                    F.append(_f("actual", f"{en} changed {c:.1f}% versus {prev['dataset'].period_label} ({q2(prev['st']['income'][key])} to {q2(ci[key])}). The drivers are not in the data: ask management.",
                                f"{ar}: تغير {c:.1f}% مقارنة بـ {prev['dataset'].period_label} ({q2(prev['st']['income'][key])} إلى {q2(ci[key])}). الأسباب غير متوفرة في البيانات: اسأل الإدارة.",
                                [_cite(cur, [key]), _cite(prev, [key])], severity="attention" if abs(c) >= 20 else "info"))
    if kind in ("liquidity_alerts", "risk_identification", "management_report_draft"):
        cr = rat["current_ratio"]["value"]
        if cr is not None and cr < D("1.2"):
            F.append(_f("actual", f"Current ratio is {cr:.2f} (below 1.2 working threshold). Short-term obligations may be hard to meet.", f"نسبة التداول {cr:.2f} (أقل من 1.2). قد يصعب الوفاء بالالتزامات قصيرة الأجل.", [_cite(cur, ["cash", "receivables", "inventory", "payables", "short_debt"])], severity="high"))
        if cb["cash"] < cb["current_liabilities"] * D("0.1"):
            F.append(_f("actual", "Cash covers less than 10% of current liabilities.", "النقد يغطي أقل من 10% من الالتزامات المتداولة.", [_cite(cur, ["cash"])], severity="high"))
    if kind in ("risk_identification", "management_report_draft"):
        ic = rat["interest_coverage"]["value"]
        if ic is not None and ic < 2:
            F.append(_f("actual", f"Interest coverage is {ic:.2f}x.", f"تغطية الفوائد {ic:.2f} مرة.", [_cite(cur, ["interest", "opex"])], severity="high"))
        if rat["debt_to_equity"]["value"] is not None and rat["debt_to_equity"]["value"] > 2:
            F.append(_f("actual", "Debt to equity above 2x.", "نسبة الدين إلى حقوق الملكية أعلى من 2.", [_cite(cur, ["short_debt", "long_debt", "equity"])], severity="high"))
        if ci["net_income"] < 0:
            F.append(_f("actual", "The period shows a net loss.", "الفترة تظهر صافي خسارة.", [_cite(cur, ["revenue", "cogs", "opex"])], severity="high"))
    if kind == "unusual_items":
        for l in cur["lines"]:
            amt = abs(l["debit"] - l["credit"])
            if prev:
                pl = [x for x in prev["lines"] if x["code"] == l["code"] and x["code"]]
                if pl:
                    pa = abs(pl[0]["debit"] - pl[0]["credit"]); c = chg(amt, pa)
                    if c is not None and abs(c) >= 50 and amt >= ci["revenue"] * D("0.01"):
                        F.append(_f("actual", f"Account {l['code']} {l['name']} moved {c:.0f}% versus prior period.", f"الحساب {l['code']} {l['name']} تغير {c:.0f}% عن الفترة السابقة.", [_cite(cur, [l["category"]]), _cite(prev, [l["category"]])], severity="attention"))
        base["missing_information"].append("Transaction-level data (general ledger) was not provided: only balance movements are screened.")
    if kind == "cost_optimisation":
        if ci["revenue"] > 0:
            for cat, label in (("cogs", "Cost of sales"), ("opex", "Operating expenses")):
                share = ci[cat] / ci["revenue"] * 100
                txt = f"{label} are {share:.1f}% of revenue."
                if prev and prev["st"]["income"]["revenue"] > 0:
                    ps_ = prev["st"]["income"][cat] / prev["st"]["income"]["revenue"] * 100
                    txt += f" Prior period: {ps_:.1f}%. " + ("Review for savings." if share > ps_ else "Ratio improved.")
                F.append(_f("actual", txt, f"{label} تمثل {share:.1f}% من الإيراد.", [_cite(cur, [cat])], assumptions=["Suggestion is a review prompt, not a savings estimate"]))
        base["missing_information"].append("Cost centre and supplier-level data not available: no specific savings can be quantified.")
    if kind == "cash_flow":
        if prev:
            cfo = _ifrs.cash_flow_indirect(ci["net_income"], ci["depreciation"], cb["receivables"] - prev["st"]["balance_sheet"]["receivables"], cb["inventory"] - prev["st"]["balance_sheet"]["inventory"], cb["payables"] - prev["st"]["balance_sheet"]["payables"], 0, 0, 0, prev["st"]["balance_sheet"]["cash"])
            F.append(_f("actual", f"Estimated operating cash flow (indirect): {q2(cfo['cfo'])}. Cash moved from {q2(prev['st']['balance_sheet']['cash'])} to {q2(cb['cash'])}.", f"التدفق النقدي التشغيلي التقديري (غير مباشر): {q2(cfo['cfo'])}. تغير النقد من {q2(prev['st']['balance_sheet']['cash'])} إلى {q2(cb['cash'])}.", [_cite(cur, ["cash", "receivables", "inventory", "payables"]), _cite(prev, ["cash"])],
                        assumptions=["Investing and financing flows are not derivable from two trial balances; shown figure covers operations only"]))
        else:
            base["missing_information"].append("A prior period is needed to estimate cash flow.")
    if kind == "management_report_draft":
        F.append(_f("actual", f"Financial health screening: {fsa.health_assessment(list(rat.values()))['level']}. This is a ratio screen, not an audit opinion.", "فحص الصحة المالية مبني على النسب فقط وليس رأي مراجعة.", [_cite(cur, ["revenue"])]))
    if not F:
        base["missing_information"].append("No notable findings from the available data.")
    return base
