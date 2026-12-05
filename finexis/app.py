"""FINEXIS HTTP application (Tornado). A small regex router dispatches JSON endpoints under /api."""
import base64, hashlib, json, os, re, secrets, shutil, subprocess, sys, time
from datetime import timedelta, date
from decimal import Decimal
import tornado.ioloop, tornado.web
from sqlalchemy import func
from . import __version__, calcs, ai, reports, security as sec, docs, loginsec, pagination
from .config import Settings
from .db import (Base, make_engine, make_sessionmaker, now, uid, Tenant, User, Client, Engagement, Dataset, DatasetLine, Document, Workpaper, Finding,
                 ModelRun, Risk, Control, InfoRequest, Deliverable, AuditLog, AccountMap, MfaRecoveryCode, PasswordResetToken, Session as DbSession)
from .engines import accounting as ac, fsa, audit as audit_eng, risk as risk_eng, ifrs, tax
from .engines.money import D, q2

ROUTES = []
def route(method, pattern):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn)); return fn
    return deco

class HttpError(Exception):
    def __init__(self, status, msg, **extra):
        self.status, self.msg, self.extra = status, msg, extra

def enc(o):
    if isinstance(o, Decimal):
        return format(o, "f")
    if hasattr(o, "__table__"):
        return {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name not in ("password_hash", "mfa_secret_enc", "storage_path", "token_hash")}
    return str(o)

def row(o):
    return json.loads(json.dumps(o, default=enc))

class Ctx:
    """Context handed to dataset-based calculators."""
    def __init__(self, db, user):
        self.db, self.user = db, user
    def dataset(self, did):
        ds = self.db.query(Dataset).filter_by(id=did, tenant_id=self.user.tenant_id).first()
        if not ds:
            raise HttpError(404, "dataset not found")
        if ds.status != "approved":
            raise HttpError(409, "dataset is not approved: review and approve the imported data first")
        return ds, self.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id).all()

class Api(tornado.web.RequestHandler):
    def initialize(self, app_ctx):
        self.app_ctx = app_ctx
    def set_default_headers(self):
        self.set_header("X-Content-Type-Options", "nosniff"); self.set_header("X-Frame-Options", "DENY")
        self.set_header("Cache-Control", "no-store"); self.set_header("Referrer-Policy", "no-referrer")
    async def dispatch(self, path):
        db = self.app_ctx["Session"]()
        self.db, self.user, self.sess = db, None, None
        try:
            tok = self.request.headers.get("Authorization", "")[7:] if self.request.headers.get("Authorization", "").startswith("Bearer ") else None
            self.user, self.sess = sec.lookup_session(db, tok)
            for m, rx, fn in ROUTES:
                mt = rx.match(path)
                if m == self.request.method and mt:
                    if self.sess and self.sess.mfa_pending and not path.startswith("/api/auth/"):
                        raise HttpError(403, "MFA enrolment required before using the system", code="mfa_setup_required")
                    out = fn(self, *mt.groups())
                    if out is not None:
                        self.set_header("Content-Type", "application/json"); self.write(json.dumps(out, default=enc, ensure_ascii=False))
                    return
            raise HttpError(404, "no such endpoint")
        except HttpError as e:
            self.set_status(e.status); self.write({"error": e.msg, **e.extra})
        except ValueError as e:
            self.set_status(400); self.write({"error": str(e)})
        except Exception as e:  # never leak internals
            db.rollback(); self.set_status(500); self.write({"error": "internal error"}); print("ERROR", type(e).__name__, e, file=sys.stderr)
        finally:
            db.close()
    get = post = put = delete = dispatch
    def prepare(self):
        pass
    # helpers
    def body(self):
        try:
            return json.loads(self.request.body or b"{}")
        except Exception:
            raise HttpError(400, "invalid JSON")
    def need(self, perm):
        if not self.user:
            raise HttpError(401, "authentication required")
        if not sec.can(self.user.role, perm):
            sec.log(self.db, self.user.tenant_id, self.user.id, "access_denied", detail={"perm": perm, "path": self.request.path})
            raise HttpError(403, "not permitted")
        return self.user
    def admin_only(self, msg="system admin only"):
        if not self.user: raise HttpError(401, "authentication required")
        if self.user.role != "system_admin":
            sec.log(self.db, self.user.tenant_id, self.user.id, "access_denied", detail={"perm": "system_admin", "path": self.request.path})
            raise HttpError(403, msg)
    def audit(self, action, et=None, eid=None, detail=None):
        sec.log(self.db, self.user.tenant_id, self.user.id, action, et, eid, detail)
    def q(self, M):
        q = self.db.query(M).filter(M.tenant_id == self.user.tenant_id)
        if self.user.role == "client_user" and hasattr(M, "client_id"):
            q = q.filter(M.client_id == self.user.client_id)
        return q
    def get_or_404(self, M, i):
        o = self.q(M).filter(M.id == i).first()
        if not o:
            raise HttpError(404, "not found")
        return o
    def client_ok(self, cid):
        c = self.q(Client).filter(Client.id == cid).first() if cid else None
        if not c:
            raise HttpError(404, "client not found")
        return c

# ---------------------------------------------------------------- auth
def _client_ip(h):
    xff = h.request.headers.get("X-Forwarded-For", "")
    return (xff.split(",")[0].strip() or h.request.remote_ip or "")[:64]

@route("POST", "/api/auth/login")
def login(h):
    b = h.body(); db = h.db
    email = (b.get("email") or "").lower().strip()
    ip = _client_ip(h)
    if loginsec.ip_blocked(db, ip):
        loginsec.record(db, email, ip, False)
        sec.log(db, None, None, "login_ip_blocked", detail={"email": email, "ip": ip})
        raise HttpError(429, "too many failed attempts from this network: try again later")
    u = db.query(User).filter_by(email=email).first()

    def register_failure():
        """Every rejected attempt counts toward throttling and lockout, verified password or not."""
        if u:
            u.failed_logins = (u.failed_logins or 0) + 1
            if u.failed_logins >= max(1, loginsec.get_limit(db, "login.max_attempts")):
                mins = loginsec.lockout_minutes(db, u)
                u.locked_until = (now() + timedelta(minutes=mins)).isoformat()
                db.commit(); loginsec.notify_admins_lockout(db, u, ip)
                sec.log(db, u.tenant_id, u.id, "login_locked", detail={"minutes": mins, "ip": ip})
            else:
                db.commit()
            sec.log(db, u.tenant_id, u.id, "login_failed", detail={"ip": ip})
            loginsec.record(db, email, ip, False, u.tenant_id)
        else:
            loginsec.record(db, email, ip, False)

    if u and u.locked_until and u.locked_until > now().isoformat():
        loginsec.record(db, email, ip, False, u.tenant_id)
        raise HttpError(423, "account temporarily locked")
    wait = loginsec.progressive_wait_seconds(db, email) if email else 0
    if wait > 0:
        register_failure()
        raise HttpError(429, f"too many attempts: wait {wait} seconds", retry_after=wait)
    if not u or not u.active or not sec.verify_password(b.get("password") or "", u.password_hash):
        register_failure()
        raise HttpError(401, "invalid credentials")
    s = h.app_ctx["settings"]
    if u.mfa_enabled:
        secret = sec.fernet(s.secret_key).decrypt(u.mfa_secret_enc.encode()).decode()
        if not b.get("otp"):
            raise HttpError(401, "one-time code required", code="mfa_required")
        if not sec.verify_totp(secret, b["otp"]):
            # a one-time recovery code also satisfies MFA; each code is single-use
            digest = hashlib.sha256(str(b["otp"]).strip().lower().encode()).hexdigest()
            rc = db.query(MfaRecoveryCode).filter_by(user_id=u.id, code_hash=digest, used=False).first()
            if rc:
                rc.used = True; db.commit(); sec.log(db, u.tenant_id, u.id, "mfa_recovery_used")
            else:
                sec.log(db, u.tenant_id, u.id, "mfa_failed"); loginsec.record(db, email, ip, False, u.tenant_id)
                raise HttpError(401, "invalid one-time code")
    u.failed_logins = 0; db.commit()
    loginsec.record(db, email, ip, True, u.tenant_id)
    pending = (u.role in s.require_mfa_roles) and not u.mfa_enabled
    tok = sec.create_session(db, u, s.session_hours, mfa_pending=pending)
    sec.log(db, u.tenant_id, u.id, "login", detail={"mfa_pending": pending, "ip": ip})
    return {"token": tok, "mfa_setup_required": pending, "user": me_dict(u)}                                                                                                                                                                                       

