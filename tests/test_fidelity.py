import json
import re
import unittest

from helpers import L0_AXES, L3_AXES, ONE, PASS_CMD, PY, Repo, code_review, git, install_example_plan, no_terminal, SetUpOnce
from runtime import docs, redpill
from runtime.common import fingerprint
from runtime.state.store import Workspace
from runtime.verification import evidence, fidelity
from runtime.verification.plan_check import check_plan
from test_guard_and_docs import guard

PYTEST = f'{PY} -m pytest -q -p no:cacheprovider tests/test_new.py'
HEAD = "import pathlib\nimport sys\n\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
ASSERTS_TWO = HEAD + "from src import feature\n\n\ndef test_value():\n    assert feature.value() == 2\n"
ASSERTS_ONE = HEAD + "from src import feature\n\n\ndef test_value():\n    assert feature.value() == 1\n"
NEEDS_NEW_MODULE = HEAD + "from src import newmod\n\n\ndef test_value():\n    assert newmod.value() == 2\n"
VALUE = "def value():\n    return {}\n"
SPLIT = re.compile(r"(?<!\\)\|")


def cells(row):
    return [c.strip() for c in SPLIT.split(row)[1:-1]]


class Fixture(SetUpOnce, unittest.TestCase):
    """An L3 feature whose TEST-001 runs pytest on tests/test_new.py. The code it starts from returns 1."""

    def setUp(self):
        r = self.r = Repo()
        r.write(".gitignore", "__pycache__/\n.pytest_cache/\n")
        r.write("src/feature.py", VALUE.format(1))
        r.write("tests/regression/test_single.py", "def test_ok():\n    assert 1 + 1 == 2\n")
        r.commit("the code the feature starts from")
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        self.fdir = install_example_plan(r, task_files=True)

        def own(plan):
            t = self.find(plan, "TEST-001")
            t.update(command=PYTEST, test_files=["tests/test_new.py"])
            t.pop("fail_first", None)
            t.pop("fail_first_reason", None)
            self.find(plan, "TEST-012")["test_files"] = ["tests/regression/test_single.py"]
        self.edit_plan(own)
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def find(self, plan, tid):
        return next(t for t in plan["tests"] if t["id"] == tid)

    def edit_plan(self, fn):
        path = self.fdir / ".internal" / "test-plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        fn(plan)
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

    def approve_design(self):
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.r.hr("approve", "design", "--by", "alice")[0], 0)

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def results(self):
        return self.feature().test_results()

    def status(self, tid="TEST-001"):
        f = self.feature()
        rows = evidence.summarize(f.test_plan(), f.test_results(), fingerprint(self.r.root),
                                  mode=f.state().get("mode"))["rows"]
        return next(x for x in rows if x["test"]["id"] == tid)["status"]

    def verification(self):
        self.r.hr("render")
        return (self.fdir / "verification.md").read_text(encoding="utf-8")


