"""Issue 54: verified checkpoints, and the rollback of a task worktree to one before the feature is blocked."""
import json
import shutil
import unittest
from pathlib import Path
from unittest import mock

from helpers import L3_AXES, ONE, PY, Repo, git, install_example_plan
from runtime.config import set_section
from runtime.scheduler import checkpoints
from runtime.state.store import Workspace
from runtime.verification import evidence
from test_parallel import CHECKS, FILES, exists_cmd

ROUTER = FILES["TASK-002"]
GUARD = (f'{PY} -c "import os,sys; p=\'{ROUTER}\'; '
         'sys.exit(0 if os.path.exists(p) and \'BROKEN\' not in open(p).read() else 1)"')
REF = "hr/failed/FEAT-001-multi-drone/TASK-002"


class Base(unittest.TestCase):
    def setUp(self):
        self.r = r = Repo()
        r.write(".gitignore", ".venv/\n")
        r.commit("ignore the environment")
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r)
        plan = json.loads((fdir / ".internal/test-plan.json").read_text(encoding="utf-8"))
        for t in plan["tests"]:
            if t["id"] in CHECKS:
                t["command"] = exists_cmd(CHECKS[t["id"]])
            if t["id"] == "TEST-002":
                t["command"] = GUARD
        (fdir / ".internal/test-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        r.hr("transition", "planning")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        self.assertEqual(r.hr("approve", "design", "--by", "alice")[0], 0)
        (r.root / ".venv" / "bin").mkdir(parents=True)
        (r.root / ".venv" / "bin" / "python").write_text("py", encoding="utf-8")
        self.config("worktree", shared_paths=[".venv"])
        self.wt_root = r.root.parent / f"{r.root.name}.hr-worktrees"

    def tearDown(self):
        shutil.rmtree(self.wt_root, ignore_errors=True)
        self.r.cleanup()

    def config(self, section, **values):
        set_section(self.r.root / ".human-rights" / "config.yaml", section, values)

    def ok(self, *argv):
        code, out = self.r.hr(*argv)
        self.assertEqual(code, 0, f"hr {' '.join(argv)}\n{out}")
        return out

    def commit_in(self, root: Path, rel: str, text: str, msg="FEAT-001 work"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", msg)
        return git(root, "rev-parse", "HEAD")

    def task_one(self):
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(self.r.root, FILES["TASK-001"], "# TASK-001\n")
        self.ok("task", "TASK-001", "implemented")
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")

    def start_two(self):
        self.task_one()
        self.ok("worktree", "create", "TASK-002")
        return self.wt()

    def wt(self) -> Path:
        return Path(self.r.state()["parallel"]["worktrees"]["TASK-002"]["path"])

    def rec(self):
        return self.r.state()["parallel"]["worktrees"]["TASK-002"]

    def verified_two(self):
        w = self.wt()
        sha = self.commit_in(w, ROUTER, "# router\n", "FEAT-001 TASK-002")
        self.ok("task", "TASK-002", "implemented")
        self.ok("verify", "--task", "TASK-002")
        self.ok("task", "TASK-002", "verified")
        return sha

    def break_it(self):
        return self.commit_in(self.wt(), ROUTER, "# router BROKEN\n", "FEAT-001 TASK-002 break it")

    def fail_three_times(self):
        outs = [self.r.hr("verify", "--task", "TASK-002") for _ in range(3)]
        for code, _ in outs:
            self.assertEqual(code, 1)
        return outs[-1][1]


class CheckpointTest(Base):
    def test_a_verified_task_records_a_checkpoint_in_its_worktree_and_a_sequential_one_in_the_feature(self):
        self.task_one()
        main = self.r.state()["checkpoint"]
        self.assertEqual((main["sha"], main["kind"], main["task_id"]), (git(self.r.root, "rev-parse", "HEAD"), "task", "TASK-001"))
        self.assertTrue(main["run_ids"])
        self.start_two()
        self.assertNotIn("checkpoint", self.rec())
        sha = self.verified_two()
        self.assertEqual(self.rec()["checkpoint"]["sha"], sha)
        self.assertEqual(self.r.state()["checkpoint"]["task_id"], "TASK-001", "a worktree commit is not on the feature branch")
        self.assertIn(f"checkpoint {sha[:10]}", self.ok("worktree", "list"))
        self.assertIn("last verified checkpoint:", self.ok("status"))

    def test_uncommitted_code_is_not_a_checkpoint(self):
        self.ok("task", "TASK-001", "in_progress")
        self.commit_in(self.r.root, FILES["TASK-001"], "# TASK-001\n")
        self.ok("verify", "--task", "TASK-001")
        self.r.write("src/link/session.py", "# not committed\n")
        self.assertEqual(checkpoints.record_task(Workspace(self.r.root).resolve("FEAT-001"), "TASK-001", None, []), None)
        self.assertNotIn("checkpoint", self.r.state())

    def test_every_integration_test_passing_on_clean_code_is_a_checkpoint(self):
        self.task_one()
        real = evidence.required_tests

        def only_registry(plan, level=None, task_id=None, graph=None):
            tests = real(plan, level=level, task_id=task_id, graph=graph)
            return [t for t in tests if t["id"] == "TEST-012"] if level == "integration" else tests

        with mock.patch.object(evidence, "required_tests", only_registry):
            self.ok("verify", "--test", "TEST-012")
        cp = self.r.state()["checkpoint"]
        self.assertEqual((cp["kind"], cp["sha"]), ("integration", git(self.r.root, "rev-parse", "HEAD")))
        self.assertTrue(cp["run_ids"])


class RollbackOnFailureTest(Base):
    def enable(self):
        self.config("rollback", enabled=True)

    def test_three_failures_save_the_failed_state_reset_the_worktree_and_block(self):
        r = self.r
        self.enable()
        w = self.start_two()
        good = self.verified_two()
        bad = self.break_it()
        main_head = git(r.root, "rev-parse", "HEAD")
        out = self.fail_three_times()
        self.assertIn("escalated to a human", out)

        self.assertEqual(git(w, "rev-parse", "HEAD"), good)
        self.assertEqual((w / ROUTER).read_text(encoding="utf-8"), "# router\n")
        self.assertEqual(git(w, "status", "--porcelain"), "", "a shared link is not a change")
        self.assertTrue((w / ".venv" / "bin" / "python").is_file(), "the shared paths are back after the reset")
        self.assertTrue((r.root / ".venv" / "bin" / "python").is_file())
        self.assertEqual(git(r.root, "rev-parse", "HEAD"), main_head, "the feature branch is not touched")

        self.assertEqual(git(r.root, "rev-parse", f"refs/heads/{REF}/1^"), bad, "the failed commits stay reachable")
        self.assertIn("BROKEN", git(r.root, "show", f"{REF}/1:{ROUTER}"))
        st = r.state()
        self.assertEqual(st["state"], "blocked")
        self.assertIn(good[:10], st["block_reason"])
        self.assertIn(f"{REF}/1", st["block_reason"])
        entry = self.rec()["rollbacks"][0]
        self.assertEqual((entry["trigger"], entry["checkpoint"], entry["checkpoint_kind"], entry["failed_runs"]),
                         ("failure_limit", good, "checkpoint", 3))
        diff = (r.root / entry["diff"]).read_text(encoding="utf-8")
        self.assertIn("+# router BROKEN", diff)
        report = (r.root / entry["report"]).read_text(encoding="utf-8")
        for needle in (good, bad, f"{REF}/1", entry["diff"], "TEST-002 failed 3 times", "RUN-"):
            self.assertIn(needle, report)
        tasks = {t["id"]: t for t in json.loads((r.feature_dir() / ".internal/task-graph.json").read_text(encoding="utf-8"))["tasks"]}
        self.assertEqual(tasks["TASK-002"]["status"], "rework_required")
        status = self.ok("status")
        self.assertIn("rolled back: TASK-002", status)
        self.assertIn(f"{REF}/1", status)
        events = (r.feature_dir() / ".internal/events.jsonl").read_text(encoding="utf-8")
        self.assertIn("worktree_rolled_back", events)

    def test_without_a_checkpoint_the_worktree_goes_back_to_the_commit_it_started_from(self):
        self.enable()
        w = self.start_two()
        base = self.rec()["base_sha"]
        self.break_it()
        self.fail_three_times()
        self.assertEqual(git(w, "rev-parse", "HEAD"), base)
        self.assertFalse((w / ROUTER).exists())
        self.assertEqual(self.rec()["rollbacks"][0]["checkpoint_kind"], "base")
        self.assertIn("started from", (self.r.root / self.rec()["rollbacks"][0]["report"]).read_text(encoding="utf-8"))

    def test_rollback_is_off_by_default(self):
        w = self.start_two()
        self.verified_two()
        bad = self.break_it()
        self.fail_three_times()
        self.assertEqual(self.r.state()["state"], "blocked")
        self.assertEqual(git(w, "rev-parse", "HEAD"), bad)
        self.assertNotIn("rollbacks", self.rec())
        self.assertEqual(git(self.r.root, "branch", "--list", "hr/failed/*"), "")
        self.assertNotIn("rolled back", self.r.state()["block_reason"])

    def test_a_failure_outside_a_task_worktree_blocks_without_resetting_the_feature_branch(self):
        self.enable()
        self.ok("task", "TASK-001", "in_progress")
        head = self.commit_in(self.r.root, FILES["TASK-001"], "# TASK-001\n")
        self.ok("verify", "--task", "TASK-001")
        self.ok("task", "TASK-001", "verified")
        broken = FILES["TASK-001"]
        head = self.commit_in(self.r.root, broken, "# BROKEN\n")
        plan_path = self.r.feature_dir() / ".internal/test-plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        for t in plan["tests"]:
            if t["id"] == "TEST-001":
                t["command"] = f'{PY} -c "import sys; sys.exit(1)"'
        plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        for _ in range(3):
            self.r.hr("verify", "--test", "TEST-001")
        st = self.r.state()
        self.assertEqual(st["state"], "blocked")
        self.assertEqual(git(self.r.root, "rev-parse", "HEAD"), head)
        self.assertIn("never reset automatically", st["block_reason"])
        self.assertIn("last verified checkpoint of the feature branch", st["block_reason"])

    def test_an_unreachable_checkpoint_is_not_used_and_nothing_is_reset(self):
        self.enable()
        w = self.start_two()
        self.verified_two()
        bad = self.break_it()
        stray = git(self.r.root, "commit-tree", git(self.r.root, "rev-parse", "HEAD^{tree}"), "-m", "elsewhere")
        sp = self.r.feature_dir() / ".internal/state.json"
        st = json.loads(sp.read_text(encoding="utf-8"))
        st["parallel"]["worktrees"]["TASK-002"]["checkpoint"]["sha"] = stray
        sp.write_text(json.dumps(st, indent=2), encoding="utf-8")
        self.fail_three_times()
        st = self.r.state()
        self.assertEqual(st["state"], "blocked")
        self.assertIn("not in the history", st["block_reason"])
        self.assertEqual(git(w, "rev-parse", "HEAD"), bad)
        self.assertEqual(git(self.r.root, "branch", "--list", "hr/failed/*"), "")


class RollbackOnBoundaryTest(Base):
    def test_a_boundary_breach_when_verifying_saves_uncommitted_work_and_resets_the_worktree(self):
        r = self.r
        self.config("rollback", enabled=True)
        w = self.start_two()
        good = self.verified_two()
        r.policy("limits:\n  max_files: 0\n")
        self.commit_in(w, ROUTER, "# router BROKEN\n", "FEAT-001 TASK-002 more")
        (w / ROUTER).write_text("# router, edited and not committed\n", encoding="utf-8")
        (w / "src" / "command" / "scratch.py").write_text("# untracked\n", encoding="utf-8")
        code, out = r.hr("task", "TASK-002", "verified")
        self.assertEqual(code, 3, out)
        self.assertIn("max_files", out)
        self.assertIn("rolled back to", out)

        self.assertEqual(git(w, "rev-parse", "HEAD"), good)
        self.assertEqual(git(w, "status", "--porcelain"), "")
        self.assertFalse((w / "src" / "command" / "scratch.py").exists())
        self.assertEqual(git(r.root, "show", f"{REF}/1:src/command/scratch.py"), "# untracked")
        self.assertIn("edited and not committed", git(r.root, "show", f"{REF}/1:{ROUTER}"))
        st = r.state()
        self.assertEqual(st["state"], "blocked")
        self.assertIn("went over the change boundary", st["block_reason"])
        entry = self.rec()["rollbacks"][0]
        self.assertEqual(entry["trigger"], "boundary")
        report = (r.root / entry["report"]).read_text(encoding="utf-8")
        self.assertIn("max_files", report)
        self.assertIn("scratch.py", (r.root / entry["diff"]).read_text(encoding="utf-8"))

    def test_a_boundary_breach_with_rollback_off_is_only_refused(self):
        r = self.r
        self.start_two()
        r.policy("limits:\n  max_files: 0\n")
        code, out = r.hr("task", "TASK-002", "verified")
        self.assertEqual(code, 3, out)
        self.assertNotIn("rolled back", out)
        self.assertNotEqual(r.state()["state"], "blocked")
        self.assertNotIn("rollbacks", self.rec())

    def test_a_task_without_a_worktree_is_never_rolled_back_or_blocked(self):
        r = self.r
        self.config("rollback", enabled=True)
        self.ok("task", "TASK-001", "in_progress")
        head = self.commit_in(r.root, FILES["TASK-001"], "# TASK-001\n")
        self.ok("verify", "--task", "TASK-001")
        r.policy("limits:\n  max_files: 0\n")
        code, out = r.hr("task", "TASK-001", "verified")
        self.assertEqual(code, 3, out)
        self.assertNotIn("rolled back", out)
        self.assertNotEqual(r.state()["state"], "blocked")
        self.assertEqual(git(r.root, "rev-parse", "HEAD"), head)


class ManualRollbackTest(Base):
    def test_hr_worktree_rollback_saves_then_resets_without_blocking_and_needs_no_config(self):
        r = self.r
        w = self.start_two()
        good = self.verified_two()
        (w / ROUTER).write_text("# half done\n", encoding="utf-8")
        (w / "notes.txt").write_text("scratch\n", encoding="utf-8")
        out = self.ok("worktree", "rollback", "TASK-002")
        self.assertIn(good[:10], out)
        self.assertEqual(git(w, "rev-parse", "HEAD"), good)
        self.assertEqual((w / ROUTER).read_text(encoding="utf-8"), "# router\n")
        self.assertFalse((w / "notes.txt").exists())
        self.assertEqual(git(r.root, "show", f"{REF}/1:notes.txt"), "scratch")
        self.assertNotEqual(r.state()["state"], "blocked")
        self.assertEqual(self.rec()["status"], "active")

        code, out = r.hr("worktree", "rollback", "TASK-002")
        self.assertEqual(code, 3)
        self.assertIn("already at", out)
        (w / "again.txt").write_text("second\n", encoding="utf-8")
        self.ok("worktree", "rollback", "TASK-002")
        self.assertEqual(git(r.root, "show", f"{REF}/2:again.txt"), "second")
        self.assertEqual(len(self.rec()["rollbacks"]), 2)
        code, out = r.hr("worktree", "rollback", "TASK-003")
        self.assertEqual(code, 3)
        self.assertIn("no active worktree", out)

    def test_the_report_follows_the_document_language(self):
        self.config("docs", language="ko")
        w = self.start_two()
        self.verified_two()
        (w / "notes.txt").write_text("scratch\n", encoding="utf-8")
        self.ok("worktree", "rollback", "TASK-002")
        report = (self.r.root / self.rec()["rollbacks"][0]["report"]).read_text(encoding="utf-8")
        self.assertIn("롤백", report)

    def test_state_files_still_match_their_schemas(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from runtime.schema_check import SCHEMAS_DIR

        w = self.start_two()
        self.verified_two()
        (w / "notes.txt").write_text("scratch\n", encoding="utf-8")
        self.ok("worktree", "rollback", "TASK-002")
        schema = json.loads((SCHEMAS_DIR / "state.schema.json").read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(self.r.state()))
        self.assertEqual([e.message for e in errors], [])


if __name__ == "__main__":
    unittest.main()
