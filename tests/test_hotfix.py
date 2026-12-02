import datetime
import json
import subprocess
import sys
import unittest

from helpers import L0_AXES, L3_AXES, ONE, PLUGIN, Repo, code_review, install_example_plan, SetUpOnce
from runtime import redpill
from runtime.state.store import Workspace

TASKS = ("TASK-001", "TASK-002", "TASK-003", "TASK-004")
URGENT = "Login is down in production and customers are locked out, ship the fix now and I will review it tomorrow"


def guard(command):
    proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                          input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}).encode(),
                          stdout=subprocess.PIPE)
    out = proc.stdout.decode().strip()
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"


class HotfixBase(SetUpOnce, unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        r = self.r
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        install_example_plan(r, task_files=True)
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def declare(self):
        self.r.say(URGENT)
        code, out = self.r.hr("hotfix", "start", "--quote", "Login is down in production")
        self.assertEqual(code, 0, out)
        return out

    def implement(self):
        r = self.r
        for tid in TASKS:
            r.hr("task", tid, "in_progress")
            r.write(f"src/{tid.lower()}.py", f"# {tid}\n")
            r.commit(f"FEAT-001 {tid}")
            r.hr("task", tid, "implemented")
            code, out = r.hr("verify", "--task", tid)
            self.assertEqual(code, 0, out)
            self.assertEqual(r.hr("task", tid, "verified")[0], 0)
        self.assertEqual(r.hr("transition", "verifying_tasks")[0], 0)
        self.assertEqual(r.hr("transition", "integrating")[0], 0)

    def to_ready(self):
        r = self.r
        self.declare()
        self.assertEqual(r.hr("transition", "executing")[0], 0)
        self.implement()
        r.hr("verify", "--level", "all")
        r.hr("record-manual", "TEST-013", "passed", "--by", "bob", "--evidence", "https://example.com/rec.mp4")
        r.hr("impact", "--recheck", "--searched", "target_system,session")
        self.assertEqual(code_review(r)[0], 0)
        code, out = r.hr("transition", "ready_to_merge")
        self.assertEqual(code, 0, out)

    def set_due(self, iso):
        path = self.r.feature_dir() / ".internal" / "state.json"
        st = json.loads(path.read_text(encoding="utf-8"))
        st["hotfix"]["due_at"] = iso
        path.write_text(json.dumps(st), encoding="utf-8")


class DeclareTest(HotfixBase):
    def test_the_human_must_give_a_reason_in_their_own_words(self):
        r = self.r
        code, out = r.hr("hotfix", "start")
        self.assertEqual(code, 2)
        self.assertIn("reason", out)
        code, out = r.hr("hotfix", "start", "--by", "alice", "--reason", "urgent")
        self.assertEqual(code, 2, "a one-word reason is not a reason")
        self.assertIsNone(r.state()["hotfix"])
        r.say(URGENT)
        code, out = r.hr("hotfix", "start", "--quote", "something the human never said")
        self.assertEqual(code, 3, out)
        self.assertIsNone(r.state()["hotfix"])
        code, out = r.hr("hotfix", "start", "--quote", "Login is down in production")
        self.assertEqual(code, 0, out)
        hot = r.state()["hotfix"]
        self.assertEqual(hot["reason"], "Login is down in production")
        self.assertEqual(hot["via"], "chat")
        self.assertEqual(hot["deferred_gates"], ["design", "final"])
        self.assertIsNone(hot["due_at"], "the clock starts when the change is ready to merge")

    def test_the_reason_at_a_terminal_is_given_with_by(self):
        code, out = self.r.hr("hotfix", "start", "--by", "alice", "--reason", "customers are locked out of login")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.r.state()["hotfix"]["via"], "cli")

    def test_the_hook_denies_the_commands_without_a_quote(self):
        self.assertEqual(guard(".human-rights/hr hotfix start"), "deny")
        self.assertEqual(guard(".human-rights/hr hotfix review design"), "deny")
        self.assertEqual(guard('.human-rights/hr -f FEAT-001 hotfix start --quote "now"'), "allow")
        self.assertEqual(guard('.human-rights/hr hotfix review final --quote "ok"'), "allow")

    def test_only_a_feature_with_a_gate_to_defer_can_be_a_hotfix(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "Center login card")
            r.hr("classify", "--axes", L0_AXES)
            code, out = r.hr("hotfix", "start", "--by", "alice", "--reason", "customers are locked out")
            self.assertEqual(code, 3, out)
            self.assertIn("nothing to defer", out)
        finally:
            r.cleanup()

    def test_it_is_declared_once_and_before_the_design_reaches_the_human(self):
        r = self.r
        self.declare()
        code, out = r.hr("hotfix", "start", "--by", "alice", "--reason", "customers are locked out")
        self.assertEqual(code, 3)
        self.assertIn("already a hotfix", out)
        r2 = Repo()
        try:
            r2.hr("init")
            r2.hr("new", "Multi-vehicle control")
            r2.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
            install_example_plan(r2)
            r2.hr("transition", "planning")
            r2.hr("transition", "awaiting_design_approval")
            code, out = r2.hr("hotfix", "start", "--by", "alice", "--reason", "customers are locked out")
            self.assertEqual(code, 3, out)
            self.assertIn("before the design goes to the human", out)
        finally:
            r2.cleanup()