class FailFirstTest(Fixture):
    def test_a_failing_run_before_the_change_comes_first_and_the_pass_after_it_is_accepted(self):
        r = self.r
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_TWO)
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 1, out)
        self.assertIn("[BASE] TEST-001  failed before the change: assertion/failure (exit=1", out)
        base = self.results()["base_runs"]
        self.assertEqual(len(base), 1)
        self.assertEqual((base[0]["status"], base[0]["before"], base[0]["exit_code"]), ("failed", "failure", 1))
        self.assertEqual(base[0]["base_sha"], r.state()["git"]["base_sha"])
        self.assertEqual(list(base[0]["files"]), ["tests/test_new.py"])
        self.assertEqual(self.results()["locks"]["TEST-001"]["via"], "failed_before")

        r.write("src/feature.py", VALUE.format(2))
        r.commit("implement")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 0, out)
        self.assertNotIn("[BASE]", out, "a run with the same test files is already recorded")
        self.assertEqual(len(self.results()["base_runs"]), 1)
        self.assertEqual(self.status(), "passed")
        row = next(l for l in self.verification().splitlines() if "TEST-001" in l and l.startswith("| REQ"))
        self.assertIn("failed before: assertion/failure", row)
        self.assertIn("`tests/test_new.py`", row)

    def test_the_base_run_leaves_the_working_tree_alone(self):
        r = self.r
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_TWO)
        r.hr("verify", "--test", "TEST-001")
        listing = git(r.root, "worktree", "list").splitlines()
        self.assertEqual(len(listing), 1, listing)
        self.assertEqual(git(r.root, "status", "--porcelain", "--", ".", ":(exclude).human-rights"), "?? tests/test_new.py")
        self.assertEqual((r.root / "src" / "feature.py").read_text(encoding="utf-8"), VALUE.format(1))

    def test_a_pass_without_a_failing_run_before_is_not_accepted(self):
        r = self.r
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_TWO)
        r.write("src/feature.py", VALUE.format(2))
        r.commit("implement and test together")
        f = self.feature()
        fidelity_runs = f.test_results().get("base_runs", [])
        self.assertEqual(fidelity_runs, [])
        r.hr("verify", "--test", "TEST-001")
        self.assertEqual(self.status(), "passed", "the run before the change failed: the pass counts")
        results = self.results()
        results["base_runs"] = []
        f.save("test_results", results)
        self.assertEqual(self.status(), "no_base")
        self.assertIn("no failing run before the change", docs.results_block(f))

    def test_an_error_before_the_change_counts_as_failing_and_is_recorded_as_an_error(self):
        r = self.r
        self.approve_design()
        r.write("tests/test_new.py", NEEDS_NEW_MODULE)
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertIn("failed before the change: error (exit=2", out)
        base = self.results()["base_runs"][-1]
        self.assertEqual((base["status"], base["before"], base["exit_code"]), ("error", "error", 2))
        r.write("src/newmod.py", VALUE.format(2))
        r.commit("implement")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.status(), "passed")
        row = next(l for l in self.verification().splitlines() if "TEST-001" in l and l.startswith("| REQ"))
        self.assertIn("failed before: error", row)
        self.assertNotIn("assertion/failure", row)

    def test_a_runner_that_cannot_tell_errors_from_failures_records_the_exit_code(self):
        self.assertEqual(fidelity.classify("pytest tests/a.py", 1), {"status": "failed", "before": "failure"})
        for rc in (2, 3, 4, 5):
            self.assertEqual(fidelity.classify("python -m pytest -q", rc)["before"], "error")
        self.assertEqual(fidelity.classify("go test ./...", 1), {"status": "failed", "before": "exit"})
        self.assertEqual(fidelity.classify("python -m unittest", 2), {"status": "failed", "before": "exit"})
        self.assertEqual(fidelity.classify("pytest", 124)["before"], "error")
        self.assertEqual(fidelity.classify("pytest", 0)["status"], "passed")
        self.assertEqual(fidelity.how_failed({"before": "exit", "exit_code": 7}), "exit 7")

    def test_a_test_that_passes_before_the_change_is_reported_and_the_human_decides(self):
        r = self.r
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_ONE)
        r.commit("a test the old code already passes")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 1, out)
        self.assertIn("[BASE-PASS] TEST-001  passes before the change", out)
        self.assertIn("[PASS, NOT ACCEPTED] TEST-001", out)
        self.assertIn("The human decides in chat", out)
        self.assertEqual(self.status(), "passed_at_base")
        self.assertNotIn("locks", self.results(), "no lock until the test has failed before the change")
        self.assertIn("passes before the change", docs.results_block(self.feature()))

        with no_terminal():
            self.assertEqual(r.hr("base-pass", "TEST-001", "regression", "--by", "alice")[0], 3)
        r.say("it is a regression test, re-type it")
        code, out = r.hr("base-pass", "TEST-001", "regression", "--quote", "it is a regression test")
        self.assertEqual(code, 0, out)
        self.assertIn("invalidated", out)
        decision = self.results()["base_decisions"][0]
        self.assertEqual((decision["test_id"], decision["choice"], decision["via"]), ("TEST-001", "regression", "chat"))
        self.assertIn("The human says it is a regression test", docs.results_block(self.feature()))
        self.assertEqual(r.hr("base-pass", "TEST-002", "fix-test", "--quote", "it is a regression test")[0], 2)

        self.edit_plan(lambda p: self.find(p, "TEST-001").update(type="regression"))
        r.hr("status")
        self.assertIsNone(r.state()["approvals"]["design"], "re-typing the test is a plan change")

    def test_regression_and_static_tests_need_no_failing_run_before(self):
        r = self.r
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(type="static"))
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_ONE)
        r.commit("test")
        code, out = r.hr("verify", "--test", "TEST-001", "TEST-012")
        self.assertEqual(code, 0, out)
        self.assertNotIn("[BASE]", out)
        self.assertEqual(self.results().get("base_runs", []), [])
        self.assertEqual((self.status("TEST-001"), self.status("TEST-012")), ("passed", "passed"))
        cell = next(l for l in self.verification().splitlines() if "TEST-012" in l and l.startswith("| REQ"))
        self.assertIn("not required to fail first: regression test", cell)
        self.assertIn("not required to fail first: static check", self.verification())

    def test_fail_first_false_needs_a_reason_the_human_reads_next_to_the_test(self):
        r = self.r
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(fail_first=False))
        code, out = r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("TEST-001: `fail_first: false` needs `fail_first_reason`", out)
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(fail_first_reason="  "))
        self.assertEqual(r.hr("plan-check")[0], 3)
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(fail_first_reason="it checks a config file that has no old state"))
        self.assertEqual(r.hr("plan-check")[0], 0)
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(fail_first="no"))
        self.assertIn("`fail_first` must be true or false", r.hr("plan-check")[1])
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(fail_first=False))
        self.approve_design()
        r.write("tests/test_new.py", ASSERTS_ONE)
        r.commit("test")
        self.assertEqual(r.hr("verify", "--test", "TEST-001")[0], 0)
        self.assertEqual(self.results().get("base_runs", []), [])
        row = next(l for l in self.verification().splitlines() if "TEST-001" in l and l.startswith("| REQ"))
        self.assertIn("not required to fail first: it checks a config file that has no old state", row)

    def test_levels_below_l2_are_not_affected(self):
        self.assertFalse(fidelity.requires_fail_first({"id": "T", "command": "x", "type": "unit"}, "L1"))
        self.assertFalse(fidelity.requires_fail_first({"id": "T", "command": "x", "type": "unit"}, None))
        self.assertTrue(fidelity.requires_fail_first({"id": "T", "command": "x", "type": "unit"}, "L2"))
        f = self.feature()
        plan = f.test_plan()
        for t in plan["tests"]:
            t.pop("test_files", None)
        for mode in ("L0", "L1"):
            res = check_plan(f.requirements(), f.task_graph(), plan, mode)
            self.assertFalse([h for h in res["hard_fail"] if "test_files" in h], mode)
        self.assertTrue([h for h in check_plan(f.requirements(), f.task_graph(), plan, "L2")["hard_fail"]
                         if "test_files" in h])

    def test_l0_runs_and_renders_as_before(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "Center login card", "--slug", "login-card")
            r.hr("classify", "--axes", L0_AXES)
            r.hr("transition", "executing")
            code, out = r.hr("verify", "--adhoc", PASS_CMD, "--title", "lint")
            self.assertEqual(code, 0, out)
            self.assertNotIn("[BASE]", out)
            f = Workspace(r.root).resolve(None)
            self.assertNotIn("base_runs", f.test_results())
            header = docs.results_block(f).splitlines()[3]
            self.assertEqual(len(cells(header)), 6)
        finally:
            r.cleanup()


