"""v1.2.0 security hardening tests: login protection (progressive delay, configurable lockout,
IP limiting, admin notification), MFA recovery codes and disable, admin security settings, backup API."""
import os
from tests.test_api import Base, PW
from finexis.db import LoginAttempt, Notification, User
from finexis import security as sec

class TestLoginProtection(Base):
    def test_attempts_recorded_and_lockout_notified(self):
        for _ in range(5): self.login("viewer", "bad")
        db = self.ctx["Session"]()
        self.assertGreaterEqual(db.query(LoginAttempt).filter_by(email="viewer@demo.finexis.invalid", success=False).count(), 5)
        admin = db.query(User).filter_by(email="admin@demo.finexis.invalid").first()
        self.assertTrue(db.query(Notification).filter_by(user_id=admin.id).count() >= 1)  # lockout notification
        db.close()
        self.assertEqual(self.login("viewer")[0], 423)
    def test_admin_views_attempts(self):
        self.login("viewer", "bad")
        t = self.login("admin")
        c, rows = self.api("GET", "/api/admin/login-attempts", t)
        self.assertEqual(c, 200); self.assertTrue(any(r["email"] == "viewer@demo.finexis.invalid" and not r["success"] for r in rows))
        self.assertEqual(self.api("GET", "/api/admin/login-attempts", self.login("analyst"))[0], 403)
    def test_limits_configurable(self):
        t = self.login("admin")
        c, cur = self.api("GET", "/api/admin/security-settings", t); self.assertEqual(c, 200)
        self.assertEqual(cur["login.max_attempts"], 5)
        c, new = self.api("PUT", "/api/admin/security-settings", t, {"limits": {"login.max_attempts": 2}})
        self.assertEqual(new["login.max_attempts"], 2)
        self.assertEqual(self.api("PUT", "/api/admin/security-settings", t, {"limits": {"nope": 1}})[0], 400)
        self.assertEqual(self.api("PUT", "/api/admin/security-settings", self.login("analyst"), {"limits": {"login.max_attempts": 9}})[0], 403)
        self.login("viewer", "bad"); self.login("viewer", "bad")
        self.assertEqual(self.login("viewer")[0], 423)  # locked after 2 with the new limit
    def test_progressive_delay_kicks_in(self):
        self.login("viewer", "bad"); self.login("viewer", "bad")
        c, b = self.login("viewer", "bad")
        self.assertEqual(c, 429); self.assertGreaterEqual(b["retry_after"], 0)
    def test_successful_login_resets(self):
        self.login("viewer", "bad")
        self.assertIsInstance(self.login("viewer"), str)
        db = self.ctx["Session"](); u = db.query(User).filter_by(email="viewer@demo.finexis.invalid").first()
        self.assertEqual(u.failed_logins, 0); db.close()

class TestMfaLifecycle(Base):
    def test_recovery_codes_single_use(self):
        t = self.login("partner")
        c, s = self.api("POST", "/api/auth/mfa/setup", t)
        c, conf = self.api("POST", "/api/auth/mfa/confirm", t, {"otp": sec.totp(s["secret"])})
        self.assertEqual(c, 200); self.assertEqual(len(conf["recovery_codes"]), 10)
        code = conf["recovery_codes"][0]
        tok = self.login("partner", otp=code); self.assertIsInstance(tok, str)           # works once
        self.assertEqual(self.login("partner", otp=code)[0], 401)                        # second use rejected
    def test_regenerate_requires_password(self):
        t = self.login("partner")
        c, s = self.api("POST", "/api/auth/mfa/setup", t)
        self.api("POST", "/api/auth/mfa/confirm", t, {"otp": sec.totp(s["secret"])})
        self.assertEqual(self.api("POST", "/api/auth/mfa/recovery-codes", t, {"password": "wrong"})[0], 401)
        c, r = self.api("POST", "/api/auth/mfa/recovery-codes", t, {"password": PW})
        self.assertEqual(c, 200); self.assertEqual(len(r["recovery_codes"]), 10)
    def test_disable_self_with_password_and_admin_for_other(self):
        t = self.login("partner")
        c, s = self.api("POST", "/api/auth/mfa/setup", t)
        self.api("POST", "/api/auth/mfa/confirm", t, {"otp": sec.totp(s["secret"])})
        self.assertEqual(self.api("POST", "/api/auth/mfa/disable", t, {"password": "wrong"})[0], 401)
        self.assertEqual(self.api("POST", "/api/auth/mfa/disable", t, {"password": PW})[1]["ok"], True)
        r = self.login("partner"); self.assertIsInstance(r, str)   # no MFA any more
        # analyst cannot disable for someone else; admin can
        db = self.ctx["Session"](); partner = db.query(User).filter_by(email="partner@demo.finexis.invalid").first(); db.close()
        self.assertEqual(self.api("POST", "/api/auth/mfa/disable", self.login("analyst"), {"user_id": partner.id})[0], 403)
        self.assertEqual(self.api("POST", "/api/auth/mfa/disable", self.login("admin"), {"user_id": partner.id})[1]["ok"], True)

