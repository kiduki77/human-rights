"""Issue 42: a fresh worktree gets its untracked dependencies, and an environment error is not a failing test."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_fidelity
from helpers import L3_AXES, ONE, PY, Repo, git, install_example_plan
from runtime import docs
from runtime.common import dirty_paths
from runtime.config import set_section
from runtime.verification import fidelity, worktree_env


SCRIPTS = Path(tempfile.mkdtemp(prefix="hr-env-scripts-"))


def command_for(code):
    """A setup command that runs `code`, as a single-quoted yaml value, so it reads the same with and without PyYAML."""
    script = SCRIPTS / f"s{len(list(SCRIPTS.iterdir()))}.py"
    script.write_text(code + "\n", encoding="utf-8")
    return "'" + f"{PY} {script}" + "'"


def tearDownModule():
    shutil.rmtree(SCRIPTS, ignore_errors=True)


class PrepareTest(unittest.TestCase):
    def setUp(self):
        self.main = Path(tempfile.mkdtemp(prefix="hr-env-main-"))
        self.tree = Path(tempfile.mkdtemp(prefix="hr-env-tree-"))
        (self.main / ".venv" / "bin").mkdir(parents=True)
        (self.main / ".venv" / "bin" / "tool").write_text("tool", encoding="utf-8")
        (self.main / "local.env").write_text("KEY=1", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.main, ignore_errors=True)
        shutil.rmtree(self.tree, ignore_errors=True)

    def test_a_directory_and_a_file_appear_in_the_worktree_and_release_leaves_the_main_checkout_alone(self):
        prep = worktree_env.prepare(self.main, self.tree, {"shared_paths": [".venv", "local.env"]}, 30)
        self.assertTrue(prep["ok"])
        self.assertEqual({s["path"] for s in prep["shared"]}, {".venv", "local.env"})
        self.assertEqual((self.tree / ".venv" / "bin" / "tool").read_text(encoding="utf-8"), "tool")
        self.assertEqual((self.tree / "local.env").read_text(encoding="utf-8"), "KEY=1")
        worktree_env.release(self.tree, prep)
        self.assertFalse((self.tree / ".venv").exists() or (self.tree / ".venv").is_symlink())
        self.assertFalse((self.tree / "local.env").exists())
        self.assertEqual((self.main / ".venv" / "bin" / "tool").read_text(encoding="utf-8"), "tool")
        self.assertTrue((self.main / "local.env").is_file())

    def test_without_the_right_to_make_symlinks_a_directory_gets_a_junction_and_a_file_a_copy(self):
        with mock.patch("os.symlink", side_effect=OSError("a required privilege is not held")):
            prep = worktree_env.prepare(self.main, self.tree, {"shared_paths": [".venv", "local.env"]}, 30)
        method = {s["path"]: s["method"] for s in prep["shared"]}
        self.assertEqual(method["local.env"], "copy")
        self.assertEqual(method[".venv"], "junction" if os.name == "nt" else "copy")
        self.assertEqual((self.tree / ".venv" / "bin" / "tool").read_text(encoding="utf-8"), "tool")
        worktree_env.release(self.tree, prep)
        self.assertFalse((self.tree / ".venv").exists())
        self.assertEqual((self.main / ".venv" / "bin" / "tool").read_text(encoding="utf-8"), "tool",
                         "removing a junction must not remove what it leads to")

    def test_a_path_that_cannot_be_shared_is_skipped_with_the_reason(self):
        (self.tree / "tracked").mkdir()
        (self.main / "tracked").mkdir()
        prep = worktree_env.prepare(
            self.main, self.tree, {"shared_paths": ["../outside", "/abs", ".git", "missing", "tracked", "C:/x"]}, 30)
        self.assertEqual(prep["shared"], [])
        why = {s["path"]: s["why"] for s in prep["skipped"]}
        self.assertEqual(len(why), 6, why)
        self.assertIn("main checkout", why["missing"])
        self.assertIn("already", why["tracked"])
        self.assertTrue(prep["ok"])

    def test_the_setup_command_runs_in_the_worktree_and_its_failure_is_reported(self):
        ok = worktree_env.prepare(self.main, self.tree, {"setup_command": f'{PY} -c "open(\'made.txt\', \'w\').close()"'}, 30)
        self.assertTrue(ok["ok"])
        self.assertTrue((self.tree / "made.txt").exists())
        self.assertEqual(ok["setup"]["exit_code"], 0)
        bad = worktree_env.prepare(
            self.main, self.tree, {"setup_command": f'{PY} -c "import sys; print(\'no network\'); sys.exit(3)"'}, 30)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["setup"]["exit_code"], 3)
        self.assertIn("no network", bad["setup"]["output_tail"])
        self.assertIn("exit=3", worktree_env.describe(bad))

    def test_nothing_is_configured_nothing_is_done_and_nothing_is_recorded(self):
        prep = worktree_env.prepare(self.main, self.tree, None, 30)
        self.assertEqual((prep["ok"], prep["shared"], prep["setup"]), (True, [], None))
        self.assertIsNone(worktree_env.record(prep))
        self.assertEqual(worktree_env.describe(prep), "")


class ClassifyTest(unittest.TestCase):
    def test_only_the_obvious_environment_errors_are_set_apart(self):
        for rc in (127, 9009):
            self.assertEqual(fidelity.classify("anything --run", rc),
                             {"status": "error", "before": "environment", "cause": "command_not_found"})
        self.assertEqual(fidelity.classify("pytest", 127)["before"], "environment")
        self.assertEqual(fidelity.classify("x", 1, "setup_failed")["cause"], "setup_failed")
        self.assertEqual(fidelity.classify("x", None, "spawn_failed")["before"], "environment")
        self.assertEqual(fidelity.classify("go test ./...", 1), {"status": "failed", "before": "exit"})
        self.assertEqual(fidelity.classify("pytest", 1), {"status": "failed", "before": "failure"})
        self.assertEqual(fidelity.classify("pytest", 2)["before"], "error", "the pytest split stays as it was")
        self.assertEqual(fidelity.classify("pytest", 124)["before"], "error")
        self.assertEqual(fidelity.classify("x", 0)["status"], "passed")


class BaseRunTest(test_fidelity.Fixture):
    """TEST-001 exits 127 until `marker.txt` exists, then 1 until `feature.txt` exists, then 0."""
    COMMAND = (f'{PY} -c "import sys, pathlib; sys.exit(127 if not pathlib.Path(\'marker.txt\').exists() else '
               f'(0 if pathlib.Path(\'feature.txt\').exists() else 1))"')

    def setUp(self):
        super().setUp()
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(command=self.COMMAND))
        self.r.write("tests/test_new.py", "x = 1\n")
        self.r.commit("the files the plan names")
        self.approve_design()

    def config(self, **values):
        set_section(self.r.root / ".human-rights" / "config.yaml", "worktree", values)

    def row(self):
        return next(l for l in self.verification().splitlines() if "TEST-001" in l and l.startswith("| REQ"))

    def test_a_missing_tool_before_the_change_is_an_environment_error_and_never_the_failing_run(self):
        r = self.r
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 1, out)
        self.assertIn("[BASE-ENV] TEST-001  environment error before the change: command not found (exit=127", out)
        self.assertIn("worktree.setup_command", out)
        base = self.results()["base_runs"][-1]
        self.assertEqual((base["status"], base["before"], base["exit_code"], base["env_cause"]),
                         ("error", "environment", 127, "command_not_found"))
        self.assertNotIn("TEST-001", self.results().get("locks", {}), "the test is not locked on an environment error")

        r.write("marker.txt", "")
        r.write("feature.txt", "")
        r.commit("implement")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertIn("[PASS, NOT ACCEPTED] TEST-001", out)
        self.assertEqual(fidelity.proof_state(self.results(), self.find(self.feature().test_plan(), "TEST-001"),
                                              r.root), "environment")
        self.assertEqual(self.status(), "no_base", "the pass after an environment error is not accepted")
        self.assertIn("environment error (command not found)", self.row())
        self.assertIn("worktree.setup_command", self.row())

    def test_an_environment_error_is_run_again_and_the_setup_makes_the_proof_count(self):
        r = self.r
        r.hr("verify", "--test", "TEST-001")
        r.write("marker.txt", "")
        r.write("feature.txt", "")
        r.commit("implement")
        r.hr("verify", "--test", "TEST-001")
        self.assertEqual(self.status(), "no_base")

        self.config(setup_command=command_for("open('marker.txt', 'w').close()"))
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 0, out)
        self.assertIn("[BASE] TEST-001  failed before the change: exit 1", out)
        runs = self.results()["base_runs"]
        self.assertEqual(len(runs), 3, "an environment error does not stop the next verify from running the base again")
        self.assertEqual((runs[-1]["before"], runs[-1]["exit_code"]), ("exit", 1))
        self.assertEqual(runs[-1]["worktree_env"]["setup"]["exit_code"], 0)
        self.assertEqual(self.status(), "passed")
        self.assertEqual(self.results()["locks"]["TEST-001"]["via"], "failed_before")
        self.assertIn("failed before: exit 1", self.row())

    def test_a_failing_setup_is_an_environment_error_and_the_test_does_not_run(self):
        r = self.r
        self.config(setup_command=command_for("import sys; print('pip failed'); sys.exit(4)"))
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 1, out)
        self.assertIn("[BASE-ENV] TEST-001  environment error before the change: the worktree setup failed (exit=4", out)
        base = self.results()["base_runs"][-1]
        self.assertEqual((base["before"], base["env_cause"], base["exit_code"]), ("environment", "setup_failed", 4))
        log = (r.root / base["log_ref"]).read_text(encoding="utf-8")
        self.assertIn("worktree.setup_command failed", log)
        self.assertIn("pip failed", log)
        self.assertNotIn("TEST-001", self.results().get("locks", {}))

    def test_the_command_that_cannot_start_is_an_environment_error(self):
        with mock.patch("runtime.verification.fidelity.run_shell", side_effect=FileNotFoundError("no shell")):
            code, out = self.r.hr("verify", "--test", "TEST-001")
        self.assertIn("[BASE-ENV] TEST-001  environment error before the change: the command could not start", out)
        base = self.results()["base_runs"][-1]
        self.assertEqual((base["before"], base["env_cause"], base["exit_code"]), ("environment", "spawn_failed", None))

    def test_shared_paths_reach_the_base_worktree_and_the_main_checkout_keeps_them(self):
        r = self.r
        (r.root / "deps").mkdir()
        (r.root / "deps" / "marker.txt").write_text("", encoding="utf-8")
        r.write(".gitignore", "__pycache__/\n.pytest_cache/\ndeps/\n")
        r.commit("ignore the deps")
        self.config(shared_paths=["deps"], setup_command=command_for(
            "import shutil; shutil.copy('deps/marker.txt', 'marker.txt')"))
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertIn("failed before the change: exit 1", out)
        base = self.results()["base_runs"][-1]
        self.assertEqual([s["path"] for s in base["worktree_env"]["shared"]], ["deps"])
        self.assertIn(base["worktree_env"]["shared"][0]["method"], ("symlink", "junction", "copy"))
        self.assertTrue((r.root / "deps" / "marker.txt").is_file())
        self.assertEqual(len(git(r.root, "worktree", "list").splitlines()), 1)

    def test_the_cell_and_the_planted_row_agree_in_both_languages(self):
        from runtime.i18n import t

        self.r.hr("verify", "--test", "TEST-001")
        f = self.feature()
        test = self.find(f.test_plan(), "TEST-001")
        for lang in ("en", "ko"):
            cell = fidelity.binding_cell(lang, test, f.test_results(), self.r.root, "L3")
            self.assertIn(t(lang, "env_cause_command_not_found"), cell)
        self.assertEqual(len(test_fidelity.cells(docs.results_block(f).splitlines()[4])), 7)


class TaskWorktreeTest(unittest.TestCase):
    def setUp(self):
        self.r = r = Repo()
        r.write(".gitignore", ".venv/\n")
        r.commit("ignore the environment")
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        install_example_plan(r)
        r.hr("transition", "planning")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        self.assertEqual(r.hr("approve", "design", "--by", "alice")[0], 0)
        (r.root / ".venv" / "bin").mkdir(parents=True)
        (r.root / ".venv" / "bin" / "python").write_text("py", encoding="utf-8")
        self.wt_root = r.root.parent / f"{r.root.name}.hr-worktrees"

    def tearDown(self):
        shutil.rmtree(self.wt_root, ignore_errors=True)
        self.r.cleanup()

    def config(self, **values):
        set_section(self.r.root / ".human-rights" / "config.yaml", "worktree", values)

    def worktree(self):
        return Path(self.r.state()["parallel"]["worktrees"]["TASK-001"]["path"])

    def test_a_task_worktree_gets_the_shared_paths_and_the_setup_and_removing_it_keeps_the_originals(self):
        r = self.r
        self.config(shared_paths=[".venv"], setup_command=command_for("open('ready.txt', 'w').close()"))
        code, out = r.hr("worktree", "create", "TASK-001")
        self.assertEqual(code, 0, out)
        self.assertIn("environment: shared .venv (", out)
        wt = self.worktree()
        self.assertEqual((wt / ".venv" / "bin" / "python").read_text(encoding="utf-8"), "py")
        self.assertTrue((wt / "ready.txt").exists())
        env = r.state()["parallel"]["worktrees"]["TASK-001"]["env"]
        self.assertEqual(env["shared"][0]["path"], ".venv")
        self.assertEqual(env["setup"]["exit_code"], 0)
        self.assertEqual([p for p in dirty_paths(wt) if not p.startswith("ready.txt")], [],
                         "a link is not an uncommitted change, even though `.venv/` in .gitignore names a directory")

        code, out = r.hr("worktree", "remove", "TASK-001", "--force")
        self.assertEqual(code, 0, out)
        self.assertFalse(wt.exists())
        self.assertEqual((r.root / ".venv" / "bin" / "python").read_text(encoding="utf-8"), "py")

    def test_a_failing_setup_keeps_the_worktree_and_says_so_to_the_owner_and_the_worker(self):
        r = self.r
        self.config(setup_command=command_for("import sys; print('cmake missing'); sys.exit(2)"))
        code, out = r.hr("worktree", "create", "TASK-001")
        self.assertEqual(code, 0, out)
        self.assertIn("[SETUP FAILED]", out)
        self.assertTrue(self.worktree().is_dir())
        code, out = r.hr("worktree", "brief", "TASK-001")
        self.assertIn("The worktree setup command failed (exit=2)", out)
        self.assertIn("cmake missing", out)
        events = (r.root / ".human-rights" / "features")
        log = "\n".join(p.read_text(encoding="utf-8") for p in events.rglob("events.jsonl"))
        self.assertIn("worktree_setup_failed", log)

    def test_without_the_keys_a_worktree_is_made_as_before(self):
        code, out = self.r.hr("worktree", "create", "TASK-001")
        self.assertEqual(code, 0, out)
        self.assertNotIn("environment:", out)
        self.assertNotIn("env", self.r.state()["parallel"]["worktrees"]["TASK-001"])
        self.assertFalse((self.worktree() / ".venv").exists())


if __name__ == "__main__":
    unittest.main()
