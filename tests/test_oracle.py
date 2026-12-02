import json
import unittest
from unittest import mock

from helpers import L3_AXES, ONE, PLUGIN, Repo, install_example_plan, SetUpOnce
from runtime import oracle
from runtime.state.store import Workspace
from runtime.verification import fidelity
from test_guard_and_docs import guard

DESIGN_MARK = "ZETA-DESIGN-MARKER-7"
TEST_TEXT = "import subprocess\n\n\ndef test_routes_to_selected():\n    assert subprocess.call(['true']) == 0\n"
TESTS = {"tests": [
    {"title": "Commands go only to the selected vehicle", "type": "integration", "requirement_ids": ["REQ-002"],
     "command": "python -m unittest tests.test_oracle_routing",
     "test_files": ["tests/test_oracle_routing.py"],
     "pass_criteria": "With vehicle B selected, every command has target_system B and A, C and D receive none",
     "real": ["mavlink"], "replaced": [], "estimated_seconds": 20},
    {"title": "A link cut on one vehicle leaves the others", "type": "e2e", "requirement_ids": ["REQ-004"],
     "command": "python -m unittest tests.test_oracle_link", "test_files": ["tests/test_oracle_link.py"],
     "pass_criteria": "While A's link is cut, B's command latency stays within the baseline +50 ms",
     "real": ["mavlink"], "replaced": ["flight controller"]}],
    "skipped": [{"requirement_id": "REQ-005", "reason": "no interface is named for the existing workflow"}]}


class Base(SetUpOnce, unittest.TestCase):
    def setUp(self):
        r = self.r = Repo()
        r.write("tests/test_existing.py", TEST_TEXT)
        r.write("pytest.ini", "[pytest]\n")
        r.write("package.json", json.dumps({"scripts": {"test": "jest --ci"}}))
        r.commit("existing tests")
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        self.fdir = install_example_plan(r)
        (self.fdir / "design.md").write_text(f"# Design\n\n{DESIGN_MARK}\n", encoding="utf-8")
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def enable(self):
        cfg = self.r.root / ".human-rights" / "config.yaml"
        text = cfg.read_text(encoding="utf-8")
        self.assertIn("oracle:\n  enabled: false", text)
        cfg.write_text(text.replace("oracle:\n  enabled: false", "oracle:\n  enabled: true"), encoding="utf-8")

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def write_tests(self):
        self.r.write("tests/test_oracle_routing.py", "def test_a():\n    assert True\n")
        self.r.write("tests/test_oracle_link.py", "def test_b():\n    assert True\n")

    def submit(self, payload=None):
        self.write_tests()
        src = self.r.root.parent / f"{self.r.root.name}-submission.json"
        src.write_text(json.dumps(TESTS if payload is None else payload), encoding="utf-8")
        try:
            return self.r.hr("oracle-submit", "--from", str(src))
        finally:
            src.unlink()


class BriefTest(Base):
    def test_it_is_refused_while_the_oracle_is_off(self):
        code, out = self.r.hr("oracle-brief")
        self.assertEqual(code, 2, out)
        self.assertIn("oracle.enabled", out)

    def test_the_brief_holds_the_requirements_and_the_conventions_and_nothing_of_the_design(self):
        self.enable()
        code, out = self.r.hr("oracle-brief", "--json")
        self.assertEqual(code, 0, out)
        b = json.loads(out)
        prompt = b["prompt"]
        self.assertEqual(b["agent"], {"subagent_type": "hr-oracle-author", "model": "sonnet", "effort": "high"})
        self.assertIn("REQ-002", prompt)
        self.assertIn("every command sent has target_system B", prompt)
        for path in ("tests/test_existing.py", "pytest.ini", "package.json: scripts.test = jest --ci"):
            self.assertIn(path, prompt)
        for secret in (DESIGN_MARK, "TASK-001", "design.md\n", '"impact"', "task_ids"):
            self.assertNotIn(secret, prompt, secret)
        self.assertNotIn("Repository invariants", prompt)
        self.assertIn(f"oracle-submit -f {self.feature().id}", prompt)

    def test_commands_of_finished_features_are_listed(self):
        self.enable()
        f = self.feature()
        other = mock.Mock()
        other.load.return_value = {"state": "completed", "kind": "feature"}
        other.test_plan.return_value = {"tests": [{"id": "TEST-001", "command": "npm run e2e"}, {"id": "TEST-002"}]}
        with mock.patch.object(oracle, "Feature", return_value=other), \
                mock.patch.object(Workspace, "list_features", return_value=["FEAT-001-x", "FEAT-009-done"]):
            self.assertEqual(oracle.conventions(f)["commands"], ["npm run e2e"])

    def test_repository_invariants_have_a_place_in_the_brief(self):
        self.enable()
        with mock.patch.object(oracle, "repository_invariants", return_value=["A command never goes to two vehicles"]):
            prompt = oracle.brief(self.feature())["prompt"]
        self.assertIn("Repository invariants", prompt)
        self.assertIn("A command never goes to two vehicles", prompt)

    def test_a_group_and_the_levels_outside_the_setting_are_not_covered(self):
        self.enable()
        self.assertTrue(oracle.applies(self.feature()))
        cfg = self.r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("modes: [L2, L3]", "modes: [L2]"), encoding="utf-8")
        self.assertFalse(oracle.applies(self.feature()))
        self.assertEqual(oracle.plan_problems(self.feature()), ([], []))


