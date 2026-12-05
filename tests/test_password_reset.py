import re, unittest
from tests.test_api import Base, PW
from finexis.db import EmailQueue, PasswordResetToken

GENERIC = "If this email has an active account"

class TestPasswordReset(Base):
    def _request(self, email):
        return self.api("POST", "/api/auth/password/forgot", body={"email": email, "base_url": "http://app.test"})

    def _tokens_for(self, email):
        db = self.ctx["Session"]()
        rows = db.query(EmailQueue).filter_by(to_email=email, event="password_reset").all()
        out = []
        for row in rows:
            if row.body_text:
                m = re.search(r"#reset=([A-Za-z0-9_\-]+)", row.body_text)
                if m: out.append(m.group(1))
        db.close(); return out

    def _active_token(self, email):
        import hashlib
        from finexis.db import User
        db = self.ctx["Session"]()
        active = {t.token_hash for t in db.query(PasswordResetToken).join(User, User.id == PasswordResetToken.user_id).filter(User.email == email, PasswordResetToken.used == False)}
        db.close()
        for tok in self._tokens_for(email):
            if hashlib.sha256(tok.encode()).hexdigest() in active: return tok
        return None

    def test_generic_response_never_reveals_account(self):
        for email in ("analyst@demo.finexis.invalid", "nobody@example.invalid", "not-an-email"):
            c, b = self._request(email)
            self.assertEqual(c, 200); self.assertIn(GENERIC, b["message"])

    def test_full_reset_flow_revokes_sessions(self):
        old = self.login("analyst")
        c, _ = self._request("analyst@demo.finexis.invalid"); self.assertEqual(c, 200)
        token = self._active_token("analyst@demo.finexis.invalid")
        self.assertTrue(token, "reset link should be in the queued email body")
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"token": token, "new_password": "weak"})[0], 400)
        c, b = self.api("POST", "/api/auth/password/reset", body={"token": token, "new_password": "N3w-Str0ng-Pass!"})
        self.assertEqual(c, 200, b); self.assertGreaterEqual(b["sessions_revoked"], 1)
        self.assertEqual(self.api("GET", "/api/auth/me", old)[0], 401)                       # old session revoked
        self.assertEqual(self.login("analyst", PW)[0], 401)                                   # old password dead
        self.assertIsInstance(self.login("analyst", "N3w-Str0ng-Pass!"), str)                 # new password works
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"token": token, "new_password": "An0ther-Pass-1"})[0], 400)  # single use

    def test_bogus_token_rejected(self):
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"token": "bogus-token-value", "new_password": "An0ther-Pass-1"})[0], 400)
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"new_password": "An0ther-Pass-1"})[0], 400)

    def test_rate_limit_per_email(self):
        for i in range(3):
            self.assertEqual(self._request("manager@demo.finexis.invalid")[0], 200)
        c, b = self._request("manager@demo.finexis.invalid")
        self.assertEqual(c, 429); self.assertIn("too many", b["error"])

    def test_only_one_active_token_per_user(self):
        self._request("senior@demo.finexis.invalid")
        self._request("senior@demo.finexis.invalid")
        toks = self._tokens_for("senior@demo.finexis.invalid")
        self.assertEqual(len(toks), 2); self.assertNotEqual(toks[0], toks[1])
        active = self._active_token("senior@demo.finexis.invalid")
        stale = toks[0] if toks[1] == active else toks[1]
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"token": stale, "new_password": "An0ther-Pass-1"})[0], 400)
        self.assertEqual(self.api("POST", "/api/auth/password/reset", body={"token": active, "new_password": "An0ther-Pass-1"})[0], 200)

if __name__ == "__main__":
    unittest.main()
