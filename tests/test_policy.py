import json
import subprocess
import sys
import unittest
from unittest import mock

from helpers import L0_AXES, PLUGIN, Repo, install_example_plan
from runtime.routing import policy
from runtime.routing.router import route
from runtime.state.store import Workspace

TASKS = ("TASK-001", "TASK-002", "TASK-003", "TASK-004")
FULL = (
    'paths:\n  "src/auth/**": L3\ntriggers:\n  "migrations/**": L2\n'
    'deny_paths: ["infra/prod/**", "vendor/**"]\n'
    "limits:\n  max_files: 20\n  max_code_lines: 800\n  max_deleted_test_files: 0\n  allow_new_dependencies: false\n"
)
LOOSE = "limits:\n  max_files: 999\n"


def hook(tool, **inp):
    proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                          input=json.dumps({"tool_name": tool, "tool_input": inp}).encode(), stdout=subprocess.PIPE)
    return "deny" if b'"deny"' in proc.stdout else "allow"


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")
        self.ws = Workspace(self.r.root)
        self.file = self.r.root / ".human-rights" / "policy.yaml"
        self.seal = self.r.root / ".human-rights" / "policy.seal"

    def tearDown(self):
        self.r.cleanup()

    def start(self, *extra):
        self.r.hr("new", "Tidy the login card")
        return self.r.hr("classify", "--axes", L0_AXES, *extra)

    def plan(self):
        """An L0 feature in `executing` with the example plan, ready to verify tasks."""
        self.assertEqual(self.start()[0], 0)
        install_example_plan(self.r)
        self.assertEqual(self.r.hr("transition", "executing")[0], 0)

    def allow(self, tid, *paths):
        """Add paths to a task's scope.paths, so the scope check (a separate gate) does not refuse the edit."""
        gpath = self.r.feature_dir() / ".internal" / "task-graph.json"
        graph = json.loads(gpath.read_text(encoding="utf-8"))
        for t in graph["tasks"]:
            if t["id"] == tid:
                t["scope"]["paths"] += [p for p in paths if p not in t["scope"]["paths"]]
        gpath.write_text(json.dumps(graph, indent=2), encoding="utf-8")

    def implement(self, tid, path=None, text="x = 1\n", also=()):
        r = self.r
        path = path or f"src/{tid.lower()}.py"
        self.allow(tid, path, *also)
        self.assertEqual(r.hr("task", tid, "in_progress")[0], 0)
        r.write(path, text)
        r.commit(f"FEAT-001 {tid}")
        self.assertEqual(r.hr("task", tid, "implemented")[0], 0)
        code, out = r.hr("verify", "--task", tid)
        self.assertEqual(code, 0, out)
        return r.hr("task", tid, "verified")

    def refused(self, result, *needles):
        code, out = result
        self.assertEqual(code, 3, out)
        for n in needles:
            self.assertIn(n, out)
        return out


class FileTest(Base):
    def test_no_file_is_an_empty_policy(self):
        self.assertEqual(policy.load(self.ws), {})
        self.assertIsNone(policy.problem(self.ws))

    def test_every_section_loads_with_and_without_pyyaml(self):
        self.r.write(".human-rights/policy.yaml", FULL)
        want = {"paths": {"src/auth/**": "L3"}, "triggers": {"migrations/**": "L2"},
                "deny_paths": ["infra/prod/**", "vendor/**"],
                "limits": {"max_files": 20, "max_code_lines": 800, "max_deleted_test_files": 0,
                           "allow_new_dependencies": False}}
        self.assertEqual(policy.load(self.ws), want)
        with mock.patch.dict("sys.modules", {"yaml": None}):
            self.assertEqual(policy.load(self.ws), want)

    def test_save_writes_what_load_reads(self):
        self.r.write(".human-rights/policy.yaml", FULL)
        pol = policy.load(self.ws)
        self.file.unlink()
        policy.save(self.ws, pol)
        self.assertEqual(policy.load(self.ws), pol)
        with mock.patch.dict("sys.modules", {"yaml": None}):
            self.assertEqual(policy.load(self.ws), pol)

    def test_a_typo_is_an_error_not_a_rule_that_never_applies(self):
        for text, needle in (("limit:\n  max_files: 3\n", "unknown section"),
                             ("limits:\n  max_file: 3\n", "unknown limit"),
                             ("limits:\n  max_files: many\n", "whole number"),
                             ("limits:\n  max_files: -1\n", "whole number"),
                             ("limits:\n  allow_new_dependencies: maybe\n", "true or false"),
                             ('paths:\n  "a/**": L9\n', "level"),
                             ("deny_paths: infra/**\n", "list of globs")):
            self.r.write(".human-rights/policy.yaml", text)
            with self.assertRaises(Exception) as cm:
                policy.load(self.ws)
            self.assertIn(needle, str(cm.exception), text)
            self.assertIn("policy.yaml", str(cm.exception))


