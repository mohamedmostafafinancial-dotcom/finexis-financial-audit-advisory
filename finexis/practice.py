"""Audit practice management (v1.1.0): clients, engagements, 20-stage audit workflow, electronic working papers,
review and approval, evidence management. All records are real database rows; every action is audit-logged."""
import base64, os, re
from datetime import date, datetime, timezone
from decimal import Decimal
from .app import route, HttpError, row, enc, ROUTES
from . import security as sec, docs, pagination
from .db import (now, uid, User, Client, Engagement, EngagementStage, WorkingPaper, WorkingPaperVersion, Comment, ApprovalEvent, EvidenceLink, ExtractedField,
                 Document, Finding, Risk, Deliverable, AuditLog, Dataset, AdjustingEntry, SamplingRun, Notification)
from .engines import audit as audit_eng
from .engines.money import D, q2

def route_first(method, pattern):
    """Register a route ahead of the generic ones (used to override generic CRUD with validated practice versions)."""
    import re as _re
    def deco(fn):
        ROUTES.insert(0, (method, _re.compile("^" + pattern + "$"), fn)); return fn
    return deco

def ts_now():
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()

def need_str(b, k):
    v = b.get(k)
    if v is None or str(v).strip() == "":
        raise HttpError(400, f"{k} is required")
    return str(v).strip()

def need_body(h, perm):
    h.need(perm)
    return h.body()

def tenant_user(h, uid_):
    if not uid_:
        return None
    u = h.db.query(User).filter_by(id=uid_, tenant_id=h.user.tenant_id, active=True).first()
    if not u or u.role == "client_user":
        raise HttpError(400, "user not found in this firm")
    return u

def add_event(h, et, eid, action, level=None, reason=None, version=None):
    h.db.add(ApprovalEvent(tenant_id=h.user.tenant_id, entity_type=et, entity_id=eid, action=action, level=level, user_id=h.user.id, user_role=h.user.role, reason=reason, version=version, ts=ts_now()))
    h.db.commit()
    h.audit(f"{et}_{action}", et, eid, {"level": level, "reason": reason, "version": version})

def events(h, et, eid):
    return h.db.query(ApprovalEvent).filter_by(tenant_id=h.user.tenant_id, entity_type=et, entity_id=eid).order_by(ApprovalEvent.ts, ApprovalEvent.id).all()

def user_names(h):
    return {u.id: {"name": u.name, "role": u.role} for u in h.db.query(User).filter_by(tenant_id=h.user.tenant_id).all()}

# ====================================================================== clients
RISK = ("low", "medium", "high")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CLIENT_FIELDS = ["name_en", "name_ar", "legal_form", "cr_number", "vat_number", "zakat_number", "fiscal_year_end", "industry", "country", "city", "accounting_framework",
                 "accounting_software", "address", "ownership_structure", "related_parties", "previous_auditor", "risk_rating", "contacts", "contact_name", "contact_email",
                 "contact_phone", "currency"]

def validate_client(h, d, cid=None):
    if "name_en" in d and not str(d["name_en"] or "").strip():
        raise HttpError(400, "legal name is required")
    if d.get("risk_rating") and d["risk_rating"] not in RISK:
        raise HttpError(400, "risk rating must be low, medium or high")
    if d.get("vat_number") and not re.match(r"^3\d{13}3$", str(d["vat_number"])):
        raise HttpError(400, "VAT number must be 15 digits starting and ending with 3")
    if d.get("cr_number") and (d.get("country") or "SA") in ("SA", "Saudi Arabia") and not re.match(r"^\d{10}$", str(d["cr_number"])):
        raise HttpError(400, "Saudi commercial registration must be 10 digits")
    if d.get("zakat_number") and not re.match(r"^\d{8,15}$", str(d["zakat_number"])):
        raise HttpError(400, "Zakat number must be 8 to 15 digits")
    if d.get("contact_email") and not EMAIL.match(d["contact_email"]):
        raise HttpError(400, "contact email is not valid")
    if d.get("currency") and d["currency"] not in ("SAR", "EGP", "USD", "EUR", "AED", "GBP"):
        raise HttpError(400, "unsupported currency")
    if d.get("contacts") is not None:
        if not isinstance(d["contacts"], list) or not all(isinstance(c, dict) for c in d["contacts"]):
            raise HttpError(400, "contacts must be a list of objects")
        for c in d["contacts"]:
            if c.get("email") and not EMAIL.match(c["email"]):
                raise HttpError(400, f"contact email {c['email']} is not valid")
    for k, col in (("cr_number", Client.cr_number), ("vat_number", Client.vat_number)):
        if d.get(k):
            q = h.db.query(Client).filter(Client.tenant_id == h.user.tenant_id, col == d[k])
            if cid: q = q.filter(Client.id != cid)
            if q.first(): raise HttpError(409, f"another client already uses this {k.replace('_', ' ')}")

@route_first("POST", "/api/clients")
def client_new(h):
    b = need_body(h, "clients.write"); d = {k: b[k] for k in CLIENT_FIELDS if k in b}
    need_str(b, "name_en"); validate_client(h, d)
    n = h.db.query(Client).filter_by(tenant_id=h.user.tenant_id).count() + 1
    code = f"CL-{n:04d}"
    while h.db.query(Client).filter_by(tenant_id=h.user.tenant_id, client_code=code).first():
        n += 1; code = f"CL-{n:04d}"
    c = Client(tenant_id=h.user.tenant_id, client_code=code, **d); h.db.add(c); h.db.commit(); h.audit("clients_created", "clients", c.id, {"code": code}); return row(c)

@route_first("PUT", r"/api/clients/([0-9a-f]+)")
def client_put(h, i):
    b = need_body(h, "clients.write"); c = h.get_or_404(Client, i)
    d = {k: b[k] for k in CLIENT_FIELDS if k in b}; validate_client(h, {**row(c), **d}, i)
    for k, v in d.items(): setattr(c, k, v)
    h.db.commit(); h.audit("clients_updated", "clients", c.id, {"fields": sorted(d)}); return row(c)

@route_first("GET", "/api/clients")
def client_list(h):
    h.need("clients.read"); q = h.q(Client)
    if h.get_argument("archived", "0") != "1": q = q.filter(Client.archived.is_(False) | Client.archived.is_(None))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Client.name_en, Client.name_ar, Client.client_code, Client.cr_number, Client.vat_number, Client.zakat_number, Client.city, Client.contact_name)
        if sf is not None: q = q.filter(sf)
        for k in ("industry", "risk_rating", "country"):
            if h.get_argument(k, None): q = q.filter(getattr(Client, k) == h.get_argument(k))
        return pagination.apply(h, q, {"created_at": Client.created_at, "name_en": Client.name_en, "client_code": Client.client_code, "city": Client.city, "industry": Client.industry, "risk_rating": Client.risk_rating},
                                default_sort=Client.created_at, serializer=row)
    s = (h.get_argument("q", "") or "").strip().lower()
    out = []
    for c in q.order_by(Client.created_at.desc()).all():
        if h.get_argument("industry", None) and c.industry != h.get_argument("industry"): continue
        if h.get_argument("risk", None) and c.risk_rating != h.get_argument("risk"): continue
        if h.get_argument("country", None) and c.country != h.get_argument("country"): continue
        if s and s not in " ".join(str(x or "") for x in (c.name_en, c.name_ar, c.client_code, c.cr_number, c.vat_number, c.zakat_number, c.city, c.industry, c.contact_name)).lower(): continue
        out.append(row(c))
    return out