class TestFilesTest(Fixture):
    def test_every_command_test_at_l2_and_l3_names_its_files(self):
        r = self.r
        self.edit_plan(lambda p: self.find(p, "TEST-002").pop("test_files"))
        code, out = r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("TEST-002: a command test needs `test_files`", out)
        code, out = r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3, out)
        self.assertIn("TEST-002: a command test needs `test_files`", out)

    def test_a_path_outside_the_repository_is_refused(self):
        self.edit_plan(lambda p: self.find(p, "TEST-002").update(test_files=["../elsewhere/test.py"]))
        self.assertIn("must be a path or glob inside the repository", self.r.hr("plan-check")[1])
        self.edit_plan(lambda p: self.find(p, "TEST-002").update(test_files=["/etc/passwd"]))
        self.assertIn("must be a path or glob inside the repository", self.r.hr("plan-check")[1])
        self.edit_plan(lambda p: self.find(p, "TEST-002").update(test_files=[]))
        self.assertIn("needs `test_files`", self.r.hr("plan-check")[1])

    def test_the_files_are_part_of_the_design_approval(self):
        r = self.r
        self.approve_design()
        self.edit_plan(lambda p: self.find(p, "TEST-002").update(test_files=["tests/unit/other.py"]))
        r.hr("status")
        self.assertIsNone(r.state()["approvals"]["design"])

    def test_globs_and_directories_expand_to_files(self):
        r = self.r
        r.write("tests/suite/a_test.py", "a\n")
        r.write("tests/suite/sub/b_test.py", "b\n")
        r.write("tests/suite/readme.txt", "c\n")
        found = fidelity.read_files(r.root, ["tests/suite/*_test.py"])
        self.assertEqual(sorted(found), ["tests/suite/a_test.py"])
        found = fidelity.read_files(r.root, ["tests/suite/**/*_test.py"])
        self.assertEqual(sorted(found), ["tests/suite/a_test.py", "tests/suite/sub/b_test.py"])
        found = fidelity.read_files(r.root, ["tests/suite"])
        self.assertEqual(len(found), 3)
        self.assertEqual(fidelity.read_files(r.root, ["tests/none.py"]), {"tests/none.py": None})


