"""AI provider architecture (v1.2.0). A swappable provider interface with key management,
timeouts, retries, usage and cost logging, and privacy controls.

Hard rules:
- API keys come only from the environment (FINEXIS_AI_API_KEY). Never from code, DB seeds or the repo.
- With no configured provider, every AI endpoint reports status "offline" and the system falls back to the
  deterministic rule-based engine, clearly labelled as rule-based. No fake AI results are ever shown.
- Client data is sent to an external provider only when the admin has enabled it (system setting ai.external_consent=1).
- All drafts are DRAFT and need human approval; the AI cannot post entries, approve anything or modify client data.
"""
import json, time, urllib.request, urllib.error
from decimal import Decimal
from .db import now, uid, AiUsage, SystemSetting

class AIOffline(Exception):
    pass

class Provider:
    name = "base"
    def configured(self):
        return False
    def complete(self, system_prompt, user_prompt, settings):
        raise AIOffline("no provider configured")

class OpenAICompatible(Provider):
    """Any OpenAI-compatible chat-completions endpoint (base URL configurable)."""
    name = "openai_compatible"
    def __init__(self, api_key, base_url, model):
        self.api_key, self.base_url, self.model = api_key, base_url.rstrip("/"), model
    def configured(self):
        return bool(self.api_key)
    def complete(self, system_prompt, user_prompt, settings):
        if not self.api_key:
            raise AIOffline("FINEXIS_AI_API_KEY is not set")
        body = json.dumps({"model": self.model, "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                           "temperature": 0.2}).encode()
        last_err = None
        for attempt in range(int(settings.ai_max_retries) + 1):
            try:
                req = urllib.request.Request(self.base_url + "/chat/completions", data=body,
                                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key})
                with urllib.request.urlopen(req, timeout=int(settings.ai_timeout)) as r:
                    out = json.loads(r.read().decode())
                ch = out["choices"][0]["message"]["content"]
                u = out.get("usage") or {}
                return {"text": ch, "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"), "model": out.get("model", self.model)}
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code}: {e.read()[:200]!r}"
                if e.code in (400, 401, 403, 404, 422):
                    break  # not retryable
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt < int(settings.ai_max_retries):
                time.sleep(min(2 ** attempt, 8) * float(getattr(settings, 'ai_backoff', 1.0)))
        raise RuntimeError(f"AI provider request failed after retries: {last_err}")

def get_provider(settings):
    if settings.ai_provider == "openai_compatible" and settings.ai_api_key:
        return OpenAICompatible(settings.ai_api_key, settings.ai_base_url, settings.ai_model)
    return Provider()

def external_consent(db):
    row = db.get(SystemSetting, "ai.external_consent")
    return bool(row and row.value == "1")

def status(db, settings):
    p = get_provider(settings)
    q = db.query(AiUsage)
    tot_in = sum(r.prompt_tokens or 0 for r in q.all()); tot_out = sum(r.completion_tokens or 0 for r in q.all())
    cost = sum((r.cost_usd for r in q.all() if r.cost_usd is not None), Decimal(0))
    return {"provider": settings.ai_provider if p.configured() else "offline", "configured": p.configured(),
            "external_consent": external_consent(db),
            "model": settings.ai_model if p.configured() else None,
            "usage": {"requests": q.count(), "prompt_tokens": tot_in, "completion_tokens": tot_out, "cost_usd": str(cost)},
            "note": "No API key configured: AI drafting is offline. The deterministic rule-based engine remains available and is always labelled as such." if not p.configured()
                    else "Provider configured. Drafts are DRAFT and require human approval."}

def log_usage(db, tenant_id, user_id, provider, kind, result=None, status="ok", error=None, settings=None):
    cost = None
    if result and settings:
        cost = Decimal((result.get("prompt_tokens") or 0)) * Decimal(str(settings.ai_price_in_per_1k)) / 1000 + \
               Decimal((result.get("completion_tokens") or 0)) * Decimal(str(settings.ai_price_out_per_1k)) / 1000
    db.add(AiUsage(id=uid(), ts=now().isoformat(), tenant_id=tenant_id, user_id=user_id, provider=provider, kind=kind,
                   prompt_tokens=(result or {}).get("prompt_tokens"), completion_tokens=(result or {}).get("completion_tokens"),
                   cost_usd=cost, status=status, error=(error or "")[:500] or None))
    db.commit()

GUARDRAILS = """You are a drafting assistant inside an audit platform. Rules you must follow:
- Never invent figures, documents, findings, sources or standard references. Use only the data supplied below.
- Cite the source record for every statement, using the supplied dataset/account references.
- List missing information explicitly. State assumptions and limitations.
- Never issue a final professional opinion. Output is a DRAFT for human review and approval.
- Write in formal business Arabic AND English (two labelled parts)."""

def draft(db, settings, user, kind, context_text, rule_based_fallback):
    """Run an AI draft when a provider is configured and external sharing is consented; otherwise
    return the rule-based draft with an explicit offline status."""
    p = get_provider(settings)
    if not p.configured():
        out = rule_based_fallback()
        out["ai_status"] = "offline"
        out["ai_note"] = "No AI provider configured: this draft comes from the deterministic rule-based engine, not an AI model."
        log_usage(db, user.tenant_id, user.id, "offline", kind, status="offline")
        return out
    if not external_consent(db):
        out = rule_based_fallback()
        out["ai_status"] = "refused"
        out["ai_note"] = "External AI sharing is disabled by the administrator (ai.external_consent). Rule-based draft returned instead."
        log_usage(db, user.tenant_id, user.id, p.name, kind, status="refused")
        return out
    try:
        res = p.complete(GUARDRAILS, f"Draft type: {kind}\n\nAuthorised data:\n{context_text}", settings)
        log_usage(db, user.tenant_id, user.id, p.name, kind, result=res, settings=settings)
        return {"kind": kind, "ai_status": "ok", "provider": p.name, "model": res.get("model"),
                "draft_text": res["text"], "status": "DRAFT - requires human review and approval before any use",
                "usage": {"prompt_tokens": res.get("prompt_tokens"), "completion_tokens": res.get("completion_tokens")}}
    except Exception as e:
        log_usage(db, user.tenant_id, user.id, p.name, kind, status="error", error=str(e))
        out = rule_based_fallback()
        out["ai_status"] = "error"
        out["ai_note"] = f"AI provider failed ({type(e).__name__}); rule-based draft returned instead. No fabricated AI content is shown."
        return out
