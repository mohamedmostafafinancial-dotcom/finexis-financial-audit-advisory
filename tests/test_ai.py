"""v1.2.0 AI drafting tests: offline status (never fake AI), consent gate, provider retries/usage
against a local stub HTTP server, rule-based fallback labelling, 12 draft kinds."""
import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from tests.test_api import Base
from finexis import ai as ai_mod, ai_provider
from finexis.db import AiUsage, SystemSetting

class TestDraftsOffline(Base):
    def test_status_offline_without_key(self):
        t = self.login("analyst")
        c, s = self.api("GET", "/api/ai/status", t)
        self.assertEqual(c, 200); self.assertEqual(s["provider"], "offline"); self.assertFalse(s["configured"])
    def test_all_12_kinds_rule_based_when_offline(self):
        t = self.login("analyst")
        cid = self.cid(t, "Alfa")
        c, kinds = self.api("GET", "/api/ai/draft-kinds", t); self.assertEqual(len(kinds), 12)
        for k in kinds:
            c, d = self.api("POST", "/api/ai/draft", t, {"client_id": cid, "kind": k})
            self.assertEqual(c, 200, (k, d))
            self.assertEqual(d["ai_status"], "offline")
            self.assertIn("rule-based", d.get("ai_note", "") + d.get("method", ""))
            self.assertIn("DRAFT", d["status"]); self.assertFalse(d.get("can_post_entries", True))
        db = self.ctx["Session"]()
        self.assertEqual(db.query(AiUsage).filter_by(status="offline").count(), 12); db.close()

class _Stub(BaseHTTPRequestHandler):
    responses = []
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Stub.requests.append(json.loads(body))
        payload = _Stub.responses.pop(0) if _Stub.responses else (200, {"choices": [{"message": {"content": "DRAFT text"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "stub-1"})
        code, obj = payload
        data = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass

class TestProviderMechanics(Base):
    def setUp(self):
        super().setUp()
        _Stub.responses = []; _Stub.requests = []
        self.http = HTTPServer(("127.0.0.1", 0), _Stub)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        s = self.settings
        s.ai_provider = "openai_compatible"; s.ai_api_key = "test-key-not-real"; s.ai_base_url = f"http://127.0.0.1:{self.http.server_port}"
        s.ai_model = "stub-1"; s.ai_backoff = 0.01; s.ai_max_retries = 2; s.ai_timeout = 5; s.ai_price_in_per_1k = 0.001; s.ai_price_out_per_1k = 0.002
    def tearDown(self):
        self.http.shutdown(); super().tearDown()
    def test_retry_then_success_with_usage_and_cost(self):
        _Stub.responses = [(500, {"error": "boom"}), (200, {"choices": [{"message": {"content": "ok draft"}}], "usage": {"prompt_tokens": 100, "completion_tokens": 50}, "model": "stub-1"})]
        db = self.ctx["Session"](); db.add(SystemSetting(key="ai.external_consent", value="1")); db.commit()
        t = self.login("analyst"); cid = self.cid(t, "Alfa")
        c, d = self.api("POST", "/api/ai/draft", t, {"client_id": cid, "kind": "financial_statement_analysis"})
        self.assertEqual(c, 200, d); self.assertEqual(d["ai_status"], "ok"); self.assertEqual(d["draft_text"], "ok draft")
        self.assertEqual(len(_Stub.requests), 2)  # retried once
        u = db.query(AiUsage).filter_by(status="ok").first()
        self.assertEqual(u.prompt_tokens, 100); self.assertAlmostEqual(float(u.cost_usd), 0.0002, places=6); db.close()
    def test_consent_off_returns_rule_based_not_ai(self):
        # provider configured but admin has NOT consented to external sharing
        t = self.login("analyst"); cid = self.cid(t, "Alfa")
        c, d = self.api("POST", "/api/ai/draft", t, {"client_id": cid, "kind": "financial_statement_analysis"})
        self.assertEqual(d["ai_status"], "refused"); self.assertIn("rule-based", d["ai_note"].lower())
        self.assertEqual(len(_Stub.requests), 0)  # nothing left the system
    def test_provider_error_falls_back_honestly(self):
        _Stub.responses = [(500, {"e": 1}), (500, {"e": 2}), (500, {"e": 3})]
        db = self.ctx["Session"](); db.add(SystemSetting(key="ai.external_consent", value="1")); db.commit()
        t = self.login("analyst"); cid = self.cid(t, "Alfa")
        c, d = self.api("POST", "/api/ai/draft", t, {"client_id": cid, "kind": "cash_flow_analysis"})
        self.assertEqual(d["ai_status"], "error"); self.assertIn("rule-based", d["ai_note"].lower())
        self.assertEqual(len(_Stub.requests), 3)  # initial + 2 retries
        db.close()

if __name__ == "__main__":
    import unittest; unittest.main()