class DeferredPathTest(HotfixBase):
    def test_no_design_approval_is_waited_for_but_the_design_is_still_written(self):
        r = self.r
        self.declare()
        code, out = r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3)
        self.assertIn("hotfix", out)
        (r.feature_dir() / "design.md").unlink()
        code, out = r.hr("transition", "executing")
        self.assertEqual(code, 3, out)
        self.assertIn("design.md is missing", out)
        install_example_plan(r)
        code, out = r.hr("transition", "executing")
        self.assertEqual(code, 0, out)
        self.assertIsNone(r.state()["approvals"]["design"])

    def test_a_plan_with_a_gap_still_does_not_start(self):
        r = self.r
        fdir = r.feature_dir()
        graph = json.loads((fdir / ".internal/task-graph.json").read_text(encoding="utf-8"))
        graph["tasks"][3]["verification"] = []
        (fdir / ".internal/task-graph.json").write_text(json.dumps(graph), encoding="utf-8")
        self.declare()
        code, out = r.hr("transition", "executing")
        self.assertEqual(code, 3)
        self.assertIn("no verification method", out)

    def test_the_tests_and_the_checks_before_merge_stay(self):
        r = self.r
        self.declare()
        self.assertEqual(r.hr("transition", "executing")[0], 0)
        self.implement()
        code, out = r.hr("transition", "ready_to_merge")
        self.assertEqual(code, 3, out)
        self.assertIn("TEST-013", out, "the manual safety test is still required")
        self.assertIn("[review]", out, "the code review is still required")
        code, out = r.hr("transition", "awaiting_final_approval")
        self.assertEqual(code, 3)
        self.assertIn("hotfix", out)

    def test_the_floor_check_stays(self):
        r = Repo()
        try:
            r.hr("init")
            r.floor('"src/auth/**": L3\n')
            r.hr("new", "Tidy the login")
            l2 = json.loads(L0_AXES)
            l2["scope"]["score"] = 2
            r.hr("classify", "--axes", json.dumps(l2), *ONE)
            self.assertEqual(r.state()["mode"], "L2")
            install_example_plan(r)
            r.hr("transition", "planning")
            r.say(URGENT)
            self.assertEqual(r.hr("hotfix", "start", "--quote", "Login is down in production")[0], 0)
            code, out = r.hr("transition", "executing")
            self.assertEqual(code, 0, out)
            r.write("src/auth/login.py", "ok = True\n")
            r.commit("touch the login")
            code, out = r.hr("transition", "verifying_tasks")
            self.assertEqual(code, 3, out)
            self.assertIn("[floor]", out)
        finally:
            r.cleanup()

    def test_ready_to_merge_without_final_approval_starts_the_deadline_and_stays_open(self):
        r = self.r
        self.to_ready()
        st = r.state()
        self.assertEqual(st["state"], "ready_to_merge")
        self.assertIsNone(st["approvals"]["final"])
        hot = st["hotfix"]
        self.assertTrue(hot["due_at"])
        self.assertEqual(hot["review_hours"], 24)
        code, out = r.hr("merge-check")
        self.assertEqual(code, 0, "the change may be merged before its review")
        code, out = r.hr("transition", "completed")
        self.assertEqual(code, 3, out)
        self.assertIn("not reviewed", out)
        text = (r.feature_dir() / "overview.md").read_text(encoding="utf-8")
        self.assertIn("Hotfix", text)
        self.assertIn("unreviewed", text)

    def test_the_deadline_is_configurable(self):
        r = self.r
        r.write(".human-rights/config.yaml", (r.root / ".human-rights" / "config.yaml").read_text(encoding="utf-8")
                .replace("review_within_hours: 24", "review_within_hours: 2"))
        self.to_ready()
        hot = r.state()["hotfix"]
        self.assertEqual(hot["review_hours"], 2)
        start = hot["review_started_at"]
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        gap = datetime.datetime.strptime(hot["due_at"], fmt) - datetime.datetime.strptime(start, fmt)
        self.assertEqual(gap, datetime.timedelta(hours=2))