@route("POST", r"/api/clients/([0-9a-f]+)/(archive|restore)")
def client_archive(h, i, act):
    h.need("clients.archive"); c = h.get_or_404(Client, i)
    if act == "archive":
        open_ = [e for e in h.q(Engagement).filter(Engagement.client_id == i).all() if e.status != "completed" and not e.archived]
        if open_: raise HttpError(409, f"client has {len(open_)} open engagement(s); complete or archive them first")
    c.archived = act == "archive"; h.db.commit(); h.audit(f"clients_{act}d", "clients", c.id); return row(c)

@route("GET", r"/api/clients/([0-9a-f]+)/profile")
def client_profile(h, i):
    h.need("clients.read"); c = h.get_or_404(Client, i)
    engs = h.q(Engagement).filter(Engagement.client_id == i).all()
    risks = h.q(Risk).filter(Risk.client_id == i).all()
    fl = [f for f in h.q(Finding).all() if f.engagement_id in {e.id for e in engs}]
    open_f = [f for f in fl if f.status not in ("closed", "resolved")]
    order = {"low": 1, "medium": 2, "high": 3, "critical": 4}
    high_e = max((order.get(e.risk_level, 2) for e in engs), default=0); r_max = max((r.likelihood * r.impact for r in risks), default=0)
    score = order.get(c.risk_rating, 2) * 10 + high_e * 5 + min(r_max, 25) + len([f for f in open_f if f.severity in ("high", "critical")]) * 3
    hist = h.db.query(AuditLog).filter_by(tenant_id=h.user.tenant_id, entity_type="clients", entity_id=i).order_by(AuditLog.id.desc()).limit(50).all()
    docs_ = h.q(Document).filter(Document.client_id == i).count()
    return {"client": row(c), "engagements": [row(e) for e in engs], "reports": [row(d) for d in h.q(Deliverable).filter(Deliverable.client_id == i).all()],
            "documents": docs_, "history": [{"ts": a.ts, "action": a.action, "user_id": a.user_id, "detail": a.detail} for a in hist],
            "risk_profile": {"client_rating": c.risk_rating, "highest_engagement_risk": next((k for k, v in order.items() if v == high_e), None), "risk_register_items": len(risks),
                             "max_risk_score": r_max, "open_findings": len(open_f), "composite_score": score,
                             "basis": "client rating x10 + highest engagement risk x5 + max register score + 3 per open high/critical finding. An indicator for planning, not an assessment."}}

# ====================================================================== engagements
CATEGORIES = {
    "external_audit": ("audit", "External Audit", "التدقيق الخارجي"), "internal_audit": ("audit", "Internal Audit", "التدقيق الداخلي"),
    "financial_due_diligence": ("due_diligence", "Financial Due Diligence", "الفحص المالي النافي للجهالة"), "financial_statement_review": ("review", "Financial Statement Review", "مراجعة القوائم المالية"),
    "ifrs_advisory": ("advisory", "IFRS Advisory", "استشارات المعايير الدولية"), "tax_zakat_advisory": ("advisory", "Tax and Zakat Advisory", "استشارات الضريبة والزكاة"),
    "business_valuation": ("valuation", "Business Valuation", "تقييم الأعمال"), "feasibility_studies": ("feasibility", "Feasibility Studies", "دراسات الجدوى"),
    "financial_restructuring": ("advisory", "Financial Restructuring", "إعادة الهيكلة المالية"), "cost_consulting": ("advisory", "Cost Consulting", "استشارات التكاليف"),
    "fpa_advisory": ("advisory", "FP&A Advisory", "استشارات التخطيط والتحليل المالي"),
}
ENG_STATUS = ("planning", "fieldwork", "review", "completed")
ENG_FIELDS = ["client_id", "service_category", "title", "partner_id", "manager_id", "team", "start_date", "end_date", "period_start", "period_end", "scope", "contract_value", "risk_level",
              "materiality", "performance_materiality", "deliverables", "deadlines", "due_date", "acceptance", "progress"]

@route("GET", "/api/service-categories")
def svc_cats(h):
    if not h.user: raise HttpError(401, "authentication required")
    return [{"key": k, "type": v[0], "title_en": v[1], "title_ar": v[2]} for k, v in CATEGORIES.items()]

def validate_eng(h, d, cur=None):
    if d.get("service_category") and d["service_category"] not in CATEGORIES:
        raise HttpError(400, "unknown service category")
    if d.get("risk_level") and d["risk_level"] not in ("low", "medium", "high"):
        raise HttpError(400, "risk level must be low, medium or high")
    for k in ("start_date", "end_date", "period_start", "period_end", "due_date"):
        if d.get(k) and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(d[k])):
            raise HttpError(400, f"{k} must be YYYY-MM-DD")
    if d.get("start_date") and d.get("end_date") and d["end_date"] < d["start_date"]:
        raise HttpError(400, "end date is before start date")
    if d.get("period_start") and d.get("period_end") and d["period_end"] < d["period_start"]:
        raise HttpError(400, "financial period end is before its start")
    for k in ("contract_value", "materiality", "performance_materiality"):
        if d.get(k) not in (None, ""):
            if D(d[k]) < 0: raise HttpError(400, f"{k} cannot be negative")
    if d.get("materiality") and d.get("performance_materiality") and D(d["performance_materiality"]) > D(d["materiality"]):
        raise HttpError(400, "performance materiality cannot exceed overall materiality")
    for k in ("deliverables", "deadlines"):
        if d.get(k) is not None and not isinstance(d[k], list): raise HttpError(400, f"{k} must be a list")
    for k in ("partner_id", "manager_id"):
        if d.get(k):
            u = tenant_user(h, d[k])
            if k == "partner_id" and sec.rank(u.role) < 3: raise HttpError(400, "engagement partner must hold a partner role")
            if k == "manager_id" and sec.rank(u.role) < 2: raise HttpError(400, "engagement manager must hold a manager or partner role")
    if d.get("team") is not None:
        if not isinstance(d["team"], list): raise HttpError(400, "team must be a list")
        for m in d["team"]:
            if isinstance(m, dict) and m.get("user_id"): tenant_user(h, m["user_id"])
    if d.get("client_id"): h.client_ok(d["client_id"])

