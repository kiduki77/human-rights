import copy
import json
import unittest

from helpers import L0_AXES, L3_AXES, ONE, Repo, git, install_example_plan
from runtime import probe
from runtime.state.store import Workspace
from runtime.verification.plan_check import check_plan

from test_impact import load


def together(r, files, n, start=0):
    """n commits that each change every file in `files`."""
    for i in range(start, start + n):
        for f in files:
            r.write(f, f"v{i}\n")
        r.commit(f"change {','.join(files)} {i}")


def apart(r, f, n, start=0):
    for i in range(start, start + n):
        r.write(f, f"v{i}\n")
        r.commit(f"change {f} {i}")


def found(r, targets, **cfg):
    return probe.cochange(r.root, targets, {**probe.DEFAULTS, **cfg})


def paths(res):
    return [c["path"] for c in res["candidates"]]


class CochangeTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.cleanup()

    def test_files_committed_together_often_enough_are_candidates(self):
        together(self.r, ["src/a.py", "src/b.py"], 4)
        res = found(self.r, ["src/a.py"])
        self.assertEqual(paths(res), ["src/b.py"])
        self.assertEqual(res["candidates"][0]["count"], 4)
        self.assertEqual(res["candidates"][0]["rate"], 1.0)

    def test_fewer_than_three_commits_is_not_enough(self):
        together(self.r, ["src/a.py", "src/b.py"], 2)
        self.assertEqual(paths(found(self.r, ["src/a.py"])), [])
        self.assertEqual(paths(found(self.r, ["src/a.py"], min_cochanges=2)), ["src/b.py"])

    def test_a_rate_below_thirty_percent_is_not_enough(self):
        together(self.r, ["src/a.py", "src/b.py"], 3)
        apart(self.r, "src/a.py", 8)
        self.assertEqual(paths(found(self.r, ["src/a.py"])), [])
        self.assertEqual(paths(found(self.r, ["src/a.py"], min_rate=0.25)), ["src/b.py"])

    def test_the_lookback_is_a_number_of_commits(self):
        together(self.r, ["src/a.py", "src/b.py"], 4)
        apart(self.r, "src/c.py", 5)
        self.assertEqual(paths(found(self.r, ["src/a.py"], lookback_commits=5)), [])
        self.assertEqual(paths(found(self.r, ["src/a.py"], lookback_commits=9)), ["src/b.py"])

    def test_a_commit_that_touches_too_many_files_does_not_count(self):
        together(self.r, ["src/a.py", "src/b.py"], 2)
        for i in range(3):
            for k in range(6):
                self.r.write(f"src/bulk{k}.py", f"{i}\n")
            self.r.write("src/a.py", f"bulk{i}\n")
            self.r.write("src/b.py", f"bulk{i}\n")
            self.r.commit(f"format {i}")
        res = found(self.r, ["src/a.py"], max_files_per_commit=6)
        self.assertEqual(paths(res), [])
        self.assertEqual(res["history"]["bulk"], 3)
        self.assertIn("src/b.py", paths(found(self.r, ["src/a.py"], max_files_per_commit=50)))

    def test_a_pure_rename_does_not_count(self):
        together(self.r, ["src/a.py", "src/b.py"], 2)
        for i in range(3):
            git(self.r.root, "mv", "src/b.py", "src/c.py")
            self.r.commit(f"rename {i}")
            git(self.r.root, "mv", "src/c.py", "src/b.py")
            self.r.commit(f"rename back {i}")
        res = found(self.r, ["src/a.py"])
        self.assertEqual(paths(res), [])
        self.assertEqual(res["history"]["renames"], 6)

    def test_lockfiles_and_generated_files_are_left_out(self):
        together(self.r, ["src/a.py", "package-lock.json", "web/app.min.js", "dist/out.js", "x/Cargo.lock"], 4)
        self.assertEqual(paths(found(self.r, ["src/a.py"])), [])

    def test_extra_ignore_globs_are_configurable(self):
        together(self.r, ["src/a.py", "src/b.py", "docs/changelog.md"], 4)
        self.assertEqual(paths(found(self.r, ["src/a.py"])), ["docs/changelog.md", "src/b.py"])
        self.assertEqual(paths(found(self.r, ["src/a.py"], ignore=["docs/**"])), ["src/b.py"])
        self.assertEqual(paths(found(self.r, ["src/a.py"], ignore=["changelog.md"])), ["src/b.py"])

    def test_a_file_that_no_longer_exists_is_not_a_candidate(self):
        together(self.r, ["src/a.py", "src/b.py"], 4)
        git(self.r.root, "rm", "-q", "src/b.py")
        self.r.commit("remove b")
        self.assertEqual(paths(found(self.r, ["src/a.py"])), [])

    def test_a_folder_or_a_glob_is_a_target_and_its_own_files_are_not_candidates(self):
        together(self.r, ["src/ui/a.py", "src/ui/b.py", "src/api.py"], 4)
        for target in (["src/ui"], ["src/ui/**"], ["src/ui/"]):
            self.assertEqual(paths(found(self.r, target)), ["src/api.py"], target)

    def test_the_workspace_is_never_a_candidate(self):
        together(self.r, ["src/a.py", ".human-rights/notes.md"], 4)
        self.assertEqual(paths(found(self.r, ["src/a.py"])), [])

    def test_no_targets_and_no_history_find_nothing(self):
        together(self.r, ["src/a.py", "src/b.py"], 4)
        self.assertEqual(found(self.r, [])["candidates"], [])
        bare = Repo(use_git=False)
        try:
            self.assertEqual(found(bare, ["src/a.py"])["candidates"], [])
        finally:
            bare.cleanup()

    def test_candidates_come_with_the_strongest_first(self):
        together(self.r, ["src/a.py", "src/b.py", "src/c.py"], 4)
        together(self.r, ["src/a.py", "src/c.py"], 4, start=10)
        res = found(self.r, ["src/a.py"])
        self.assertEqual(paths(res), ["src/c.py", "src/b.py"])
        self.assertEqual([c["rate"] for c in res["candidates"]], [1.0, 0.5])


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")

    def tearDown(self):
        self.r.cleanup()

    def config(self, text):
        (self.r.root / ".human-rights" / "config.yaml").write_text("version: 1\n" + text, encoding="utf-8")
        return probe.settings(Workspace(self.r.root))

    def test_the_defaults(self):
        self.assertEqual(probe.settings(Workspace(self.r.root)), probe.DEFAULTS)
        self.assertEqual((probe.DEFAULTS["lookback_commits"], probe.DEFAULTS["min_cochanges"],
                          probe.DEFAULTS["min_rate"], probe.DEFAULTS["max_files_per_commit"]), (200, 3, 0.3, 50))

    def test_every_number_is_configurable(self):
        cfg = self.config("impact_probe:\n  lookback_commits: 50\n  min_cochanges: 2\n  min_rate: 0.5\n"
                          "  max_files_per_commit: 10\n  ignore: [\"docs/**\"]\n  sensitive: [\"ops/**\"]\n")
        self.assertEqual((cfg["lookback_commits"], cfg["min_cochanges"], cfg["min_rate"], cfg["max_files_per_commit"]),
                         (50, 2, 0.5, 10))
        self.assertEqual((cfg["ignore"], cfg["sensitive"]), (["docs/**"], ["ops/**"]))

    def test_a_value_that_makes_no_sense_falls_back(self):
        cfg = self.config("impact_probe:\n  lookback_commits: soon\n  min_cochanges: 0\n  min_rate: 3\n")
        self.assertEqual({k: cfg[k] for k in ("lookback_commits", "min_cochanges", "min_rate")},
                         {k: probe.DEFAULTS[k] for k in ("lookback_commits", "min_cochanges", "min_rate")})