def me_dict(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "client_id": u.client_id, "mfa_enabled": bool(u.mfa_enabled), "lang": u.lang,
            "permissions": sorted(sec.PERMISSIONS[u.role]) if u.role != "system_admin" else ["*"]}

@route("GET", "/api/auth/me")
def me(h):
    if not h.user: raise HttpError(401, "authentication required")
    return me_dict(h.user)

@route("POST", "/api/auth/logout")
def logout(h):
    if h.sess:
        h.sess.revoked = True; h.db.commit(); h.audit("logout")
    return {"ok": True}

@route("POST", "/api/auth/mfa/setup")
def mfa_setup(h):
    if not h.user: raise HttpError(401, "authentication required")
    secret = sec.new_totp_secret()
    h.user.mfa_secret_enc = sec.fernet(h.app_ctx["settings"].secret_key).encrypt(secret.encode()).decode(); h.user.mfa_enabled = False; h.db.commit()
    return {"secret": secret, "otpauth_uri": f"otpauth://totp/FINEXIS:{h.user.email}?secret={secret}&issuer=FINEXIS"}

def _issue_recovery_codes(db, user):
    import secrets as _s
    db.query(MfaRecoveryCode).filter_by(user_id=user.id).delete()
    codes = []
    for _ in range(10):
        c = f"{_s.token_hex(2)}-{_s.token_hex(2)}"
        db.add(MfaRecoveryCode(user_id=user.id, code_hash=hashlib.sha256(c.lower().encode()).hexdigest()))
        codes.append(c)
    db.commit()
    return codes

@route("POST", "/api/auth/mfa/confirm")
def mfa_confirm(h):
    if not h.user or not h.user.mfa_secret_enc: raise HttpError(400, "start MFA setup first")
    secret = sec.fernet(h.app_ctx["settings"].secret_key).decrypt(h.user.mfa_secret_enc.encode()).decode()
    if not sec.verify_totp(secret, h.body().get("otp", "")): raise HttpError(400, "invalid code")
    h.user.mfa_enabled = True
    if h.sess: h.sess.mfa_pending = False
    h.db.commit(); h.audit("mfa_enabled")
    codes = _issue_recovery_codes(h.db, h.user)
    return {"ok": True, "recovery_codes": codes, "recovery_note": "each code works once, in place of the authenticator code; store them safely - they are shown only now"}

@route("POST", "/api/auth/mfa/recovery-codes")
def mfa_recovery_regen(h):
    if not h.user: raise HttpError(401, "authentication required")
    if not h.user.mfa_enabled: raise HttpError(400, "MFA is not enabled")
    if not sec.verify_password(h.body().get("password", ""), h.user.password_hash): raise HttpError(401, "password incorrect")
    codes = _issue_recovery_codes(h.db, h.user); h.audit("mfa_recovery_regenerated"); return {"recovery_codes": codes}

@route("POST", "/api/auth/mfa/disable")
def mfa_disable(h):
    if not h.user: raise HttpError(401, "authentication required")
    b = h.body(); target = h.user
    if b.get("user_id") and b["user_id"] != h.user.id:
        h.admin_only("only a system admin can disable MFA for another user")
        target = h.db.query(User).filter_by(id=b["user_id"], tenant_id=h.user.tenant_id).first()
        if not target: raise HttpError(404, "user not found")
    elif not sec.verify_password(b.get("password", ""), h.user.password_hash):
        raise HttpError(401, "password incorrect")
    target.mfa_enabled = False; target.mfa_secret_enc = None
    h.db.query(MfaRecoveryCode).filter_by(user_id=target.id).delete(); h.db.commit()
    h.audit("mfa_disabled", "user", target.id, {"by": h.user.id}); return {"ok": True}

@route("POST", "/api/auth/password")
def change_pw(h):
    if not h.user: raise HttpError(401, "authentication required")
    b = h.body()
    if not sec.verify_password(b.get("current", ""), h.user.password_hash): raise HttpError(401, "current password incorrect")
    if b.get("new") == b.get("current"): raise HttpError(400, "new password must differ from the current one")
    try: sec.check_password_policy(b.get("new", ""))
    except ValueError as e: raise HttpError(400, str(e))
    h.user.password_hash = sec.hash_password(b["new"])
    # a password change ends every other session of this user (a stolen session must not survive it)
    revoked = h.db.query(DbSession).filter(DbSession.user_id == h.user.id, DbSession.id != h.sess.id).delete() if h.sess else 0
    h.db.commit(); h.audit("password_changed", detail={"other_sessions_revoked": revoked}); return {"ok": True, "other_sessions_revoked": revoked}

@route("POST", r"/api/users/([0-9a-f]+)/reset-password")
def admin_reset_pw(h, i):
    h.admin_only("only a system admin can reset another user's password")
    u = h.db.query(User).filter_by(id=i, tenant_id=h.user.tenant_id).first()
    if not u: raise HttpError(404, "user not found")
    try: sec.check_password_policy(h.body().get("new", ""))
    except ValueError as e: raise HttpError(400, str(e))
    u.password_hash = sec.hash_password(h.body()["new"]); u.failed_logins = 0; u.locked_until = None
    n = h.db.query(DbSession).filter(DbSession.user_id == u.id).delete()
    from .db import LoginAttempt   # clear the throttle for this account; the lockout itself stays in the hash-chained audit log
    cleared = h.db.query(LoginAttempt).filter(LoginAttempt.email == u.email.lower(), LoginAttempt.success == False).delete(); h.db.commit()  # noqa: E712
    h.audit("password_reset_by_admin", "user", u.id, {"sessions_revoked": n, "failed_attempts_cleared": cleared}); return {"ok": True, "sessions_revoked": n}

# ---------------------------------------------------------------- self-service password reset (v1.2.1)
RESET_WINDOW_MIN = 60
RESET_MAX_PER_EMAIL = 3
RESET_MAX_PER_IP = 10
RESET_TOKEN_MIN = 30

def _reset_counts(db, email, ip):
    cutoff = (now() - timedelta(minutes=RESET_WINDOW_MIN)).isoformat()
    q = db.query(PasswordResetToken).join(User, User.id == PasswordResetToken.user_id).filter(PasswordResetToken.created_at >= cutoff)
    return q.filter(User.email == email).count(), db.query(PasswordResetToken).filter(PasswordResetToken.created_at >= cutoff, PasswordResetToken.ip == ip).count()

@route("POST", "/api/auth/password/forgot")
def pw_forgot(h):
    """Request a reset link. The response is always generic: it never reveals whether the account exists."""
    b = h.body(); db = h.db
    email = (b.get("email") or "").lower().strip()
    ip = _client_ip(h)
    generic = {"ok": True, "message": "If this email has an active account, a password reset link has been sent. The link works once and expires in 30 minutes."}
    if not email or "@" not in email:
        return generic
    if loginsec.ip_blocked(db, ip):
        raise HttpError(429, "too many attempts from this network: try again later")
    u = db.query(User).filter_by(email=email).first()
    if not u or not u.active:
        loginsec.record(db, email, ip, False)   # unknown accounts still count toward IP throttling
        return generic
    per_email, per_ip = _reset_counts(db, email, ip)
    if per_email >= RESET_MAX_PER_EMAIL or per_ip >= RESET_MAX_PER_IP:
        loginsec.record(db, email, ip, False)
        raise HttpError(429, "too many reset requests: try again later")
    db.query(PasswordResetToken).filter_by(user_id=u.id, used=False).update({"used": True, "used_at": now().isoformat()})   # one active token per user
    token = secrets.token_urlsafe(32)
    t = PasswordResetToken(id=uid(), user_id=u.id, token_hash=hashlib.sha256(token.encode()).hexdigest(),
                           created_at=now().isoformat(), expires_at=(now() + timedelta(minutes=RESET_TOKEN_MIN)).isoformat(), ip=ip)
    db.add(t); db.commit()
    loginsec.record(db, email, ip, True, u.tenant_id)
    sec.log(db, u.tenant_id, u.id, "password_reset_requested", detail={"ip": ip})
    base = b.get("base_url") or (("https" if h.request.protocol == "https" else h.request.protocol) + "://" + h.request.host)
    from . import emailer
    emailer.notify(h, "password_reset", user_id=u.id, to_email=u.email, to_name=u.name,
                   context={"Link": base + "/#reset=" + token, "Expires": "30 minutes / 30 دقيقة",
                            "Note": "If you did not request this, ignore this email. / إن لم تطلب الاستعادة، تجاهل هذه الرسالة."},
                   dedupe_key=t.id)
    return generic