@route_first("POST", "/api/engagements")
def eng_new(h):
    b = need_body(h, "engagements.write"); d = {k: b[k] for k in ENG_FIELDS if k in b}
    need_str(b, "client_id"); c = h.client_ok(d["client_id"])
    if not b.get("service_category"):      # v1.0.0 compatibility: legacy clients send only "type" and "title"
        need_str(b, "type"); need_str(b, "title")
        e = Engagement(tenant_id=h.user.tenant_id, type=b["type"], status="planning", **{k: v for k, v in d.items() if k not in ("service_category",)})
        validate_eng(h, d); h.db.add(e); h.db.commit(); h.audit("engagements_created", "engagements", e.id, {"legacy": True}); return row(e)
    validate_eng(h, d); cat = CATEGORIES[d["service_category"]]
    if c.archived: raise HttpError(409, "client is archived")
    yr = (d.get("start_date") or date.today().isoformat())[:4]
    n = h.db.query(Engagement).filter(Engagement.tenant_id == h.user.tenant_id, Engagement.number.like(f"ENG-{yr}-%")).count() + 1
    num = f"ENG-{yr}-{n:03d}"
    while h.db.query(Engagement).filter_by(tenant_id=h.user.tenant_id, number=num).first():
        n += 1; num = f"ENG-{yr}-{n:03d}"
    d.setdefault("title", f"{cat[1]} - {c.name_en}")
    e = Engagement(tenant_id=h.user.tenant_id, number=num, type=cat[0], status="planning", **d)
    h.db.add(e); h.db.commit(); h.audit("engagements_created", "engagements", e.id, {"number": num, "category": d["service_category"]})
    if d["service_category"] in ("external_audit",):
        init_stages(h, e)
    from . import emailer
    for uid_ in {e.partner_id, e.manager_id} - {None}:
        u2 = h.db.get(User, uid_)
        if u2: emailer.notify(h, "engagement_created", user_id=uid_, to_email=u2.email, to_name=u2.name,
                              context={"Engagement": e.number or e.title, "Client": c.name_en}, dedupe_key="eng_new:" + e.id + ":" + uid_)
    return row(e)

@route_first("PUT", r"/api/engagements/([0-9a-f]+)")
def eng_put(h, i):
    b = need_body(h, "engagements.write"); e = h.get_or_404(Engagement, i)
    if e.archived: raise HttpError(409, "engagement is archived")
    if e.locked: raise HttpError(409, "engagement is finally locked; an authorised unlock with a reason is required")
    d = {k: b[k] for k in ENG_FIELDS if k in b}
    if "service_category" in d and d["service_category"] != e.service_category and e.service_category and h.db.query(EngagementStage).filter_by(engagement_id=i).count():
        raise HttpError(409, "cannot change the service category after workflow stages exist")
    if "client_id" in d and d["client_id"] != e.client_id: raise HttpError(409, "an engagement cannot move to another client")
    validate_eng(h, {**row(e), **d})
    if "status" in b:
        st = b["status"]
        if st not in ENG_STATUS: raise HttpError(400, "invalid status")
        if st == "completed" and e.service_category == "external_audit":
            pend = h.db.query(EngagementStage).filter(EngagementStage.engagement_id == i, EngagementStage.status != "approved").count()
            if pend: raise HttpError(409, f"{pend} audit stage(s) are not approved; finish the workflow first")
        d["status"] = st
    for k, v in d.items(): setattr(e, k, v)
    if "service_category" in d: e.type = CATEGORIES[d["service_category"]][0]
    h.db.commit(); h.audit("engagements_updated", "engagements", e.id, {"fields": sorted(d)}); return row(e)

@route_first("GET", "/api/engagements")
def eng_list(h):
    h.need("engagements.read"); q = h.q(Engagement)
    if h.get_argument("archived", "0") != "1": q = q.filter(Engagement.archived.is_(False) | Engagement.archived.is_(None))
    for k in ("client_id", "status", "service_category", "risk_level"):
        v = h.get_argument(k, None)
        if v: q = q.filter(getattr(Engagement, k) == v)
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Engagement.number, Engagement.title, Engagement.scope)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Engagement.created_at, "number": Engagement.number, "title": Engagement.title, "status": Engagement.status, "due_date": Engagement.due_date, "risk_level": Engagement.risk_level},
                                default_sort=Engagement.created_at, serializer=row)
    s = (h.get_argument("q", "") or "").lower()
    return [row(e) for e in q.order_by(Engagement.created_at.desc()).all() if not s or s in f"{e.number} {e.title} {e.scope or ''}".lower()]

@route("POST", r"/api/engagements/([0-9a-f]+)/(archive|restore)")
def eng_archive(h, i, act):
    h.need("clients.archive"); e = h.get_or_404(Engagement, i)
    if act == "archive" and e.status != "completed": raise HttpError(409, "only completed engagements can be archived")
    e.archived = act == "archive"; h.db.commit(); h.audit(f"engagements_{act}d", "engagements", e.id); return row(e)

# ====================================================================== 20-stage audit workflow
STAGES = [
    ("client_acceptance", "Client Acceptance", "قبول العميل"), ("independence", "Independence Assessment", "تقييم الاستقلالية"), ("engagement_acceptance", "Engagement Acceptance", "قبول التكليف"),
    ("risk_assessment", "Risk Assessment", "تقييم المخاطر"), ("audit_planning", "Audit Planning", "تخطيط المراجعة"), ("materiality", "Materiality Assessment", "تقييم الأهمية النسبية"),
    ("tb_import", "Trial Balance Import", "استيراد ميزان المراجعة"), ("account_mapping", "Account Mapping", "ربط الحسابات"), ("audit_procedures", "Audit Procedures", "إجراءات المراجعة"),
    ("evidence_collection", "Evidence Collection", "جمع الأدلة"), ("sampling", "Sampling", "المعاينة"), ("substantive_testing", "Substantive Testing", "الاختبارات الأساسية"),
    ("findings", "Findings", "الملاحظات"), ("adjusting_entries", "Adjusting Entries", "قيود التسوية"), ("fs_review", "Financial Statements Review", "مراجعة القوائم المالية"),
    ("audit_completion", "Audit Completion", "إنجاز المراجعة"), ("partner_review", "Partner Review", "مراجعة الشريك"), ("report_preparation", "Audit Report Preparation", "إعداد تقرير المراجعة"),
    ("final_approval", "Final Approval", "الاعتماد النهائي"), ("archiving", "Archiving", "الأرشفة"),
]
STAGE_MIN_RANK = {"partner_review": 3, "final_approval": 3, "audit_completion": 2, "report_preparation": 2, "archiving": 2}

def init_stages(h, e):
    if h.db.query(EngagementStage).filter_by(engagement_id=e.id).count(): return []
    out = []
    for n, (k, en, ar) in enumerate(STAGES, 1):
        s = EngagementStage(tenant_id=e.tenant_id, engagement_id=e.id, seq=n, key=k, status="pending", updated_at=ts_now()); h.db.add(s); out.append(s)
    h.db.commit(); h.audit("stages_initialised", "engagements", e.id, {"count": len(out)}); return out

def stage_row(h, s, names=None):
    names = names or {}
    en, ar = next(((a, b) for k, a, b in STAGES if k == s.key), (s.key, s.key))
    cm = h.db.query(Comment).filter_by(tenant_id=s.tenant_id, entity_type="stage", entity_id=s.id).order_by(Comment.created_at).all()
    ap = [e for e in h.db.query(ApprovalEvent).filter_by(tenant_id=s.tenant_id, entity_type="stage", entity_id=s.id).order_by(ApprovalEvent.ts).all()]
    dl = [l.document_id for l in h.db.query(EvidenceLink).filter_by(tenant_id=s.tenant_id, link_type="stage", link_ref=s.id).all()]
    overdue = bool(s.due_date and s.status != "approved" and s.due_date < date.today().isoformat())
    return {**row(s), "title_en": en, "title_ar": ar, "assigned_name": (names.get(s.assigned_user_id) or {}).get("name"), "reviewer_name": (names.get(s.reviewer_id) or {}).get("name"),
            "overdue": overdue, "supporting_documents": dl,
            "comments": [{"id": c.id, "kind": c.kind, "user": (names.get(c.user_id) or {}).get("name"), "body": c.body, "resolved": c.resolved, "at": c.created_at} for c in cm],
            "approval_history": [{"action": a.action, "user": (names.get(a.user_id) or {}).get("name"), "role": a.user_role, "reason": a.reason, "at": a.ts} for a in ap]}