class SensitiveTest(unittest.TestCase):
    def kinds(self, *paths, extra=()):
        return {s["path"]: s["kind"] for s in probe.sensitive(list(paths), list(extra))}

    def test_sensitive_paths_are_named_by_kind(self):
        got = self.kinds("src/auth/login.py", "config/.env.prod", "certs/server.pem", "src/billing/invoice.py",
                         "db/migrations/001.sql", "src/crypto/keys.py", "src/ui/panel.py", "docs/author.md")
        self.assertEqual(got, {"src/auth/login.py": "authentication", "config/.env.prod": "secrets",
                               "certs/server.pem": "secrets", "src/billing/invoice.py": "payment",
                               "db/migrations/001.sql": "migration", "src/crypto/keys.py": "cryptography"})

    def test_extra_globs_come_from_the_config(self):
        self.assertEqual(self.kinds("ops/deploy.sh", extra=["ops/**"]), {"ops/deploy.sh": "configured"})


class AnswerTest(unittest.TestCase):
    ITEMS = [{"kind": "cochange", "path": "src/ui/panel.py", "count": 5, "commits": 8, "rate": 0.625},
             {"kind": "invariant", "path": "src/auth/**", "invariant": "INV-001"}]

    def row(self, where, relation="change"):
        return {"where": where, "relation": relation}

    def test_a_row_about_the_file_a_folder_above_it_or_inside_the_glob_answers(self):
        for where in ("src/ui/panel.py", "src/ui", "./src/ui/panel.py", "src\\ui\\panel.py"):
            self.assertEqual(len(probe.unanswered(self.ITEMS[:1], [self.row(where)])), 0, where)
        for where in ("src/auth", "src/auth/session.py", "src/auth/**"):
            self.assertEqual(len(probe.unanswered(self.ITEMS[1:], [self.row(where)])), 0, where)

    def test_a_row_about_something_else_does_not(self):
        self.assertEqual(len(probe.unanswered(self.ITEMS, [self.row("src/ui/other.py"), self.row("src/authx")])), 2)
        self.assertEqual(len(probe.unanswered(self.ITEMS, None)), 2)

    def test_a_row_without_a_known_relation_does_not(self):
        self.assertEqual(len(probe.unanswered(self.ITEMS[:1], [self.row("src/ui/panel.py", "maybe")])), 1)
        self.assertEqual(len(probe.unanswered(self.ITEMS[:1], [self.row("src/ui/panel.py", "unrelated")])), 0)

    def test_the_message_names_the_numbers(self):
        msg = probe.problems(self.ITEMS, [])
        self.assertIn("5 of 8 commits (62%)", msg[0])
        self.assertIn("invariant INV-001", msg[1])
        self.assertIn("change, check or unrelated", msg[0])


