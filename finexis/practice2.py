"""v1.1.0 part 2: trial balance tools and statements, sampling, findings and adjusting entries, FX, portal messaging, sessions, practice reports and AI drafts."""
import base64, csv, io, json, re
from datetime import date
from decimal import Decimal
from .app import route, HttpError, row, ROUTES, Ctx
from .practice import route_first, need_str, need_body, add_event, events, user_names, ts_now, tenant_user
from . import security as sec, docs, ai as ai_mod, pagination
from .db import (now, uid, User, Client, Engagement, EngagementStage, WorkingPaper, Comment, Document, EvidenceLink, Finding, Risk, Deliverable, Dataset, DatasetLine,
                 AdjustingEntry, SamplingRun, AccountMap, FxRate, Message, Notification, ModelRun, Session as DbSession)
from .engines import accounting as ac, sampling as smp, statements2 as fs2, fx as fxe
from .engines.money import D, q2, ZERO

# ====================================================================== trial balance: preview, manual entry, mapping, comparative, statements
@route("POST", "/api/datasets/preview")
def ds_preview(h):
    h.need("datasets.write"); b = h.body()
    try: return {"sheets": docs.preview_columns(base64.b64decode(b["content_b64"]), b["filename"], b.get("sheet"))}
    except ValueError as e: raise HttpError(400, str(e))
    except KeyError: raise HttpError(400, "filename and content_b64 are required")

@route("POST", "/api/datasets/manual")
def ds_manual(h):
    h.need("datasets.write"); b = h.body(); c = h.client_ok(b.get("client_id")); lines = b.get("lines")
    if not isinstance(lines, list) or len(lines) < 2: raise HttpError(400, "enter at least two lines")
    maps = {m.code: m for m in h.db.query(AccountMap).filter_by(tenant_id=h.user.tenant_id, client_id=c.id).all()}
    rows = []
    for n, l in enumerate(lines, 1):
        name = str(l.get("name") or "").strip()
        if not name: raise HttpError(400, f"line {n}: account name is required")
        dr, cr = D(l.get("debit")), D(l.get("credit"))
        if dr < 0 or cr < 0: raise HttpError(400, f"line {n}: negative amounts are not allowed")
        code = str(l.get("code") or "").strip(); cat, conf = ac.auto_map(code, name)
        if l.get("category") in ac.CATEGORIES: cat, conf = l["category"], "reviewed"
        elif code in maps: cat, conf = maps[code].category, "mapped"
        rows.append({"code": code, "name": name, "debit": dr, "credit": cr, "category": cat, "mapping_confidence": conf, "source_sheet": "manual entry", "source_row": n})
    v = docs.validate_rows(rows); fp = docs.dataset_fingerprint(rows)
    ds = Dataset(tenant_id=h.user.tenant_id, client_id=c.id, period_label=b.get("period_label"), period_end=b.get("period_end"), currency=b.get("currency", c.currency), created_by=h.user.id,
                 validation={"summary": v["summary"], "issues": v["issues"], "has_errors": v["has_errors"], "fingerprint": fp, "entry": "manual"})
    h.db.add(ds); h.db.flush()
    for r in rows: h.db.add(DatasetLine(dataset_id=ds.id, tenant_id=ds.tenant_id, **r))
    h.db.commit(); h.audit("dataset_manual_entry", "dataset", ds.id, {"rows": len(rows)}); return {**row(ds), "rows": len(rows)}

@route("GET", "/api/account-maps")
def maps_list(h):
    h.need("datasets.read"); cid = h.get_argument("client_id", None); h.client_ok(cid)
    return [row(m) for m in h.db.query(AccountMap).filter_by(tenant_id=h.user.tenant_id, client_id=cid).order_by(AccountMap.code).all()]

