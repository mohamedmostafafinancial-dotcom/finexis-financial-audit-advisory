"""v1.2.0 access-control matrix: every demo role against sensitive endpoints. Expectations are written out explicitly here
(not derived from the permission table), so a silent permission widening fails the test. 'allowed' means not 401/403."""
from tests.test_api import Base, PW

ROLES = ["admin", "partner", "manager", "senior", "consultant", "analyst", "tax", "viewer"]
ALL_STAFF = set(ROLES)
MATRIX = [  # (method, path, body, allowed roles)
    ("GET", "/api/admin/login-attempts", None, {"admin"}),
    ("GET", "/api/admin/security-settings", None, {"admin"}),
    ("PUT", "/api/admin/security-settings", {"limits": {}}, {"admin"}),
    ("GET", "/api/users", None, {"admin", "partner"}),
    ("POST", "/api/users", {}, {"admin"}),
    ("GET", "/api/auditlog", None, {"admin", "partner"}),
    ("GET", "/api/backups", None, {"admin", "partner"}),
    ("POST", "/api/backups/restore", {}, {"admin"}),
    ("POST", "/api/engagements", {}, {"admin", "partner", "manager", "senior", "consultant"}),
    ("POST", "/api/clients", {}, {"admin", "partner", "manager", "senior", "consultant"}),
    ("POST", "/api/workflow/escalations/run", None, {"admin", "partner", "manager"}),
    ("GET", "/api/clients", None, ALL_STAFF),
    ("GET", "/api/dashboard", None, ALL_STAFF),
    ("GET", "/api/ai/status", None, ALL_STAFF - {"viewer"}),
    ("POST", "/api/ai/draft", {}, ALL_STAFF - {"viewer"}),
]

class TestAccessMatrix(Base):
    def test_matrix(self):
        toks = {r: self.login(r) for r in ROLES}
        for r, t in toks.items(): self.assertIsInstance(t, str, r)
        bad = []
        for m, p, body, allowed in MATRIX:
            for r in ROLES:
                c, _ = self.api(m, p, toks[r], body if body is not None else ({} if m != "GET" else None))
                ok = c not in (401, 403)
                if ok != (r in allowed): bad.append(f"{r} {m} {p} -> {c} (expected {'allow' if r in allowed else 'deny'})")
        self.assertEqual(bad, [], "\n".join(bad))
    def test_unauthenticated_denied_everywhere(self):
        for m, p, body, _ in MATRIX:
            c, _ = self.api(m, p, None, body if body is not None else ({} if m != "GET" else None)); self.assertEqual(c, 401, f"{m} {p}")
    def test_denied_access_is_logged(self):
        t = self.login("viewer"); self.api("GET", "/api/admin/login-attempts", t)
        c, rows = self.api("GET", "/api/auditlog", self.login("admin"))
        self.assertTrue(any(r.get("action") == "access_denied" for r in (rows if isinstance(rows, list) else rows.get("rows", rows.get("entries", [])))))

from tests.test_practice import P
class TestClientPortalIsolation(P):
    def test_client_user_denied_on_every_staff_endpoint(self):
        bad = []
        for m, p, body, _ in MATRIX:
            if p in ("/api/clients", "/api/dashboard"): continue   # portal users get scoped views of these, covered in test_api
            c, _ = self.api(m, p, self.t["client"], body if body is not None else ({} if m != "GET" else None))
            if c != 403: bad.append(f"{m} {p} -> {c}")
        self.assertEqual(bad, [])

class TestBackupPathConfinement(Base):
    def test_verify_and_restore_reject_paths_outside_backup_dir(self):
        t = self.login("admin")
        for ep in ("/api/backups/verify", "/api/backups/restore"):
            for p in ("/etc/passwd", "../../etc/passwd", self.tmp + "/t.db"):
                self.assertEqual(self.api("POST", ep, t, {"path": p})[0], 404, (ep, p))