@route("POST", "/api/auth/password/reset")
def pw_reset(h):
    """Set a new password with a valid single-use token; revokes every existing session."""
    b = h.body(); db = h.db
    ip = _client_ip(h)
    if loginsec.ip_blocked(db, ip):
        raise HttpError(429, "too many attempts from this network: try again later")
    token = (b.get("token") or "").strip()
    bad = HttpError(400, "the reset link is invalid or has expired: request a new one")
    if not token:
        raise bad
    t = db.query(PasswordResetToken).filter_by(token_hash=hashlib.sha256(token.encode()).hexdigest()).first()
    if not t or t.used or (t.expires_at or "") < now().isoformat():
        loginsec.record(db, "password-reset", ip, False)
        raise bad
    u = db.get(User, t.user_id)
    if not u or not u.active:
        raise bad
    try:
        sec.check_password_policy(b.get("new_password", ""))
    except ValueError as e:
        raise HttpError(400, str(e))
    u.password_hash = sec.hash_password(b["new_password"]); u.failed_logins = 0; u.locked_until = None
    t.used = True; t.used_at = now().isoformat()
    n = db.query(DbSession).filter(DbSession.user_id == u.id).delete()
    db.commit()
    sec.log(db, u.tenant_id, u.id, "password_reset_completed", detail={"sessions_revoked": n, "ip": ip})
    return {"ok": True, "sessions_revoked": n}

# ---------------------------------------------------------------- users
@route("GET", "/api/users")
def users(h):
    h.need("users.read")
    return [row(u) for u in h.db.query(User).filter_by(tenant_id=h.user.tenant_id).all()]

@route("POST", "/api/users")
def users_new(h):
    h.need("users.manage"); b = h.body()
    if b.get("role") not in sec.ROLES: raise HttpError(400, "unknown role")
    if b["role"] == "client_user":
        h.client_ok(b.get("client_id"))
    sec.check_password_policy(b.get("password", ""))
    if h.db.query(User).filter_by(email=b["email"].lower()).first(): raise HttpError(409, "email already exists")
    u = User(tenant_id=h.user.tenant_id, email=b["email"].lower(), name=b["name"], role=b["role"], client_id=b.get("client_id"), password_hash=sec.hash_password(b["password"]))
    h.db.add(u); h.db.commit(); h.audit("user_created", "user", u.id, {"role": u.role})
    from . import emailer
    emailer.notify(h, "account_created", user_id=u.id, to_email=u.email, to_name=u.name,
                   context={"Role": u.role, "Note": "Sign in and set up MFA. / سجّل الدخول وفعّل التحقق بخطوتين."}, dedupe_key="account_created:" + u.id)
    return row(u)

# ---------------------------------------------------------------- generic CRUD
ENT = {
    "clients": (Client, "clients.read", "clients.write", ["name_en", "name_ar", "legal_form", "cr_number", "vat_number", "fiscal_year_end", "industry", "contact_name", "contact_email", "contact_phone", "currency"]),
    "engagements": (Engagement, "engagements.read", "engagements.write", ["client_id", "type", "title", "period_start", "period_end", "status", "risk_level", "progress", "due_date", "team", "acceptance"]),
    "risks": (Risk, "risk.read", "risk.write", ["client_id", "ref", "title", "category", "likelihood", "impact", "owner", "status", "mitigation"]),
    "controls": (Control, "risk.read", "risk.write", ["client_id", "ref", "name", "risk_ref", "control_type", "frequency", "coso_component", "owner", "sample_size", "exceptions", "effectiveness"]),
    "findings": (Finding, "findings.read", "findings.write", ["engagement_id", "workpaper_id", "title", "severity", "description", "recommendation", "status", "account", "condition", "criteria", "cause", "effect",
                                                              "financial_impact", "risk_rating", "management_response", "responsible", "deadline"]),
    "requests": (InfoRequest, "requests.read", "requests.write", ["client_id", "engagement_id", "title", "description", "kind", "due_date"]),
}
def _validate_ent(h, name, d):
    if "client_id" in d and name != "clients":
        h.client_ok(d["client_id"])
    if "engagement_id" in d and d["engagement_id"]:
        h.get_or_404(Engagement, d["engagement_id"])
    if name == "risks":
        risk_eng.risk_rating(d.get("likelihood", 1), d.get("impact", 1))
    if name == "clients" and d.get("vat_number") and not tax.VAT_NO.match(str(d["vat_number"])):
        raise HttpError(400, "VAT number must be 15 digits starting and ending with 3")

@route("GET", r"/api/(clients|engagements|risks|controls|findings|requests)")
def ent_list(h, name):
    M, r, w, f = ENT[name]
    if name == "requests" and h.user and h.user.role == "client_user": h.need("portal.access")
    else: h.need(r)
    q = h.q(M)
    for k in ("client_id", "engagement_id"):
        v = h.get_argument(k, None)
        if v and hasattr(M, k): q = q.filter(getattr(M, k) == v)
    if pagination.wanted(h):
        sf = pagination.search_filter(h, *[getattr(M, c, None) for c in ("title", "ref", "name", "account", "description")])
        if sf is not None: q = q.filter(sf)
        sortable = {c: getattr(M, c) for c in ("created_at", "title", "status", "ref", "name") if hasattr(M, c)}
        return pagination.apply(h, q, sortable, default_sort=M.created_at, serializer=row)
    return [row(o) for o in q.order_by(M.created_at.desc()).all()]

@route("POST", r"/api/(clients|engagements|risks|controls|findings|requests)")
def ent_new(h, name):
    M, r, w, f = ENT[name]; h.need(w); b = h.body()
    d = {k: b[k] for k in f if k in b}
    _validate_ent(h, name, d)
    o = M(tenant_id=h.user.tenant_id, **d)
    if name == "requests": o.created_by = h.user.id
    h.db.add(o); h.db.commit(); h.audit(f"{name}_created", name, o.id)
    if name == "requests":
        from . import emailer
        for cu in h.db.query(User).filter_by(tenant_id=h.user.tenant_id, client_id=o.client_id, role="client_user", active=True).all():
            emailer.notify(h, "document_requested", user_id=cu.id, to_email=cu.email, to_name=cu.name,
                           context={"Request": o.title, "Due": o.due_date}, dedupe_key="doc_req:" + o.id + ":" + cu.id)
    if name == "clients":
        mgr = h.db.query(User).filter_by(tenant_id=h.user.tenant_id, role="managing_partner", active=True).first()
        if mgr:
            from . import emailer
            emailer.notify(h, "engagement_created", user_id=mgr.id, context={"Client": o.name_en, "Event": "client account created"}, dedupe_key="client_new:" + o.id)
    return row(o)

@route("PUT", r"/api/(clients|engagements|risks|controls|findings)/([0-9a-f]+)")
def ent_put(h, name, i):
    M, r, w, f = ENT[name]; h.need(w); o = h.get_or_404(M, i); b = h.body()
    d = {k: b[k] for k in f if k in b}; _validate_ent(h, name, {**row(o), **d})
    for k, v in d.items(): setattr(o, k, v)
    h.db.commit(); h.audit(f"{name}_updated", name, o.id, {"fields": list(d)}); return row(o)

@route("GET", r"/api/(clients|engagements)/([0-9a-f]+)")
def ent_get(h, name, i):
    M, r, w, f = ENT[name]; h.need(r); return row(h.get_or_404(M, i))

@route("GET", "/api/risks/heatmap")
def heat(h):
    h.need("risk.read"); q = h.q(Risk)
    if h.get_argument("client_id", None): q = q.filter(Risk.client_id == h.get_argument("client_id"))
    return risk_eng.heatmap([{"ref": r.ref, "title": r.title, "likelihood": r.likelihood, "impact": r.impact} for r in q.all()])

