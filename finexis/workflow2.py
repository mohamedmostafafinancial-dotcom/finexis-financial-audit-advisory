"""v1.2.0 audit workflow improvements: reopen with reason, reviewer/manager reassignment, due-date changes, overdue escalation,
completion checklist and final locking. Every action needs a reason where it weakens a control and is written to the hash-chained audit log."""
from datetime import date
from .app import route, HttpError, row
from . import security as sec
from .practice import need_str, need_body, add_event, tenant_user
from .db import now, User, Engagement, EngagementStage, WorkingPaper, Finding, AdjustingEntry, Notification, Deliverable

SENIOR = ("system_admin", "managing_partner", "engagement_partner")
LEAD = SENIOR + ("audit_manager",)

def _eng(h, i):
    e = h.get_or_404(Engagement, i)
    if h.user.role == "client_user": raise HttpError(403, "forbidden")
    return e

def _notify(h, user_id, text, client_id=None):
    if user_id: h.db.add(Notification(tenant_id=h.user.tenant_id, user_id=user_id, client_id=client_id, text=text[:400]))

def checklist(h, e):
    wps = h.q(WorkingPaper).filter(WorkingPaper.engagement_id == e.id).all()
    stages = h.db.query(EngagementStage).filter_by(engagement_id=e.id, tenant_id=h.user.tenant_id).all()
    fnd = h.q(Finding).filter(Finding.engagement_id == e.id).all()
    items = []
    def add(key, ok, detail): items.append({"key": key, "ok": bool(ok), "detail": detail})
    add("working_papers_approved", wps and all(w.status == "approved" for w in wps), f"{sum(w.status == 'approved' for w in wps)}/{len(wps)} approved")
    if e.service_category == "external_audit":
        add("stages_approved", stages and all(s.status == "approved" for s in stages), f"{sum(s.status == 'approved' for s in stages)}/{len(stages)} stages approved")
    add("materiality_set", e.materiality is not None, "materiality recorded" if e.materiality is not None else "materiality not recorded")
    add("partner_assigned", e.partner_id, "engagement partner assigned" if e.partner_id else "no engagement partner")
    add("manager_assigned", e.manager_id, "manager assigned" if e.manager_id else "no manager")
    add("findings_addressed", all(f.status in ("resolved", "closed", "accepted") for f in fnd) if fnd else True, f"{len(fnd)} finding(s)")
    return {"engagement_id": e.id, "items": items, "ready": all(i["ok"] for i in items),
            "opinion": "NOT GENERATED. The checklist never issues or implies an audit opinion."}

@route("GET", r"/api/engagements/([0-9a-f]+)/checklist")
def eng_checklist(h, i):
    h.need("engagements.read"); return checklist(h, _eng(h, i))

@route("POST", r"/api/engagements/([0-9a-f]+)/reopen")
def eng_reopen(h, i):
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in LEAD: raise HttpError(403, "only managers and partners can reopen an engagement")
    reason = need_str(b, "reason")
    if len(reason) < 10: raise HttpError(400, "reason must be at least 10 characters")
    if e.locked: raise HttpError(409, "engagement is finally locked; unlock it first")
    if e.status != "completed": raise HttpError(409, "only completed engagements can be reopened")
    e.status = "review"; h.db.commit()
    add_event(h, "engagement", e.id, "reopened", reason=reason)
    for uid_ in {e.partner_id, e.manager_id} - {None, h.user.id}: _notify(h, uid_, f"Engagement {e.number or e.title} reopened: {reason}", e.client_id)
    h.db.commit(); return row(e)

@route("POST", r"/api/engagements/([0-9a-f]+)/lock")
def eng_lock(h, i):
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in SENIOR: raise HttpError(403, "only a partner or administrator can finally lock an engagement")
    if e.locked: raise HttpError(409, "already locked")
    if e.status != "completed": raise HttpError(409, "only completed engagements can be locked")
    e.locked = True; h.db.commit(); add_event(h, "engagement", e.id, "locked", reason=b.get("reason")); return row(e)

