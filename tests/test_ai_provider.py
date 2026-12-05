import unittest
from tests.test_api import Base

class TestAIProviderContract(Base):
    def test_health_not_configured_without_key(self):
        t = self.login("analyst")
        c, b = self.api("GET", "/api/ai/health", t)
        self.assertEqual(c, 200, b)
        self.assertFalse(b["configured"]); self.assertEqual(b["state"], "NOT CONFIGURED")
        self.assertEqual(b["provider"], "offline")
        self.assertNotIn("key", str(b).lower().replace("api_key", ""))   # never leaks key material

    def test_health_requires_permission(self):
        self.assertEqual(self.api("GET", "/api/ai/health")[0], 401)

    def test_offline_fallback_still_drafts(self):
        t = self.login("analyst"); cid = self.cid(t, "Alfa")
        c, b = self.api("POST", "/api/ai/draft", t, {"client_id": cid, "kind": "cash_flow_analysis"})
        self.assertEqual(c, 200, b); self.assertEqual(b.get("method"), "rule-based"); self.assertTrue(b.get("findings"))

if __name__ == "__main__":
    unittest.main()
