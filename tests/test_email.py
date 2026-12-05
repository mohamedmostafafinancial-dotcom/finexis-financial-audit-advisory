import unittest
from tests.test_api import Base

class TestEmailSystem(Base):
    def setUp(self):
        super().setUp()
        self.admin = self.login("admin")

    def test_status_not_configured_without_smtp(self):
        c, b = self.api("GET", "/api/admin/email/status", self.admin)
        self.assertEqual(c, 200); self.assertFalse(b["smtp_configured"]); self.assertEqual(b["state"], "NOT CONFIGURED")
        for k in ("queued", "sent", "failed", "suppressed"): self.assertIn(k, b["queue"])

    def test_test_email_409_without_smtp(self):
        c, b = self.api("POST", "/api/admin/email/test", self.admin, {"to": "someone@example.invalid"})
        self.assertEqual(c, 409); self.assertIn("SMTP is not configured", b["error"])

    def test_queued_mail_is_never_reported_sent_without_smtp(self):
        # trigger a real queued email (password reset request queues one)
        self.api("POST", "/api/auth/password/forgot", body={"email": "analyst@demo.finexis.invalid"})
        c, q = self.api("GET", "/api/admin/email/queue", self.admin)
        self.assertEqual(c, 200)
        rows = q if isinstance(q, list) else q["items"]
        self.assertTrue(rows, "expected at least one queued email")
        self.assertTrue(all(r["status"] != "sent" for r in rows))
        res = self.api("POST", "/api/admin/email/process", self.admin)[1]
        self.assertEqual(res["sent"], 0)
        q2 = self.api("GET", "/api/admin/email/queue?status=sent", self.admin)[1]
        self.assertEqual(q2 if isinstance(q2, list) else q2["items"], [])

    def test_queue_pagination_envelope(self):
        c, b = self.api("GET", "/api/admin/email/queue?page=1&page_size=5", self.admin)
        self.assertEqual(c, 200); self.assertIn("items", b)

    def test_notification_preferences_roundtrip(self):
        t = self.login("analyst")
        c, p = self.api("GET", "/api/notifications/preferences", t)
        self.assertEqual(c, 200); self.assertTrue(p["email_enabled"]); self.assertIn("password_reset", p["events"])
        c, p2 = self.api("PUT", "/api/notifications/preferences", t, {"email_enabled": False, "locale": "en"})
        self.assertEqual(c, 200, p2); self.assertFalse(p2["email_enabled"]); self.assertEqual(p2["locale"], "en")
        p3 = self.api("GET", "/api/notifications/preferences", t)[1]
        self.assertFalse(p3["email_enabled"])
        self.assertEqual(self.api("PUT", "/api/notifications/preferences", t, {"events": ["nope_event"]})[0], 400)
        self.assertEqual(self.api("PUT", "/api/notifications/preferences", t, {"locale": "fr"})[0], 400)

    def test_admin_endpoints_require_admin(self):
        t = self.login("analyst")
        self.assertEqual(self.api("GET", "/api/admin/email/status", t)[0], 403)
        self.assertEqual(self.api("GET", "/api/admin/email/queue", t)[0], 403)

if __name__ == "__main__":
    unittest.main()