class SubmitTest(Base):
    def setUp(self):
        super().setUp()
        self.enable()

    def test_tests_join_the_plan_marked_and_their_files_are_locked(self):
        code, out = self.submit()
        self.assertEqual(code, 0, out)
        self.assertIn("2 tests accepted", out)
        self.assertIn("REQ-005: skipped by the author", out)
        self.assertIn("must-requirements with no oracle test", out)
        f = self.feature()
        plan = {t["id"]: t for t in f.test_plan()["tests"]}
        mine = [t for t in plan.values() if t.get("authored_by") == "oracle"]
        self.assertEqual([t["title"] for t in mine], [TESTS["tests"][0]["title"], TESTS["tests"][1]["title"]])
        old = [t for t in plan if not plan[t].get("authored_by")]
        self.assertTrue(all(t["id"] > max(old) for t in mine))
        for t in mine:
            self.assertEqual((t["level"], t["runner"], t["required"]), ("integration", "command", True))
            lock = f.test_results()["locks"][t["id"]]
            self.assertEqual(lock["via"], "oracle")
            self.assertEqual(list(lock["files"]), t["test_files"])
        self.assertEqual(oracle.plan_problems(f)[0], [])

    def test_a_later_change_to_an_oracle_test_file_is_listed_for_final_approval(self):
        self.submit()
        self.assertEqual(fidelity.pending(self.feature()), [])
        self.r.write("tests/test_oracle_routing.py", "def test_a():\n    pass\n")
        waiting = fidelity.pending(self.feature())
        self.assertEqual([p["test"]["authored_by"] for p in waiting], ["oracle"])
        self.assertEqual(waiting[0]["changes"][0]["path"], "tests/test_oracle_routing.py")

    def test_the_results_table_says_which_tests_the_oracle_wrote(self):
        self.submit()
        self.r.hr("render")
        text = (self.fdir / "verification.md").read_text(encoding="utf-8")
        rows = [l for l in text.splitlines() if l.startswith("| REQ")]
        mine = [l for l in rows if "oracle author" in l]
        self.assertEqual(len(mine), 2, rows)
        self.assertTrue(all("`tests/test_oracle" in l for l in mine))
        self.assertEqual(len({len(l.split(" | ")) for l in rows}), 1, "every row has the same width")

    def test_a_second_submission_replaces_the_first_until_implementation_starts(self):
        self.submit()
        first = [t["id"] for t in self.feature().test_plan()["tests"] if t.get("authored_by") == "oracle"]
        one = {"tests": TESTS["tests"][:1]}
        self.assertEqual(self.submit(one)[0], 0)
        f = self.feature()
        mine = [t for t in f.test_plan()["tests"] if t.get("authored_by") == "oracle"]
        self.assertEqual(len(mine), 1)
        self.assertIn(mine[0]["id"], f.test_results()["locks"])
        self.assertFalse(set(first) - {mine[0]["id"]} & set(f.test_results()["locks"]))
        f.emit("state_changed", **{"from": "planning", "to": "executing", "reason": "test"})
        code, out = self.submit(one)
        self.assertEqual(code, 2, out)
        self.assertIn("locked", out)

    def test_bad_submissions_are_rejected_with_the_reason(self):
        cases = {
            "unit": ({"type": "unit"}, "`type` must be one of integration, e2e, contract"),
            "unknown requirement": ({"requirement_ids": ["REQ-099"]}, "`requirement_ids` must list ids"),
            "missing file": ({"test_files": ["tests/not_written.py"]}, "does not exist"),
            "no test files": ({"test_files": []}, "needs `test_files`"),
            "no pass criteria": ({"pass_criteria": ""}, "pass_criteria"),
            "no lists": ({"real": None, "replaced": None}, "what it connects to for real"),
            "unknown field": ({"depends_on": "TASK-001"}, "unknown field `depends_on`"),
        }
        for name, (change, expect) in cases.items():
            bad = dict(TESTS["tests"][0], **change)
            bad = {k: v for k, v in bad.items() if v is not None}
            code, out = self.submit({"tests": [bad]})
            self.assertEqual(code, 2, f"{name}: {out}")
            self.assertIn(expect, out, name)
        code, out = self.submit({"tests": [], "skipped": []})
        self.assertIn("at least one test", out)
        code, out = self.submit({"tests": [], "skipped": [{"requirement_id": "REQ-099", "reason": "x"}]})
        self.assertIn("skipped 1", out)
        self.assertNotIn("authored_by", json.dumps(self.feature().test_plan()))