@route("POST", r"/api/engagements/([0-9a-f]+)/stages/init")
def stages_init(h, i):
    h.need("audit.write"); e = h.get_or_404(Engagement, i)
    if e.service_category != "external_audit": raise HttpError(400, "the 20-stage workflow applies to External Audit engagements")
    init_stages(h, e); return {"ok": True, "stages": h.db.query(EngagementStage).filter_by(engagement_id=i).count()}

@route("GET", r"/api/engagements/([0-9a-f]+)/workflow")
def workflow(h, i):
    h.need("audit.read"); e = h.get_or_404(Engagement, i); names = user_names(h)
    ss = h.db.query(EngagementStage).filter_by(engagement_id=i, tenant_id=h.user.tenant_id).order_by(EngagementStage.seq).all()
    rows = [stage_row(h, s, names) for s in ss]
    cur = next((s for s in ss if s.status != "approved"), None)
    done = sum(1 for s in ss if s.status == "approved")
    return {"engagement": {"id": e.id, "number": e.number, "title": e.title, "status": e.status}, "stages": rows, "total": len(ss), "approved": done,
            "completion_pct": round(done * 100 / len(ss)) if ss else 0, "current_stage": cur.seq if cur else None, "current_key": cur.key if cur else None,
            "outstanding": [{"seq": r["seq"], "key": r["key"], "status": r["status"], "overdue": r["overdue"], "due_date": r["due_date"]} for r in rows if r["status"] != "approved"],
            "overdue_count": sum(1 for r in rows if r["overdue"])}

@route("PUT", r"/api/stages/([0-9a-f]+)")
def stage_put(h, i):
    b = need_body(h, "audit.write"); s = h.get_or_404(EngagementStage, i)
    if s.status == "approved": raise HttpError(409, "approved stages are locked")
    _e = h.db.get(Engagement, s.engagement_id)
    if _e is not None and _e.locked: raise HttpError(409, "engagement is finally locked")
    for k in ("assigned_user_id", "reviewer_id"):
        if k in b: tenant_user(h, b[k]); setattr(s, k, b[k] or None)
    if "due_date" in b:
        if b["due_date"] and not re.match(r"^\d{4}-\d{2}-\d{2}$", b["due_date"]): raise HttpError(400, "due_date must be YYYY-MM-DD")
        s.due_date = b["due_date"] or None
    if s.assigned_user_id and s.assigned_user_id == s.reviewer_id: raise HttpError(400, "assigned user and reviewer must be different people")
    s.updated_at = ts_now(); h.db.commit(); h.audit("stage_updated", "stage", s.id, {k: b[k] for k in b if k in ("assigned_user_id", "reviewer_id", "due_date")})
    from . import emailer
    e2 = h.db.get(Engagement, s.engagement_id)
    for k, ev in (("assigned_user_id", "staff_assigned"), ("reviewer_id", "reviewer_assigned")):
        if b.get(k):
            u2 = h.db.get(User, b[k])
            if u2 and u2.id != h.user.id:
                emailer.notify(h, ev, user_id=u2.id, to_email=u2.email, to_name=u2.name,
                               context={"Engagement": e2.number if e2 else "", "Stage": s.key}, dedupe_key=ev + ":" + s.id + ":" + u2.id)
    return stage_row(h, s, user_names(h))

def stage_gate(h, e, s):
    """Real preconditions linking a stage to the data it depends on. Returns an error message or None."""
    k = s.key
    if k == "independence" and not (e.acceptance or {}).get("independence_assessed"):
        return "record the independence assessment on the engagement (acceptance.independence_assessed) before submitting this stage"
    if k == "materiality" and not e.materiality:
        return "set overall materiality on the engagement before submitting this stage"
    if k == "tb_import" and not h.q(Dataset).filter(Dataset.client_id == e.client_id, Dataset.status == "approved").count():
        return "no approved trial balance exists for this client"
    if k == "audit_procedures" and not h.db.query(WorkingPaper).filter_by(engagement_id=e.id, tenant_id=e.tenant_id).count():
        return "create at least one working paper before submitting audit procedures"
    if k == "evidence_collection" and not h.q(Document).filter(Document.engagement_id == e.id).count():
        return "no evidence has been uploaded for this engagement"
    if k == "sampling" and not h.db.query(SamplingRun).filter_by(engagement_id=e.id, tenant_id=e.tenant_id).count():
        return "no sampling run has been saved for this engagement"
    if k == "adjusting_entries":
        pend = h.db.query(AdjustingEntry).filter(AdjustingEntry.engagement_id == e.id, AdjustingEntry.tenant_id == e.tenant_id, AdjustingEntry.status.in_(["proposed", "submitted"])).count()
        if pend: return f"{pend} adjusting entr{'y is' if pend == 1 else 'ies are'} still undecided (approve or reject each)"
    if k == "audit_completion":
        wps = h.db.query(WorkingPaper).filter_by(engagement_id=e.id, tenant_id=e.tenant_id).all()
        if not wps or any(w.status != "approved" for w in wps):
            return "all working papers must be approved before the completion stage"
        open_notes = h.db.query(Comment).filter(Comment.tenant_id == e.tenant_id, Comment.entity_type == "working_paper", Comment.kind == "review_note", Comment.resolved.is_(False),
                                                Comment.entity_id.in_([w.id for w in wps])).count()
        if open_notes: return f"{open_notes} review note(s) on working papers are unresolved"
        fo = [f for f in h.q(Finding).filter(Finding.engagement_id == e.id).all() if f.status == "open" and (f.risk_rating or f.severity) in ("high", "critical") and not f.management_response]
        if fo: return f"{len(fo)} high-risk finding(s) have no management response"
    return None