class CommandTest(Base):
    def test_the_owner_builds_the_policy_and_each_change_is_recorded(self):
        r = self.r
        for argv in (("set", "max_files", "12"), ("set", "allow_new_dependencies", "false"),
                     ("add", "deny_paths", "infra/prod/**"), ("add", "triggers", "migrations/**", "L2"),
                     ("add", "paths", "src/auth/**", "L3")):
            code, out = r.hr("policy", *argv, "--by", "owner")
            self.assertEqual(code, 0, out)
            self.assertIn("decided by owner via cli", out)
        self.assertEqual(policy.load(self.ws), {
            "paths": {"src/auth/**": "L3"}, "triggers": {"migrations/**": "L2"}, "deny_paths": ["infra/prod/**"],
            "limits": {"max_files": 12, "allow_new_dependencies": False}})
        self.assertIsNone(policy.problem(self.ws))
        seal = json.loads(self.seal.read_text(encoding="utf-8"))
        self.assertEqual((seal["by"], seal["via"]), ("owner", "cli"))
        code, out = r.hr("policy")
        self.assertIn("limits  max_files = 12", out)
        self.assertIn("deny_paths  infra/prod/**", out)

    def test_loosening_is_the_same_kind_of_decision(self):
        r = self.r
        r.policy(FULL)
        self.assertEqual(r.hr("policy", "set", "max_files", "50", "--by", "owner")[0], 0)
        self.assertEqual(policy.load(self.ws)["limits"]["max_files"], 50)
        self.assertEqual(r.hr("policy", "unset", "max_code_lines", "--by", "owner")[0], 0)
        self.assertEqual(r.hr("policy", "remove", "deny_paths", "vendor/**", "--by", "owner")[0], 0)
        self.assertEqual(r.hr("policy", "remove", "triggers", "migrations/**", "--by", "owner")[0], 0)
        pol = policy.load(self.ws)
        self.assertNotIn("max_code_lines", pol["limits"])
        self.assertEqual(pol["deny_paths"], ["infra/prod/**"])
        self.assertNotIn("triggers", pol)
        self.assertIsNone(policy.problem(self.ws))

    def test_a_change_needs_a_human(self):
        code, out = self.r.hr("policy", "set", "max_files", "3")
        self.assertEqual(code, 2, out)
        self.assertFalse(self.file.exists())

    def test_bad_input_changes_nothing(self):
        r = self.r
        for argv in (("set", "max_files"), ("set", "max_files", "lots"), ("set", "bogus", "1"),
                     ("set", "allow_new_dependencies", "1"), ("unset", "max_files"),
                     ("add", "paths", "a/**"), ("add", "paths", "a/**", "L9"), ("add", "nowhere", "a/**", "L1"),
                     ("add", "deny_paths", "a,b"), ("remove", "deny_paths", "a/**")):
            code, out = r.hr("policy", *argv, "--by", "owner")
            self.assertEqual(code, 2, (argv, out))
        self.assertFalse(self.file.exists())
        self.assertFalse(self.seal.exists())