class PlanCheckTest(unittest.TestCase):
    def setUp(self):
        self.req, self.graph, self.plan = load()

    def hard(self, req, probed, mode="L3"):
        return check_plan(req, self.graph, self.plan, mode, None, probed)["hard_fail"]

    def test_an_unanswered_candidate_fails_at_l2_and_l3(self):
        probed = [{"kind": "cochange", "path": "src/ui/panel.py", "count": 5, "commits": 8, "rate": 0.625}]
        for mode in ("L2", "L3"):
            self.assertTrue(any("src/ui/panel.py" in h for h in self.hard(self.req, probed, mode)), mode)

    def test_a_row_for_it_passes(self):
        probed = [{"kind": "cochange", "path": "src/ui/panel.py", "count": 5, "commits": 8, "rate": 0.625}]
        req = copy.deepcopy(self.req)
        req["impact"]["consumers"].append({"id": "IMP-900", "where": "src/ui/panel.py", "relation": "unrelated",
                                           "reason": "shows nothing about the target", "evidence": "src/ui/panel.py:1-9"})
        self.assertEqual(self.hard(req, probed), [])

    def test_a_row_for_it_without_a_reason_still_fails(self):
        probed = [{"kind": "cochange", "path": "src/ui/panel.py", "count": 5, "commits": 8, "rate": 0.625}]
        req = copy.deepcopy(self.req)
        req["impact"]["consumers"].append({"id": "IMP-900", "where": "src/ui/panel.py", "relation": "unrelated",
                                           "evidence": "src/ui/panel.py:1-9"})
        self.assertTrue(any("IMP-900" in h and "why it is not affected" in h for h in self.hard(req, probed)))

    def test_nothing_probed_changes_nothing(self):
        self.assertEqual(self.hard(self.req, None), [])
        self.assertEqual(self.hard(self.req, []), [])

    def test_below_l2_nothing_is_required(self):
        probed = [{"kind": "cochange", "path": "src/ui/panel.py", "count": 5, "commits": 8, "rate": 0.625}]
        self.assertFalse(any("panel.py" in h for h in self.hard(self.req, probed, "L1")))


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")

    def tearDown(self):
        self.r.cleanup()

    def state(self):
        return self.r.state()

    def events(self, kind):
        return [e for e in Workspace(self.r.root).resolve(None).events() if e["event"] == kind]


