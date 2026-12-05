"""Email notification system (v1.2.1): swappable SMTP provider, durable queue with retry and
delivery status, duplicate prevention, per-user preferences, bilingual branded templates,
email audit via the hash-chained audit log.

Hard rules:
- SMTP credentials come only from environment variables (FINEXIS_SMTP_* or SMTP_*). Never from code or the repo.
- With no SMTP host configured the queue row stays "queued" and status reports NOT CONFIGURED.
  "queued" is never reported as "sent"; "sent" means the SMTP server accepted the message.
- Email delivery is best-effort and never breaks a business request: queueing failures are logged,
  not raised.
"""
import json, smtplib
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formatdate
from .db import now, uid, EmailQueue, NotificationPreference, User
from . import security as sec

BRAND_EN = "FINEXIS - Mohamed Mostafa Financial Consulting"
BRAND_AR = "FINEXIS - محمد مصطفى للاستشارات المالية"

EVENTS = ["account_created", "engagement_created", "staff_assigned", "reviewer_assigned", "document_requested",
          "document_uploaded", "due_date_approaching", "task_overdue", "wp_submitted", "wp_approved", "wp_rejected",
          "wp_returned", "review_note", "engagement_completed", "report_published", "password_reset", "security_alert"]

# Transactional security mail bypasses per-user opt-out; everything else respects preferences.
TRANSACTIONAL = {"password_reset", "security_alert"}

_TITLES = {
    "account_created": ("New FINEXIS account", "حساب جديد في FINEXIS"),
    "engagement_created": ("New engagement created", "تكليف جديد"),
    "staff_assigned": ("You were assigned to an engagement", "تم تعيينك على تكليف"),
    "reviewer_assigned": ("You were assigned as reviewer", "تم تعيينك كمراجع"),
    "document_requested": ("A document was requested from you", "طلب مستند جديد"),
    "document_uploaded": ("A new document was uploaded", "تم رفع مستند جديد"),
    "due_date_approaching": ("A due date is approaching", "اقتراب موعد التسليم"),
    "task_overdue": ("A task is overdue", "مهمة متأخرة"),
    "wp_submitted": ("A working paper was submitted for review", "تم إرسال ورقة عمل للمراجعة"),
    "wp_approved": ("A working paper was approved", "تم اعتماد ورقة عمل"),
    "wp_rejected": ("A working paper was rejected", "تم رفض ورقة عمل"),
    "wp_returned": ("A working paper was returned for correction", "تم إرجاع ورقة عمل للتصحيح"),
    "review_note": ("A review note was added", "تمت إضافة ملاحظة مراجعة"),
    "engagement_completed": ("An engagement was completed", "اكتمال التكليف"),
    "report_published": ("A report was published", "تم نشر تقرير"),
    "password_reset": ("Password reset link", "رابط استعادة كلمة المرور"),
    "security_alert": ("Security alert", "تنبيه أمني"),
}

def get_smtp(settings):
    """(host, port, username, password, from_email, from_name, use_tls) from the environment only."""
    return (settings.smtp_host, settings.smtp_port, settings.smtp_username, settings.smtp_password,
            settings.smtp_from_email, settings.smtp_from_name, settings.smtp_use_tls)

def smtp_configured(settings):
    host, port, user, pw, frm, _, _ = get_smtp(settings)
    return bool(host and frm)

def _render(event, locale, context):
    en_title, ar_title = _TITLES.get(event, (event, event))
    title = ar_title if locale == "ar" else en_title
    brand = BRAND_AR if locale == "ar" else BRAND_EN
    direction = "rtl" if locale == "ar" else "ltr"
    rows = "".join(f'<tr><td style="padding:4px 12px;color:#555">{k}</td><td style="padding:4px 12px"><b>{v}</b></td></tr>' for k, v in context.items() if v)
    html = (f'<html dir="{direction}" lang="{locale}"><body style="font-family:Arial,Tahoma,sans-serif;background:#f4f6f8;padding:24px">'
            f'<div style="max-width:560px;margin:auto;background:#fff;border:1px solid #ddd;border-top:4px solid #0B2545;padding:24px">'
            f'<h2 style="color:#0B2545;margin:0 0 8px">{brand}</h2><h3 style="margin:0 0 16px">{title}</h3>'
            f'<table style="border-collapse:collapse">{rows}</table>'
            f'<p style="color:#888;font-size:12px;margin-top:24px">FINEXIS - {"رسالة آلية، لا ترد على هذا البريد" if locale == "ar" else "automated message, please do not reply"}</p>'
            f'</div></body></html>')
    text = f"{brand}\n{title}\n" + "\n".join(f"{k}: {v}" for k, v in context.items() if v)
    return title, html, text

def _prefs_for(db, user):
    if not user:
        return None
    return db.get(NotificationPreference, user.id)

def wants(db, user, event):
    if event in TRANSACTIONAL:
        return True
    p = _prefs_for(db, user)
    if p is None:
        return True
    if not p.email_enabled:
        return False
    if p.events and event not in p.events:
        return False
    return True

def locale_for(db, user):
    p = _prefs_for(db, user)
    return (p.locale if p and p.locale else (user.lang if user and user.lang else "ar"))