class SealTest(Base):
    def test_a_loosened_file_stops_classification(self):
        self.r.policy(FULL)
        self.file.write_text(LOOSE, encoding="utf-8")
        self.refused(self.start(), "[policy]", "hr policy accept")

    def test_a_removed_file_stops_classification(self):
        self.r.policy(FULL)
        self.file.unlink()
        self.refused(self.start(), "missing")

    def test_rules_nobody_recorded_stop_classification(self):
        self.r.write(".human-rights/policy.yaml", FULL)
        self.refused(self.start(), "no owner decision recorded")

    def test_layout_and_comments_are_not_a_change(self):
        self.r.policy(FULL)
        self.file.write_bytes(b"# reviewed in March\r\nlimits:\r\n\r\n  max_files:    20\r\n  max_code_lines: 800\r\n"
                              b"  max_deleted_test_files: 0\r\n  allow_new_dependencies: false\r\n"
                              b"deny_paths: [ \"vendor/**\",\"infra/prod/**\" ]\r\ntriggers:\r\n  'migrations/**': L2\r\n"
                              b"paths:\r\n  \"src/auth/**\": L3\r\n")
        self.assertEqual(self.start()[0], 0)

    def test_a_change_during_the_feature_stops_the_next_step(self):
        self.r.policy(FULL)
        self.assertEqual(self.start()[0], 0)
        self.file.write_text(LOOSE, encoding="utf-8")
        self.refused(self.r.hr("transition", "executing"), "[policy]")

    def test_both_files_removed_during_the_feature_stop_the_next_step(self):
        self.r.policy(FULL)
        self.assertEqual(self.start()[0], 0)
        self.file.unlink()
        self.seal.unlink()
        self.refused(self.r.hr("transition", "executing"), "[policy]")

    def test_both_files_removed_between_features_are_found_in_history(self):
        self.r.policy(FULL)
        self.r.commit("add the policy")
        self.file.unlink()
        self.seal.unlink()
        self.r.commit("tidy")
        self.refused(self.start(), "there was a policy before")

    def test_a_tampered_policy_stops_a_task_from_being_verified(self):
        self.r.policy("limits:\n  max_files: 1\n")
        self.plan()
        self.file.write_text(LOOSE, encoding="utf-8")
        r = self.r
        r.hr("task", "TASK-001", "in_progress")
        r.hr("task", "TASK-001", "implemented")
        r.hr("verify", "--task", "TASK-001")
        self.refused(r.hr("task", "TASK-001", "verified"), "[policy]", "not what the owner last decided")

    def test_accept_records_a_hand_edit_and_add_waits_for_it(self):
        r = self.r
        r.policy(FULL)
        self.file.write_text("limits:\n  max_files: 5\n", encoding="utf-8")
        self.refused(r.hr("policy", "set", "max_files", "6", "--by", "owner"), "hr policy accept")
        self.assertEqual(r.hr("policy", "accept", "--by", "owner")[0], 0)
        self.assertEqual(r.hr("policy", "set", "max_files", "6", "--by", "owner")[0], 0)
        self.assertEqual(self.start()[0], 0)

    def test_the_list_says_so(self):
        self.r.policy(FULL)
        self.file.write_text("limits:\n  max_files: 5\n", encoding="utf-8")
        code, out = self.r.hr("policy")
        self.assertEqual(code, 0, out)
        self.assertIn("[policy]", out)


class RaiseTest(Base):
    def test_a_boundary_trigger_raises_an_l0_feature_and_says_why(self):
        self.r.policy('triggers:\n  "migrations/**": L2\n')
        code, out = self.start("--paths", "migrations/0002.sql")
        self.assertEqual(code, 0, out)
        self.assertIn("mode: L2", out)
        self.assertIn("boundary trigger `migrations/**` (L2) raised L0 -> L2", out)
        st = self.r.state()
        self.assertTrue(st["required_gates"]["design"])
        self.assertEqual(st["routing"]["floor"]["hits"][0]["source"], "trigger")

    def test_policy_paths_mean_what_floor_rules_mean(self):
        self.r.policy('paths:\n  "src/auth/**": L3\n')
        code, out = self.start("--paths", "src/auth/login.py")
        self.assertIn("mode: L3", out)
        self.assertIn("owner floor `src/auth/**` (L3)", out)

    def test_floor_and_policy_together_the_stricter_one_wins(self):
        r = self.r
        r.floor('"src/auth/**": L2\n"docs/**": L3\n')
        r.policy('paths:\n  "src/auth/**": L3\n  "docs/**": L1\n')
        hits = policy.hits(self.ws, {}, ["src/auth/a.py", "docs/a.md"])
        self.assertEqual([(h["pattern"], h["level"]) for h in hits], [("docs/**", "L3"), ("src/auth/**", "L3")])
        code, out = self.start("--paths", "src/auth/a.py")
        self.assertIn("mode: L3", out)

    def test_a_floor_without_a_policy_is_what_it_was(self):
        self.r.floor('"src/auth/**": L3\n')
        code, out = self.start("--paths", "src/auth/a.py")
        self.assertIn("mode: L3", out)
        self.assertIsNone(self.r.state()["routing"]["floor"]["hits"][0].get("source"))

    def test_the_guard_refuses_a_late_transition_below_the_trigger(self):
        r = self.r
        self.assertEqual(self.start()[0], 0)
        r.policy('triggers:\n  "migrations/**": L2\n')
        r.write("migrations/0002.sql", "select 1;\n")
        r.commit("migrate")
        out = self.refused(r.hr("transition", "executing"), "[policy]", "at least L2")
        self.assertIn("migrations/0002.sql", out)

    def test_route_labels_only_triggers(self):
        hit = {"pattern": "m/**", "level": "L2", "paths": ["m/a"], "source": "trigger"}
        axes = {k: {"score": 0, "basis": "t", "confirmed": True, "confidence": "high"} for k in (
            "ambiguity", "scope", "architecture", "risk", "verification", "dependency")}
        got = route(axes, [], {}, [hit])
        self.assertIn("owner boundary trigger `m/**` (L2) raised L0 -> L2: m/a", got["reasons"])