@route("POST", "/api/account-maps")
def maps_set(h):
    b = need_body(h, "datasets.write"); c = h.client_ok(b.get("client_id")); code = need_str(b, "code"); cat = b.get("category")
    if cat not in ac.CATEGORIES: raise HttpError(400, "unknown category")
    m = h.db.query(AccountMap).filter_by(tenant_id=h.user.tenant_id, client_id=c.id, code=code).first()
    if m: m.category, m.fs_caption = cat, b.get("fs_caption")
    else: m = AccountMap(tenant_id=h.user.tenant_id, client_id=c.id, code=code, category=cat, fs_caption=b.get("fs_caption"), created_by=h.user.id); h.db.add(m)
    h.db.commit(); h.audit("account_map_set", "client", c.id, {"code": code, "category": cat}); return row(m)

@route("POST", r"/api/datasets/([0-9a-f]+)/apply-maps")
def ds_apply_maps(h, i):
    h.need("datasets.write"); ds = h.get_or_404(Dataset, i)
    if ds.status == "approved": raise HttpError(409, "approved data is locked")
    maps = {m.code: m.category for m in h.db.query(AccountMap).filter_by(tenant_id=ds.tenant_id, client_id=ds.client_id).all()}; n = 0
    for l in h.db.query(DatasetLine).filter_by(dataset_id=i, tenant_id=ds.tenant_id).all():
        if l.code in maps and l.category != maps[l.code]: l.category, l.mapping_confidence = maps[l.code], "mapped"; n += 1
    h.db.commit(); h.audit("maps_applied", "dataset", i, {"changed": n}); return {"changed": n}

def _ds_lines(h, did, need_approved=True):
    ds = h.get_or_404(Dataset, did)
    if need_approved and ds.status != "approved": raise HttpError(409, "dataset is not approved: only approved trial balances feed statements")
    doc = h.db.get(Document, ds.document_id) if ds.document_id else None
    ls = [{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category, "mapping_confidence": l.mapping_confidence, "source_sheet": l.source_sheet,
           "source_row": l.source_row, "document": doc.filename if doc else ds.validation and ds.validation.get("entry")} for l in h.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id).all()]
    return ds, ls

@route("GET", "/api/statements")
def statements(h):
    h.need("datasets.read"); cur, cl = _ds_lines(h, h.get_argument("dataset_id", ""))
    prior, pl = (None, None)
    if h.get_argument("prior_dataset_id", None):
        prior, pl = _ds_lines(h, h.get_argument("prior_dataset_id"))
        if prior.client_id != cur.client_id: raise HttpError(409, "prior dataset belongs to a different client")
        if (prior.period_end or "") >= (cur.period_end or "9999"): raise HttpError(409, "prior dataset must be an earlier period")
    out = fs2.full_set(cl, pl); out["dataset"] = {"id": cur.id, "period": cur.period_label, "period_end": cur.period_end, "currency": cur.currency, "prior": prior.period_label if prior else None}
    return out

@route("GET", "/api/datasets/compare")
def ds_compare(h):
    h.need("datasets.read"); cur, cl = _ds_lines(h, h.get_argument("current", ""), False); pr, pl = _ds_lines(h, h.get_argument("prior", ""), False)
    if cur.client_id != pr.client_id: raise HttpError(409, "datasets belong to different clients")
    return {"current": cur.period_label, "prior": pr.period_label, "rows": fs2.compare(cl, pl, D(h.get_argument("threshold_pct", "20")))}

# ====================================================================== sampling
@route("GET", "/api/sampling/size")
def sampling_size(h):
    h.need("audit.read")
    try:
        n, how = smp.sample_size(h.get_argument("method", "mus"), int(h.get_argument("items")), h.get_argument("value"), h.get_argument("tolerable"), h.get_argument("expected", "0"), int(h.get_argument("confidence", "95")), h.get_argument("risk", "moderate"))
    except (ValueError, TypeError) as e: raise HttpError(400, str(e))
    return {"sample_size": n, "basis": how}