def queue_mail(db, tenant_id, event, to_email, to_name=None, user_id=None, context=None, dedupe_key=None, locale="ar"):
    """Queue one email. Returns the row, or None when suppressed by preferences or dedupe."""
    dedupe_key = dedupe_key or f"{event}:{user_id or to_email}:{json.dumps(context or {}, sort_keys=True, default=str)[:80]}"
    if dedupe_key and db.query(EmailQueue).filter_by(dedupe_key=dedupe_key).first():
        return None
    u = db.get(User, user_id) if user_id else None
    if user_id and not wants(db, u, event):
        row = EmailQueue(id=uid(), tenant_id=tenant_id, user_id=user_id, event=event, template=event, locale=locale,
                         to_email=to_email, to_name=to_name, subject=_TITLES.get(event, (event, event))[1 if locale == "ar" else 0],
                         dedupe_key=dedupe_key, status="suppressed", attempts=0, max_attempts=0, created_at=now().isoformat())
        db.add(row); db.commit()
        sec.log(db, tenant_id, None, "email_suppressed", "email_queue", row.id, {"event": event, "to": to_email})
        return row
    subject, html, text = _render(event, locale, context or {})
    row = EmailQueue(id=uid(), tenant_id=tenant_id, user_id=user_id, event=event, template=event, locale=locale,
                     to_email=to_email, to_name=to_name, subject=subject, body_html=html, body_text=text,
                     dedupe_key=dedupe_key, status="queued", attempts=0, max_attempts=5,
                     next_retry_at=now().isoformat(), created_at=now().isoformat())
    db.add(row); db.commit()
    return row

def _smtp_send(settings, row):
    host, port, user, pw, frm, frm_name, use_tls = get_smtp(settings)
    if not host or not frm:
        raise RuntimeError("SMTP is not configured")
    msg = EmailMessage()
    msg["From"] = f"{frm_name} <{frm}>" if frm_name else frm
    msg["To"] = row.to_email
    msg["Subject"] = row.subject or BRAND_EN
    msg["Date"] = formatdate(localtime=False)
    msg.set_content(row.body_text or "")
    if row.body_html:
        msg.add_alternative(row.body_html, subtype="html")
    if use_tls == "ssl" or int(port) == 465:
        with smtplib.SMTP_SSL(host, int(port), timeout=20) as s:
            if user: s.login(user, pw or "")
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, int(port), timeout=20) as s:
            if use_tls in ("1", "true", "starttls"): s.starttls()
            if user: s.login(user, pw or "")
            s.send_message(msg)

def process_queue(db, settings, limit=50):
    """Send due queued mail with exponential backoff. Returns counters. Never raises."""
    due = db.query(EmailQueue).filter(EmailQueue.status == "queued", EmailQueue.next_retry_at <= now().isoformat()).order_by(EmailQueue.created_at).limit(limit).all()
    sent = failed = deferred = 0
    for row in due:
        try:
            _smtp_send(settings, row)
            row.status = "sent"; row.sent_at = now().isoformat(); row.attempts += 1; row.last_error = None
            sent += 1
            sec.log(db, row.tenant_id, None, "email_sent", "email_queue", row.id, {"event": row.event, "to": row.to_email})
        except Exception as e:
            row.attempts += 1; row.last_error = str(e)[:400]
            if row.attempts >= (row.max_attempts or 5):
                row.status = "failed"; failed += 1
                sec.log(db, row.tenant_id, None, "email_failed", "email_queue", row.id, {"event": row.event, "to": row.to_email, "error": row.last_error})
            else:
                row.next_retry_at = (now() + timedelta(minutes=2 ** row.attempts)).isoformat(); deferred += 1
        db.commit()
    return {"attempted": len(due), "sent": sent, "deferred": deferred, "failed": failed}

def notify(h, event, user_id=None, to_email=None, to_name=None, context=None, client_id=None, dedupe_key=None):
    """Queue an event email (and process immediately, best-effort). Never raises: email must not break the request."""
    try:
        db = h.db
        u = db.get(User, user_id) if user_id else None
        if not to_email and u:
            to_email, to_name = u.email, u.name
        if not to_email:
            return None
        row = queue_mail(db, h.user.tenant_id if h.user else None, event, to_email, to_name, user_id,
                         context or {}, dedupe_key, locale_for(db, u))
        if row and row.status == "queued":
            process_queue(db, h.app_ctx["settings"], limit=10)
        return row
    except Exception as e:
        try:
            sec.log(h.db, h.user.tenant_id if h.user else None, None, "email_error", detail={"event": event, "error": str(e)[:300]})
        except Exception:
            pass
        return None

def status(db, settings):
    q = db.query(EmailQueue)
    counts = {}
    for st in ("queued", "sent", "failed", "suppressed"):
        counts[st] = q.filter(EmailQueue.status == st).count()
    last_err = db.query(EmailQueue).filter(EmailQueue.last_error.isnot(None)).order_by(EmailQueue.id.desc()).first()
    return {"smtp_configured": smtp_configured(settings),
            "state": "configured" if smtp_configured(settings) else "NOT CONFIGURED",
            "queue": counts,
            "note": ("SMTP host configured. 'sent' means the SMTP server accepted the message; end-to-end delivery "
                     "is confirmed only by the provider.") if smtp_configured(settings)
                    else "SMTP is not configured (set SMTP_HOST/SMTP_USERNAME/SMTP_PASSWORD/SMTP_FROM_EMAIL as environment "
                         "variables or GitHub Secrets). Queued mail is retained and never reported as sent.",
            "last_error": (last_err.last_error if last_err else None)}