@route("POST", r"/api/stages/([0-9a-f]+)/action")
def stage_action(h, i):
    b = need_body(h, "audit.write"); s = h.get_or_404(EngagementStage, i); e = h.get_or_404(Engagement, s.engagement_id)
    act = need_str(b, "action"); reason = (b.get("reason") or "").strip() or None
    if e.archived: raise HttpError(409, "engagement is archived")
    if act == "start":
        if s.status not in ("pending", "returned"): raise HttpError(409, f"stage is {s.status}")
        prev = h.db.query(EngagementStage).filter_by(engagement_id=e.id, seq=s.seq - 1).first()
        if prev and prev.status != "approved": raise HttpError(409, f"stage {prev.seq} must be approved first")
        if not s.assigned_user_id: s.assigned_user_id = h.user.id
        s.status = "in_progress"
    elif act == "submit":
        if s.status != "in_progress": raise HttpError(409, "only an in-progress stage can be submitted")
        msg = stage_gate(h, e, s)
        if msg: raise HttpError(409, msg)
        s.status = "submitted"
    elif act in ("approve", "return", "reject"):
        h.need("audit.review")
        if s.status != "submitted": raise HttpError(409, "only a submitted stage can be reviewed")
        need_rank = max(1, STAGE_MIN_RANK.get(s.key, 1))
        if sec.rank(h.user.role) < need_rank: raise HttpError(403, f"this stage needs review by {sec.LEVEL_NAME.get(need_rank, 'a senior role')} or above")
        if h.user.id == s.assigned_user_id: raise HttpError(409, "separation of duties: the person who did the stage cannot review it")
        if s.reviewer_id and h.user.id != s.reviewer_id and sec.rank(h.user.role) < 3: raise HttpError(403, "only the responsible reviewer (or a partner) can review this stage")
        if act == "approve":
            open_notes = h.db.query(Comment).filter_by(tenant_id=s.tenant_id, entity_type="stage", entity_id=s.id, kind="review_note", resolved=False).count()
            if open_notes: raise HttpError(409, f"{open_notes} review note(s) are unresolved")
            s.status = "approved"
        else:
            if not reason: raise HttpError(400, f"a reason is required to {act} a stage")
            s.status = "returned" if act == "return" else "rejected"
    elif act == "reopen":
        if sec.rank(h.user.role) < 2: raise HttpError(403, "only managers and partners can reopen a stage")
        if not reason or len(reason) < 10: raise HttpError(400, "a reason of at least 10 characters is required to reopen a stage")
        if e.locked: raise HttpError(409, "engagement is finally locked; unlock it first")
        if s.status not in ("approved", "rejected"): raise HttpError(409, f"stage is {s.status}; only approved or rejected stages can be reopened")
        later = h.db.query(EngagementStage).filter(EngagementStage.engagement_id == e.id, EngagementStage.seq > s.seq, EngagementStage.status == "approved").count()
        if later: raise HttpError(409, f"{later} later stage(s) are already approved; reopen them first")
        s.status = "in_progress"
    elif act == "escalate":
        if not reason: raise HttpError(400, "a reason is required to escalate a stage")
        for uid_ in {s.reviewer_id, s.assigned_user_id, e.manager_id, e.partner_id} - {None, h.user.id}:
            h.db.add(Notification(tenant_id=h.user.tenant_id, user_id=uid_, client_id=e.client_id,
                                  text=f"ESCALATION: stage {s.seq} ({s.key}) of {e.number or e.title}: {reason}"[:400], created_at=ts_now()))
    else:
        raise HttpError(400, "action must be start, submit, approve, return, reject, reopen or escalate")
    s.updated_at = ts_now(); h.db.commit(); add_event(h, "stage", s.id, act, level=s.seq, reason=reason)
    allst = h.db.query(EngagementStage).filter_by(engagement_id=e.id).all()
    e.progress = round(sum(1 for x in allst if x.status == "approved") * 100 / len(allst))
    if act == "start" and e.status == "planning" and s.seq >= 9: e.status = "fieldwork"
    if s.key == "partner_review" and s.status == "approved": e.status = "review"
    if s.key == "archiving" and s.status == "approved": e.status = "completed"
    h.db.commit()
    return stage_row(h, s, user_names(h))

# ====================================================================== comments / review notes (generic)
ENTITY_MODEL = {"working_paper": WorkingPaper, "stage": EngagementStage, "finding": Finding, "engagement": Engagement, "adjusting_entry": AdjustingEntry}

@route("POST", "/api/comments")
def comment_new(h):
    b = h.body(); et = need_str(b, "entity_type"); eid = need_str(b, "entity_id"); kind = b.get("kind", "comment")
    if et not in ENTITY_MODEL: raise HttpError(400, "unknown entity type")
    if kind not in ("comment", "review_note"): raise HttpError(400, "kind must be comment or review_note")
    h.need("audit.review" if kind == "review_note" else "audit.write")
    obj = h.get_or_404(ENTITY_MODEL[et], eid)
    c = Comment(tenant_id=h.user.tenant_id, entity_type=et, entity_id=obj.id, kind=kind, user_id=h.user.id, body=need_str(b, "body")); h.db.add(c); h.db.commit()
    h.audit("comment_added", et, obj.id, {"kind": kind})
    if kind == "review_note":
        from . import emailer
        target = getattr(obj, "preparer_id", None) or getattr(obj, "assigned_user_id", None)
        u2 = h.db.get(User, target) if target else None
        if u2 and u2.id != h.user.id:
            emailer.notify(h, "review_note", user_id=u2.id, to_email=u2.email, to_name=u2.name,
                           context={"Entity": et, "Note": (c.body or "")[:200]}, dedupe_key="review_note:" + c.id)
    return row(c)

@route("GET", "/api/comments")
def comment_list(h):
    h.need("audit.read"); et, eid = h.get_argument("entity_type", ""), h.get_argument("entity_id", "")
    if et not in ENTITY_MODEL: raise HttpError(400, "unknown entity type")
    h.get_or_404(ENTITY_MODEL[et], eid); names = user_names(h)
    return [{**row(c), "user": (names.get(c.user_id) or {}).get("name")} for c in h.db.query(Comment).filter_by(tenant_id=h.user.tenant_id, entity_type=et, entity_id=eid).order_by(Comment.created_at).all()]

@route("POST", r"/api/comments/([0-9a-f]+)/resolve")
def comment_resolve(h, i):
    h.need("audit.write"); c = h.db.query(Comment).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not c: raise HttpError(404, "not found")
    if c.kind == "review_note" and h.user.id == c.user_id: raise HttpError(409, "the reviewer who raised a note cannot resolve it; the preparer responds, the reviewer clears via a new review")
    c.resolved = True; h.db.commit(); h.audit("comment_resolved", c.entity_type, c.entity_id, {"comment": c.id}); return row(c)

@route("GET", "/api/approvals")
def approvals(h):
    h.need("audit.read"); et, eid = h.get_argument("entity_type", ""), h.get_argument("entity_id", ""); names = user_names(h)
    return [{"action": a.action, "level": a.level, "user": (names.get(a.user_id) or {}).get("name"), "role": a.user_role, "reason": a.reason, "version": a.version, "at": a.ts} for a in events(h, et, eid)]

# ====================================================================== working papers
WP_CATEGORIES = {"A": ("General Audit", "المراجعة العامة", None), "B": ("Risk Assessment", "تقييم المخاطر", None), "C": ("Cash and Bank", "النقد والبنوك", "cash_bank"),
                 "D": ("Accounts Receivable", "الذمم المدينة", "receivables"), "E": ("Inventory", "المخزون", "inventory"), "F": ("Fixed Assets", "الأصول الثابتة", "fixed_assets"),
                 "G": ("Accounts Payable", "الذمم الدائنة", "payables"), "H": ("Revenue", "الإيرادات", "revenue"), "I": ("Expenses", "المصروفات", "expenses"), "J": ("Payroll", "الرواتب", "payroll"),
                 "K": ("Loans and Financing", "القروض والتمويل", "loans"), "L": ("Equity", "حقوق الملكية", "equity"), "M": ("Related Parties", "الأطراف ذات العلاقة", "related_parties"),
                 "N": ("Tax and Zakat", "الضريبة والزكاة", "tax_accounts"), "O": ("Financial Statements", "القوائم المالية", None), "P": ("Audit Completion", "إنجاز المراجعة", None)}
WP_EDIT = ["title", "account_ref", "opening", "debit", "credit", "objectives", "risk_assessment", "procedures", "sample_details", "evidence_refs", "findings_text", "conclusion"]
WP_MONEY = ("opening", "debit", "credit")
WP_EDITABLE_STATUS = ("draft", "returned")