def _population(b):
    if isinstance(b.get("population"), list): return b["population"]
    if b.get("population_csv"):
        rows = list(csv.DictReader(io.StringIO(b["population_csv"].strip())))
        if not rows or "id" not in rows[0] or "amount" not in rows[0]: raise HttpError(400, "population CSV needs id and amount columns")
        return rows
    raise HttpError(400, "provide population (list) or population_csv")

@route("POST", "/api/sampling")
def sampling_run(h):
    b = need_body(h, "sampling.run"); e = h.get_or_404(Engagement, need_str(b, "engagement_id")); method = b.get("method", "mus")
    if method not in smp.METHODS: raise HttpError(400, f"method must be one of {smp.METHODS}")
    try:
        pop = smp.clean_population(_population(b))
        if len(pop) > 20000: raise HttpError(400, "population is limited to 20,000 items per run")
        seed = int(b.get("seed")) if b.get("seed") not in (None, "") else int.from_bytes(__import__("os").urandom(3), "big")
        total = sum((p["amount"] for p in pop), ZERO)
        tol = D(b["tolerable_misstatement"]) if b.get("tolerable_misstatement") not in (None, "") else (D(e.performance_materiality) if e.performance_materiality else None)
        if tol is None: raise HttpError(400, "tolerable misstatement is required (or set performance materiality on the engagement)")
        size_basis = "entered by auditor"
        size = b.get("sample_size")
        if size in (None, ""):
            size, size_basis = smp.sample_size(method, len(pop), total, tol, b.get("expected_misstatement", 0), int(b.get("confidence", 95)), b.get("risk", "moderate"))
        res = smp.select(method, pop, int(size), seed, tolerable=tol, strata=b.get("strata"), key_threshold=b.get("key_threshold"))
    except ValueError as ex: raise HttpError(400, str(ex))
    params = {"sample_size": int(size), "size_basis": size_basis, "tolerable_misstatement": str(tol), "expected_misstatement": str(b.get("expected_misstatement", 0)), "confidence": int(b.get("confidence", 95)),
              "risk": b.get("risk", "moderate"), "materiality": str(e.materiality) if e.materiality else None, "strata": b.get("strata"), "key_threshold": b.get("key_threshold")}
    r = SamplingRun(tenant_id=h.user.tenant_id, engagement_id=e.id, name=b.get("name") or f"{method} sample", method=method, seed=seed, params=params, population=[{**p, "amount": str(p["amount"])} for p in pop],
                    population_hash=res["population_hash"], result=res, created_by=h.user.id)
    h.db.add(r); h.db.commit(); h.audit("sampling_run", "sampling", r.id, {"method": method, "seed": seed, "n": res["selected_count"]})
    return {**{k: v for k, v in row(r).items() if k != "population"}, "disclaimer": "Sampling gives a stated level of assurance about the population. It does not guarantee that all material misstatements are found."}

@route("GET", "/api/sampling")
def sampling_list(h):
    h.need("audit.read"); q = h.db.query(SamplingRun).filter_by(tenant_id=h.user.tenant_id)
    if h.get_argument("engagement_id", None): q = q.filter(SamplingRun.engagement_id == h.get_argument("engagement_id"))
    ser = lambda r: {k: v for k, v in row(r).items() if k not in ("population", "result")} | {"selected_count": (r.result or {}).get("selected_count")}
    if pagination.wanted(h):
        sf = pagination.search_filter(h, SamplingRun.name, SamplingRun.method)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": SamplingRun.created_at, "name": SamplingRun.name, "method": SamplingRun.method},
                                default_sort=SamplingRun.created_at, serializer=ser)
    return [ser(r) for r in q.order_by(SamplingRun.created_at.desc()).all()]

@route("GET", r"/api/sampling/([0-9a-f]+)")
def sampling_get(h, i):
    h.need("audit.read"); r = h.db.query(SamplingRun).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not r: raise HttpError(404, "not found")
    return {k: v for k, v in row(r).items() if k != "population"}