class ClassifyProbeTest(Base):
    def test_the_probe_lists_what_the_runtime_finds_and_does_not_classify(self):
        r = self.r
        together(r, ["src/a.py", "src/b.py"], 4)
        r.hr("new", "Rename the field")
        code, out = r.hr("classify", "--probe", "--paths", "src/a.py")
        self.assertEqual(code, 0, out)
        self.assertIn("src/b.py", out)
        self.assertIn("4 of 4 commits (100%)", out)
        self.assertIn("needs a row in `impact.consumers`", out)
        st = self.state()
        self.assertIsNone(st["routing"])
        self.assertEqual([c["path"] for c in st["impact_scan"]["cochange"]], ["src/b.py"])
        self.assertEqual(self.events("impact_scanned")[0]["cochange"], ["src/b.py"])
        self.assertEqual(self.events("classified"), [])

    def test_it_needs_no_axes_and_refuses_them(self):
        self.r.hr("new", "x")
        code, out = self.r.hr("classify", "--axes", L0_AXES, "--probe", "--paths", "src/a.py")
        self.assertEqual(code, 2, out)
        self.assertIn("does not classify", out)
        code, out = self.r.hr("classify", "--paths", "src/a.py")
        self.assertEqual(code, 2, out)
        self.assertIn("--axes is required", out)

    def test_the_probe_reports_policy_invariants_and_sensitive_paths(self):
        r = self.r
        r.floor('"src/auth/**": L3\n')
        r.hr("intent", "promote", "invariants", "--text", "Sessions expire after 30 minutes",
             "--paths", "src/auth/**,src/ui/session_panel.py", "--by", "owner")
        r.hr("new", "Change login")
        code, out = r.hr("classify", "--probe", "--paths", "src/auth/login.py")
        self.assertEqual(code, 0, out)
        self.assertIn("policy: `src/auth/**` (floor) -> L3", out)
        self.assertIn("INV-001: Sessions expire after 30 minutes", out)
        self.assertIn("also on `src/ui/session_panel.py`", out)
        self.assertIn("sensitive (authentication): src/auth/login.py", out)
        scan = self.state()["impact_scan"]
        self.assertEqual([i["path"] for i in probe.items(scan)], ["src/ui/session_panel.py"])

    def test_an_invariant_with_no_other_surface_requires_nothing(self):
        r = self.r
        r.hr("intent", "promote", "invariants", "--text", "Sessions expire", "--paths", "src/auth/**", "--by", "owner")
        r.hr("new", "Change login")
        code, out = r.hr("classify", "--probe", "--paths", "src/auth/login.py")
        self.assertEqual(code, 0, out)
        self.assertIn("no other surface", out)
        self.assertEqual(probe.items(self.state()["impact_scan"]), [])

    def test_the_probe_does_not_move_the_mode(self):
        r = self.r
        together(r, ["src/a.py", "src/b.py"], 4)
        r.hr("new", "Rename the field")
        r.hr("classify", "--axes", L0_AXES, "--paths", "src/a.py")
        before = self.state()["mode"]
        r.hr("classify", "--probe", "--paths", "src/a.py")
        self.assertEqual(self.state()["mode"], before)