@route("GET", "/api/working-paper-categories")
def wp_cats(h):
    h.need("audit.read"); return [{"ref": k, "title_en": v[0], "title_ar": v[1]} for k, v in WP_CATEGORIES.items()]

def wp_snapshot(w):
    return {k: getattr(w, k) for k in WP_EDIT + ["closing", "status", "version"]}

def wp_row(h, w, full=True):
    names = user_names(h); r = row(w)
    r.update({"category_en": WP_CATEGORIES[w.ref_letter][0], "category_ar": WP_CATEGORIES[w.ref_letter][1], "preparer": (names.get(w.preparer_id) or {}).get("name"),
              "reviewer": (names.get(w.reviewer_id) or {}).get("name"), "approval_status": w.status})
    if full:
        r["attachments"] = [{"link_id": l.id, "document_id": l.document_id} for l in h.db.query(EvidenceLink).filter_by(tenant_id=w.tenant_id, link_type="workpaper", link_ref=w.id).all()]
        r["open_review_notes"] = h.db.query(Comment).filter_by(tenant_id=w.tenant_id, entity_type="working_paper", entity_id=w.id, kind="review_note", resolved=False).count()
        nxt = (w.required_levels or [])[w.approval_level] if w.status in ("submitted", "in_review") and w.approval_level < len(w.required_levels or []) else None
        r["next_review_level"] = nxt; r["next_reviewer_role"] = sec.LEVEL_NAME.get(nxt)
    return r

def wp_apply(w, b):
    changed = {}
    for k in WP_EDIT:
        if k not in b: continue
        v = b[k]
        if k in WP_MONEY: v = q2(D(v)) if v not in (None, "") else D(0)
        elif k == "evidence_refs":
            if not isinstance(v, list): raise HttpError(400, "evidence_refs must be a list")
            v = [str(x) for x in v]
        else: v = None if v is None else str(v)
        if getattr(w, k) != v:
            changed[k] = v; setattr(w, k, v)
    w.closing = q2(D(w.opening) + D(w.debit) - D(w.credit))
    return changed

@route("POST", "/api/working-papers")
def wp_create(h):
    b = need_body(h, "audit.write"); e = h.get_or_404(Engagement, need_str(b, "engagement_id")); letter = need_str(b, "ref_letter").upper()
    if letter not in WP_CATEGORIES: raise HttpError(400, "reference must be A to P")
    if e.archived or e.status == "completed": raise HttpError(409, "engagement is closed")
    n = h.db.query(WorkingPaper).filter_by(engagement_id=e.id, ref_letter=letter).count() + 1
    en, ar, tpl = WP_CATEGORIES[letter]
    t = audit_eng.TEMPLATES.get(tpl) if tpl else None
    w = WorkingPaper(tenant_id=h.user.tenant_id, engagement_id=e.id, ref_letter=letter, number=f"{letter}-{n}", title=b.get("title") or en, status="draft", version=1, evidence_refs=[],
                     opening=D(0), debit=D(0), credit=D(0), closing=D(0), objectives=(t[2] if t else ""), procedures=("\n".join(t[3]) if t else ""), preparer_id=h.user.id, approval_level=0,
                     required_levels=[], updated_at=ts_now())
    h.db.add(w); h.db.flush(); wp_apply(w, {k: b[k] for k in WP_EDIT if k in b and k != "title"})
    h.db.add(WorkingPaperVersion(tenant_id=w.tenant_id, wp_id=w.id, version=1, snapshot=wp_snapshot(w), saved_by=h.user.id, saved_at=ts_now(), note="created"))
    h.db.commit(); h.audit("working_paper_created", "working_paper", w.id, {"number": w.number}); return wp_row(h, w)

@route("GET", "/api/working-papers")
def wp_list2(h):
    h.need("audit.read"); q = h.db.query(WorkingPaper).filter_by(tenant_id=h.user.tenant_id)
    for k in ("engagement_id", "ref_letter", "status"):
        if h.get_argument(k, None): q = q.filter(getattr(WorkingPaper, k) == h.get_argument(k))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, WorkingPaper.title, WorkingPaper.number)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"ref_letter": WorkingPaper.ref_letter, "number": WorkingPaper.number, "status": WorkingPaper.status, "updated_at": WorkingPaper.updated_at, "created_at": WorkingPaper.created_at},
                                default_sort=WorkingPaper.number, serializer=lambda w: wp_row(h, w, full=False))
    return [wp_row(h, w, full=False) for w in q.order_by(WorkingPaper.ref_letter, WorkingPaper.number).all()]

@route("GET", r"/api/working-papers/([0-9a-f]+)")
def wp_get(h, i):
    h.need("audit.read"); w = h.db.query(WorkingPaper).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not w: raise HttpError(404, "not found")
    return wp_row(h, w)

@route("PUT", r"/api/working-papers/([0-9a-f]+)")
def wp_save(h, i):
    """Autosave endpoint. Optimistic concurrency: the client sends base_version; a stale base is a 409 with the current version so nothing is overwritten."""
    b = need_body(h, "audit.write"); w = h.db.query(WorkingPaper).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not w: raise HttpError(404, "not found")
    if w.locked or w.status not in WP_EDITABLE_STATUS: raise HttpError(409, f"working paper is {w.status} and locked; return it for correction or reopen it first")
    if b.get("base_version") is not None and int(b["base_version"]) != w.version:
        raise HttpError(409, "someone saved a newer version; reload before editing", code="version_conflict", current_version=w.version)
    snap_before = wp_snapshot(w)
    try: changed = wp_apply(w, b)
    except ValueError as ex: h.db.rollback(); raise HttpError(400, str(ex))
    if not changed:
        return wp_row(h, w)
    w.version += 1; w.updated_at = ts_now()
    h.db.add(WorkingPaperVersion(tenant_id=w.tenant_id, wp_id=w.id, version=w.version, snapshot=wp_snapshot(w), saved_by=h.user.id, saved_at=ts_now(), note=b.get("note") or "autosave"))
    h.db.commit(); h.audit("working_paper_saved", "working_paper", w.id, {"version": w.version, "fields": sorted(changed)}); return wp_row(h, w)

@route("GET", r"/api/working-papers/([0-9a-f]+)/versions")
def wp_versions(h, i):
    h.need("audit.read"); w = h.db.query(WorkingPaper).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not w: raise HttpError(404, "not found")
    names = user_names(h); vs = h.db.query(WorkingPaperVersion).filter_by(wp_id=i, tenant_id=w.tenant_id).order_by(WorkingPaperVersion.version).all()
    out, prev = [], None
    for v in vs:
        diff = sorted(k for k in v.snapshot if k not in ("version", "status") and (prev is None or prev.get(k) != v.snapshot.get(k)))
        out.append({"version": v.version, "saved_by": (names.get(v.saved_by) or {}).get("name"), "saved_at": v.saved_at, "note": v.note, "changed_fields": diff, "snapshot": v.snapshot}); prev = v.snapshot
    return out