class FinalFlow(Fixture):
    """Through the whole flow to final approval, with TEST-012 (a regression test) locked at its first pass."""
    ORIGINAL = "def test_ok():\n    assert 1 + 1 == 2\n"
    WEAKER = "def test_ok():\n    assert True\n"
    TASKS = ("TASK-001", "TASK-002", "TASK-003", "TASK-004")

    def setUp(self):
        super().setUp()
        r = self.r
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(command=PASS_CMD, fail_first=False,
                                                                 fail_first_reason="the fixture command passes"))
        r.write("tests/test_new.py", "x = 1\n")
        r.commit("the files the plan names")
        self.approve_design()
        for tid in self.TASKS:
            r.hr("task", tid, "in_progress")
            r.write(f"src/{tid.lower()}.py", f"# {tid}\n")
            r.commit(f"FEAT-001 {tid}")
            r.hr("task", tid, "implemented")
            r.hr("verify", "--task", tid)
            r.hr("task", tid, "verified")
        r.hr("transition", "verifying_tasks")
        r.hr("transition", "integrating")

    def finish(self):
        r = self.r
        r.hr("verify", "--level", "all")
        r.hr("record-manual", "TEST-013", "passed", "--by", "bob")
        r.hr("impact", "--recheck", "--searched", "target_system")
        code_review(r)

    def weaken(self):
        self.r.write("tests/regression/test_single.py", self.WEAKER)
        self.r.commit("make the regression test pass")

    def to_final_gate(self):
        self.finish()
        code, out = self.r.hr("transition", "awaiting_final_approval")
        self.assertEqual(code, 0, out)

    def test_a_test_is_locked_when_it_first_passes(self):
        self.r.hr("verify", "--test", "TEST-012")
        lock = self.results()["locks"]["TEST-012"]
        self.assertEqual(lock["via"], "first_pass")
        self.assertEqual(list(lock["files"]), ["tests/regression/test_single.py"])
        self.assertTrue(lock["files"]["tests/regression/test_single.py"])
        self.assertEqual(fidelity.pending(self.feature()), [])

    def test_a_change_after_the_lock_makes_the_result_stale_and_is_listed_at_final_approval(self):
        r = self.r
        r.hr("verify", "--test", "TEST-012")
        self.assertEqual(self.status("TEST-012"), "passed")
        self.weaken()
        self.assertEqual(self.status("TEST-012"), "stale", "the covers do not name the test file, and it still goes stale")
        self.assertEqual(r.state()["approvals"]["design"]["approver"], "alice", "the design approval stays valid")
        self.to_final_gate()
        self.assertEqual(self.status("TEST-012"), "passed")
        code, out = r.hr("approve", "final", "--by", "alice")
        self.assertEqual(code, 3, out)
        self.assertIn("tests changed after they were locked: TEST-012 (tests/regression/test_single.py)", out)
        code, out = r.hr("test-change")
        self.assertIn("TEST-012: tests/regression/test_single.py (modified)", out)
        r.hr("render")
        for name in ("verification.md", "overview.md"):
            text = (self.fdir / name).read_text(encoding="utf-8")
            self.assertIn("`tests/regression/test_single.py` (changed)", text, name)
            self.assertIn("-    assert 1 + 1 == 2", text, name)
            self.assertIn("+    assert True", text, name)
            self.assertIn("--- when locked", text, name)
        self.assertEqual(r.hr("doc-check")[0], 0)

    def test_accepting_the_change_in_chat_locks_the_new_content_and_lets_final_approval_through(self):
        r = self.r
        r.hr("verify", "--test", "TEST-012")
        self.weaken()
        self.to_final_gate()
        code, out = r.hr("test-change", "accept", "TEST-012")
        self.assertEqual(code, 2, out)
        with no_terminal():
            code, out = r.hr("test-change", "accept", "TEST-012", "--by", "alice")
        self.assertEqual(code, 3, out)
        self.assertIn("this process has none", out)
        code, out = r.hr("test-change", "accept", "TEST-012", "--quote", "accept it")
        self.assertEqual(code, 3, out)
        r.say("fine, the weaker assertion is acceptable")
        code, out = r.hr("test-change", "accept", "TEST-099", "--quote", "weaker assertion")
        self.assertEqual(code, 2, out)
        code, out = r.hr("test-change", "accept", "TEST-012", "--quote", "weaker assertion")
        self.assertEqual(code, 0, out)
        self.assertEqual(fidelity.pending(self.feature()), [])
        lock = self.results()["locks"]["TEST-012"]
        self.assertEqual(len(lock["accepted"]), 1)
        self.assertEqual((lock["accepted"][0]["via"], lock["accepted"][0]["changes"][0]["kind"]), ("chat", "modified"))
        r.say("approve")
        code, out = r.hr("approve", "final", "--quote", "approve")
        self.assertEqual(code, 0, out)
        self.assertIn("accepted by", self.verification())

    def test_putting_the_file_back_clears_the_change(self):
        r = self.r
        r.hr("verify", "--test", "TEST-012")
        self.weaken()
        self.assertEqual(len(fidelity.pending(self.feature())), 1)
        r.write("tests/regression/test_single.py", self.ORIGINAL)
        r.commit("restore the assertion")
        self.assertEqual(fidelity.pending(self.feature()), [])
        self.to_final_gate()
        code, out = r.hr("approve", "final", "--by", "alice")
        self.assertEqual(code, 0, out)

    def test_a_new_or_deleted_file_under_the_named_paths_is_a_change(self):
        r = self.r
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(test_files=["tests/regression"]))
        r.hr("verify", "--test", "TEST-012")
        r.write("tests/regression/test_extra.py", "def test_x():\n    pass\n")
        r.commit("a second file in the directory")
        ch = fidelity.pending(self.feature())[0]["changes"]
        self.assertEqual([(c["path"], c["kind"]) for c in ch], [("tests/regression/test_extra.py", "added")])

    def test_the_command_or_files_changing_in_the_plan_starts_a_new_lock(self):
        r = self.r
        r.hr("verify", "--test", "TEST-012")
        f = self.feature()
        test = self.find(f.test_plan(), "TEST-012")
        self.assertIsNotNone(fidelity.lock_of(f.test_results(), test))
        test["test_files"] = ["tests/regression"]
        self.assertIsNone(fidelity.lock_of(f.test_results(), test))
        self.assertEqual(fidelity.changes(f.test_results(), test, r.root), [])