@route("POST", r"/api/sampling/([0-9a-f]+)/replay")
def sampling_replay(h, i):
    """Re-runs the selection from the stored population, seed and parameters and proves it is identical."""
    h.need("audit.read"); r = h.db.query(SamplingRun).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not r: raise HttpError(404, "not found")
    p = r.params
    res = smp.select(r.method, r.population, p["sample_size"], r.seed, tolerable=D(p["tolerable_misstatement"]), strata=p.get("strata"), key_threshold=p.get("key_threshold"))
    return {"identical": json.loads(json.dumps(res["selected"], default=str)) == json.loads(json.dumps(r.result["selected"], default=str)) and res["population_hash"] == r.population_hash, "population_hash": res["population_hash"], "seed": r.seed}

@route("POST", r"/api/sampling/([0-9a-f]+)/evaluate")
def sampling_eval(h, i):
    b = need_body(h, "sampling.run"); r = h.db.query(SamplingRun).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not r: raise HttpError(404, "not found")
    try: ev = smp.evaluate(r.result, b.get("exceptions", []), D(r.params["tolerable_misstatement"]))
    except (ValueError, KeyError) as ex: raise HttpError(400, str(ex))
    r.evaluation = ev; h.db.commit(); h.audit("sampling_evaluated", "sampling", r.id, {"exceptions": ev["exception_count"], "projected": str(ev["projected_misstatement"])}); return ev

# ====================================================================== findings register extras
@route("POST", r"/api/findings/([0-9a-f]+)/status")
def finding_status(h, i):
    b = need_body(h, "findings.write"); f = h.get_or_404(Finding, i); st = b.get("status")
    if st not in ("open", "responded", "resolved", "closed", "accepted_risk"): raise HttpError(400, "invalid status")
    if st in ("closed", "resolved") and not f.management_response: raise HttpError(409, "a management response is required before closing a finding")
    if st == "closed" and sec.rank(h.user.role) < 2: raise HttpError(403, "closing a finding needs manager level or above")
    f.status = st; h.db.commit(); add_event(h, "finding", f.id, "status_" + st, reason=b.get("reason")); return row(f)

# ====================================================================== adjusting entries
@route("POST", "/api/adjusting-entries")
def aje_new(h):
    b = need_body(h, "adjust.write"); e = h.get_or_404(Engagement, need_str(b, "engagement_id"))
    da, ca = need_str(b, "debit_account"), need_str(b, "credit_account")
    if da == ca: raise HttpError(400, "debit and credit accounts must differ")
    amt = D(b.get("amount"))
    if amt <= 0: raise HttpError(400, "amount must be positive")
    if not (b.get("description") or "").strip(): raise HttpError(400, "description is required")
    if b.get("evidence_document_id"):
        d = h.get_or_404(Document, b["evidence_document_id"])
        if d.engagement_id and d.engagement_id != e.id: raise HttpError(409, "evidence belongs to a different engagement")
    if b.get("finding_id"):
        f = h.get_or_404(Finding, b["finding_id"])
        if f.engagement_id != e.id: raise HttpError(409, "finding belongs to a different engagement")
    n = h.db.query(AdjustingEntry).filter_by(engagement_id=e.id).count() + 1
    a = AdjustingEntry(tenant_id=h.user.tenant_id, engagement_id=e.id, ref=f"AJE-{n:03d}", description=b["description"], debit_account=da, credit_account=ca, amount=q2(amt),
                       evidence_document_id=b.get("evidence_document_id"), finding_id=b.get("finding_id"), created_by=h.user.id)
    h.db.add(a); h.db.commit(); h.audit("aje_created", "adjusting_entry", a.id, {"ref": a.ref, "amount": str(a.amount)}); return row(a)