class ImpactScanTest(Base):
    def planned(self, paths="src/a.py", scan=False):
        r = self.r
        together(r, ["src/a.py", "src/b.py"], 4)
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command", "--paths", paths)
        install_example_plan(r)
        r.hr("transition", "planning")
        if scan:
            self.assertEqual(r.hr("impact", "--scan")[0], 0)

    def add_row(self, where, relation="unrelated"):
        path = self.r.feature_dir() / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["impact"]["consumers"].append({"id": "IMP-900", "where": where, "relation": relation,
                                           "reason": "does not show the target", "evidence": f"{where}:1-9"})
        path.write_text(json.dumps(req), encoding="utf-8")

    def test_scan_records_the_candidates_for_the_paths_of_the_feature(self):
        self.planned()
        code, out = self.r.hr("impact", "--scan")
        self.assertEqual(code, 0, out)
        self.assertIn("src/b.py", out)
        scan = self.state()["impact_scan"]
        self.assertEqual(scan["declared"], ["src/a.py"])
        self.assertEqual([c["path"] for c in scan["cochange"]], ["src/b.py"])

    def test_the_plan_check_names_what_the_table_leaves_out(self):
        self.planned(scan=True)
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("src/b.py", out)
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3, out)
        self.assertIn("src/b.py", out)
        self.add_row("src/b.py")
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 0, out)

    def test_without_a_recorded_scan_the_plan_check_looks_for_itself(self):
        self.planned()
        self.assertNotIn("impact_scan", self.state())
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("src/b.py", out)

    def test_a_scan_made_for_other_paths_is_not_used(self):
        self.planned(scan=True)
        self.r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command", "--paths", "src/c.py")
        code, out = self.r.hr("plan-check")
        self.assertNotIn("src/b.py", out)

    def test_nothing_is_required_when_no_path_is_known(self):
        self.planned(paths="")
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 0, out)

    def test_the_second_search_is_refused_while_a_candidate_is_unanswered(self):
        self.planned()
        code, out = self.r.hr("impact", "--recheck", "--searched", "target_system")
        self.assertEqual(code, 3, out)
        self.assertIn("not recorded", out)
        self.assertIn("src/b.py", out)
        self.assertNotIn("impact_recheck", self.state())
        self.assertIn("impact_scan", self.state())
        self.add_row("src/b.py")
        code, out = self.r.hr("impact", "--recheck", "--searched", "target_system")
        self.assertEqual(code, 0, out)
        self.assertIn("impact_recheck", self.state())

    def test_a_candidate_that_shows_up_after_the_plan_is_caught_at_the_recheck(self):
        r = self.r
        together(r, ["src/a.py", "src/b.py"], 2)
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command", "--paths", "src/a.py")
        install_example_plan(r)
        r.hr("transition", "planning")
        self.assertEqual(r.hr("plan-check")[0], 0)
        (r.root / ".human-rights" / "config.yaml").write_text(
            "version: 1\nimpact_probe:\n  min_cochanges: 2\n", encoding="utf-8")
        code, out = r.hr("impact", "--recheck", "--searched", "target_system")
        self.assertEqual(code, 3, out)
        self.assertIn("src/b.py", out)

    def test_below_l2_the_recheck_asks_for_nothing_more(self):
        r = self.r
        together(r, ["src/a.py", "src/b.py"], 4)
        r.hr("new", "Number the pins")
        r.hr("classify", "--axes", L0_AXES, "--paths", "src/a.py")
        code, out = r.hr("impact", "--recheck", "--searched", "pin")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["impact_scan"]["cochange"][0]["path"], "src/b.py")

    def test_scan_and_recheck_are_two_commands(self):
        self.planned()
        code, out = self.r.hr("impact", "--scan", "--recheck", "--searched", "x")
        self.assertEqual(code, 2, out)

    def test_the_design_shows_what_the_runtime_found(self):
        self.planned(scan=True)
        self.add_row("src/b.py")
        self.r.hr("render")
        design = (self.r.feature_dir() / "design.md").read_text(encoding="utf-8")
        self.assertIn("Found by the runtime without a model", design)
        self.assertIn("`src/b.py` (changed together in 4 of 4 commits)", design)

    def test_the_design_is_shown_in_korean_too(self):
        self.planned(scan=True)
        (self.r.root / ".human-rights" / "config.yaml").write_text("version: 1\ndocs:\n  language: ko\n", encoding="utf-8")
        self.r.hr("render")
        design = (self.r.feature_dir() / "design.md").read_text(encoding="utf-8")
        self.assertIn("모델 없이 런타임이 찾은 것", design)
        self.assertIn("`src/b.py` (최근 4개 커밋 중 4개에서 함께 변경)", design)

    def test_a_linked_invariant_surface_is_required_too(self):
        r = self.r
        r.hr("intent", "promote", "invariants", "--text", "One target per command",
             "--paths", "src/a.py,src/ui/selector.py", "--by", "owner")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command", "--paths", "src/a.py")
        install_example_plan(r)
        r.hr("transition", "planning")
        code, out = r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("src/ui/selector.py, linked by invariant INV-001", out.replace("`", ""))
        self.add_row("src/ui")
        # the invariant also needs a test or a waiver (intent drift); waive it so only the probe is checked here
        path = r.feature_dir() / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["intent_waivers"] = [{"id": "INV-001", "reason": "covered by the selector tests of another feature"}]
        path.write_text(json.dumps(req), encoding="utf-8")
        code, out = r.hr("plan-check")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