@route("POST", "/api/controls/([0-9a-f]+)/test")
def ctl_test(h, i):
    h.need("risk.write"); c = h.get_or_404(Control, i); b = h.body()
    r = risk_eng.control_test_result(b["sample_size"], b["exceptions"], b.get("tolerable_exceptions", 0))
    c.sample_size, c.exceptions, c.effectiveness = r["sample_size"], r["exceptions"], r["conclusion"]; h.db.commit(); h.audit("control_tested", "control", c.id, r); return row(r)

# ---------------------------------------------------------------- datasets & documents
MAGIC = {".pdf": [b"%PDF"], ".xlsx": [b"PK\x03\x04"], ".xlsm": [b"PK\x03\x04"], ".docx": [b"PK\x03\x04"], ".xls": [b"\xd0\xcf\x11\xe0"], ".png": [b"\x89PNG"],
         ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"], ".tif": [b"II*\x00", b"MM\x00*"], ".tiff": [b"II*\x00", b"MM\x00*"]}

def _save_file(h, client_id, engagement_id, filename, data, by_client=False, request_id=None, version_of=None, doc_class=None):
    st = h.app_ctx["settings"]
    if len(data) > st.max_upload_mb * 1024 * 1024: raise HttpError(413, "file too large")
    if not data: raise HttpError(400, "file is empty")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".pdf", ".docx", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".xml"):
        raise HttpError(400, "file type not allowed")
    if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
        raise HttpError(400, "file content does not match its extension")
    filename = re.sub(r"[^\w.\- \u0600-\u06FF]", "_", os.path.basename(filename))[:200] or "file"
    digest = docs.sha256(data)
    dup = h.q(Document).filter(Document.sha256 == digest, Document.client_id == client_id).first()
    text, note = docs.extract_text(data, filename)
    os.makedirs(st.doc_dir, exist_ok=True)
    ver, root = 1, None
    if version_of:
        prev = h.get_or_404(Document, version_of); root = prev.version_of or prev.id
        if prev.client_id != client_id: raise HttpError(409, "a new version must belong to the same client")
        ver = (h.q(Document).filter((Document.id == root) | (Document.version_of == root)).count()) + 1
    d = Document(id=uid(), tenant_id=h.user.tenant_id, client_id=client_id, engagement_id=engagement_id, filename=os.path.basename(filename), mime=ext, size=len(data), sha256=digest,
                 doc_class=doc_class or docs.classify(filename, text), uploaded_by=h.user.id, by_client=by_client, request_id=request_id, extracted_text=text[:200000], extraction_note=note,
                 version=ver, version_of=root, review_status="pending", page_count=(text.count("\f") + 1) if text else None, ocr_lang="+".join(docs.ocr_langs()) if "OCR" in (note or "") else None)
    d.storage_path = os.path.join(st.doc_dir, d.id + ".enc")
    with open(d.storage_path, "wb") as f: f.write(sec.fernet(st.secret_key).encrypt(data))
    h.db.add(d); h.db.commit(); h.audit("document_uploaded", "document", d.id, {"sha256": digest, "client_id": client_id, "duplicate_of": dup.id if dup else None})
    return d, dup

@route("POST", "/api/documents")
def doc_upload(h):
    if not h.user: raise HttpError(401, "authentication required")
    b = h.body()
    if h.user.role == "client_user":
        h.need("portal.access"); cid = h.user.client_id
    else:
        h.need("docs.write"); cid = b.get("client_id"); h.client_ok(cid)
    data = base64.b64decode(b["content_b64"])
    if b.get("engagement_id"): h.get_or_404(Engagement, b["engagement_id"])
    d, dup = _save_file(h, cid, b.get("engagement_id"), b["filename"], data, by_client=h.user.role == "client_user", request_id=b.get("request_id"), version_of=b.get("version_of"), doc_class=b.get("doc_class"))
    from . import emailer
    ctx = {"Document": d.filename, "Client": h.client_ok(cid).name_en}
    if d.by_client:
        e = h.db.get(Engagement, d.engagement_id) if d.engagement_id else None
        for uid_ in {(e.manager_id if e else None), (e.partner_id if e else None), d.request_id and None} - {None}:
            emailer.notify(h, "document_uploaded", user_id=uid_, context={**ctx, "Uploaded by": "client portal"}, dedupe_key="doc_up:" + d.id + ":" + uid_)
    else:
        for cu in h.db.query(User).filter_by(tenant_id=h.user.tenant_id, client_id=cid, role="client_user", active=True).all():
            emailer.notify(h, "document_uploaded", user_id=cu.id, to_email=cu.email, to_name=cu.name, context=ctx, dedupe_key="doc_up:" + d.id + ":" + cu.id)
    return {**row(d), "extracted_text": (d.extracted_text or "")[:500], "duplicate_of": dup.id if dup else None}

@route("GET", "/api/documents")
def doc_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    if h.user.role == "client_user": h.need("portal.access")
    else: h.need("docs.read")
    q = h.q(Document)
    if h.get_argument("client_id", None): q = q.filter(Document.client_id == h.get_argument("client_id"))
    if h.get_argument("engagement_id", None) and h.user.role != "client_user": q = q.filter(Document.engagement_id == h.get_argument("engagement_id"))
    for k in ("doc_class", "review_status"):
        if h.get_argument(k, None): q = q.filter(getattr(Document, k) == h.get_argument(k))
    ser = lambda d: {k: v for k, v in row(d).items() if k != "extracted_text"}
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Document.filename)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Document.created_at, "filename": Document.filename, "size": Document.size, "review_status": Document.review_status, "doc_class": Document.doc_class},
                                default_sort=Document.created_at, serializer=ser)
    return [ser(d) for d in q.order_by(Document.created_at.desc()).all()]

@route("GET", "/api/documents/([0-9a-f]+)/download")
def doc_dl(h, i):
    if not h.user: raise HttpError(401, "authentication required")
    h.need("portal.access" if h.user.role == "client_user" else "docs.read")
    d = h.get_or_404(Document, i); h.audit("document_downloaded", "document", d.id)
    data = sec.fernet(h.app_ctx["settings"].secret_key).decrypt(open(d.storage_path, "rb").read())
    h.set_header("Content-Type", "application/octet-stream"); h.set_header("Content-Disposition", f'attachment; filename="{d.filename}"'); h.write(data)

@route("POST", "/api/datasets/import")
def ds_import(h):
    h.need("datasets.write"); b = h.body(); c = h.client_ok(b.get("client_id"))
    data = base64.b64decode(b["content_b64"]); filename = b["filename"]
    d, dup = _save_file(h, c.id, b.get("engagement_id"), filename, data)
    p = docs.parse_trial_balance(data, filename, b.get("column_map"))
    maps = {m.code: m for m in h.db.query(AccountMap).filter_by(tenant_id=h.user.tenant_id, client_id=c.id).all()}
    for r_ in p["rows"]:
        if r_["code"] in maps and maps[r_["code"]].category in ac.CATEGORIES:
            r_["category"], r_["mapping_confidence"] = maps[r_["code"]].category, "mapped"
    v = docs.validate_rows(p["rows"])
    fp = docs.dataset_fingerprint(p["rows"])
    same = [x for x in h.q(Dataset).filter(Dataset.client_id == c.id).all() if (x.validation or {}).get("fingerprint") == fp]
    issues = p["issues"] + v["issues"]
    if same: issues.append({"severity": "warning", "issue": f"identical content already imported as dataset {same[0].id}"})
    if dup: issues.append({"severity": "warning", "issue": f"identical file already uploaded as document {dup.id}"})
    ds = Dataset(tenant_id=h.user.tenant_id, client_id=c.id, period_label=b.get("period_label"), period_end=b.get("period_end"), currency=b.get("currency", c.currency), document_id=d.id,
                 created_by=h.user.id, validation={"summary": v["summary"], "issues": issues, "has_errors": v["has_errors"], "fingerprint": fp})
    h.db.add(ds); h.db.flush()
    for r in p["rows"]:
        h.db.add(DatasetLine(dataset_id=ds.id, tenant_id=ds.tenant_id, source_document_id=d.id, **r))
    h.db.commit(); h.audit("dataset_imported", "dataset", ds.id, {"rows": len(p["rows"])}); return {**row(ds), "rows": len(p["rows"])}

