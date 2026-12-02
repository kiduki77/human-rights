import json
import shutil
import unittest
from pathlib import Path

from helpers import ONE, L3_AXES, Repo, git, install_example_plan, SetUpOnce
from runtime import scope
from runtime.common import GateError
from test_parallel import CHECKS, FILES, exists_cmd


class InPathsTest(unittest.TestCase):
    def test_a_plain_entry_covers_the_file_and_what_is_under_it(self):
        self.assertTrue(scope.in_paths("src/link/registry.py", ["src/link/registry.py"]))
        self.assertTrue(scope.in_paths("src/link/registry.py", ["src/link", "docs"]))
        self.assertTrue(scope.in_paths("src/link/registry.py", ["./src/link/"]))
        self.assertTrue(scope.in_paths("src/link/registry.py", ["src\\link"]))
        self.assertFalse(scope.in_paths("src/linker/registry.py", ["src/link"]))
        self.assertFalse(scope.in_paths("src/command/router.py", ["src/link/registry.py"]))

    def test_a_glob_covers_the_whole_path(self):
        self.assertTrue(scope.in_paths("src/a.py", ["src/*.py"]))
        self.assertFalse(scope.in_paths("src/sub/a.py", ["src/*.py"]))
        self.assertTrue(scope.in_paths("src/sub/a.py", ["src/**/*.py"]))
        self.assertTrue(scope.in_paths("src/sub/a.py", ["src/*"]), "a glob that matches a directory covers its files")
        self.assertFalse(scope.in_paths("README.md", ["src/**"]))

    def test_a_lockfile_has_no_exception(self):
        self.assertFalse(scope.in_paths("package-lock.json", ["src/link"]))
        self.assertTrue(scope.in_paths("package-lock.json", ["src/link", "package-lock.json"]))


class EnforceWithoutPathsTest(unittest.TestCase):
    def test_no_paths_is_allowed_at_l0_and_l1_and_refused_at_l2_and_l3(self):
        task = {"id": "TASK-001", "scope": {"paths": []}}
        for mode in ("L0", "L1"):
            scope.enforce(None, {"mode": mode}, task, Path("."))
        for mode in ("L2", "L3", None):
            with self.assertRaises(GateError) as ctx:
                scope.enforce(None, {"mode": mode}, task, Path("."))
            self.assertIn("declares no scope.paths", str(ctx.exception))


class ScopeFlowTest(SetUpOnce, unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        r = self.r
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r)
        plan = json.loads((fdir / ".internal/test-plan.json").read_text(encoding="utf-8"))
        for t in plan["tests"]:
            if t["id"] in CHECKS:
                t["command"] = exists_cmd(CHECKS[t["id"]])
            if t["id"] in ("TEST-002", "TEST-003", "TEST-012"):
                t["parallel_safe"] = True
        (fdir / ".internal/test-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        r.hr("transition", "planning")
        self.ok("transition", "awaiting_design_approval")
        self.ok("approve", "design", "--by", "alice")
        self.wt_root = r.root.parent / f"{r.root.name}.hr-worktrees"

    def tearDown(self):
        shutil.rmtree(self.wt_root, ignore_errors=True)
        self.r.cleanup()

    def ok(self, *argv):
        code, out = self.r.hr(*argv)
        self.assertEqual(code, 0, f"hr {' '.join(argv)}\n{out}")
        return out

    def refused(self, *argv):
        code, out = self.r.hr(*argv)
        self.assertEqual(code, 3, f"hr {' '.join(argv)}\n{out}")
        return out

    def commit_in(self, root: Path, *rels: str, msg: str = "FEAT-001 work"):
        for rel in rels:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"# {rel}\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", msg)

    def worktree(self, task) -> Path:
        return Path(self.r.state()["parallel"]["worktrees"][task]["path"])

    def test_a_file_outside_the_paths_refuses_verified_until_it_is_reverted(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"], "src/other/helper.py", "package-lock.json")
        self.ok("task", "TASK-001", "implemented")
        self.ok("verify", "--task", "TASK-001")
        out = self.refused("task", "TASK-001", "verified")
        self.assertIn("src/other/helper.py", out)
        self.assertIn("package-lock.json", out)
        self.assertNotIn(FILES["TASK-001"] + ",", out.split("scope.paths (")[1].split("):")[1])
        self.assertIn("hr scope-change --task TASK-001", out)
        git(r.root, "rm", "-q", "src/other/helper.py", "package-lock.json")
        git(r.root, "commit", "-q", "-m", "FEAT-001 revert")
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")

    def test_the_test_files_of_the_task_count_as_inside(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"], "tests/unit/test_registry.py", "tests/regression/test_a.py")
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")

    def test_another_tasks_test_files_are_not_inside(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"], "tests/unit/test_command_router.py")
        self.ok("verify", "--task", "TASK-001")
        self.assertIn("tests/unit/test_command_router.py", self.refused("task", "TASK-001", "verified"))

    def test_a_later_task_is_not_charged_with_the_earlier_tasks_files(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"])
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")
        self.ok("task", "TASK-002", "in_progress")
        self.commit_in(r.root, FILES["TASK-002"])
        self.ok("verify", "--task", "TASK-002")
        self.ok("task", "TASK-002", "verified")

    def test_uncommitted_files_are_seen_too(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"])
        self.ok("verify", "--task", "TASK-001")
        (r.root / "stray.txt").write_text("x", encoding="utf-8")
        out = self.refused("task", "TASK-001", "verified")
        self.assertTrue("stray.txt" in out or "committed code" in out)

    def test_a_worktree_task_with_a_stray_file_is_refused_at_verified_and_at_merge(self):
        r = self.r
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(r.root, FILES["TASK-001"])
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")
        self.ok("schedule", "--start", "--max", "1")
        w2 = self.worktree("TASK-002")
        brief = json.loads(self.ok("worktree", "brief", "TASK-002", "--json"))["prompt"]
        self.assertIn("test files your checks name: tests/unit/test_command_router.py", brief)
        self.commit_in(w2, FILES["TASK-002"], "src/ui/vehicle_selector.py")
        self.ok("verify", "--task", "TASK-002")
        out = self.refused("task", "TASK-002", "verified")
        self.assertIn("src/ui/vehicle_selector.py", out)
        self.assertNotIn("src/command/router.py,", out.split("):")[1])

        git(w2, "rm", "-q", "src/ui/vehicle_selector.py")
        git(w2, "commit", "-q", "-m", "FEAT-001 TASK-002 revert")
        self.ok("verify", "--task", "TASK-002")
        self.ok("task", "TASK-002", "verified")
        self.commit_in(w2, "docs/stray.md", msg="FEAT-001 TASK-002 stray")
        out = self.refused("worktree", "merge", "TASK-002")
        self.assertIn("docs/stray.md", out)
        self.assertIn("outside its scope.paths", out)
        self.assertFalse((r.root / "docs/stray.md").exists())


if __name__ == "__main__":
    unittest.main()