class ReviewTest(HotfixBase):
    def test_the_deferred_review_closes_the_hotfix(self):
        r = self.r
        self.to_ready()
        r.say(URGENT)
        code, out = r.hr("hotfix", "review", "design", "--quote", "Login is down")
        self.assertEqual(code, 3, "the message that declared the hotfix cannot approve it")
        self.assertIn("new message", out)
        r.say("I read the design document and the plan, it is what I wanted. Approved.")
        code, out = r.hr("hotfix", "review", "final", "--quote", "it is what I wanted")
        self.assertEqual(code, 3, "the final review comes after the design review")
        code, out = r.hr("hotfix", "review", "design", "--quote", "it is what I wanted")
        self.assertEqual(code, 0, out)
        self.assertIn("still to review: final", out)
        self.assertTrue(r.state()["approvals"]["design"]["deferred"])
        self.assertEqual(r.hr("transition", "completed")[0], 3)
        r.say("I read the results and the diff too, I accept the remaining risk. Approved.")
        code, out = r.hr("hotfix", "review", "final", "--quote", "I read the results", "--risks", "none known")
        self.assertEqual(code, 0, out)
        self.assertIn("hotfix reviewed", out)
        st = r.state()
        self.assertTrue(st["approvals"]["final"]["deferred"])
        self.assertTrue(st["hotfix"]["reviewed_at"])
        code, out = r.hr("transition", "completed")
        self.assertEqual(code, 0, out)
        self.assertEqual(r.hr("metrics")[0], 0)

    def test_the_review_needs_the_human_not_a_script(self):
        r = self.r
        self.to_ready()
        code, out = r.hr("hotfix", "review", "design", "--by", "alice")
        self.assertEqual(code, 0, "at a terminal the human may use --by")
        from helpers import no_terminal

        with no_terminal():
            code, out = r.hr("hotfix", "review", "final", "--by", "alice")
        self.assertEqual(code, 3, out)
        self.assertIn("terminal", out)

    def test_final_review_is_refused_until_the_change_is_ready_to_merge(self):
        r = self.r
        self.declare()
        r.hr("transition", "executing")
        code, out = r.hr("hotfix", "review", "design", "--by", "alice")
        self.assertEqual(code, 0, out)
        code, out = r.hr("hotfix", "review", "final", "--by", "alice")
        self.assertEqual(code, 3)
        self.assertIn("ready to merge", out)

    def test_a_review_that_finds_the_code_changed_is_not_approved_on_stale_results(self):
        r = self.r
        self.to_ready()
        r.hr("hotfix", "review", "design", "--by", "alice")
        r.write("src/task-002.py", "# changed after the change was ready\n")
        r.commit("late change")
        code, out = r.hr("hotfix", "review", "final", "--by", "alice")
        self.assertEqual(code, 3, out)


class DrillTest(HotfixBase):
    def test_no_drill_runs_on_a_deferred_review(self):
        r = self.r
        r.hr("redpill", "on", "--by", "alice", "--one-in", "1", "--author", "builtin")
        self.declare()
        self.assertEqual(r.hr("transition", "executing")[0], 0)
        self.assertIsNone(redpill.load(self.feature())["active"])
        self.implement()
        r.hr("verify", "--level", "all")
        r.hr("record-manual", "TEST-013", "passed", "--by", "bob", "--evidence", "https://example.com/rec.mp4")
        r.hr("impact", "--recheck", "--searched", "target_system,session")
        self.assertEqual(code_review(r)[0], 0)
        self.assertEqual(r.hr("transition", "ready_to_merge")[0], 0)
        self.assertIsNone(redpill.load(self.feature())["active"])
        self.assertEqual(r.hr("hotfix", "review", "design", "--by", "alice")[0], 0)
        self.assertEqual(r.hr("hotfix", "review", "final", "--by", "alice")[0], 0)
        data = redpill.load(self.feature())
        self.assertEqual(data["history"], [], "no drill was planted")
        self.assertEqual([a["drills_on"] for a in data["approvals"]], [False, False])
        self.assertTrue(all(a["deferred"] for a in data["approvals"]))
        self.assertEqual(r.state()["hotfix"]["drills_skipped"], ["design", "final"])

    def test_a_drill_that_is_already_planted_cannot_be_dodged_by_declaring_a_hotfix(self):
        r = self.r
        r.hr("redpill", "on", "--by", "alice", "--one-in", "1", "--author", "builtin")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        self.assertIsNotNone(redpill.load(self.feature())["active"])
        code, out = r.hr("hotfix", "start", "--by", "alice", "--reason", "customers are locked out")
        self.assertEqual(code, 3, out)
        self.assertIsNotNone(redpill.load(self.feature())["active"])

    def test_a_feature_that_is_not_a_hotfix_is_still_drilled(self):
        r = self.r
        r.hr("redpill", "on", "--by", "alice", "--one-in", "1", "--author", "builtin")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        code, out = r.hr("approve", "design", "--by", "alice")
        self.assertEqual(code, 3, "the rubber stamp is refused as before")