@route("GET", "/api/adjusting-entries")
def aje_list(h):
    h.need("audit.read"); q = h.db.query(AdjustingEntry).filter_by(tenant_id=h.user.tenant_id)
    if h.get_argument("engagement_id", None): q = q.filter(AdjustingEntry.engagement_id == h.get_argument("engagement_id"))
    if h.get_argument("status", None): q = q.filter(AdjustingEntry.status == h.get_argument("status"))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, AdjustingEntry.ref, AdjustingEntry.debit_account, AdjustingEntry.credit_account, AdjustingEntry.description)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"ref": AdjustingEntry.ref, "amount": AdjustingEntry.amount, "status": AdjustingEntry.status, "created_at": AdjustingEntry.created_at},
                                default_sort=AdjustingEntry.ref, serializer=row)
    return [row(a) for a in q.order_by(AdjustingEntry.ref).all()]

@route("POST", r"/api/adjusting-entries/([0-9a-f]+)/action")
def aje_action(h, i):
    b = need_body(h, "adjust.write"); a = h.get_or_404(AdjustingEntry, i); act = need_str(b, "action"); reason = (b.get("reason") or "").strip() or None
    if act == "submit":
        if a.status not in ("proposed",): raise HttpError(409, f"entry is {a.status}")
        if a.created_by != h.user.id and sec.rank(h.user.role) < 1: raise HttpError(403, "only the preparer or a senior can submit")
        if not a.evidence_document_id: raise HttpError(409, "an adjusting entry needs supporting evidence before submission")
        d = h.db.get(Document, a.evidence_document_id)
        if not d or d.review_status != "accepted": raise HttpError(409, "the supporting document must be reviewed and accepted first")
        a.status = "submitted"
    elif act in ("approve", "reject"):
        h.need("adjust.approve")
        if a.status != "submitted": raise HttpError(409, "only submitted entries can be decided")
        if a.created_by == h.user.id: raise HttpError(409, "separation of duties: the preparer cannot approve their own entry")
        if sec.rank(h.user.role) < 2: raise HttpError(403, "approval needs manager level or above")
        if act == "reject" and not reason: raise HttpError(400, "a reason is required to reject")
        a.status = "approved" if act == "approve" else "rejected"; a.approved_by = h.user.id
    elif act == "classify":
        h.need("adjust.approve")
        if a.status != "approved": raise HttpError(409, "only approved entries can be classified")
        cl = b.get("classification")
        if cl not in ("adjusted", "unadjusted", "waived"): raise HttpError(400, "classification must be adjusted, unadjusted or waived")
        if cl != "adjusted" and not reason: raise HttpError(400, "a reason is required to leave a misstatement unadjusted or waived")
        a.classification = cl
    elif act == "post":
        h.need("adjust.approve")
        if a.status != "approved": raise HttpError(409, "only approved entries can be posted")
        if a.classification != "adjusted": raise HttpError(409, "only entries classified as adjusted are posted")
        a.posting_status = "posted_to_audit_schedule"   # internal audit schedule only; nothing is sent to any accounting system
    else:
        raise HttpError(400, "action must be submit, approve, reject, classify or post")
    h.db.commit(); add_event(h, "adjusting_entry", a.id, act, reason=reason); return row(a)

@route("GET", r"/api/engagements/([0-9a-f]+)/misstatements")
def misstatements(h, i):
    """Schedules of adjusted and unadjusted differences."""
    h.need("audit.read"); e = h.get_or_404(Engagement, i)
    es = h.db.query(AdjustingEntry).filter_by(engagement_id=i, tenant_id=e.tenant_id, status="approved").all()
    adj = [x for x in es if x.classification == "adjusted"]; un = [x for x in es if x.classification == "unadjusted"]
    tot = lambda xs: q2(sum((D(x.amount) for x in xs), ZERO))
    mat = D(e.materiality) if e.materiality else None; pm = D(e.performance_materiality) if e.performance_materiality else None
    return {"adjusted": [row(x) for x in adj], "unadjusted": [row(x) for x in un], "total_adjusted": tot(adj), "total_unadjusted": tot(un),
            "overall_materiality": q2(mat) if mat else None, "unadjusted_exceeds_materiality": bool(mat and D(tot(un)) > mat),
            "note": "Unadjusted differences must be evaluated individually and in aggregate against materiality by the engagement partner. Nothing is posted to client books."}