@route("GET", "/api/datasets")
def ds_list(h):
    h.need("datasets.read"); q = h.q(Dataset)
    if h.get_argument("client_id", None): q = q.filter(Dataset.client_id == h.get_argument("client_id"))
    if h.get_argument("status", None): q = q.filter(Dataset.status == h.get_argument("status"))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Dataset.period_label, Dataset.kind)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"period_end": Dataset.period_end, "created_at": Dataset.created_at, "status": Dataset.status, "period_label": Dataset.period_label},
                                default_sort=Dataset.period_end, serializer=row)
    return [row(d) for d in q.order_by(Dataset.period_end).all()]

@route("GET", r"/api/datasets/([0-9a-f]+)/lines")
def ds_lines_paged(h, i):
    """Trial balance lines, database-paginated (sorting, filtering by category, search by code/name)."""
    h.need("datasets.read"); ds = h.get_or_404(Dataset, i)
    q = h.db.query(DatasetLine).filter_by(dataset_id=i, tenant_id=ds.tenant_id)
    if h.get_argument("category", None): q = q.filter(DatasetLine.category == h.get_argument("category"))
    if not pagination.wanted(h):
        return [row(l) for l in q.order_by(DatasetLine.code, DatasetLine.name).all()]
    sf = pagination.search_filter(h, DatasetLine.code, DatasetLine.name)
    if sf is not None: q = q.filter(sf)
    return pagination.apply(h, q, {"code": DatasetLine.code, "name": DatasetLine.name, "category": DatasetLine.category, "debit": DatasetLine.debit, "credit": DatasetLine.credit},
                            default_sort=DatasetLine.code, serializer=row)

@route("GET", "/api/datasets/([0-9a-f]+)")
def ds_get(h, i):
    h.need("datasets.read"); ds = h.get_or_404(Dataset, i)
    return {**row(ds), "lines": [row(l) for l in h.db.query(DatasetLine).filter_by(dataset_id=i, tenant_id=ds.tenant_id).all()]}

@route("PUT", "/api/datasets/([0-9a-f]+)/lines/([0-9a-f]+)")
def ds_line(h, i, lid):
    h.need("datasets.write"); ds = h.get_or_404(Dataset, i)
    if ds.status == "approved": raise HttpError(409, "approved data is locked")
    l = h.db.query(DatasetLine).filter_by(id=lid, dataset_id=i, tenant_id=ds.tenant_id).first()
    cat = h.body().get("category")
    if not l or cat not in ac.CATEGORIES: raise HttpError(400, "invalid line or category")
    l.category, l.mapping_confidence = cat, "reviewed"; h.db.commit(); h.audit("mapping_changed", "dataset_line", lid, {"category": cat}); return row(l)

@route("POST", "/api/datasets/([0-9a-f]+)/approve")
def ds_approve(h, i):
    h.need("datasets.approve"); ds = h.get_or_404(Dataset, i)
    if ds.created_by == h.user.id: raise HttpError(409, "four-eyes rule: the importer cannot approve their own data")
    if (ds.validation or {}).get("has_errors"): raise HttpError(409, "validation errors must be fixed before approval")
    ds.status, ds.approved_by = "approved", h.user.id; h.db.commit(); h.audit("dataset_approved", "dataset", ds.id); return row(ds)

@route("GET", "/api/datasets/([0-9a-f]+)/trace")
def ds_trace(h, i):
    h.need("datasets.read"); ds = h.get_or_404(Dataset, i)
    d = h.db.get(Document, ds.document_id)
    return [{"account": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "document": d.filename if d else None, "document_id": l.source_document_id, "sheet": l.source_sheet, "row": l.source_row}
            for l in h.db.query(DatasetLine).filter_by(dataset_id=i, tenant_id=ds.tenant_id).all()]

# ---------------------------------------------------------------- audit workpapers
@route("GET", "/api/workpaper-templates")
def wp_tpl(h):
    h.need("audit.read"); return [{"kind": k, "title_en": v[0], "title_ar": v[1], "objective": v[2], "procedures": v[3]} for k, v in audit_eng.TEMPLATES.items()]

@route("POST", "/api/workpapers")
def wp_new(h):
    h.need("audit.write"); b = h.body(); e = h.get_or_404(Engagement, b["engagement_id"])
    data = audit_eng.new_workpaper(b["kind"], b.get("account_balance", 0))
    w = Workpaper(tenant_id=h.user.tenant_id, engagement_id=e.id, kind=b["kind"], data=data); h.db.add(w); h.db.commit(); h.audit("workpaper_created", "workpaper", w.id); return row(w)

@route("GET", "/api/workpapers")
def wp_list(h):
    h.need("audit.read"); q = h.q(Workpaper)
    if h.get_argument("engagement_id", None): q = q.filter(Workpaper.engagement_id == h.get_argument("engagement_id"))
    return [row(w) for w in q.all()]

@route("PUT", "/api/workpapers/([0-9a-f]+)")
def wp_put(h, i):
    h.need("audit.write"); w = h.get_or_404(Workpaper, i)
    if w.status in ("reviewed", "approved"): raise HttpError(409, "reviewed working papers are locked; return to draft first")
    b = h.body(); data = dict(w.data)
    for k in ("account_balance", "audit_objective", "audit_procedure", "evidence", "sample_selection", "test_results", "exceptions", "conclusion"):
        if k in b: data[k] = b[k]
    w.data = data; h.db.commit(); h.audit("workpaper_updated", "workpaper", w.id); return row(w)

@route("POST", "/api/workpapers/([0-9a-f]+)/advance")
def wp_adv(h, i):
    w = h.get_or_404(Workpaper, i); to = h.body().get("to")
    h.need("audit.review" if to in ("reviewed", "approved") else "audit.write")
    data = audit_eng.advance(dict(w.data), to, h.user.id, date.today().isoformat())
    w.data, w.status = data, data["status"]; h.db.commit(); h.audit("workpaper_" + to, "workpaper", w.id); return row(w)

@route("GET", "/api/engagements/([0-9a-f]+)/completion")
def eng_completion(h, i):
    h.need("audit.read"); h.get_or_404(Engagement, i)
    return audit_eng.completion_check([{"kind": w.kind, "status": w.status} for w in h.q(Workpaper).filter(Workpaper.engagement_id == i)])

# ---------------------------------------------------------------- calculators & saved models
@route("GET", "/api/calc")
def calc_cat(h):
    if not h.user: raise HttpError(401, "authentication required")
    return calcs.catalog()

@route("GET", "/api/calc/([a-z0-9_]+)/schema")
def calc_schema(h, k):
    if not h.user: raise HttpError(401, "authentication required")
    if k not in calcs.REG: raise HttpError(404, "unknown calculator")
    return calcs.schema(k)

@route("POST", "/api/calc/([a-z0-9_]+)")
def calc_run(h, k):
    h.need("calc.use")
    if k not in calcs.REG: raise HttpError(404, "unknown calculator")
    b = h.body(); out = calcs.run(k, b.get("inputs", {}), Ctx(h.db, h.user)); h.audit("calc_run", "calc", k); return out

@route("POST", "/api/models")
def model_save(h):
    h.need("models.write"); b = h.body(); h.client_ok(b.get("client_id"))
    if b["kind"] not in calcs.REG: raise HttpError(400, "unknown kind")
    out = calcs.run(b["kind"], b["inputs"], Ctx(h.db, h.user))  # recomputed server side: stored output always matches inputs
    m = ModelRun(tenant_id=h.user.tenant_id, client_id=b["client_id"], engagement_id=b.get("engagement_id"), kind=b["kind"], name=b.get("name") or b["kind"], inputs=b["inputs"],
                 outputs=out, trace=out["trace"], created_by=h.user.id)
    h.db.add(m); h.db.commit(); h.audit("model_saved", "model", m.id, {"kind": m.kind}); return row(m)

@route("GET", "/api/models")
def model_list(h):
    h.need("models.read"); q = h.q(ModelRun)
    for k in ("client_id", "kind"):
        if h.get_argument(k, None): q = q.filter(getattr(ModelRun, k) == h.get_argument(k))
    return [{**{k: v for k, v in row(m).items() if k != "outputs"}, "summary": (m.outputs or {}).get("result", {}).get("summary")} for m in q.order_by(ModelRun.created_at.desc()).all()]

