"""Login attempt protection (v1.2.0): attempt recording, progressive delay, temporary lockout,
IP-based and user-based rate limiting, admin notifications. All limits are configurable from the
admin UI (system_settings) with safe defaults. Never relies on IP alone: the per-account counter
and lockout apply regardless of source address."""
from datetime import timedelta
from .db import now, LoginAttempt, SystemSetting, User, Notification

DEFAULTS = {
    "login.max_attempts": "5",          # consecutive failures before lockout
    "login.lockout_minutes": "15",      # base lockout
    "login.progressive_max_factor": "8",# lockout duration cap = base x this
    "login.delay_max_seconds": "30",    # progressive response delay cap
    "login.ip_max_attempts": "30",      # failed attempts per IP inside the window
    "login.ip_window_minutes": "60",
    "login.ip_block_minutes": "30",
    "ai.external_consent": "0",        # 1 = approved data may be sent to the configured AI provider
}

def get_limit(db, key):
    row = db.get(SystemSetting, key)
    v = (row.value if row else None) or DEFAULTS[key]
    return int(v)

def set_limits(db, updates, user_id):
    for k, v in updates.items():
        if k not in DEFAULTS:
            raise ValueError(f"unknown setting {k}")
        iv = int(v)
        if iv < 0 or iv > 100000:
            raise ValueError(f"{k} out of range")
        row = db.get(SystemSetting, k)
        if row:
            row.value, row.updated_by, row.updated_at = str(iv), user_id, now().isoformat()
        else:
            db.add(SystemSetting(key=k, value=str(iv), updated_by=user_id, updated_at=now().isoformat()))
    db.commit()

def current_limits(db):
    return {k: get_limit(db, k) for k in DEFAULTS}

def record(db, email, ip, success, tenant_id=None):
    db.add(LoginAttempt(ts=now().isoformat(), email=(email or "").lower()[:200], ip=(ip or "")[:64], success=bool(success), tenant_id=tenant_id))
    db.commit()

def _failed_since(db, minutes, email=None, ip=None):
    cutoff = (now() - timedelta(minutes=minutes)).isoformat()
    q = db.query(LoginAttempt).filter(LoginAttempt.ts >= cutoff, LoginAttempt.success == False)  # noqa: E712
    if email:
        q = q.filter(LoginAttempt.email == email)
    if ip:
        q = q.filter(LoginAttempt.ip == ip)
    return q.count()

def ip_blocked(db, ip):
    """True while an IP is over its failure budget. Block length = ip_block_minutes from the most recent failure."""
    if not ip:
        return False
    win, maxa = get_limit(db, "login.ip_window_minutes"), get_limit(db, "login.ip_max_attempts")
    block = get_limit(db, "login.ip_block_minutes")
    recent = db.query(LoginAttempt).filter(LoginAttempt.ip == ip, LoginAttempt.ts >= (now() - timedelta(minutes=block)).isoformat(),
                                           LoginAttempt.success == False).count()  # noqa: E712
    return recent > 0 and _failed_since(db, win, ip=ip) >= maxa

def progressive_wait_seconds(db, email):
    """Seconds the caller must wait before another try for this account. The required gap doubles with
    each recent failure (1s, 2s, 4s, ... capped at login.delay_max_seconds)."""
    from datetime import datetime
    cutoff = (now() - timedelta(minutes=30)).isoformat()
    fails = db.query(LoginAttempt).filter(LoginAttempt.email == email, LoginAttempt.success == False,
                                          LoginAttempt.ts >= cutoff).order_by(LoginAttempt.id.desc()).all()  # noqa: E712
    if len(fails) < 2:
        return 0
    cap = get_limit(db, "login.delay_max_seconds")
    wait = min(2 ** (len(fails) - 2), cap)
    try:
        elapsed = (now() - datetime.fromisoformat(fails[0].ts)).total_seconds()
    except Exception:
        return 0
    return max(0, int(wait - elapsed)) if elapsed < wait else 0

def lockout_minutes(db, user):
    """Progressive lockout: each consecutive lockout multiplies the base duration (capped)."""
    base = get_limit(db, "login.lockout_minutes")
    maxa = max(1, get_limit(db, "login.max_attempts"))
    factor_cap = get_limit(db, "login.progressive_max_factor")
    cycles = max(0, (user.failed_logins or 0) // maxa)
    return base * min(2 ** cycles, factor_cap)

def notify_admins_lockout(db, user, ip):
    for admin in db.query(User).filter_by(tenant_id=user.tenant_id, role="system_admin", active=True).all():
        db.add(Notification(tenant_id=user.tenant_id, user_id=admin.id,
                            text=f"Security: account {user.email} locked after repeated failed logins (IP {ip or 'unknown'})",
                            created_at=now().isoformat()))
    try:
        from . import emailer
        for admin in db.query(User).filter_by(tenant_id=user.tenant_id, role="system_admin", active=True).all():
            emailer.queue_mail(db, user.tenant_id, "security_alert", admin.email, admin.name, admin.id,
                               {"Account": user.email, "Event": "account locked after repeated failed logins", "IP": ip or "unknown"},
                               dedupe_key=f"lockout:{user.id}:{now().isoformat()[:13]}", locale=emailer.locale_for(db, admin))
    except Exception:
        pass
    db.commit()