class TestBackupApi(Base):
    def test_backup_history_verify_and_restore_auth(self):
        t = self.login("admin")
        c, b = self.api("POST", "/api/backup", t); self.assertEqual(c, 200, b)
        path = b["file"]; self.assertTrue(os.path.exists(path))
        c, hist = self.api("GET", "/api/backups", t)
        self.assertEqual(hist[0]["status"], "ok"); self.assertEqual(hist[0]["path"], path)
        c, v = self.api("POST", "/api/backups/verify", t, {"path": path})
        self.assertTrue(v["checksums_ok"])
        # non-admin cannot restore; partner cannot even backup (no backup.run)
        self.assertEqual(self.api("POST", "/api/backups/restore", self.login("manager"), {"path": path})[0], 403)
        self.assertEqual(self.api("POST", "/api/backup", self.login("analyst"))[0], 403)
        c, r = self.api("POST", "/api/backups/restore", t, {"path": path})
        self.assertEqual(c, 200); self.assertGreaterEqual(r["restored_files"], 1)
        c, al = self.api("GET", "/api/auditlog?limit=5", t)
        self.assertTrue(any(a["action"] == "backup_restored" for a in al))

if __name__ == "__main__":
    import unittest; unittest.main()

class TestPasswordAndSessions(Base):
    def test_password_change_revokes_other_sessions_and_validates(self):
        t1 = self.login("analyst"); t2 = self.login("analyst")
        self.assertEqual(self.api("GET", "/api/clients", t2)[0], 200)
        self.assertEqual(self.api("POST", "/api/auth/password", t1, {"current": PW, "new": "weak"})[0], 400)
        self.assertEqual(self.api("POST", "/api/auth/password", t1, {"current": PW, "new": PW})[0], 400)
        self.assertEqual(self.api("POST", "/api/auth/password", t1, {"current": "wrong", "new": "New-Passw0rd-Z1x"})[0], 401)
        c, r = self.api("POST", "/api/auth/password", t1, {"current": PW, "new": "New-Passw0rd-Z1x"}); self.assertEqual(c, 200); self.assertGreaterEqual(r["other_sessions_revoked"], 1)
        self.assertEqual(self.api("GET", "/api/clients", t1)[0], 200)   # current session stays
        self.assertEqual(self.api("GET", "/api/clients", t2)[0], 401)   # other session ended
        self.assertEqual(self.login("analyst", "New-Passw0rd-Z1x") is not None and isinstance(self.login("analyst", "New-Passw0rd-Z1x"), str), True)
    def test_admin_reset_clears_lock_and_sessions(self):
        for _ in range(5): self.login("viewer", "bad")
        self.assertEqual(self.login("viewer")[0], 423)
        a = self.login("admin"); c, us = self.api("GET", "/api/users", a); vid = [u["id"] for u in us if u["email"].startswith("viewer@")][0]
        self.assertEqual(self.api("POST", f"/api/users/{vid}/reset-password", self.login("analyst"), {"new": "Reset-Passw0rd-Q2x"})[0], 403)
        self.assertEqual(self.api("POST", f"/api/users/{vid}/reset-password", a, {"new": "weak"})[0], 400)
        self.assertEqual(self.api("POST", f"/api/users/{vid}/reset-password", a, {"new": "Reset-Passw0rd-Q2x"})[0], 200)
        self.assertIsInstance(self.login("viewer", "Reset-Passw0rd-Q2x"), str)