@route("POST", r"/api/working-papers/([0-9a-f]+)/action")
def wp_action(h, i):
    b = need_body(h, "audit.write"); w = h.db.query(WorkingPaper).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not w: raise HttpError(404, "not found")
    e = h.get_or_404(Engagement, w.engagement_id); act = need_str(b, "action"); reason = (b.get("reason") or "").strip() or None
    if act == "submit":
        if w.status not in WP_EDITABLE_STATUS: raise HttpError(409, f"cannot submit a {w.status} working paper")
        missing = [k for k in ("procedures", "conclusion") if not (getattr(w, k) or "").strip()]
        if missing: raise HttpError(409, "cannot submit without: " + ", ".join(missing))
        linked = h.db.query(EvidenceLink).filter_by(tenant_id=w.tenant_id, link_type="workpaper", link_ref=w.id).count()
        if not (w.evidence_refs or linked): raise HttpError(409, "cannot submit without evidence (references or attached documents)")
        rejected = [l.document_id for l in h.db.query(EvidenceLink).filter_by(tenant_id=w.tenant_id, link_type="workpaper", link_ref=w.id).all()
                    if (h.db.get(Document, l.document_id) or Document()).review_status == "rejected"]
        if rejected: raise HttpError(409, "a rejected document is still attached; detach it or replace it")
        w.preparer_id = h.user.id; w.required_levels = [1, 2, 3] if e.risk_level == "high" else [1, 2]; w.approval_level = 0
        w.status, w.locked = "submitted", True
    elif act in ("review", "return", "reject", "reopen"):
        h.need("audit.review")
        if act == "review":
            if w.status not in ("submitted", "in_review"): raise HttpError(409, "working paper is not awaiting review")
            level = w.required_levels[w.approval_level]
            if sec.rank(h.user.role) < level: raise HttpError(403, f"this review level needs {sec.LEVEL_NAME[level]} or above")
            if h.user.id == w.preparer_id: raise HttpError(409, "separation of duties: the preparer cannot review their own working paper")
            cycle = [x for x in events(h, "working_paper", w.id)]
            last_submit = max((n for n, x in enumerate(cycle) if x.action == "submit"), default=-1)
            if any(x.user_id == h.user.id and x.action == "review" for x in cycle[last_submit + 1:]): raise HttpError(409, "separation of duties: each review level must be signed by a different person")
            if h.db.query(Comment).filter_by(tenant_id=w.tenant_id, entity_type="working_paper", entity_id=w.id, kind="review_note", resolved=False).count():
                raise HttpError(409, "unresolved review notes: the preparer must respond or the paper must be returned")
            w.approval_level += 1; w.reviewer_id = h.user.id
            w.status = "approved" if w.approval_level >= len(w.required_levels) else "in_review"
            w.locked = True
            add_event(h, "working_paper", w.id, "review", level=level, reason=reason, version=w.version)
            h.db.commit(); return wp_row(h, w)
        if act == "return":
            if w.status not in ("submitted", "in_review"): raise HttpError(409, "working paper is not awaiting review")
            if not reason: raise HttpError(400, "a reason is required to return a working paper")
            if h.user.id == w.preparer_id: raise HttpError(409, "the preparer cannot return their own working paper")
            w.status, w.locked, w.approval_level = "returned", False, 0
        elif act == "reject":
            if w.status not in ("submitted", "in_review"): raise HttpError(409, "working paper is not awaiting review")
            if not reason: raise HttpError(400, "a reason is required to reject a working paper")
            if sec.rank(h.user.role) < 2: raise HttpError(403, "rejection needs manager level or above")
            w.status, w.locked = "rejected", True
        else:   # reopen
            if w.status not in ("approved", "rejected"): raise HttpError(409, "only approved or rejected working papers can be reopened")
            if sec.rank(h.user.role) < 2: raise HttpError(403, "controlled reopening needs manager level or above")
            if not reason or len(reason) < 10: raise HttpError(400, "reopening needs a documented reason (at least 10 characters)")
            if e.status == "completed" or e.archived: raise HttpError(409, "the engagement is completed; reopen the engagement first")
            w.status, w.locked, w.approval_level = "returned", False, 0; w.version += 1
            h.db.add(WorkingPaperVersion(tenant_id=w.tenant_id, wp_id=w.id, version=w.version, snapshot=wp_snapshot(w), saved_by=h.user.id, saved_at=ts_now(), note="reopened: " + reason))
    else:
        raise HttpError(400, "action must be submit, review, return, reject or reopen")
    w.updated_at = ts_now(); h.db.commit(); add_event(h, "working_paper", w.id, act, level=(w.approval_level or None), reason=reason, version=w.version)
    from . import emailer
    ev = {"submit": "wp_submitted", "review": "wp_approved", "return": "wp_returned", "reject": "wp_rejected"}.get(act)
    if ev:
        targets = {w.reviewer_id} if act == "submit" else {w.preparer_id}
        if act == "review" and w.status != "approved": targets = set()
        for uid_ in targets - {None, h.user.id}:
            u2 = h.db.get(User, uid_)
            if u2: emailer.notify(h, ev, user_id=uid_, to_email=u2.email, to_name=u2.name,
                                  context={"Working paper": w.number or w.title, "Status": w.status, "Reason": reason},
                                  dedupe_key=ev + ":" + w.id + ":" + str(w.version) + ":" + uid_)
    return wp_row(h, w)

# ====================================================================== evidence management
OCR_FIELDS = ["document_number", "date", "amount", "vat_number", "commercial_registration", "supplier_name", "customer_name", "tax_amount", "invoice_line"]

@route("GET", "/api/evidence")
def evidence_search(h):
    h.need("docs.read"); q = h.q(Document)
    for k in ("engagement_id", "client_id", "doc_class", "review_status"):
        if h.get_argument(k, None): q = q.filter(getattr(Document, k) == h.get_argument(k))
    names = user_names(h)
    ser = lambda d: ({**{k: v for k, v in row(d).items() if k != "extracted_text"},
                      "uploader": (names.get(d.uploaded_by) or {}).get("name"),
                      "links": [{"id": l.id, "type": l.link_type, "ref": l.link_ref} for l in h.db.query(EvidenceLink).filter_by(tenant_id=d.tenant_id, document_id=d.id).all()]})
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Document.filename, Document.extracted_text)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Document.created_at, "filename": Document.filename, "size": Document.size, "review_status": Document.review_status, "doc_class": Document.doc_class},
                                default_sort=Document.created_at, serializer=ser)
    s = (h.get_argument("q", "") or "").strip().lower(); out = []
    for d in q.order_by(Document.created_at.desc()).limit(500).all():
        hay = (d.filename + " " + (d.extracted_text or "")).lower()
        if s and s not in hay: continue
        snip = None
        if s and d.extracted_text and s in d.extracted_text.lower():
            p = d.extracted_text.lower().index(s); snip = d.extracted_text[max(0, p - 40):p + 80].replace("\n", " ")
        r = {k: v for k, v in row(d).items() if k != "extracted_text"}
        r["uploader"] = (names.get(d.uploaded_by) or {}).get("name"); r["snippet"] = snip
        r["links"] = [{"id": l.id, "type": l.link_type, "ref": l.link_ref} for l in h.db.query(EvidenceLink).filter_by(tenant_id=d.tenant_id, document_id=d.id).all()]
        out.append(r)
    return out