class GuardTest(unittest.TestCase):
    def test_the_hook_denies_the_human_decisions_without_a_quote(self):
        self.assertEqual(guard("Bash", command=".human-rights/hr test-change accept TEST-001 --by me"), "deny")
        self.assertEqual(guard("Bash", command=".human-rights/hr test-change accept TEST-001"), "deny")
        self.assertEqual(guard("Bash", command='.human-rights/hr test-change accept TEST-001 --quote "ok"'), "allow")
        self.assertEqual(guard("Bash", command=".human-rights/hr test-change"), "allow")
        self.assertEqual(guard("Bash", command=".human-rights/hr test-change list"), "allow")
        self.assertEqual(guard("Bash", command=".human-rights/hr base-pass TEST-001 regression --by me"), "deny")
        self.assertEqual(guard("Bash", command='.human-rights/hr base-pass TEST-001 fix-test --quote "fix it"'), "allow")
        self.assertEqual(guard("PowerShell", command=".human-rights\\hr.cmd test-change accept TEST-001 --by me"), "deny")
        self.assertEqual(guard("Bash", command=".human-rights/hr verify --rerun-base"), "allow")


class RedPillTest(Fixture):
    def real_header(self):
        return cells(next(l for l in docs.results_block(self.feature()).splitlines() if l.startswith("| ")))

    def test_the_results_table_has_the_new_column_at_l3(self):
        header = self.real_header()
        self.assertEqual(len(header), 7)
        self.assertEqual(header[-1], "Fail first, test files")

    def test_a_planted_test_row_carries_the_same_cell(self):
        f = self.feature()
        real = {cells(l)[-1] for l in docs.results_block(f).splitlines()[4:] if l.startswith("| ") and "TEST" in l}
        class Stub:
            def __init__(self, r):
                self.r = r

            def random(self):
                return self.r

            def choice(self, seq):
                return seq[-1]

            def randrange(self, n):
                return 0

        for gate in ("design", "final"):
            act = redpill._easy_or_normal(f, gate, Stub(0.9), "easy")
            row = cells(act["row"])
            self.assertEqual(len(row), 7, act["row"])
            self.assertIn(row[-1], real | {"-"}, act["row"])
            self.assertNotEqual(row[-1], "-")

    def test_every_row_of_a_drilled_results_table_has_the_same_width(self):
        r = self.r
        r.hr("redpill", "on", "--one-in", "1", "--author", "builtin", "--difficulty", "easy")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        act = redpill.load(self.feature())["active"]
        self.assertIsNotNone(act)
        text = (self.fdir / "overview.md").read_text(encoding="utf-8")
        block = re.search(r"<!-- hr:results:start -->(.*?)<!-- hr:results:end -->", text, re.S).group(1)
        widths = {len(cells(l)) for l in block.splitlines() if l.startswith("|") and not set(l) <= set("|- ")}
        self.assertEqual(widths, {7}, "a planted row is as wide as the others")
        self.assertNotIn(act["id"] + "-", text)

    def test_the_new_block_is_not_a_place_for_a_plant(self):
        self.assertNotIn("test-changes", redpill.BLOCK_FILES)


if __name__ == "__main__":
    unittest.main()