# ====================================================================== FX
@route("POST", "/api/fx/rates")
def fx_set(h):
    b = need_body(h, "fx.write"); base, quote = need_str(b, "base").upper(), need_str(b, "quote").upper()
    if base not in fxe.CURRENCIES or quote not in fxe.CURRENCIES or base == quote: raise HttpError(400, "base and quote must be two different currencies from " + ", ".join(fxe.CURRENCIES))
    d = need_str(b, "rate_date")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", d): raise HttpError(400, "rate_date must be YYYY-MM-DD")
    r_ = D(b.get("rate"))
    if r_ <= 0: raise HttpError(400, "rate must be positive")
    src = need_str(b, "source")
    if h.db.query(FxRate).filter_by(tenant_id=h.user.tenant_id, rate_date=d, base=base, quote=quote).first(): raise HttpError(409, "a rate for this pair and date already exists; rates are immutable, load a new date")
    x = FxRate(tenant_id=h.user.tenant_id, rate_date=d, base=base, quote=quote, rate=r_, source=src, created_by=h.user.id); h.db.add(x); h.db.commit(); h.audit("fx_rate_added", "fx", x.id, {"pair": base + quote, "date": d}); return row(x)

@route("GET", "/api/fx/rates")
def fx_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    h.need("dashboard.read"); q = h.db.query(FxRate).filter_by(tenant_id=h.user.tenant_id)
    if h.get_argument("base", None): q = q.filter(FxRate.base == h.get_argument("base"))
    return [row(r) for r in q.order_by(FxRate.rate_date.desc()).limit(500).all()]

def _rates(h):
    return [{"rate_date": r.rate_date, "base": r.base, "quote": r.quote, "rate": r.rate, "source": r.source} for r in h.db.query(FxRate).filter_by(tenant_id=h.user.tenant_id).all()]

@route("GET", "/api/fx/convert")
def fx_convert(h):
    h.need("dashboard.read")
    try: return fxe.convert(_rates(h), h.get_argument("amount"), h.get_argument("date"), h.get_argument("from").upper(), h.get_argument("to").upper())
    except fxe.RateMissing as e: raise HttpError(404, str(e))
    except ValueError as e: raise HttpError(400, str(e))

@route("POST", "/api/fx/calc")
def fx_calc(h):
    """kind: realized | unrealized | translate. Rates may be given or looked up (rate_date) from loaded dated rates."""
    b = need_body(h, "dashboard.read"); kind = b.get("kind"); rates = _rates(h)
    def rate(k, ccy_from, ccy_to, date_k):
        if b.get(k) not in (None, ""): return D(b[k]), {"source": "entered by user"}
        try: r = fxe.lookup(rates, b[date_k], ccy_from, ccy_to); return r["rate"], r
        except fxe.RateMissing as e: raise HttpError(404, str(e))
        except KeyError: raise HttpError(400, f"provide {k} or {date_k}")
    try:
        if kind in ("realized", "unrealized"):
            ccy, func = b.get("currency", "USD"), b.get("functional_currency", "SAR")
            bk, bi = rate("booking_rate", ccy, func, "booking_date")
            if kind == "realized":
                sr, si = rate("settlement_rate", ccy, func, "settlement_date"); out = fxe.realized(b["amount"], bk, sr, b.get("direction", "receivable")); out["rates"] = {"booking": str(bk), "settlement": str(sr), "sources": [bi.get("source"), si.get("source")]}
            else:
                cr, ci = rate("closing_rate", ccy, func, "closing_date"); out = fxe.unrealized(b["amount"], bk, cr, b.get("direction", "receivable")); out["rates"] = {"booking": str(bk), "closing": str(cr), "sources": [bi.get("source"), ci.get("source")]}
            return out
        if kind == "translate":
            h.client_ok(b.get("client_id")); ds, ls = _ds_lines(h, b["dataset_id"]); func, pres = b.get("functional_currency", ds.currency), b.get("presentation_currency", "SAR")
            cl, ci = rate("closing_rate", func, pres, "closing_date"); av, ai_ = rate("average_rate", func, pres, "average_date"); hi, hi_ = rate("historical_equity_rate", func, pres, "historical_date")
            out = fxe.translate_tb(ls, cl, av, hi); out["functional_currency"], out["presentation_currency"] = func, pres; out["sources"] = [ci.get("source"), ai_.get("source"), hi_.get("source")]; return out
    except (ValueError, KeyError) as e:
        if isinstance(e, HttpError): raise
        raise HttpError(400, str(e) if not isinstance(e, KeyError) else f"missing field {e}")
    raise HttpError(400, "kind must be realized, unrealized or translate")

