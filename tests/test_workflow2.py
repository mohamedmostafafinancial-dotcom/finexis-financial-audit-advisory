"""v1.2.0 workflow improvements: reopen with reason, reassign, due date, escalation, checklist, final lock."""
from tests.test_practice import P

class TestWorkflowV120(P):
    def done_eng(self):
        c, e = self.api("POST", "/api/engagements", self.t["manager"], {"client_id": self.cid, "service_category": "cost_consulting", "manager_id": self.uid["manager"]}); self.assertEqual(c, 200, e)
        c, e = self.api("PUT", f"/api/engagements/{e['id']}", self.t["manager"], {"status": "completed"}); self.assertEqual(c, 200, e); return e
    def test_reopen_requires_reason_and_role(self):
        e = self.done_eng(); u = f"/api/engagements/{e['id']}/reopen"
        self.assertEqual(self.api("POST", u, self.t["manager"], {})[0], 400)
        self.assertEqual(self.api("POST", u, self.t["manager"], {"reason": "short"})[0], 400)
        self.assertEqual(self.api("POST", u, self.t["analyst"], {"reason": "needs more procedures here"})[0], 403)
        c, r = self.api("POST", u, self.t["manager"], {"reason": "client supplied late evidence"}); self.assertEqual(c, 200); self.assertEqual(r["status"], "review")
        self.assertEqual(self.api("POST", u, self.t["manager"], {"reason": "client supplied late evidence"})[0], 409)  # no longer completed
    def test_final_lock_blocks_edits_and_reopen_until_unlock(self):
        e = self.done_eng(); i = e["id"]
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/lock", self.t["manager"], {})[0], 403)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/lock", self.t["partner"], {})[0], 200)
        self.assertEqual(self.api("PUT", f"/api/engagements/{i}", self.t["manager"], {"title": "x"})[0], 409)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reopen", self.t["partner"], {"reason": "client supplied late evidence"})[0], 409)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/unlock", self.t["partner"], {"reason": "x"})[0], 400)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/unlock", self.t["manager"], {"reason": "authorised amendment request"})[0], 403)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/unlock", self.t["partner"], {"reason": "authorised amendment request"})[0], 200)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reopen", self.t["partner"], {"reason": "client supplied late evidence"})[0], 200)
    def test_cannot_lock_unfinished(self):
        e = self.eng(); self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/lock", self.t["partner"], {})[0], 409)
    def test_reassign_reviewer_and_notifies(self):
        e = self.eng(); i = e["id"]
        c, r = self.api("POST", f"/api/engagements/{i}/reassign", self.t["manager"], {"manager_id": self.uid["manager"], "reviewer_id": self.uid["epartner"], "reason": "workload"}); self.assertEqual(c, 200, r)
        self.assertEqual(r["manager_id"], self.uid["manager"])
        c, n = self.api("GET", "/api/notifications", self.t["epartner"]); self.assertTrue(any("reviewer" in x["text"] for x in n), n)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reassign", self.t["manager"], {"manager_id": self.uid["manager"]})[0], 400)  # reason required
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reassign", self.t["analyst"], {"manager_id": self.uid["senior"], "reason": "r"})[0], 403)
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reassign", self.t["manager"], {"manager_id": self.uid["analyst"], "reason": "r"})[0], 400)  # role too low
        self.assertEqual(self.api("POST", f"/api/engagements/{i}/reassign", self.t["manager"], {"manager_id": "nonexistent", "reason": "r"})[0], 400)
    def test_due_date_change(self):
        e = self.eng(); i = e["id"]; u = f"/api/engagements/{i}/due-date"
        self.assertEqual(self.api("POST", u, self.t["manager"], {"due_date": "2026-13-45", "reason": "r"})[0], 400)
        self.assertEqual(self.api("POST", u, self.t["manager"], {"due_date": "2026-09-01"})[0], 400)
        c, r = self.api("POST", u, self.t["manager"], {"due_date": "2026-09-01", "reason": "client delay"}); self.assertEqual(c, 200); self.assertEqual(r["due_date"], "2026-09-01")
    def test_overdue_escalation_idempotent(self):
        e = self.eng(manager_id=self.uid["manager"], due_date="2020-01-01"); self.assertEqual(self.api("POST", "/api/workflow/escalations/run", self.t["analyst"])[0], 403)
        c, r = self.api("POST", "/api/workflow/escalations/run", self.t["manager"]); self.assertEqual(c, 200); self.assertGreaterEqual(r["sent"], 1)
        c, r2 = self.api("POST", "/api/workflow/escalations/run", self.t["manager"]); self.assertEqual(r2["sent"], 0)
    def test_checklist_never_issues_opinion(self):
        e = self.eng(); c, r = self.api("GET", f"/api/engagements/{e['id']}/checklist", self.t["manager"]); self.assertEqual(c, 200)
        self.assertFalse(r["ready"]); self.assertIn("NOT GENERATED", r["opinion"])
        self.assertEqual(self.api("GET", f"/api/engagements/{e['id']}/checklist", self.t["client"])[0], 403)
