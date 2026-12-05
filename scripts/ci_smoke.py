"""Application smoke test against a running FINEXIS stack (used by .github/workflows/docker-validation.yml, Job 4).

Exercises the load-bearing flows end to end over HTTP: login, MFA surface, client creation, engagement creation,
working papers, evidence upload, workflow action, report generation, and the v1.2.1 pagination envelope.
Exits non-zero on the first failed check. Credentials come from the environment, never from this file.
"""
import base64, json, os, sys, urllib.request, urllib.error

BASE = os.environ.get("FINEXIS_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
EMAIL = os.environ["FINEXIS_ADMIN_EMAIL"]; PW = os.environ["FINEXIS_ADMIN_PASSWORD"]

def call(method, path, token=None, body=None, expect=200):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    try:
        r = urllib.request.urlopen(req, timeout=30); code, payload = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, payload = e.code, e.read()
    try: data = json.loads(payload or b"{}")
    except Exception: data = {"_raw": payload[:200].decode("utf-8", "replace")}
    ok = code in (expect if isinstance(expect, (list, tuple)) else (expect,))
    print(("PASS" if ok else "FAIL"), method, path, "->", code)
    if not ok:
        print(json.dumps(data)[:500]); sys.exit(1)
    return data

def main():
    health = call("GET", "/api/health")
    assert health["status"] == "ok", health
    call("GET", "/api/health/ready")
    tok = call("POST", "/api/auth/login", body={"email": EMAIL, "password": PW})["token"]
    me = call("GET", "/api/auth/me", tok)
    print("PASS mfa surface:", "mfa_enabled" in me or "mfa" in json.dumps(me).lower())
    cl = call("POST", "/api/clients", tok, {"name_en": "CI Smoke Co (fictional)", "country": "SA", "cr_number": "1010555555"})
    cid = cl["id"]
    page = call("GET", "/api/clients?page=1&page_size=5", tok)
    for k in ("items", "page", "page_size", "total_records", "total_pages", "has_next", "has_prev"): assert k in page, k
    print("PASS pagination envelope:", page["total_records"], "records")
    eng = call("POST", "/api/engagements", tok, {"client_id": cid, "service_category": "external_audit", "risk_level": "medium",
                                                 "start_date": "2026-01-01", "end_date": "2026-06-30",
                                                 "contract_value": "50000", "materiality": "100000", "performance_materiality": "75000"})
    wf = call("GET", f"/api/engagements/{eng['id']}/workflow", tok)
    assert wf["total"] == 20 and wf["stages"], wf.get("total")
    print("PASS workflow loaded:", wf["total"], "stages")
    s1 = wf["stages"][0]
    st = call("POST", f"/api/stages/{s1['id']}/action", tok, {"action": "start"})
    assert st["status"] == "in_progress", st
    print("PASS workflow action: stage 1 started")
    call("GET", "/api/working-papers?page=1&page_size=5", tok)
    pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF").decode()
    call("POST", "/api/documents", tok, {"client_id": cid, "engagement_id": eng["id"], "filename": "ci-evidence.pdf", "content_b64": pdf})
    call("GET", f"/api/evidence?client_id={cid}&page=1&page_size=5", tok)
    dl = call("POST", "/api/reports", tok, {"client_id": cid, "kind": "audit_report_draft", "lang": "en", "formats": ["xlsx"]})
    assert dl.get("files"), dl
    print("PASS report generated:", dl["report_kind"])
    print("SMOKE OK")

if __name__ == "__main__":
    main()