@route("GET", r"/api/documents/([0-9a-f]+)/preview")
def doc_preview(h, i):
    h.need("docs.read"); d = h.get_or_404(Document, i)
    if d.mime in (".png", ".jpg", ".jpeg"):
        data = sec.fernet(h.app_ctx["settings"].secret_key).decrypt(open(d.storage_path, "rb").read())
        if len(data) > 3_000_000: return {"kind": "none", "note": "image too large to preview, download instead"}
        return {"kind": "image", "mime": "image/png" if d.mime == ".png" else "image/jpeg", "content_b64": base64.b64encode(data).decode(), "extracted_text": (d.extracted_text or "")[:3000], "note": d.extraction_note}
    if d.extracted_text:
        pages = d.extracted_text.split("\f")
        return {"kind": "text", "pages": [p[:4000] for p in pages[:5]], "page_count": len(pages), "note": d.extraction_note}
    return {"kind": "none", "note": d.extraction_note or "no preview available for this type, download instead"}

@route("POST", r"/api/documents/([0-9a-f]+)/review")
def doc_review(h, i):
    b = need_body(h, "evidence.review"); d = h.get_or_404(Document, i); dec = b.get("decision")
    if dec not in ("accepted", "rejected", "pending"): raise HttpError(400, "decision must be accepted, rejected or pending")
    if dec != "pending" and d.uploaded_by == h.user.id: raise HttpError(409, "separation of duties: the uploader cannot accept or reject their own evidence")
    if dec == "rejected" and not (b.get("note") or "").strip(): raise HttpError(400, "a reason is required to reject evidence")
    d.review_status, d.review_note, d.reviewed_by, d.reviewed_at = dec, b.get("note"), h.user.id, ts_now(); h.db.commit()
    add_event(h, "document", d.id, dec, reason=b.get("note"), version=d.version); return {k: v for k, v in row(d).items() if k != "extracted_text"}

@route("POST", r"/api/documents/([0-9a-f]+)/links")
def doc_link(h, i):
    b = need_body(h, "docs.write"); d = h.get_or_404(Document, i); lt = need_str(b, "link_type"); ref = need_str(b, "link_ref")
    if lt not in ("account", "procedure", "finding", "workpaper", "stage"): raise HttpError(400, "link_type must be account, procedure, finding, workpaper or stage")
    model = {"finding": Finding, "workpaper": WorkingPaper, "stage": EngagementStage}.get(lt)
    if model:
        obj = h.get_or_404(model, ref)
        eid = getattr(obj, "engagement_id", None); 
        if eid and d.engagement_id and d.engagement_id != eid: raise HttpError(409, "document belongs to a different engagement")
        if lt == "workpaper" and obj.locked: raise HttpError(409, "working paper is locked; attachments cannot change")
    if h.db.query(EvidenceLink).filter_by(tenant_id=d.tenant_id, document_id=d.id, link_type=lt, link_ref=ref).first(): raise HttpError(409, "already linked")
    l = EvidenceLink(tenant_id=d.tenant_id, document_id=d.id, link_type=lt, link_ref=ref, note=b.get("note"), created_by=h.user.id); h.db.add(l); h.db.commit()
    h.audit("evidence_linked", "document", d.id, {"type": lt, "ref": ref}); return row(l)

@route("GET", r"/api/documents/([0-9a-f]+)/links")
def doc_links(h, i):
    h.need("docs.read"); d = h.get_or_404(Document, i)
    return [row(l) for l in h.db.query(EvidenceLink).filter_by(tenant_id=d.tenant_id, document_id=d.id).all()]

@route("DELETE", r"/api/evidence-links/([0-9a-f]+)")
def link_del(h, i):
    h.need("docs.write"); l = h.db.query(EvidenceLink).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not l: raise HttpError(404, "not found")
    if l.link_type == "workpaper":
        w = h.db.get(WorkingPaper, l.link_ref)
        if w and w.locked: raise HttpError(409, "working paper is locked; attachments cannot change")
    h.db.delete(l); h.db.commit(); h.audit("evidence_unlinked", "document", l.document_id, {"type": l.link_type, "ref": l.link_ref}); return {"ok": True}

@route("GET", r"/api/findings/([0-9a-f]+)/evidence")
def finding_evidence(h, i):
    h.need("findings.read"); f = h.get_or_404(Finding, i)
    links = h.db.query(EvidenceLink).filter_by(tenant_id=f.tenant_id, link_type="finding", link_ref=f.id).all()
    out = []
    for l in links:
        d = h.db.get(Document, l.document_id)
        out.append({"document_id": d.id, "filename": d.filename, "sha256": d.sha256, "review_status": d.review_status, "uploaded_at": d.created_at})
    wp = h.db.get(WorkingPaper, f.workpaper_id) if f.workpaper_id else None
    aj = [row(a) for a in h.db.query(AdjustingEntry).filter_by(tenant_id=f.tenant_id, finding_id=f.id).all()]
    return {"finding": row(f), "evidence": out, "working_paper": (wp_row(h, wp, False) if wp else None), "adjusting_entries": aj,
            "traceable": bool(out) and all(x["review_status"] == "accepted" for x in out)}

@route("GET", r"/api/documents/([0-9a-f]+)/versions")
def doc_versions(h, i):
    h.need("docs.read"); d = h.get_or_404(Document, i); root = d.version_of or d.id
    chain = h.q(Document).filter((Document.id == root) | (Document.version_of == root)).order_by(Document.version).all()
    return [{k: v for k, v in row(x).items() if k != "extracted_text"} for x in chain]

@route("POST", r"/api/documents/([0-9a-f]+)/extract")
def doc_extract(h, i):
    h.need("docs.write"); d = h.get_or_404(Document, i)
    if not d.extracted_text: raise HttpError(409, "no text could be extracted from this document (" + (d.extraction_note or "unknown") + ")")
    h.db.query(ExtractedField).filter_by(tenant_id=d.tenant_id, document_id=d.id, status="unverified").delete()
    found = docs.extract_fields(d.extracted_text)
    for f in found:
        h.db.add(ExtractedField(tenant_id=d.tenant_id, document_id=d.id, field=f["field"], value=f["value"], confidence=f["confidence"], page=f["page"]))
    h.db.commit(); h.audit("fields_extracted", "document", d.id, {"count": len(found)})
    return {"count": len(found), "note": "Extracted values are UNVERIFIED suggestions. A person must verify each one before it is used in a calculation or conclusion."}

@route("GET", r"/api/documents/([0-9a-f]+)/fields")
def doc_fields(h, i):
    h.need("docs.read"); d = h.get_or_404(Document, i); q = h.db.query(ExtractedField).filter_by(tenant_id=d.tenant_id, document_id=d.id)
    if h.get_argument("usable", "0") == "1": q = q.filter(ExtractedField.status == "verified")
    return [row(f) for f in q.order_by(ExtractedField.page, ExtractedField.field).all()]

@route("POST", r"/api/fields/([0-9a-f]+)/verify")
def field_verify(h, i):
    b = need_body(h, "docs.write"); f = h.db.query(ExtractedField).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not f: raise HttpError(404, "not found")
    dec = b.get("decision")
    if dec not in ("verified", "rejected"): raise HttpError(400, "decision must be verified or rejected")
    if dec == "verified" and f.field in ("amount", "tax_amount"):
        try: D(b.get("value", f.value))
        except ValueError: raise HttpError(400, "verified amount is not a number")
    f.status, f.verified_by, f.verified_at = dec, h.user.id, ts_now()
    f.verified_value = b.get("value", f.value) if dec == "verified" else None; h.db.commit(); h.audit("field_" + dec, "document", f.document_id, {"field": f.field}); return row(f)