# ====================================================================== portal messaging and notifications
@route("POST", "/api/messages")
def msg_new(h):
    if not h.user: raise HttpError(401, "authentication required")
    b = h.body()
    if h.user.role == "client_user": h.need("portal.access"); cid = h.user.client_id
    else: h.need("messages.write"); cid = h.client_ok(b.get("client_id")).id
    body = need_str(b, "body")
    if len(body) > 5000: raise HttpError(400, "message too long")
    if b.get("engagement_id"): h.get_or_404(Engagement, b["engagement_id"])
    m = Message(tenant_id=h.user.tenant_id, client_id=cid, engagement_id=b.get("engagement_id"), sender_id=h.user.id, sender_role=h.user.role, body=body); h.db.add(m)
    if h.user.role == "client_user":
        for u in h.db.query(User).filter(User.tenant_id == h.user.tenant_id, User.role.in_(["audit_manager", "engagement_partner", "managing_partner"]), User.active.is_(True)).all():
            h.db.add(Notification(tenant_id=h.user.tenant_id, user_id=u.id, client_id=cid, text="New client message"))
    else:
        for u in h.db.query(User).filter_by(tenant_id=h.user.tenant_id, client_id=cid, role="client_user", active=True).all():
            h.db.add(Notification(tenant_id=h.user.tenant_id, user_id=u.id, client_id=cid, text="New message from your audit team"))
    h.db.commit(); h.audit("message_sent", "client", cid); return row(m)

@route("GET", "/api/messages")
def msg_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    if h.user.role == "client_user": h.need("portal.access"); cid = h.user.client_id
    else: h.need("messages.write"); cid = h.client_ok(h.get_argument("client_id", None)).id
    names = user_names(h)
    q = h.db.query(Message).filter_by(tenant_id=h.user.tenant_id, client_id=cid)
    ser = lambda m: {**row(m), "sender": (names.get(m.sender_id) or {}).get("name")}
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Message.body)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Message.created_at}, default_sort=Message.created_at, serializer=ser)
    return [ser(m) for m in q.order_by(Message.created_at).all()]

@route("GET", "/api/notifications")
def notif_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    q = h.db.query(Notification).filter_by(tenant_id=h.user.tenant_id, user_id=h.user.id)
    if h.get_argument("unread", "0") == "1": q = q.filter(Notification.read.is_(False))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Notification.text)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Notification.created_at, "read": Notification.read}, default_sort=Notification.created_at, serializer=row)
    return [row(n) for n in q.order_by(Notification.created_at.desc()).limit(50).all()]

@route("POST", r"/api/notifications/([0-9a-f]+)/read")
def notif_read(h, i):
    if not h.user: raise HttpError(401, "authentication required")
    n = h.db.query(Notification).filter_by(id=i, tenant_id=h.user.tenant_id, user_id=h.user.id).first()
    if not n: raise HttpError(404, "not found")
    n.read = True; h.db.commit(); return row(n)