class LimitsTest(Base):
    def test_files_over_the_limit_stop_the_task_that_crosses_it(self):
        self.r.policy("limits:\n  max_files: 2\n")
        self.plan()
        self.assertEqual(self.implement("TASK-001")[0], 0)
        self.assertEqual(self.implement("TASK-002")[0], 0)
        self.refused(self.implement("TASK-003"), "max_files", "this change has 3 changed files",
                     "the limit is 2", "show this to the human")
        graph = json.loads((self.r.feature_dir() / ".internal" / "task-graph.json").read_text(encoding="utf-8"))
        self.assertEqual({t["id"]: t["status"] for t in graph["tasks"]}["TASK-003"], "implemented")

    def test_at_the_limit_is_allowed(self):
        self.r.policy("limits:\n  max_files: 3\n")
        self.plan()
        for tid in TASKS[:3]:
            self.assertEqual(self.implement(tid)[0], 0)

    def test_code_lines_count_added_and_removed_code_but_not_tests(self):
        self.r.policy("limits:\n  max_code_lines: 10\n")
        self.plan()
        self.assertEqual(self.implement("TASK-001", "tests/test_big.py", "t = 1\n" * 50)[0], 0)
        self.assertEqual(self.implement("TASK-002", "src/a.py", "x = 1\n" * 10)[0], 0)
        self.refused(self.implement("TASK-003", "src/b.py", "x = 1\n"), "max_code_lines", "11 changed code lines")

    def test_deleting_a_test_file_is_counted(self):
        r = self.r
        r.write("tests/test_old.py", "def test_a():\n    pass\n")
        r.commit("an old test")
        r.policy("limits:\n  max_deleted_test_files: 0\n")
        self.plan()
        (r.root / "tests" / "test_old.py").unlink()
        self.refused(self.implement("TASK-001", also=("tests/test_old.py",)), "max_deleted_test_files",
                     "1 deleted test files")

    def test_a_new_dependency_is_refused_when_none_is_allowed(self):
        self.r.policy("limits:\n  allow_new_dependencies: false\n")
        self.plan()
        self.refused(self.implement("TASK-001", "package.json", '{"dependencies": {"left-pad": "1"}}\n'),
                     "[policy]", "allow_new_dependencies", "left-pad")

    def test_dependencies_are_fine_when_the_limit_is_true(self):
        self.r.policy("limits:\n  allow_new_dependencies: true\n")
        self.plan()
        self.assertEqual(self.implement("TASK-001", "package.json", '{"dependencies": {"left-pad": "1"}}\n')[0], 0)

    def test_the_later_transitions_check_again(self):
        r = self.r
        self.plan()
        for tid in TASKS:
            self.assertEqual(self.implement(tid)[0], 0)
        r.policy("limits:\n  max_files: 2\n")
        self.refused(r.hr("transition", "verifying_tasks"), "executing -> verifying_tasks blocked", "[policy]",
                     "max_files", "4 changed files")
        r.policy("limits:\n  max_files: 4\n")
        self.assertEqual(r.hr("transition", "verifying_tasks")[0], 0)
        r.policy("limits:\n  max_files: 1\n")
        self.refused(r.hr("transition", "integrating"), "max_files")

    def test_a_policy_with_no_limits_measures_nothing(self):
        self.r.policy('deny_paths: ["vendor/**"]\n')
        self.plan()
        with mock.patch("runtime.size.totals", side_effect=AssertionError("measured")):
            self.assertEqual(self.implement("TASK-001")[0], 0)

    def test_a_change_that_cannot_be_measured_is_refused_when_limits_are_set(self):
        r = Repo(use_git=False)
        try:
            r.hr("init")
            r.policy("limits:\n  max_files: 5\n")
            r.hr("new", "Tidy")
            r.hr("classify", "--axes", L0_AXES)
            f = Workspace(r.root).resolve(None)
            problems = policy.boundary_problems(f, f.state())
            self.assertTrue(any("cannot be measured" in p for p in problems), problems)
        finally:
            r.cleanup()

    def test_the_list_shows_where_the_feature_stands(self):
        self.r.policy("limits:\n  max_files: 1\n")
        self.plan()
        self.implement("TASK-001")
        self.assertIn("inside the boundary", self.r.hr("policy")[1])
        self.refused(self.implement("TASK-002"), "max_files")
        self.assertIn("over the boundary", self.r.hr("policy")[1])