@route("GET", "/api/models/([0-9a-f]+)")
def model_get(h, i):
    h.need("models.read"); return row(h.get_or_404(ModelRun, i))

@route("POST", "/api/models/([0-9a-f]+)/approve")
def model_approve(h, i):
    h.need("models.approve"); m = h.get_or_404(ModelRun, i)
    if m.created_by == h.user.id: raise HttpError(409, "four-eyes rule: the preparer cannot approve their own model")
    m.status, m.approved_by = "approved", h.user.id; h.db.commit(); h.audit("model_approved", "model", m.id); return row(m)

@route("GET", "/api/ifrs")
def ifrs_cat(h):
    if not h.user: raise HttpError(401, "authentication required")
    return {"disclaimer": ifrs.DISCLAIMER, "standards": list(ifrs.CATALOG.values())}

@route("GET", "/api/tax/rates")
def tax_rates(h):
    if not h.user: raise HttpError(401, "authentication required")
    return {"rates": tax.RATES, "verification": tax.RATES_VERIFICATION, "checklist": tax.COMPLIANCE_CHECKLIST}

# ---------------------------------------------------------------- dashboard
def _periods_for(h, client_id, dfrom, dto):
    q = h.q(Dataset).filter(Dataset.status == "approved")
    if client_id: q = q.filter(Dataset.client_id == client_id)
    if dfrom: q = q.filter(Dataset.period_end >= dfrom)
    if dto: q = q.filter(Dataset.period_end <= dto)
    out = []
    for ds in q.order_by(Dataset.period_end).all():
        lines = [{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in h.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id)]
        out.append((ds, ac.statements(lines)))
    return out

@route("GET", "/api/dashboard")
def dashboard(h):
    h.need("dashboard.read"); cid = h.get_argument("client_id", None); dfrom, dto = h.get_argument("from", None), h.get_argument("to", None)
    cq = h.q(Client); eq = h.q(Engagement)
    if cid: eq = eq.filter(Engagement.client_id == cid)
    engs = eq.all()
    reqs = h.q(InfoRequest).filter(InfoRequest.status.in_(["open", "needs_more"]))
    if cid: reqs = reqs.filter(InfoRequest.client_id == cid)
    pend = h.q(Workpaper).filter(Workpaper.status.in_(["prepared", "reviewed"])).count()
    kp = {"total_clients": cq.count() if not cid else 1, "active_engagements": sum(1 for e in engs if e.status != "completed"), "completed_engagements": sum(1 for e in engs if e.status == "completed"),
          "pending_reviews": pend + h.q(Dataset).filter(Dataset.status == "pending_review").count(), "advisory_projects": sum(1 for e in engs if e.type != "audit"),
          "reports_generated": h.q(Deliverable).count(), "outstanding_requests": reqs.count(), "high_risk_engagements": sum(1 for e in engs if e.risk_level == "high" and e.status != "completed")}
    pers = _periods_for(h, cid, dfrom, dto)
    agg = {}
    for ds, st in pers:
        a = agg.setdefault(ds.period_end[:4] if ds.period_end else ds.period_label, {k: Decimal(0) for k in ("revenue", "gross_profit", "ebitda", "net_income", "cash", "current_assets", "current_liabilities", "receivables", "inventory", "payables")})
        i, b = st["income"], st["balance_sheet"]
        for k in ("revenue", "gross_profit", "ebitda", "net_income"): a[k] += i[k]
        for k in ("cash", "current_assets", "current_liabilities", "receivables", "inventory", "payables"): a[k] += b[k]
    fin = []
    keys = sorted(agg); prev_cash = None
    for k in keys:
        a = agg[k]; wc = a["current_assets"] - a["current_liabilities"]
        fin.append({"period": k, **{x: q2(a[x]) for x in ("revenue", "gross_profit", "ebitda", "net_income", "cash")}, "working_capital": q2(wc),
                    "current_ratio": None if a["current_liabilities"] == 0 else (a["current_assets"] / a["current_liabilities"]).quantize(Decimal("0.01")),
                    "net_margin_pct": None if a["revenue"] == 0 else (a["net_income"] / a["revenue"] * 100).quantize(Decimal("0.1")),
                    "net_cash_change": None if prev_cash is None else q2(a["cash"] - prev_cash)}); prev_cash = a["cash"]
    mon = [{"id": e.id, "client_id": e.client_id, "title": e.title, "status": e.status, "progress": e.progress, "due_date": e.due_date, "risk_level": e.risk_level, "team": e.team,
            "review": "pending" if e.status == "review" else "-"} for e in engs]
    outd = [{"client_id": r.client_id, "title": r.title, "due_date": r.due_date, "status": r.status} for r in reqs.all()]
    return {"kpis": kp, "financial": fin, "engagements": mon, "outstanding_documents": outd, "filters": {"client_id": cid, "from": dfrom, "to": dto},
            "data_basis": "approved trial balances only" if fin else "no approved trial balances in the selected range"}

# ---------------------------------------------------------------- AI
@route("POST", "/api/ai/analyze")
def ai_run(h):
    h.need("ai.use"); b = h.body(); c = h.client_ok(b.get("client_id"))
    sets = []
    for ds in h.q(Dataset).filter(Dataset.client_id == c.id, Dataset.status == "approved").all():
        sets.append((ds, h.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id).all()))
    out = ai.analyze(b.get("kind", "explain_statements"), sets); h.audit("ai_analysis", "client", c.id, {"kind": out["kind"], "findings": len(out["findings"])}); return out

@route("GET", "/api/ai/status")
def ai_status(h):
    h.need("ai.use")
    from . import ai_provider
    return ai_provider.status(h.db, h.app_ctx["settings"])

@route("GET", "/api/ai/health")
def ai_health(h):
    """Provider health check: configured? reachable? Never exposes or logs the API key."""
    h.need("ai.use")
    from . import ai_provider
    p = ai_provider.get_provider(h.app_ctx["settings"])
    if not p.configured():
        return {"provider": "offline", "configured": False, "state": "NOT CONFIGURED",
                "note": "Set AI_PROVIDER/AI_API_KEY/AI_MODEL/AI_BASE_URL (environment or GitHub Secrets) to enable the provider. Rule-based fallback stays available."}
    try:
        res = p.complete("Reply with the single word: ok", "health check", h.app_ctx["settings"])
        ai_provider.log_usage(h.db, h.user.tenant_id, h.user.id, p.name, "health_check", result=res, settings=h.app_ctx["settings"])
        return {"provider": p.name, "configured": True, "state": "ok", "model": res.get("model")}
    except Exception as e:
        ai_provider.log_usage(h.db, h.user.tenant_id, h.user.id, p.name, "health_check", status="error", error=str(e))
        return {"provider": p.name, "configured": True, "state": "error", "error": f"{type(e).__name__}: {str(e)[:200]}"}

@route("GET", "/api/ai/draft-kinds")
def ai_draft_kinds(h):
    h.need("ai.use"); return ai.DRAFT_KINDS

@route("POST", "/api/ai/draft")
def ai_draft(h):
    h.need("ai.use"); b = h.body(); c = h.client_ok(b.get("client_id"))
    kind = b.get("kind")
    if kind not in ai.DRAFT_KINDS: raise HttpError(400, f"kind must be one of {ai.DRAFT_KINDS}")
    sets = []
    for ds in h.q(Dataset).filter(Dataset.client_id == c.id, Dataset.status == "approved").all():
        sets.append((ds, h.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id).all()))
    from . import ai_provider
    # context text: approved figures only, each line traceable to its dataset
    lines = []
    for ds, ll in sets:
        lines.append(f"Dataset {ds.id} ({ds.period_label}, status {ds.status}):")
        for l in ll[:200]:
            lines.append(f"  account {l.code or '-'} {l.name}: debit {l.debit} credit {l.credit} category {l.category}")
    ctx = "\n".join(lines)[:30000] or "No approved data available."
    out = ai_provider.draft(h.db, h.app_ctx["settings"], h.user, kind, ctx, lambda: ai.draft_fallback(kind, sets))
    h.audit("ai_draft", "client", c.id, {"kind": kind, "ai_status": out.get("ai_status")})
    return out