@route("POST", r"/api/engagements/([0-9a-f]+)/unlock")
def eng_unlock(h, i):
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in ("system_admin", "managing_partner"): raise HttpError(403, "only the managing partner or administrator can unlock")
    reason = need_str(b, "reason")
    if len(reason) < 10: raise HttpError(400, "reason must be at least 10 characters")
    if not e.locked: raise HttpError(409, "engagement is not locked")
    e.locked = False; h.db.commit(); add_event(h, "engagement", e.id, "unlocked", reason=reason); return row(e)

@route("POST", r"/api/engagements/([0-9a-f]+)/reassign")
def eng_reassign(h, i):
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in LEAD: raise HttpError(403, "only managers and partners can reassign")
    if e.locked or e.archived: raise HttpError(409, "engagement is locked or archived")
    reason = need_str(b, "reason"); changed = {}
    for k in ("partner_id", "manager_id"):
        if k in b:
            if b[k]:
                u = tenant_user(h, b[k])
                if k == "partner_id" and sec.rank(u.role) < 3: raise HttpError(400, "engagement partner must hold a partner role")
                if k == "manager_id" and sec.rank(u.role) < 2: raise HttpError(400, "engagement manager must hold a manager or partner role")
            changed[k] = [getattr(e, k), b[k] or None]; setattr(e, k, b[k] or None); _notify(h, b[k], f"You were assigned to engagement {e.number or e.title}", e.client_id)
    if "reviewer_id" in b:   # bulk-replace the reviewer on open stages and unapproved working papers
        rv = b["reviewer_id"]; tenant_user(h, rv); n = 0
        for s in h.db.query(EngagementStage).filter(EngagementStage.engagement_id == e.id, EngagementStage.status != "approved"):
            s.reviewer_id = rv; n += 1
        for w in h.q(WorkingPaper).filter(WorkingPaper.engagement_id == e.id, WorkingPaper.status.in_(("draft", "submitted", "in_review", "returned"))):
            w.reviewer_id = rv; n += 1
        changed["reviewer_id"] = {"to": rv, "items": n}; _notify(h, rv, f"You are now the reviewer for engagement {e.number or e.title}", e.client_id)
    if not changed: raise HttpError(400, "nothing to reassign")
    h.db.commit(); add_event(h, "engagement", e.id, "reassigned", reason=reason); h.audit("engagement_reassigned", "engagements", e.id, changed); return {**row(e), "changes": changed}

@route("POST", r"/api/engagements/([0-9a-f]+)/due-date")
def eng_due(h, i):
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in LEAD: raise HttpError(403, "only managers and partners can change due dates")
    if e.locked or e.archived: raise HttpError(409, "engagement is locked or archived")
    nd = need_str(b, "due_date"); reason = need_str(b, "reason")
    try: date.fromisoformat(nd)
    except ValueError: raise HttpError(400, "due_date must be YYYY-MM-DD")
    old = e.due_date; e.due_date = nd; h.db.commit()
    add_event(h, "engagement", e.id, "due_date_changed", reason=f"{old} -> {nd}: {reason}")
    for uid_ in {e.partner_id, e.manager_id} - {None, h.user.id}: _notify(h, uid_, f"Due date of {e.number or e.title} changed to {nd}", e.client_id)
    h.db.commit(); return row(e)