@route("GET", "/api/portal/queries")
def portal_queries(h):
    h.need("portal.access"); from .db import InfoRequest
    q = h.q(InfoRequest).filter(InfoRequest.client_id == h.user.client_id, InfoRequest.kind == "query")
    if pagination.wanted(h):
        sf = pagination.search_filter(h, InfoRequest.title, InfoRequest.description, InfoRequest.response)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": InfoRequest.created_at, "title": InfoRequest.title, "status": InfoRequest.status, "due_date": InfoRequest.due_date},
                                default_sort=InfoRequest.created_at, serializer=row)
    return [row(r) for r in q.all()]

# ====================================================================== sessions
@route("GET", "/api/auth/sessions")
def sess_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    return [{"id": s.id, "created_at": s.created_at, "expires_at": s.expires_at, "current": h.sess is not None and s.id == h.sess.id} for s in h.db.query(DbSession).filter_by(user_id=h.user.id, revoked=False).all() if s.expires_at > now().isoformat()]

@route("POST", "/api/auth/sessions/revoke-others")
def sess_revoke(h):
    if not h.user: raise HttpError(401, "authentication required")
    n = 0
    for s in h.db.query(DbSession).filter_by(user_id=h.user.id, revoked=False).all():
        if h.sess is None or s.id != h.sess.id: s.revoked = True; n += 1
    h.db.commit(); h.audit("sessions_revoked", "user", h.user.id, {"count": n}); return {"revoked": n}

# ====================================================================== dashboard v2 (practice KPIs)
@route("GET", "/api/practice/dashboard")
def practice_dash(h):
    h.need("dashboard.read"); today = date.today().isoformat()
    cs = [c for c in h.q(Client).all() if not c.archived]; es = [e for e in h.q(Engagement).all() if not e.archived]
    active = [e for e in es if e.status != "completed"]
    stages = h.db.query(EngagementStage).filter_by(tenant_id=h.user.tenant_id).all()
    overdue_st = [s for s in stages if s.due_date and s.status != "approved" and s.due_date < today]
    wps = h.db.query(WorkingPaper).filter_by(tenant_id=h.user.tenant_id).all()
    pending_wp = [w for w in wps if w.status in ("submitted", "in_review")]
    fl = h.q(Finding).all(); open_f = [f for f in fl if f.status in ("open", "responded")]
    load = {}
    for s in stages:
        if s.assigned_user_id and s.status in ("in_progress", "returned", "submitted"): load[s.assigned_user_id] = load.get(s.assigned_user_id, 0) + 1
    for w in wps:
        if w.status in ("draft", "returned") and w.preparer_id: load[w.preparer_id] = load.get(w.preparer_id, 0) + 1
    names = user_names(h)
    tot_stages = len(stages); done = sum(1 for s in stages if s.status == "approved")
    return {"active_clients": len(cs), "active_engagements": len(active), "pending_reviews": len(pending_wp) + len([s for s in stages if s.status == "submitted"]),
            "overdue_tasks": len(overdue_st), "open_findings": len(open_f), "engagement_revenue": q2(sum((D(e.contract_value) for e in es if e.contract_value), ZERO)),
            "engagement_revenue_active": q2(sum((D(e.contract_value) for e in active if e.contract_value), ZERO)),
            "team_workload": sorted([{"user": (names.get(k) or {}).get("name", k), "open_items": v} for k, v in load.items()], key=lambda x: -x["open_items"]),
            "completion_rate": round(done * 100 / tot_stages) if tot_stages else None, "high_risk_engagements": len([e for e in active if e.risk_level == "high"]),
            "basis": {"completion_rate": "approved workflow stages / all stages on audit engagements", "engagement_revenue": "sum of contract values entered on engagements (not invoiced revenue)"}}