@route("GET", "/api/ai/kinds")
def ai_kinds(h):
    h.need("ai.use"); return ai.KINDS

# ---------------------------------------------------------------- reports & portal
@route("GET", "/api/report-kinds")
def rep_kinds(h):
    if not h.user: raise HttpError(401, "authentication required")
    return [{"kind": k, "title_en": v[0], "title_ar": v[1]} for k, v in reports.KINDS.items()]

@route("POST", "/api/reports")
def rep_new(h):
    h.need("reports.generate"); b = h.body(); c = h.client_ok(b.get("client_id")); kind = b.get("kind"); lang = b.get("lang", "ar")
    if kind not in reports.KINDS or lang not in ("ar", "en"): raise HttpError(400, "invalid kind or language")
    eng = h.get_or_404(Engagement, b["engagement_id"]) if b.get("engagement_id") else None
    sets = [(ds, h.db.query(DatasetLine).filter_by(dataset_id=ds.id, tenant_id=ds.tenant_id).all()) for ds in h.q(Dataset).filter(Dataset.client_id == c.id, Dataset.status == "approved").all()]
    models = h.q(ModelRun).filter(ModelRun.client_id == c.id).all()
    wps = h.q(Workpaper).filter(Workpaper.engagement_id == eng.id).all() if eng else []
    fl = h.q(Finding).filter(Finding.engagement_id == eng.id).all() if eng else []
    rk = h.q(Risk).filter(Risk.client_id == c.id).all()
    d = reports.build(h.db, kind, c, eng, lang, sets, models, wps, fl, rk, demo=bool(c.is_demo), params=b.get("params") or {})
    dl = Deliverable(tenant_id=h.user.tenant_id, client_id=c.id, engagement_id=eng.id if eng else None, title=f"{d['title']} - {d['client']}", report_kind=kind, lang=lang, created_by=h.user.id)
    h.db.add(dl); h.db.flush()
    base = os.path.join(h.app_ctx["settings"].data_dir, f"reports_{h.app_ctx['settings'].env}"); os.makedirs(base, exist_ok=True)
    files = {}
    for fmt_ in b.get("formats", ["pdf", "docx", "xlsx"]):
        p = os.path.join(base, f"{dl.id}.{fmt_}")
        {"pdf": reports.render_pdf, "docx": reports.render_docx, "xlsx": reports.render_xlsx}[fmt_](d, p); files[fmt_] = p
    dl.files = files; h.db.commit(); h.audit("report_generated", "deliverable", dl.id, {"kind": kind, "lang": lang}); return row(dl)

@route("GET", "/api/deliverables")
def dl_list(h):
    if not h.user: raise HttpError(401, "authentication required")
    h.need("portal.access" if h.user.role == "client_user" else "reports.read")
    q = h.q(Deliverable)
    if h.user.role == "client_user": q = q.filter(Deliverable.status == "approved")
    if h.get_argument("client_id", None): q = q.filter(Deliverable.client_id == h.get_argument("client_id"))
    if h.get_argument("status", None): q = q.filter(Deliverable.status == h.get_argument("status"))
    if pagination.wanted(h):
        sf = pagination.search_filter(h, Deliverable.title, Deliverable.report_kind)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": Deliverable.created_at, "title": Deliverable.title, "status": Deliverable.status, "report_kind": Deliverable.report_kind},
                                default_sort=Deliverable.created_at, serializer=row)
    return [row(d) for d in q.order_by(Deliverable.created_at.desc()).all()]

@route("POST", "/api/deliverables/([0-9a-f]+)/approve")
def dl_approve(h, i):
    h.need("reports.approve"); d = h.get_or_404(Deliverable, i)
    if d.created_by == h.user.id: raise HttpError(409, "four-eyes rule: the preparer cannot approve their own deliverable")
    d.status, d.approved_by = "approved", h.user.id; h.db.commit(); h.audit("deliverable_approved", "deliverable", d.id)
    from . import emailer
    for cu in h.db.query(User).filter_by(tenant_id=h.user.tenant_id, client_id=d.client_id, role="client_user", active=True).all():
        emailer.notify(h, "report_published", user_id=cu.id, to_email=cu.email, to_name=cu.name,
                       context={"Report": d.title, "Kind": d.report_kind}, dedupe_key="report_pub:" + d.id + ":" + cu.id)
    return row(d)

@route("GET", r"/api/deliverables/([0-9a-f]+)/file/(pdf|docx|xlsx)")
def dl_file(h, i, fmt_):
    if not h.user: raise HttpError(401, "authentication required")
    h.need("portal.access" if h.user.role == "client_user" else "reports.read")
    d = h.get_or_404(Deliverable, i)
    if h.user.role == "client_user" and d.status != "approved": raise HttpError(404, "not found")
    p = (d.files or {}).get(fmt_)
    if not p or not os.path.exists(p): raise HttpError(404, "file not found")
    h.audit("deliverable_downloaded", "deliverable", d.id, {"fmt": fmt_})
    h.set_header("Content-Type", {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}[fmt_])
    h.set_header("Content-Disposition", f'attachment; filename="finexis_{d.report_kind}.{fmt_}"'); h.write(open(p, "rb").read())

@route("GET", "/api/portal/summary")
def portal(h):
    h.need("portal.access"); cid = h.user.client_id; c = h.client_ok(cid)
    engs = h.q(Engagement).filter(Engagement.client_id == cid).all()
    return {"client": {"name_en": c.name_en, "name_ar": c.name_ar}, "engagements": [{"id": e.id, "title": e.title, "status": e.status, "progress": e.progress, "due_date": e.due_date} for e in engs],
            "requests": [row(r) for r in h.q(InfoRequest).filter(InfoRequest.client_id == cid).all()], "deliverables": [row(d) for d in h.q(Deliverable).filter(Deliverable.client_id == cid, Deliverable.status == "approved").all()]}

@route("POST", "/api/requests/([0-9a-f]+)/respond")
def req_respond(h, i):
    h.need("portal.access"); r = h.get_or_404(InfoRequest, i); b = h.body()
    if r.status == "accepted": raise HttpError(409, "request already accepted")
    r.response = b.get("response"); r.status = "submitted"
    if b.get("document_id"):
        d = h.get_or_404(Document, b["document_id"]); r.document_id = d.id
    h.db.commit(); h.audit("request_responded", "request", r.id); return row(r)

@route("POST", "/api/requests/([0-9a-f]+)/review")
def req_review(h, i):
    h.need("requests.write"); r = h.get_or_404(InfoRequest, i); b = h.body()
    if b.get("decision") not in ("accepted", "needs_more"): raise HttpError(400, "decision must be accepted or needs_more")
    r.status, r.reviewer_note = b["decision"], b.get("note"); h.db.commit(); h.audit("request_reviewed", "request", r.id, {"decision": r.status}); return row(r)

# ---------------------------------------------------------------- governance
@route("GET", "/api/auditlog")
def alog(h):
    h.need("auditlog.read")
    q = h.db.query(AuditLog).filter_by(tenant_id=h.user.tenant_id)
    if pagination.wanted(h):
        sf = pagination.search_filter(h, AuditLog.action, AuditLog.entity_type, AuditLog.entity_id)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"ts": AuditLog.ts, "id": AuditLog.id, "action": AuditLog.action, "entity_type": AuditLog.entity_type},
                                default_sort=AuditLog.id, serializer=row)
    return [row(r) for r in q.order_by(AuditLog.id.desc()).limit(int(h.get_argument("limit", "200"))).all()]

@route("GET", "/api/auditlog/verify")
def alog_v(h):
    h.need("auditlog.read"); return sec.verify_log(h.db, h.user.tenant_id)

@route("POST", "/api/backup")
def backup(h):
    h.need("backup.run")
    from .backup import make_backup
    path = make_backup(h.app_ctx["settings"], created_by=h.user.id); h.audit("backup_created", detail={"file": os.path.basename(path)}); return {"file": path}

@route("GET", "/api/backups")
def backup_list(h):
    h.need("backup.run")
    from .backup import backup_history
    return backup_history(h.app_ctx["settings"])