def run_escalations(h):
    """Notify owners of overdue engagements and stages. Idempotent per day: one notification per (user, text) per day."""
    from . import emailer
    today = now().isoformat()[:10]; out = []
    existing = {(n.user_id, n.text) for n in h.db.query(Notification).filter(Notification.tenant_id == h.user.tenant_id, Notification.created_at >= today)}
    def push(uid_, text, cid):
        if uid_ and (uid_, text[:400]) not in existing:
            existing.add((uid_, text[:400])); _notify(h, uid_, text, cid); out.append({"user_id": uid_, "text": text})
    for e in h.q(Engagement).filter(Engagement.status != "completed", Engagement.archived == False):  # noqa: E712
        if e.due_date and e.due_date < today:
            for uid_ in {e.partner_id, e.manager_id}: push(uid_, f"OVERDUE: engagement {e.number or e.title} was due {e.due_date}", e.client_id)
        for s in h.db.query(EngagementStage).filter(EngagementStage.engagement_id == e.id, EngagementStage.status != "approved"):
            if s.due_date and s.due_date < today:
                for uid_ in {s.assigned_user_id, s.reviewer_id, e.manager_id}: push(uid_, f"OVERDUE: stage {s.seq} ({s.key}) of {e.number or e.title} was due {s.due_date}", e.client_id)
    h.db.commit()
    # email copy of each overdue notification (dedupe per user per day per text)
    from .db import User as _U
    for item in out:
        u2 = h.db.get(_U, item.get("user_id")) if item.get("user_id") else None
        if u2:
            emailer.notify(h, "task_overdue", user_id=u2.id, to_email=u2.email, to_name=u2.name,
                           context={"Task": item.get("text", "")[:200]},
                           dedupe_key="overdue:" + item["user_id"] + ":" + now().isoformat()[:10] + ":" + item.get("text", "")[:60])
    return out

@route("POST", r"/api/engagements/([0-9a-f]+)/complete")
def eng_complete(h, i):
    """Mark an engagement completed: requires a fully satisfied completion checklist (and, for external audits,
    every stage approved). Only a partner or the administrator may complete an engagement."""
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in SENIOR: raise HttpError(403, "only a partner or administrator can mark an engagement completed")
    if e.locked: raise HttpError(409, "engagement is finally locked; unlock it first")
    if e.status == "completed": raise HttpError(409, "engagement is already completed")
    if e.status == "cancelled": raise HttpError(409, "a cancelled engagement cannot be completed")
    chk = checklist(h, e)
    if not chk["ready"]: raise HttpError(409, "completion checklist is not satisfied: " + "; ".join(x["detail"] for x in chk["items"] if not x["ok"]))
    e.status = "completed"; e.progress = 100; h.db.commit()
    add_event(h, "engagement", e.id, "completed", reason=b.get("reason"))
    from . import emailer
    for uid_ in {e.partner_id, e.manager_id} - {None, h.user.id}:
        _notify(h, uid_, f"Engagement {e.number or e.title} marked completed", e.client_id)
        u2 = h.db.get(User, uid_)
        if u2: emailer.notify(h, "engagement_completed", user_id=uid_, to_email=u2.email, to_name=u2.name,
                              context={"Engagement": e.number or e.title}, dedupe_key="eng_completed:" + e.id + ":" + uid_)
    h.db.commit(); return row(e)

@route("POST", r"/api/engagements/([0-9a-f]+)/cancel")
def eng_cancel(h, i):
    """Cancel an open engagement. Requires a documented reason; locked or completed engagements cannot be cancelled."""
    b = need_body(h, "engagements.write"); e = _eng(h, i)
    if h.user.role not in LEAD: raise HttpError(403, "only managers and partners can cancel an engagement")
    if e.locked: raise HttpError(409, "engagement is finally locked; unlock it first")
    if e.status in ("completed", "cancelled"): raise HttpError(409, f"engagement is {e.status}")
    reason = need_str(b, "reason")
    if len(reason) < 10: raise HttpError(400, "reason must be at least 10 characters")
    e.status = "cancelled"; h.db.commit()
    add_event(h, "engagement", e.id, "cancelled", reason=reason)
    for uid_ in {e.partner_id, e.manager_id} - {None, h.user.id}: _notify(h, uid_, f"Engagement {e.number or e.title} cancelled: {reason}", e.client_id)
    h.db.commit(); return row(e)

@route("POST", "/api/workflow/escalations/run")
def escalations(h):
    h.need("audit.review")
    if h.user.role not in LEAD: raise HttpError(403, "managers and partners only")
    sent = run_escalations(h); h.audit("escalations_run", detail={"sent": len(sent)}); return {"sent": len(sent), "notifications": sent}