class DeadlineTest(HotfixBase):
    def test_an_overdue_hotfix_blocks_new_features_until_it_is_reviewed(self):
        r = self.r
        self.to_ready()
        code, out = r.hr("status")
        self.assertIn("UNREVIEWED HOTFIX", out)
        self.assertNotIn("OVERDUE", out)
        self.assertEqual(r.hr("new", "Something else")[0], 0, "not overdue yet")
        r.hr("status", "-f", "FEAT-001")
        self.set_due("2020-01-01T00:00:00Z")
        code, out = r.hr("status", "-f", "FEAT-001")
        self.assertIn("OVERDUE HOTFIX", out)
        code, out = r.hr("status", "-f", "FEAT-002")
        self.assertIn("OVERDUE hotfix in FEAT-001", out, "every feature's status warns")
        code, out = r.hr("new", "Another thing")
        self.assertEqual(code, 3, out)
        self.assertIn("FEAT-001", out)
        self.assertIn("past its review deadline", out)
        r.hr("hotfix", "review", "design", "-f", "FEAT-001", "--by", "alice")
        self.assertEqual(r.hr("new", "Another thing")[0], 3, "one gate is still to review")
        self.assertEqual(r.hr("hotfix", "review", "final", "-f", "FEAT-001", "--by", "alice")[0], 0)
        code, out = r.hr("new", "Another thing")
        self.assertEqual(code, 0, out)

    def test_a_hotfix_started_from_a_group_is_blocked_too(self):
        r = self.r
        self.to_ready()
        self.set_due("2020-01-01T00:00:00Z")
        code, out = r.hr("start", "-f", "FEAT-001")
        self.assertEqual(code, 3, out)
        self.assertIn("past its review deadline", out)

    def test_metrics_show_the_hotfix(self):
        r = self.r
        self.to_ready()
        code, out = r.hr("metrics")
        self.assertIn("hotfix: unreviewed", out)
        self.set_due("2020-01-01T00:00:00Z")
        code, out = r.hr("metrics", "--all", "--json")
        data = json.loads(out)
        self.assertEqual(data["hotfix"]["hotfixes"], 1)
        self.assertEqual(data["hotfix"]["unreviewed"], 1)
        self.assertEqual(data["hotfix"]["overdue"], 1)
        code, out = r.hr("metrics", "--all")
        self.assertIn("overdue 1", out)
        r.hr("hotfix", "review", "design", "--by", "alice")
        r.hr("hotfix", "review", "final", "--by", "alice")
        data = json.loads(r.hr("metrics", "--all", "--json")[1])
        self.assertEqual((data["hotfix"]["reviewed"], data["hotfix"]["unreviewed"]), (1, 0))

    def test_a_cancelled_hotfix_is_no_longer_open(self):
        r = self.r
        self.declare()
        self.assertEqual(r.hr("abort", "--reason", "not needed after all")[0], 0)
        code, out = r.hr("status", "-f", "FEAT-001")
        self.assertNotIn("UNREVIEWED", out)
        self.assertEqual(r.hr("new", "Another thing")[0], 0)


class SchemaTest(HotfixBase):
    def test_the_hotfix_record_matches_the_state_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from runtime.schema_check import SCHEMAS_DIR

        self.to_ready()
        r = self.r
        r.hr("hotfix", "review", "design", "--by", "alice")
        r.hr("hotfix", "review", "final", "--by", "alice")
        schema = json.loads((SCHEMAS_DIR / "state.schema.json").read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(r.state()))
        self.assertEqual([e.message for e in errors], [])
        self.assertEqual(r.hr("check")[0], 0)


if __name__ == "__main__":
    unittest.main()