def _backup_path(h, p):
    """Only archives inside the configured backup directory can be verified or restored (no arbitrary file reads)."""
    root = os.path.realpath(os.path.join(h.app_ctx["settings"].data_dir, "backups"))
    rp = os.path.realpath(p) if p else ""
    if not rp or os.path.commonpath([root, rp]) != root or not os.path.isfile(rp): raise HttpError(404, "backup file not found")
    return rp

@route("POST", "/api/backups/verify")
def backup_verify(h):
    h.need("backup.run")
    from .backup import verify_archive
    p = _backup_path(h, h.body().get("path"))
    return verify_archive(h.app_ctx["settings"], p)

@route("POST", "/api/backups/restore")
def backup_restore(h):
    h.admin_only("only a system admin can restore: a restore replaces current data")
    from .backup import restore_backup
    p = _backup_path(h, h.body().get("path"))
    uid_, tid_ = h.user.id, h.user.tenant_id
    h.db.rollback(); h.db.close(); h.app_ctx["engine"].dispose()   # release every connection: pg_restore --clean must not wait on this request's own locks
    n = restore_backup(h.app_ctx["settings"], p)
    sec.log(h.db, tid_, uid_, "backup_restored", detail={"file": os.path.basename(p), "files": n}); return {"restored_files": n}

@route("GET", "/api/admin/security-settings")
def sec_settings_get(h):
    h.admin_only("system admin only")
    return loginsec.current_limits(h.db)

@route("PUT", "/api/admin/security-settings")
def sec_settings_put(h):
    h.admin_only("system admin only")
    b = h.body().get("limits", {})
    try:
        loginsec.set_limits(h.db, b, h.user.id)
    except ValueError as e:
        raise HttpError(400, str(e))
    h.audit("security_settings_changed", detail={"keys": sorted(b)})
    return loginsec.current_limits(h.db)

@route("GET", "/api/admin/login-attempts")
def login_attempts(h):
    h.admin_only("system admin only")
    from .db import LoginAttempt
    q = h.db.query(LoginAttempt)
    ser = lambda a: {"ts": a.ts, "email": a.email, "ip": a.ip, "success": a.success}
    if pagination.wanted(h):
        sf = pagination.search_filter(h, LoginAttempt.email, LoginAttempt.ip)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"ts": LoginAttempt.ts, "id": LoginAttempt.id, "email": LoginAttempt.email},
                                default_sort=LoginAttempt.id, serializer=ser)
    return [ser(a) for a in q.order_by(LoginAttempt.id.desc()).limit(int(h.get_argument("limit", "100"))).all()]

@route("GET", "/api/admin/email/status")
def email_status(h):
    h.admin_only("system admin only")
    from . import emailer
    return emailer.status(h.db, h.app_ctx["settings"])

@route("POST", "/api/admin/email/test")
def email_test(h):
    """Send a real test email. Only works when SMTP is configured; 409 otherwise (a queue stub is never reported as sent)."""
    h.admin_only("system admin only")
    from . import emailer
    if not emailer.smtp_configured(h.app_ctx["settings"]):
        raise HttpError(409, "SMTP is not configured: set SMTP_HOST/SMTP_USERNAME/SMTP_PASSWORD/SMTP_FROM_EMAIL environment variables")
    to = (h.body().get("to") or h.user.email or "").strip()
    if "@" not in to:
        raise HttpError(400, "a valid recipient address is required")
    row = emailer.queue_mail(h.db, h.user.tenant_id, "security_alert", to, h.user.name, h.user.id,
                             {"Message": "FINEXIS SMTP test message", "By": h.user.email}, locale="en")
    res = emailer.process_queue(h.db, h.app_ctx["settings"], limit=5)
    return {"queued": bool(row), "result": res, "status": (row.status if row else None)}

@route("POST", "/api/admin/email/process")
def email_process(h):
    h.admin_only("system admin only")
    from . import emailer
    return emailer.process_queue(h.db, h.app_ctx["settings"], limit=100)

@route("GET", "/api/admin/email/queue")
def email_queue_list(h):
    h.admin_only("system admin only")
    from .db import EmailQueue
    q = h.db.query(EmailQueue)
    if h.get_argument("status", None): q = q.filter(EmailQueue.status == h.get_argument("status"))
    ser = lambda r: {k: v for k, v in row(r).items() if k not in ("body_html", "body_text")}
    if pagination.wanted(h):
        sf = pagination.search_filter(h, EmailQueue.to_email, EmailQueue.event, EmailQueue.subject)
        if sf is not None: q = q.filter(sf)
        return pagination.apply(h, q, {"created_at": EmailQueue.created_at, "status": EmailQueue.status, "to_email": EmailQueue.to_email, "event": EmailQueue.event},
                                default_sort=EmailQueue.created_at, serializer=ser)
    return [ser(r) for r in q.order_by(EmailQueue.created_at.desc()).limit(100).all()]

@route("GET", "/api/notifications/preferences")
def notif_prefs_get(h):
    if not h.user: raise HttpError(401, "authentication required")
    from .db import NotificationPreference
    from . import emailer
    p = h.db.get(NotificationPreference, h.user.id)
    return {"user_id": h.user.id, "email_enabled": (p.email_enabled if p else True),
            "events": (p.events if p and p.events else list(emailer.EVENTS)), "locale": (p.locale if p else h.user.lang)}

@route("PUT", "/api/notifications/preferences")
def notif_prefs_put(h):
    if not h.user: raise HttpError(401, "authentication required")
    from .db import NotificationPreference
    from . import emailer
    b = h.body(); p = h.db.get(NotificationPreference, h.user.id)
    if not p:
        p = NotificationPreference(user_id=h.user.id, tenant_id=h.user.tenant_id); h.db.add(p)
    if "email_enabled" in b: p.email_enabled = bool(b["email_enabled"])
    if "events" in b:
        ev = [e for e in b["events"] if e in emailer.EVENTS]
        if len(ev) != len(b["events"]): raise HttpError(400, f"events must be a subset of {emailer.EVENTS}")
        p.events = ev
    if "locale" in b:
        if b["locale"] not in ("ar", "en"): raise HttpError(400, "locale must be ar or en")
        p.locale = b["locale"]
    p.updated_at = now().isoformat(); h.db.commit(); h.audit("notification_preferences_updated", "user", h.user.id)
    return {"user_id": h.user.id, "email_enabled": p.email_enabled, "events": p.events or list(emailer.EVENTS), "locale": p.locale}

@route("GET", "/api/health")
def health(h):
    return {"status": "ok", "version": __version__, "env": h.app_ctx["settings"].env}

@route("GET", "/api/health/ready")
def health_ready(h):
    """Readiness: the database answers and the schema is migrated. Used by the container healthcheck."""
    from sqlalchemy import text
    try:
        h.db.execute(text("SELECT 1")); v = h.db.execute(text("SELECT max(version) FROM schema_migrations")).scalar()
    except Exception:
        raise HttpError(503, "database not ready")
    return {"status": "ready", "version": __version__, "schema": v}

import sys as _sys  # noqa: E402
if __name__ == "__main__":   # running as `python -m finexis.app`: alias so practice imports this same module
    _sys.modules.setdefault("finexis.app", _sys.modules["__main__"])
from . import practice, practice2, workflow2  # noqa: E402,F401  (registers v1.1.0 routes)

class Index(tornado.web.StaticFileHandler):
    def set_extra_headers(self, path):
        self.set_header("Cache-Control", "no-cache")
        self.set_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")

def make_app(settings=None):
    from .migrate import migrate
    settings = settings or Settings()
    engine = make_engine(settings.database_url); migrate(engine)
    ctx = {"settings": settings, "engine": engine, "Session": make_sessionmaker(engine)}
    fe = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
    app = tornado.web.Application([(r"(/api/.*)", Api, {"app_ctx": ctx}), (r"/()", Index, {"path": fe, "default_filename": "index.html"}), (r"/(.*)", Index, {"path": fe})],
                                  max_body_size=settings.max_upload_mb * 1400000 + 100000)
    app.ctx = ctx
    return app

def main():
    from .backup import start_scheduler
    s = Settings(); app = make_app(s); app.listen(s.port, s.host)
    start_scheduler(app.ctx)
    print(f"FINEXIS {__version__} [{s.env}] listening on http://{s.host}:{s.port}"); tornado.ioloop.IOLoop.current().start()

if __name__ == "__main__":
    main()
