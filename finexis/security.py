"""Authentication, MFA (TOTP RFC 6238), RBAC, encryption at rest, hash-chained audit log."""
import base64, hashlib, hmac, json, os, secrets, struct, time
from datetime import timedelta
from cryptography.fernet import Fernet
from .db import User, Session as DbSession, AuditLog, now

PASSWORD_MIN = 12

def hash_password(pw):
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()

def verify_password(pw, stored):
    try:
        _, n, r, p, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False

def check_password_policy(pw):
    if len(pw) < PASSWORD_MIN:
        raise ValueError(f"password must be at least {PASSWORD_MIN} characters")
    if pw.lower() == pw or pw.upper() == pw or not any(c.isdigit() for c in pw):
        raise ValueError("password needs upper and lower case letters and a digit")

# ---- TOTP ----
def new_totp_secret():
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")

def totp(secret, t=None, step=30, digits=6):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = int((t if t is not None else time.time()) // step)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)

def verify_totp(secret, code, window=1):
    code = str(code).strip()
    now_t = time.time()
    return any(hmac.compare_digest(totp(secret, now_t + w * 30), code) for w in range(-window, window + 1))

# ---- encryption at rest ----
def fernet(secret_key):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret_key.encode()).digest()))

# ---- RBAC ----
ROLES = ["system_admin", "managing_partner", "engagement_partner", "audit_manager", "senior_auditor", "auditor", "financial_consultant",
         "financial_analyst", "tax_consultant", "client_user", "read_only"]
# Review seniority used by the approval workflows. system_admin has rank 0 on purpose: administering the system does not confer audit sign-off.
ROLE_RANK = {"auditor": 0, "financial_analyst": 0, "tax_consultant": 0, "financial_consultant": 0, "read_only": -1, "client_user": -1, "system_admin": -1,
             "senior_auditor": 1, "audit_manager": 2, "engagement_partner": 3, "managing_partner": 3}
LEVEL_NAME = {1: "senior_auditor", 2: "audit_manager", 3: "engagement_partner"}
def rank(role):
    return ROLE_RANK.get(role, -1)

_READ = {"clients.read", "engagements.read", "audit.read", "models.read", "docs.read", "risk.read", "reports.read", "dashboard.read", "requests.read", "findings.read", "datasets.read"}
_PRACTICE = {"evidence.review", "adjust.write", "adjust.approve", "fx.write", "clients.archive", "messages.write", "sampling.run"}
_WRITE_ADV = {"clients.write", "engagements.write", "models.write", "docs.write", "requests.write", "calc.use", "reports.generate", "datasets.write", "ai.use"}
PERMISSIONS = {
    "system_admin": {"*"},
    "managing_partner": _PRACTICE | _READ | _WRITE_ADV | {"audit.write", "audit.review", "models.approve", "datasets.approve", "reports.approve", "risk.write", "findings.write", "users.read", "auditlog.read", "backup.run"},
    "engagement_partner": _READ | _WRITE_ADV | _PRACTICE | {"audit.write", "audit.review", "models.approve", "datasets.approve", "reports.approve", "risk.write", "findings.write", "auditlog.read"},
    "auditor": _READ | (_WRITE_ADV - {"clients.write", "engagements.write", "reports.generate"}) | {"audit.write", "findings.write", "sampling.run", "messages.write", "adjust.write"},
    "audit_manager": _PRACTICE | _READ | _WRITE_ADV | {"audit.write", "audit.review", "models.approve", "datasets.approve", "reports.approve", "risk.write", "findings.write"},
    "senior_auditor": {"evidence.review", "adjust.write", "sampling.run", "messages.write"} | _READ | _WRITE_ADV | {"audit.write", "audit.review", "risk.write", "findings.write"},
    "financial_consultant": {"fx.write", "messages.write", "sampling.run"} | _READ | _WRITE_ADV | {"risk.write", "models.approve", "reports.approve"},
    "financial_analyst": _READ | (_WRITE_ADV - {"clients.write", "engagements.write"}),
    "tax_consultant": _READ | (_WRITE_ADV - {"clients.write", "engagements.write"}) | {"tax.use"},
    "client_user": {"portal.access"},
    "read_only": _READ,
}

def can(role, perm):
    p = PERMISSIONS.get(role, set())
    return "*" in p or perm in p

# ---- sessions ----
def create_session(db, user, hours, mfa_pending=False):
    token = secrets.token_urlsafe(32)
    s = DbSession(user_id=user.id, token_hash=hashlib.sha256(token.encode()).hexdigest(), created_at=now().isoformat(),
                  expires_at=(now() + timedelta(hours=hours)).isoformat(), mfa_pending=mfa_pending)
    db.add(s); db.commit()
    return token

def lookup_session(db, token):
    if not token:
        return None, None
    s = db.query(DbSession).filter_by(token_hash=hashlib.sha256(token.encode()).hexdigest(), revoked=False).first()
    if not s or s.expires_at < now().isoformat():
        return None, None
    u = db.get(User, s.user_id)
    if not u or not u.active:
        return None, None
    return u, s

# ---- audit log (hash chained, tamper evident) ----
def _digest(prev, rec):
    return hashlib.sha256((prev + json.dumps(rec, sort_keys=True, default=str)).encode()).hexdigest()

def log(db, tenant_id, user_id, action, entity_type=None, entity_id=None, detail=None):
    last = db.query(AuditLog).filter_by(tenant_id=tenant_id).order_by(AuditLog.id.desc()).first()
    prev = last.hash if last else "0" * 64
    ts = now().isoformat()
    rec = {"t": tenant_id, "u": user_id, "ts": ts, "a": action, "et": entity_type, "ei": entity_id, "d": detail}
    row = AuditLog(tenant_id=tenant_id, user_id=user_id, ts=ts, action=action, entity_type=entity_type, entity_id=entity_id,
                   detail=detail, prev_hash=prev, hash=_digest(prev, rec))
    db.add(row); db.commit()

def verify_log(db, tenant_id):
    prev, n = "0" * 64, 0
    for r in db.query(AuditLog).filter_by(tenant_id=tenant_id).order_by(AuditLog.id).all():
        rec = {"t": r.tenant_id, "u": r.user_id, "ts": r.ts, "a": r.action, "et": r.entity_type, "ei": r.entity_id, "d": r.detail}
        if r.prev_hash != prev or r.hash != _digest(prev, rec):
            return {"valid": False, "broken_at_id": r.id, "checked": n}
        prev, n = r.hash, n + 1
    return {"valid": True, "checked": n}
