"""Demonstration environment. ALL DATA IS FICTIONAL. Companies, numbers, people and documents are invented."""
import os, secrets
from decimal import Decimal
from . import calcs, security as sec
from .db import *
from .engines import accounting as ac
from .engines.money import D, q2

DEMO = "DEMONSTRATION DATA – FICTIONAL"
COMPANIES = [
    # name_en, name_ar, industry, base revenue, gm, opex%, dso, dio, dpo, growth, vat
    ("Alfa Manufacturing", "ألفا للصناعات", "manufacturing", 42_000_000, 0.31, 0.14, 62, 85, 55, 0.08, "300111222200003"),
    ("Al Noor Contracting", "النور للمقاولات", "contracting", 68_000_000, 0.18, 0.08, 95, 20, 70, 0.05, "300222333300003"),
    ("Gulf Trading", "الخليج للتجارة", "trading", 25_000_000, 0.16, 0.09, 48, 70, 50, 0.04, "300333444400003"),
    ("Horizon Logistics", "الأفق للخدمات اللوجستية", "logistics", 31_000_000, 0.27, 0.15, 55, 5, 45, 0.10, "300444555500003"),
    ("Arabian Catering", "العربية للإعاشة", "catering", 18_000_000, 0.38, 0.17, 40, 12, 38, 0.12, "300555666600003"),
]

def make_tb(rev, gm, opex_pct, dso, dio, dpo, fa_cost, loan, capital, dep, interest, tax_rate=0.025):
    """Build a balanced pre-closing trial balance; retained earnings (opening) is the balancing figure."""
    rev = D(rev); cogs = rev * D(1 - gm); opex = rev * D(opex_pct); ebit = rev - cogs - opex - D(dep); ebt = ebit - D(interest)
    tax = max(ebt, D(0)) * D(tax_rate) * 8   # zakat/tax expense, fictional effective charge
    ar = rev * D(dso) / 365; inv = cogs * D(dio) / 365; ap = cogs * D(dpo) / 365
    accum = D(dep) * 4
    cash = rev * D("0.05")
    assets_dr = cash + ar + inv + D(fa_cost)
    lines = [("1010", "Cash at bank", cash, 0), ("1100", "Accounts receivable", ar, 0), ("1200", "Inventory", inv, 0), ("1500", "Property, plant and equipment", D(fa_cost), 0),
             ("1590", "Accumulated depreciation", 0, accum), ("2010", "Accounts payable", 0, ap), ("2500", "Long term loan", 0, D(loan)), ("3010", "Share capital", 0, D(capital)),
             ("4010", "Sales revenue", 0, rev), ("5010", "Cost of sales", cogs, 0), ("6010", "Operating expenses", opex, 0), ("6900", "Depreciation expense", D(dep), 0),
             ("7010", "Interest expense", D(interest), 0), ("8010", "Zakat and income tax expense", tax, 0)]
    dr = sum((D(l[2]) for l in lines), D(0)); cr = sum((D(l[3]) for l in lines), D(0)); plug = dr - cr
    lines.append(("3020", "Retained earnings (opening)", 0 if plug >= 0 else -plug, plug if plug >= 0 else 0))
    return [(c, n, q2(d), q2(cr_)) for c, n, d, cr_ in lines]

