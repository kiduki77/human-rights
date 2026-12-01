import unittest

from helpers import L0_AXES, PASS_CMD, Repo, code_review, no_terminal
from runtime import docs, redpill, view
from runtime.common import HRError, fingerprint
from runtime.config import set_section
from runtime.state.store import Workspace
from runtime.verification import environments, evidence
from runtime.verification.plan_check import check_plan
from test_fidelity import Fixture, cells
from test_guard_and_docs import guard

ENVS = ["hardware", "staging", "sim"]


class Stub:
    def __init__(self, r):
        self.r = r

    def random(self):
        return self.r

    def choice(self, seq):
        return seq[-1]

    def randrange(self, n):
        return 0


def set_environments(repo, envs=ENVS):
    set_section(repo.root / ".human-rights" / "config.yaml", "verification", {"environments": envs})


class Flow(Fixture):
    """An L3 feature with the owner's list in force. TEST-001 is meant for hardware, every other test for the
    simulator, and everything runs in the simulator."""
    TASKS = ("TASK-001", "TASK-002", "TASK-003", "TASK-004")

    def setUp(self):
        super().setUp()
        r = self.r
        set_environments(r)

        def name(plan):
            for t in plan["tests"]:
                t["environment"] = "sim"
            self.find(plan, "TEST-001").update(environment="hardware", command=PASS_CMD, fail_first=False,
                                               fail_first_reason="the fixture command passes")
        self.edit_plan(name)
        r.write("tests/test_new.py", "x = 1\n")
        r.commit("the files the plan names")
        self.approve_design()
        for tid in self.TASKS:
            r.hr("task", tid, "in_progress")
            r.write(f"src/{tid.lower()}.py", f"# {tid}\n")
            r.commit(f"FEAT-001 {tid}")
            r.hr("task", tid, "implemented")
            self.assertEqual(r.hr("verify", "--task", tid, "--env", "sim")[0], 0)
            code, out = r.hr("task", tid, "verified")
            self.assertEqual(code, 0, out)
        r.hr("transition", "verifying_tasks")
        r.hr("transition", "integrating")

    def to_final_gate(self):
        r = self.r
        code, out = r.hr("verify", "--level", "all", "--env", "sim")
        self.assertEqual(code, 0, out)
        r.hr("record-manual", "TEST-013", "passed", "--by", "bob", "--env", "sim")
        r.hr("impact", "--recheck", "--searched", "target_system")
        code_review(r)
        code, out = r.hr("transition", "awaiting_final_approval")
        self.assertEqual(code, 0, out)

    def row(self, text, tid):
        return next(cells(l) for l in text.splitlines() if l.startswith("| ") and f" {tid} " in l)