class DenyPathsTest(Base):
    def setUp(self):
        super().setUp()
        self.r.policy('deny_paths: ["infra/prod/**"]\n')

    def test_a_forbidden_path_in_the_diff_stops_the_task(self):
        self.plan()
        self.refused(self.implement("TASK-001", "infra/prod/db.tf", "x\n"), "deny_paths `infra/prod/**`",
                     "infra/prod/db.tf", "hr policy override")

    def test_a_forbidden_path_declared_up_front_stops_it_too(self):
        self.assertEqual(self.start("--paths", "infra/prod/db.tf")[0], 0)
        install_example_plan(self.r)
        self.assertEqual(self.r.hr("transition", "executing")[0], 0)
        self.r.hr("task", "TASK-001", "in_progress")
        self.r.hr("task", "TASK-001", "implemented")
        self.r.hr("verify", "--task", "TASK-001")
        self.refused(self.r.hr("task", "TASK-001", "verified"), "infra/prod/db.tf")

    def test_other_paths_are_fine(self):
        self.plan()
        self.assertEqual(self.implement("TASK-001", "infra/dev/db.tf", "x\n")[0], 0)

    def test_an_override_is_a_quoted_human_command_for_one_feature(self):
        r = self.r
        self.plan()
        self.refused(self.implement("TASK-001", "infra/prod/db.tf", "x\n"), "deny_paths")
        code, out = r.hr("policy", "override", "infra/prod/db.tf")
        self.assertEqual(code, 2, out)
        r.say("Yes, the prod database file may be changed for this feature")
        code, out = r.hr("policy", "override", "infra/prod/db.tf", "--quote", "prod database file may be changed")
        self.assertEqual(code, 0, out)
        rec = r.state()["policy_overrides"][0]
        self.assertEqual((rec["pattern"], rec["via"], rec["quote"]),
                         ("infra/prod/db.tf", "chat", "prod database file may be changed"))
        events = [json.loads(x) for x in (r.feature_dir() / ".internal" / "events.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertTrue(any(e["event"] == "policy_override" and e["actor"].startswith("human:") for e in events))
        self.assertEqual(r.hr("task", "TASK-001", "verified")[0], 0)
        self.assertEqual(policy.load(self.ws)["deny_paths"], ["infra/prod/**"], "the policy itself is unchanged")

    def test_an_override_covers_only_what_it_names_and_only_its_feature(self):
        r = self.r
        self.plan()
        r.write("infra/prod/other.tf", "x\n")
        r.commit("another forbidden file")
        r.hr("policy", "override", "infra/prod/db.tf", "--by", "owner")
        out = self.refused(self.implement("TASK-001", "infra/prod/db.tf", "x\n"), "deny_paths", "infra/prod/other.tf")
        self.assertNotIn("db.tf", out.split("hr policy override")[0])
        self.assertEqual(policy.overrides({}), [])
        self.assertEqual(len(policy.overrides(r.state())), 1)

    def test_the_override_is_refused_while_the_policy_is_tampered_with(self):
        self.plan()
        self.file.write_text('deny_paths: ["other/**"]\n', encoding="utf-8")
        self.refused(self.r.hr("policy", "override", "infra/prod/db.tf", "--by", "owner"), "[policy]")


class HookTest(unittest.TestCase):
    def test_the_hook_protects_the_files_and_the_commands(self):
        for cmd in (".human-rights/hr policy set max_files 5", ".human-rights/hr policy add deny_paths x/**",
                    ".human-rights/hr policy unset max_files", ".human-rights/hr policy remove paths a/**",
                    ".human-rights/hr policy override infra/**", ".human-rights/hr policy accept"):
            self.assertEqual(hook("Bash", command=cmd), "deny", cmd)
            self.assertEqual(hook("Bash", command=cmd + ' --quote "ok"'), "allow", cmd)
        self.assertEqual(hook("Bash", command=".human-rights/hr policy"), "allow")
        self.assertEqual(hook("Bash", command=".human-rights/hr -f FEAT-001 policy list"), "allow")
        for name in ("policy.yaml", "policy.seal"):
            self.assertEqual(hook("Write", file_path=f"/repo/.human-rights/{name}"), "deny")
            self.assertEqual(hook("Edit", file_path=f"C:\\repo\\.human-rights\\{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"echo x > .human-rights/{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"sed -i s/5/99/ .workflow/{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"cat .human-rights/{name}"), "allow")
        self.assertEqual(hook("Write", file_path="/repo/docs/policy.yaml"), "allow")


if __name__ == "__main__":
    unittest.main()