class PlanCheckTest(Base):
    def setUp(self):
        super().setUp()
        self.enable()

    def edit_plan(self, fn):
        path = self.fdir / ".internal" / "test-plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        fn(plan)
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

    def mine(self, plan):
        return [t for t in plan["tests"] if t.get("authored_by") == "oracle"]

    def test_the_plan_does_not_pass_without_the_oracle_tests(self):
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("the oracle author has not written tests", out)
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertNotEqual(code, 0)
        self.assertIn("oracle author", out)

    def test_a_submitted_plan_passes_and_reports_what_was_skipped(self):
        self.submit()
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 0, out)
        self.assertIn("oracle: REQ-005 has no oracle test", out)
        self.assertNotIn("not written tests", out)

    def test_the_planner_cannot_change_remove_or_claim_an_oracle_entry(self):
        self.submit()
        self.assertEqual(oracle.plan_problems(self.feature())[0], [])

        def linked(plan):
            self.mine(plan)[0]["task_ids"] = ["TASK-001"]
        self.edit_plan(linked)
        self.assertEqual(oracle.plan_problems(self.feature())[0], [], "linking a task is the planner's job")

        def loosen(plan):
            self.mine(plan)[0]["pass_criteria"] = "the command exits"
        self.edit_plan(loosen)
        hard = oracle.plan_problems(self.feature())[0]
        self.assertTrue(any("was changed" in p for p in hard), hard)
        self.assertEqual(self.r.hr("plan-check")[0], 3)

        def exempt(plan):
            self.mine(plan)[0]["pass_criteria"] = TESTS["tests"][0]["pass_criteria"]
            self.mine(plan)[0]["fail_first"] = False
            self.mine(plan)[0]["fail_first_reason"] = "easier"
        self.edit_plan(exempt)
        self.assertTrue(oracle.plan_problems(self.feature())[0])

        def drop(plan):
            plan["tests"] = [t for t in plan["tests"] if t.get("authored_by") != "oracle"]
        self.edit_plan(drop)
        self.assertTrue(any("missing from test-plan.json" in p for p in oracle.plan_problems(self.feature())[0]))

    def test_a_test_cannot_claim_to_be_the_oracles(self):
        self.submit()

        def claim(plan):
            next(t for t in plan["tests"] if not t.get("authored_by"))["authored_by"] = "oracle"
        self.edit_plan(claim)
        self.assertTrue(any("did not submit it" in p for p in oracle.plan_problems(self.feature())[0]))

    def test_changed_requirements_are_a_warning(self):
        self.submit()
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["requirements"][0]["text"] += " (changed)"
        path.write_text(json.dumps(req), encoding="utf-8")
        hard, warn = oracle.plan_problems(self.feature())
        self.assertEqual(hard, [])
        self.assertTrue(any("requirements.json changed" in w for w in warn), warn)


class SurfaceTest(unittest.TestCase):
    def test_the_hook_protects_the_record(self):
        self.assertEqual(guard("Bash", command="echo {} > .human-rights/features/FEAT-001-x/.internal/oracle.json"), "deny")

    def test_the_agent_prompt_exists_and_names_the_commands(self):
        text = (PLUGIN / "agents" / "hr-oracle-author.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: hr-oracle-author\n"))
        for word in ("`test_files`", "`real`", "`skipped`", "oracle-submit", "design.md", "task-graph.json"):
            self.assertIn(word, text)

    def test_the_schema_knows_the_marker(self):
        schema = json.loads((PLUGIN / "schemas" / "test-plan.schema.json").read_text(encoding="utf-8"))
        props = schema["properties"]["tests"]["items"]["properties"]
        self.assertEqual(props["authored_by"]["enum"], ["oracle"])


if __name__ == "__main__":
    unittest.main()