class SubstitutePassTest(Flow):
    def test_a_run_elsewhere_than_planned_is_a_substitute_pass_that_still_counts_for_the_tasks(self):
        runs = [x for x in self.results()["runs"] if x["test_id"] == "TEST-001"]
        self.assertEqual({x["environment"] for x in runs}, {"sim"})
        self.assertEqual((runs[-1]["environments"], runs[-1]["target_environment"]), (ENVS, "hardware"))
        self.assertEqual(self.r.hr("verify", "--level", "all", "--env", "sim")[0], 0)
        self.assertEqual(self.status(), "passed_in_substitute")
        self.assertEqual(self.status("TEST-012"), "passed")
        self.assertTrue(evidence.is_pass("passed_in_substitute", False))

    def test_the_results_table_shows_both_environments_without_a_new_column(self):
        self.to_final_gate()
        text = self.verification()
        header = cells(next(l for l in text.splitlines() if l.startswith("| ") and "Requirement" in l))
        self.assertEqual(len(header), 7)
        row = self.row(text, "TEST-001")
        self.assertEqual(len(row), 7)
        self.assertIn("pass in a substitute environment", row[4])
        self.assertIn("planned: hardware, ran in: sim", row[4])
        self.assertNotIn("substitute", self.row(text, "TEST-012")[4])
        shown = {x["id"]: x for x in view._result_rows("en", docs.results_block(self.feature()))}
        self.assertEqual(shown["TEST-001"]["result_class"], "stale")
        self.assertEqual(shown["TEST-012"]["result_class"], "pass")

    def test_the_substitutes_block_lists_them_apart(self):
        self.to_final_gate()
        self.r.hr("render")
        for name in ("verification.md", "overview.md"):
            text =(self.fdir / name).read_text(encoding="utf-8")
            block = text.split("<!-- hr:substitutes:start -->")[1].split("<!-- hr:substitutes:end -->")[0]
            self.assertIn("| TEST-001", block, name)
            self.assertIn("| hardware | sim | waiting for your decision |", block, name)
            self.assertNotIn("TEST-012", block, name)
        self.assertEqual(self.r.hr("doc-check")[0], 0)

    def test_final_approval_waits_for_the_human_to_accept_each_one(self):
        r = self.r
        self.to_final_gate()
        code, out = r.hr("approve", "final", "--by", "alice")
        self.assertEqual(code, 3, out)
        self.assertIn("passed in another environment than the plan names: TEST-001 (planned hardware, ran in sim)", out)
        code, out = r.hr("status")
        self.assertIn("passed in another environment than planned: TEST-001", out)
        code, out = r.hr("substitute")
        self.assertIn("TEST-001: planned hardware, ran in sim", out)
        self.assertEqual(r.hr("substitute", "accept", "TEST-001")[0], 2)
        with no_terminal():
            code, out = r.hr("substitute", "accept", "TEST-001", "--by", "alice")
        self.assertEqual(code, 3, out)
        r.say("the simulator pass is fine for now, I know the gap")
        self.assertEqual(r.hr("substitute", "accept", "TEST-099", "--quote", "simulator pass is fine")[0], 2)
        self.assertEqual(r.hr("substitute", "accept", "TEST-012", "--quote", "simulator pass is fine")[0], 2)
        code, out = r.hr("substitute", "accept", "TEST-001", "--quote", "simulator pass is fine")
        self.assertEqual(code, 0, out)
        self.assertEqual(environments.pending(self.feature()), [])
        accepted = self.results()["substitute_acceptances"][0]
        self.assertEqual((accepted["test_id"], accepted["environment"], accepted["target"], accepted["via"]),
                         ("TEST-001", "sim", "hardware", "chat"))
        r.say("approve")
        code, out = r.hr("approve", "final", "--quote", "approve")
        self.assertEqual(code, 0, out)
        record = r.state()["approvals"]["final"]
        self.assertEqual(record["substitutes"], [{"test_id": "TEST-001", "run_id": accepted["run_id"],
                                                  "planned": "hardware", "ran_in": "sim"}])
        text = self.verification()
        self.assertIn("gap accepted by", self.row(text, "TEST-001")[4])
        self.assertIn("gap accepted by", text.split("<!-- hr:substitutes:start -->")[1])

    def test_a_run_in_the_planned_environment_clears_it(self):
        r = self.r
        self.to_final_gate()
        self.assertEqual(len(environments.pending(self.feature())), 1)
        code, out = r.hr("verify", "--test", "TEST-001", "--env", "hardware")
        self.assertEqual(code, 0, out)
        self.assertNotIn("SUBSTITUTE", out)
        self.assertEqual(self.status(), "passed")
        self.assertEqual(environments.pending(self.feature()), [])
        self.assertEqual(r.hr("approve", "final", "--by", "alice")[0], 0)
        self.assertEqual(r.state()["approvals"]["final"]["substitutes"], [])

    def test_a_later_substitute_run_needs_its_own_acceptance(self):
        r = self.r
        self.to_final_gate()
        r.say("accept the simulator pass")
        self.assertEqual(r.hr("substitute", "accept", "TEST-001", "--quote", "accept the simulator pass")[0], 0)
        code, out = r.hr("verify", "--test", "TEST-001", "--env", "sim")
        self.assertIn("[PASS, IN SUBSTITUTE] TEST-001", out)
        self.assertEqual([x["test"]["id"] for x in environments.pending(self.feature())], ["TEST-001"])

    def test_the_run_must_say_where_it_ran(self):
        r = self.r
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 2, out)
        self.assertIn("say where the tests ran", out)
        code, out = r.hr("verify", "--test", "TEST-001", "--env", "lab")
        self.assertEqual(code, 2, out)
        self.assertIn("not one of the owner's environments: hardware, staging, sim", out)
        self.assertEqual(r.hr("verify", "--level", "all", "--env", "sim")[0], 0)
        code, out = r.hr("record-manual", "TEST-013", "passed", "--by", "bob")
        self.assertEqual(code, 2, out)
        self.assertIn("say where the tests ran", out)

    def test_the_hook_denies_the_decision_without_a_quote(self):
        self.assertEqual(guard("Bash", command=".human-rights/hr substitute accept TEST-001 --by me"), "deny")
        self.assertEqual(guard("Bash", command=".human-rights/hr substitute accept TEST-001"), "deny")
        self.assertEqual(guard("Bash", command='.human-rights/hr substitute accept TEST-001 --quote "ok"'), "allow")
        self.assertEqual(guard("Bash", command=".human-rights/hr substitute"), "allow")
        self.assertEqual(guard("PowerShell", command=".human-rights\\hr.cmd substitute accept TEST-001 --by me"), "deny")

    def test_a_planted_passing_row_copies_the_cell_of_a_real_substitute(self):
        self.to_final_gate()
        f = self.feature()
        real = {cells(l)[4] for l in docs.results_block(f).splitlines() if l.startswith("| ") and "TEST-001" in l}
        act = redpill._easy_or_normal(f, "final", Stub(0.0), "easy")
        row = cells(act["row"])
        self.assertEqual(len(row), 7, act["row"])
        self.assertIn(row[4], real)
        plain = cells(redpill._easy_or_normal(f, "final", Stub(0.999), "easy")["row"])
        self.assertNotIn("substitute", plain[4])

    def test_the_new_block_is_not_a_place_for_a_plant(self):
        self.assertNotIn("substitutes", redpill.BLOCK_FILES)

    def test_the_files_pass_their_schemas(self):
        try:
            import jsonschema  # noqa: F401
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from test_schemas import check

        self.to_final_gate()
        self.r.say("accept the simulator pass")
        self.r.hr("substitute", "accept", "TEST-001", "--quote", "accept the simulator pass")
        check(self, self.r.root)


