import unittest
from tests.test_practice import P

class TestStageRejectReopenEscalate(P):
    def stage(self, e, n): return self.api("GET", f"/api/engagements/{e['id']}/workflow", self.t["manager"])[1]["stages"][n - 1]
    def act(self, sid, tok, a, reason=None): return self.api("POST", f"/api/stages/{sid}/action", tok, {"action": a, **({"reason": reason} if reason else {})})

    def test_reject_requires_reason_and_marks_rejected(self):
        e = self.eng(); s1 = self.stage(e, 1)
        self.act(s1["id"], self.t["auditor"], "start"); self.act(s1["id"], self.t["auditor"], "submit")
        self.assertEqual(self.act(s1["id"], self.t["senior"], "reject")[0], 400)     # reason required
        c, r = self.act(s1["id"], self.t["senior"], "reject", "working papers are incomplete")
        self.assertEqual(c, 200, r); self.assertEqual(r["status"], "rejected")
        self.assertEqual(self.act(s1["id"], self.t["auditor"], "start")[0], 409)     # rejected stages do not restart directly

    def test_reopen_rules(self):
        e = self.eng(); s1, s2 = self.stage(e, 1), self.stage(e, 2)
        self.act(s1["id"], self.t["auditor"], "start"); self.act(s1["id"], self.t["auditor"], "submit")
        self.act(s1["id"], self.t["senior"], "approve")
        self.assertEqual(self.act(s1["id"], self.t["senior"], "reopen", "need to fix the stage")[0], 403)   # senior below manager rank
        self.assertEqual(self.act(s1["id"], self.t["manager"], "reopen")[0], 400)                          # reason required
        self.assertEqual(self.act(s1["id"], self.t["manager"], "reopen", "short")[0], 400)                 # min 10 chars
        c, r = self.act(s1["id"], self.t["manager"], "reopen", "reopen to correct scoping")
        self.assertEqual(c, 200, r); self.assertEqual(r["status"], "in_progress")
        self.assertEqual(self.act(s2["id"], self.t["auditor"], "start")[0], 409)     # gate holds again until stage 1 re-approved

    def test_escalate_notifies(self):
        from finexis.db import Notification
        e = self.eng(); s1 = self.stage(e, 1)
        self.act(s1["id"], self.t["auditor"], "start")
        c, _ = self.act(s1["id"], self.t["senior"], "escalate", "client has not provided bank statements")
        self.assertEqual(c, 200)
        db = self.ctx["Session"]()
        notes = db.query(Notification).filter(Notification.text.like("ESCALATION%")).all()
        self.assertTrue(notes); self.assertIn("bank statements", notes[0].text)
        db.close()
        self.assertEqual(self.act(s1["id"], self.t["auditor"], "escalate")[0], 400)  # reason required

class TestEngagementCompleteCancel(P):
    def test_complete_blocked_until_checklist_ready(self):
        e = self.eng()
        c, b = self.api("POST", f"/api/engagements/{e['id']}/complete", self.t["partner"], {})
        self.assertEqual(c, 409); self.assertIn("checklist", b["error"])
        self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/complete", self.t["analyst"], {})[0], 403)

    def test_cancel_requires_reason_and_is_final(self):
        e = self.eng()
        self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/cancel", self.t["analyst"], {"reason": "client asked us to stop"} )[0], 403)
        self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/cancel", self.t["manager"], {"reason": "short"})[0], 400)
        c, r = self.api("POST", f"/api/engagements/{e['id']}/cancel", self.t["manager"], {"reason": "client terminated the contract"})
        self.assertEqual(c, 200, r); self.assertEqual(r["status"], "cancelled")
        self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/cancel", self.t["manager"], {"reason": "trying to cancel twice"})[0], 409)
        self.assertEqual(self.api("POST", f"/api/engagements/{e['id']}/complete", self.t["partner"], {})[0], 409)

if __name__ == "__main__":
    unittest.main()