def seed(Session, settings, password=None):
    db = Session()
    pw = password or os.environ.get("FINEXIS_DEMO_PASSWORD") or (secrets.token_urlsafe(9) + "Aa1")
    sec.check_password_policy(pw)
    t = Tenant(name="Mohamed Mostafa Financial Consulting (demo)"); db.add(t); db.flush()
    roles = [("admin", "system_admin"), ("partner", "managing_partner"), ("manager", "audit_manager"), ("senior", "senior_auditor"), ("consultant", "financial_consultant"),
             ("analyst", "financial_analyst"), ("tax", "tax_consultant"), ("viewer", "read_only")]
    users = {}
    for n, r in roles:
        u = User(tenant_id=t.id, email=f"{n}@demo.finexis.invalid", name=f"{n.title()} (demo)", role=r, password_hash=sec.hash_password(pw)); db.add(u); users[n] = u
    db.flush()
    clients = {}
    for k, (en, ar, ind, rev, gm, op, dso, dio, dpo, g, vat) in enumerate(COMPANIES):
        c = Client(tenant_id=t.id, name_en=f"{en} ({DEMO})", name_ar=f"{ar} (بيانات تجريبية)", legal_form="LLC (fictional)", cr_number=f"10100{k}0000{k}", vat_number=vat, industry=ind,
                   contact_name="Fictional Contact", contact_email=f"contact{k}@example.invalid", contact_phone="+966500000000", is_demo=True); db.add(c); db.flush(); clients[en] = c
        for y, yr in enumerate((2023, 2024, 2025)):
            r = D(rev) * (D(1 + g) ** y)
            tb = make_tb(r, gm, op, dso, dio, dpo, fa_cost=r * D("0.35"), loan=r * D("0.12"), capital=r * D("0.15"), dep=r * D("0.025"), interest=r * D("0.008"))
            ds = Dataset(tenant_id=t.id, client_id=c.id, period_label=f"FY{yr}", period_end=f"{yr}-12-31", status="approved", created_by=users["analyst"].id, approved_by=users["manager"].id,
                         validation={"summary": ac.trial_balance([{"debit": x[2], "credit": x[3]} for x in tb]), "issues": [], "has_errors": False, "note": DEMO}); db.add(ds); db.flush()
            for code, name, dr, cr in tb:
                cat, conf = ac.auto_map(code, name)
                db.add(DatasetLine(dataset_id=ds.id, tenant_id=t.id, code=code, name=name, debit=dr, credit=cr, category=cat, mapping_confidence=conf, source_sheet="demo-generator", source_row=0))
    db.flush()
    # engagements, workpapers, findings
    e_audit = Engagement(tenant_id=t.id, client_id=clients["Alfa Manufacturing"].id, type="audit", title=f"FY2025 statutory audit ({DEMO})", period_start="2025-01-01", period_end="2025-12-31", status="fieldwork",
                         risk_level="high", progress=55, due_date="2026-03-31", team=[{"name": "Senior (demo)", "role": "senior_auditor"}, {"name": "Manager (demo)", "role": "audit_manager"}],
                         acceptance={"independence_assessed": True, "conflict_check": "none identified (fictional)", "engagement_letter": "signed (fictional)", "materiality": None}); db.add(e_audit)
    e_val = Engagement(tenant_id=t.id, client_id=clients["Gulf Trading"].id, type="valuation", title=f"Business valuation ({DEMO})", status="review", risk_level="medium", progress=80, due_date="2026-01-20", team=[{"name": "Consultant (demo)", "role": "financial_consultant"}]); db.add(e_val)
    e_feas = Engagement(tenant_id=t.id, client_id=clients["Arabian Catering"].id, type="feasibility", title=f"Central kitchen feasibility ({DEMO})", status="planning", risk_level="low", progress=20, due_date="2026-02-28"); db.add(e_feas)
    e_dd = Engagement(tenant_id=t.id, client_id=clients["Horizon Logistics"].id, type="due_diligence", title=f"Buy-side due diligence ({DEMO})", status="fieldwork", risk_level="high", progress=40, due_date="2026-01-30"); db.add(e_dd)
    e_done = Engagement(tenant_id=t.id, client_id=clients["Al Noor Contracting"].id, type="advisory", title=f"FY2024 cost review ({DEMO})", status="completed", risk_level="low", progress=100, due_date="2025-09-30"); db.add(e_done)
    db.flush()
    from .engines import audit as ae
    wp1 = ae.new_workpaper("cash_bank", "2100000"); wp1.update(test_results="Balances agreed to bank confirmations (fictional)", conclusion="No exceptions (fictional)", evidence=[{"doc": "bank_confirmation_demo.pdf"}])
    ae.advance(wp1, "prepared", users["senior"].id, "2026-01-10"); ae.advance(wp1, "reviewed", users["manager"].id, "2026-01-12"); ae.advance(wp1, "approved", users["manager"].id, "2026-01-13")
    wp2 = ae.new_workpaper("receivables", "5150000"); wp2["exceptions"] = [{"description": "3 confirmations not returned", "status": "open"}]
    wp3 = ae.new_workpaper("inventory", "9800000")
    for w in (wp1, wp2, wp3):
        db.add(Workpaper(tenant_id=t.id, engagement_id=e_audit.id, kind=w["kind"], status=w["status"], data=w))
    db.add(Finding(tenant_id=t.id, engagement_id=e_audit.id, title="Receivable confirmations outstanding (fictional)", severity="medium", description="Three customer confirmations were not returned; alternative procedures pending.", recommendation="Perform subsequent receipts testing."))
    # requests, risks, controls
    db.add(InfoRequest(tenant_id=t.id, client_id=clients["Alfa Manufacturing"].id, engagement_id=e_audit.id, title="Signed bank confirmation letters (fictional)", description="Upload scanned confirmations for all bank accounts.", due_date="2026-01-25", created_by=users["senior"].id))
    db.add(InfoRequest(tenant_id=t.id, client_id=clients["Alfa Manufacturing"].id, engagement_id=e_audit.id, title="Explain the Q4 increase in selling expenses (fictional)", kind="query", due_date="2026-01-28", created_by=users["senior"].id))
    for ref, title, cat, l, i in (("R1", "Revenue cut-off error", "financial reporting", 4, 4), ("R2", "Inventory obsolescence", "operations", 3, 4), ("R3", "Receivable collectability", "credit", 4, 3), ("R4", "Unauthorised payments", "fraud", 2, 5), ("R5", "IT access control weakness", "IT", 3, 3)):
        db.add(Risk(tenant_id=t.id, client_id=clients["Alfa Manufacturing"].id, ref=ref, title=title + " (fictional)", category=cat, likelihood=l, impact=i, owner="Finance Manager (fictional)", mitigation="See control matrix"))
    for ref, name, rr, ct, fr, co in (("C1", "Monthly bank reconciliation reviewed", "R4", "detective", "monthly", "Control Activities"), ("C2", "Three-way match before payment", "R4", "preventive", "per transaction", "Control Activities"), ("C3", "Quarterly inventory count", "R2", "detective", "quarterly", "Monitoring")):
        db.add(Control(tenant_id=t.id, client_id=clients["Alfa Manufacturing"].id, ref=ref, name=name + " (fictional)", risk_ref=rr, control_type=ct, frequency=fr, coso_component=co, owner="Controller (fictional)"))
    db.commit()
    # saved models (computed by the real engines from default inputs) - one approved, one draft
    from .app import Ctx
    class U: tenant_id = t.id
    for kind, cl, status in (("val_dcf", "Gulf Trading", "approved"), ("feas_project", "Arabian Catering", "draft"), ("rest_13w", "Horizon Logistics", "draft"), ("dd_qoe", "Horizon Logistics", "draft"),
                             ("cost_catering", "Arabian Catering", "approved"), ("tax_vat_recon", "Gulf Trading", "draft"), ("tax_zakat", "Gulf Trading", "draft"), ("ifrs_lease", "Alfa Manufacturing", "draft"), ("fpa_variance", "Alfa Manufacturing", "draft")):
        inp = {f["key"]: f["default"] for f in calcs.REG[kind]["fields"]}
        out = calcs.run(kind, inp, None)
        db.add(ModelRun(tenant_id=t.id, client_id=clients[cl].id, kind=kind, name=f"{calcs.REG[kind]['title_en']} ({DEMO})", inputs=inp, outputs=out, trace=out["trace"], status=status,
                        created_by=users["consultant"].id, approved_by=users["partner"].id if status == "approved" else None))
    db.add(User(tenant_id=t.id, email="client@demo.finexis.invalid", name="Client user (demo, Alfa)", role="client_user", client_id=clients["Alfa Manufacturing"].id, password_hash=sec.hash_password(pw)))
    db.commit(); db.close()
    return {"password": pw, "users": [f"{n}@demo.finexis.invalid" for n, _ in roles] + ["client@demo.finexis.invalid"], "note": "Demo password is generated per seed run; set FINEXIS_DEMO_PASSWORD to choose one."}