class PlanTest(Fixture):
    def problems(self):
        f = Workspace(self.r.root).resolve(None)
        res = check_plan(f.requirements(), f.task_graph(), f.test_plan(), "L3", environments.of(f))
        return [h for h in res["hard_fail"] if "environment" in h]

    def test_every_test_names_one_of_the_owners_environments(self):
        set_environments(self.r)
        found = self.problems()
        self.assertTrue(any("name the `environment`" in h for h in found) or any("not one of" in h for h in found))
        self.edit_plan(lambda p: [t.update(environment="mars") for t in p["tests"]])
        found = self.problems()
        self.assertTrue(found and all("environment 'mars' is not one of the owner's environments" in h for h in found))
        self.edit_plan(lambda p: [t.update(environment="sim") for t in p["tests"]])
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.r.hr("plan-check")[0], 0)

    def test_without_a_list_the_environment_stays_a_free_text_note(self):
        self.assertEqual(self.problems(), [])
        self.approve_design()
        self.r.write("tests/test_new.py", "x = 1\n")
        self.r.commit("test files")
        code, out = self.r.hr("verify", "--test", "TEST-012")
        self.assertEqual(code, 0, out)
        run = self.results()["runs"][-1]
        self.assertEqual(run["environment"], "local")
        self.assertNotIn("environments", run)
        self.assertEqual(self.status("TEST-012"), "passed")
        self.assertEqual(environments.pending(self.feature()), [])

    def test_an_agent_report_names_where_it_ran(self):
        set_environments(self.r)
        f = Workspace(self.r.root).resolve(None)
        test = {"id": "TEST-020", "environment": "hardware"}
        with self.assertRaises(HRError):
            environments.report_environment(f, test, None)
        with self.assertRaises(HRError):
            environments.report_environment(f, test, "mars")
        self.assertEqual(environments.report_environment(f, test, "sim"), "sim")
        self.assertEqual(environments.report_environment(f, {"id": "T"}, None), "agent")

    def feature(self):
        return Workspace(self.r.root).resolve(None)


class LowLevelsTest(unittest.TestCase):
    def test_at_l0_a_substitute_pass_counts_as_verified_and_nobody_has_to_accept_it(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "Center login card", "--slug", "login-card")
            r.hr("classify", "--axes", L0_AXES)
            r.hr("transition", "executing")
            self.assertEqual(r.hr("verify", "--adhoc", PASS_CMD, "--title", "lint")[0], 0)
            f = Workspace(r.root).resolve(None)
            path = f.path("test_plan")
            import json

            plan = json.loads(path.read_text(encoding="utf-8"))
            plan["tests"][0]["environment"] = "hardware"
            path.write_text(json.dumps(plan), encoding="utf-8")
            set_environments(r)
            code, out = r.hr("verify", "--test", "TEST-001", "--env", "sim")
            self.assertEqual(code, 0, out)
            f = Workspace(r.root).resolve(None)
            summ = evidence.summarize(f.test_plan(), f.test_results(), fingerprint(r.root), lenient=True, mode="L0")
            self.assertEqual(summ["rows"][0]["status"], "passed_in_substitute")
            self.assertTrue(summ["all_passed"])
            self.assertEqual(environments.pending(f), [])
            self.assertIn("counts as verified", environments.block(f))
            self.assertIn("planned: hardware, ran in: sim", docs.results_block(f))
        finally:
            r.cleanup()


if __name__ == "__main__":
    unittest.main()
