"""An L1 change that reaches L2 only on risk keeps one gate: the human approves the plan in chat before any edit."""
import json
import unittest

from helpers import ONE, Repo
from runtime import human
from runtime.state.store import Workspace

AXES = ("ambiguity", "scope", "architecture", "risk", "verification", "dependency")


def axes(**scores):
    return json.dumps({k: {"score": scores.get(k, 0), "basis": "probe", "confirmed": True, "confidence": "high"}
                       for k in AXES})


class PlanGateTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")
        self.r.hr("new", "Refuse payment on cancelled orders", "--slug", "refuse")

    def tearDown(self):
        self.r.cleanup()

    def test_risk_only_change_waits_for_a_chat_approval_of_the_plan(self):
        r = self.r
        code, out = r.hr("classify", "--axes", axes(risk=2, scope=1), *ONE)
        self.assertEqual(code, 0, out)
        self.assertIn("mode: L1", out)
        self.assertIn("hr approve plan", out)
        self.assertTrue(r.state()["plan_gate"])

        code, out = r.hr("transition", "executing")
        self.assertNotEqual(code, 0, out)
        self.assertIn("hr approve plan", out)

        r.say("yes, go ahead with that plan")
        code, out = r.hr("approve", "plan", "--quote", "yes, go ahead with that plan")
        self.assertEqual(code, 0, out)
        st = r.state()
        self.assertEqual(st["state"], "executing")
        self.assertEqual((st["approvals"]["plan"]["via"], st["approvals"]["plan"]["approver"]), ("chat", "test"))

    def test_a_message_from_before_the_classification_does_not_approve(self):
        r = self.r
        r.say("fix it")
        path = human.prompts_path(Workspace(r.root))
        entry = json.loads(path.read_text(encoding="utf-8").splitlines()[-1])
        entry["at"] = "2000-01-01T00:00:00.000000Z"
        path.write_text(json.dumps(entry) + chr(10), encoding="utf-8")
        r.hr("classify", "--axes", axes(risk=2), *ONE)
        code, out = r.hr("approve", "plan", "--quote", "fix it")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(r.state()["state"], "triaging")

    def test_no_plan_approval_where_none_is_required(self):
        r = self.r
        r.hr("classify", "--axes", axes(scope=1), *ONE)
        r.say("ok")
        code, out = r.hr("approve", "plan", "--quote", "ok")
        self.assertNotEqual(code, 0, out)
        self.assertIn("no plan approval is required", out)
        self.assertEqual(r.hr("transition", "executing")[0], 0)


if __name__ == "__main__":
    unittest.main()
