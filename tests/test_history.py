import datetime
import json
import unittest
from unittest import mock

from helpers import L0_AXES, ONE, Repo
from runtime import history, metrics
from runtime.config import DEFAULTS
from runtime.routing.router import route
from runtime.state.store import Feature, Workspace

AXES = ("ambiguity", "scope", "architecture", "risk", "verification", "dependency")
DONE = {"from": "verifying_tasks", "to": "completed", "reason": "done", "actor": "agent"}
REWORK = {"from": "verifying_tasks", "to": "rework_required", "reason": "redo", "actor": "agent"}


def axes(**scores):
    return {k: {"score": scores.get(k, 0), "basis": "test", "confirmed": True, "confidence": "high"} for k in AXES}


def axes_json(**scores):
    return json.dumps(axes(**scores))


def evidence(module="src/auth", completed=6, defects=1, mismatches=0, rework=0, triggers=("incidents",)):
    return {"module": module, "completed": completed, "escaped_defects": defects, "intent_mismatches": mismatches,
            "rework_rounds": rework, "triggers": list(triggers)}


def past(triggered=(), ignored=()):
    return {"modules": [e["module"] for e in (*triggered, *ignored)], "settings": dict(history.DEFAULTS),
            "triggered": list(triggered), "ignored": list(ignored)}


class ModuleTest(unittest.TestCase):
    def test_module_is_the_top_level_directory(self):
        self.assertEqual(history.module_of("docs/a/b.md"), "docs")
        self.assertEqual(history.module_of("services/billing/api.py"), "services")

    def test_a_common_source_root_adds_the_second_segment(self):
        for root in ("src", "lib", "app", "packages"):
            self.assertEqual(history.module_of(f"{root}/auth/login.py"), f"{root}/auth")
            self.assertEqual(history.module_of(f"{root}/auth/deep/er/x.py"), f"{root}/auth")

    def test_a_file_directly_under_a_source_root_is_the_root(self):
        self.assertEqual(history.module_of("src/app.py"), "src")

    def test_top_level_files_and_the_workspace_have_no_module(self):
        self.assertIsNone(history.module_of("README.md"))
        self.assertIsNone(history.module_of(".human-rights/floor.yaml"))
        self.assertIsNone(history.module_of(""))

    def test_separators_are_normalised(self):
        self.assertEqual(history.module_of("src\\auth\\login.py"), "src/auth")
        self.assertEqual(history.module_of("./src/auth/login.py"), "src/auth")


class RouteTest(unittest.TestCase):
    def test_no_history_changes_nothing(self):
        r = route(axes(risk=1), [], DEFAULTS)
        self.assertEqual((r["effective_scores"]["risk"], r["mode"], r["history"]), (1, "L1", None))

    def test_a_triggered_module_adds_one_to_risk_and_says_why_with_the_numbers(self):
        r = route(axes(risk=1), [], DEFAULTS, history=past([evidence(defects=2, mismatches=1, rework=3)]))
        self.assertEqual((r["effective_scores"]["risk"], r["mode"]), (2, "L2"))
        self.assertEqual(r["axes"]["risk"]["score"], 1)
        self.assertEqual({k: r["history"][k] for k in ("risk_before", "risk_after", "bump")},
                         {"risk_before": 1, "risk_after": 2, "bump": 1})
        text = "\n".join(r["reasons"])
        self.assertIn("risk raised 1 -> 2", text)
        self.assertIn("`src/auth`: 2 escaped defects, 1 intent mismatches, 3 rework rounds in the last 90 days", text)
        self.assertIn("6 completed features", text)
        self.assertTrue(any(g["gate"] == "design" for g in r["gates"]))

    def test_the_bump_can_move_l2_to_l3(self):
        self.assertEqual(route(axes(risk=2), [], DEFAULTS, history=past([evidence()]))["mode"], "L3")

    def test_several_modules_still_add_only_one(self):
        r = route(axes(risk=0), [], DEFAULTS, history=past([evidence("src/auth"), evidence("src/pay"), evidence("db")]))
        self.assertEqual(r["effective_scores"]["risk"], 1)
        self.assertEqual(sum("history of `" in x for x in r["reasons"]), 3)

    def test_risk_never_goes_above_three_and_the_reason_says_so(self):
        r = route(axes(risk=3), [], DEFAULTS, history=past([evidence()]))
        self.assertEqual((r["effective_scores"]["risk"], r["history"]["bump"]), (3, 0))
        self.assertIn("risk is already 3: no change", "\n".join(r["reasons"]))

    def test_it_stacks_on_the_unconfirmed_low_confidence_bump_up_to_three_only(self):
        a = axes()
        a["risk"] = {"score": 2, "basis": "guess", "confirmed": False, "confidence": "low"}
        self.assertEqual(route(a, [], DEFAULTS, history=past([evidence()]))["effective_scores"]["risk"], 3)

    def test_a_module_with_too_few_features_is_reported_and_not_used(self):
        r = route(axes(risk=1), [], DEFAULTS, history=past(ignored=[evidence(completed=3)]))
        self.assertEqual((r["effective_scores"]["risk"], r["mode"], r["history"]["bump"]), (1, "L1", 0))
        self.assertIn("history of `src/auth` not used", "\n".join(r["reasons"]))
        self.assertIn("only 3 completed features touched it (needs 5)", "\n".join(r["reasons"]))

    def test_other_scores_are_never_changed(self):
        r = route(axes(scope=1, risk=1), [], DEFAULTS, history=past([evidence()]))
        self.assertEqual({k: v for k, v in r["effective_scores"].items() if k != "risk"},
                         {k: (1 if k == "scope" else 0) for k in AXES if k != "risk"})

    def test_korean_reasons(self):
        r = route(axes(risk=1), [], DEFAULTS, history=past([evidence()]), lang="ko")
        self.assertIn("위험이 1 -> 2", "\n".join(r["reasons"]))


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")
        self.ws = Workspace(self.r.root)
        self.n = 0

    def tearDown(self):
        self.r.cleanup()

    def config(self, text):
        self.r.write(".human-rights/config.yaml", "version: 1\n" + text)

    def past_feature(self, paths=("src/auth/login.py",), done=True, defects=0, mismatches=0, rework=0, failures=0):
        code, out = self.r.hr("new", "earlier change")
        self.assertEqual(code, 0, out)
        fid = out.split()[0]
        f = Feature(self.ws, fid)
        st = f.state()
        st["routing"] = {"declared_paths": list(paths)}
        if done:
            st["state"] = "completed"
        f.save_state(st)
        for _ in range(rework):
            f.emit("state_changed", **REWORK)
        for _ in range(failures):
            f.emit("failure_recorded", retry_count=1)
        if done:
            f.emit("state_changed", **DONE)
            f.emit(history.PATHS_EVENT, paths=list(paths))
        for kind, n in (("escaped_defect", defects), ("intent_mismatch", mismatches)):
            if n:
                f.emit("metric_recorded", kind=kind, value=n, note="", visible_at_approval="no")
        return fid

    def history_of(self, fid):
        return self.r.state(fid)["routing"]["history"]

    def classify(self, fid=None, paths="src/auth/new.py", **scores):
        code, out = self.r.hr("new", "target change")
        self.assertEqual(code, 0, out)
        fid = out.split()[0]
        code, out = self.r.hr("classify", "--axes", axes_json(**scores), "--paths", paths, *ONE)
        self.assertEqual(code, 0, out)
        return fid, out


class ClassifyTest(Base):
    def test_an_escaped_defect_in_a_module_with_enough_features_raises_risk_and_shows_it(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, out = self.classify(risk=1)
        self.assertIn("risk raised 1 -> 2", out)
        self.assertIn("history of `src/auth`: 1 escaped defects, 0 intent mismatches, 0 rework rounds in the last 90 days", out)
        self.assertIn("5 completed features touched it", out)
        st = self.r.state(fid)
        self.assertEqual((st["mode"], st["routing"]["effective_scores"]["risk"]), ("L2", 2))
        self.assertEqual(st["routing"]["axes"]["risk"]["score"], 1)
        self.assertEqual(self.history_of(fid)["bump"], 1)
        self.assertTrue(st["required_gates"]["design"])
        self.assertTrue(any("raised 1 -> 2" in x for x in st["routing"]["reasons"]))
        classified = [e for e in Feature(self.ws, fid).events() if e["event"] == "classified"][-1]
        self.assertEqual(classified["history"]["bump"], 1)

    def test_an_intent_mismatch_counts_too_whatever_its_visibility(self):
        for i in range(5):
            self.past_feature(mismatches=1 if i == 0 else 0)
        fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 1)
        self.assertIn("1 intent mismatches", out)

    def test_four_completed_features_are_not_enough(self):
        for i in range(4):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, out = self.classify(risk=1)
        self.assertEqual((self.r.state(fid)["mode"], self.history_of(fid)["bump"]), ("L1", 0))
        self.assertIn("history of `src/auth` not used", out)
        self.assertIn("only 4 completed features touched it (needs 5)", out)

    def test_features_that_are_not_completed_do_not_count_toward_the_sample(self):
        for i in range(4):
            self.past_feature(defects=1 if i == 0 else 0)
        self.past_feature(done=False)
        fid, _ = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 0)

    def test_a_module_with_no_trouble_changes_nothing_and_prints_nothing(self):
        for _ in range(6):
            self.past_feature()
        fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 0)
        self.assertNotIn("history of", out)

    def test_only_features_that_touched_the_module_count(self):
        for i in range(5):
            self.past_feature(paths=("src/billing/x.py",), defects=1 if i == 0 else 0)
        fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 0)
        self.assertNotIn("history of", out)
        fid2, out2 = self.classify(paths="src/billing/y.py", risk=1)
        self.assertEqual(self.history_of(fid2)["bump"], 1)

    def test_repeated_rework_raises_risk_at_the_threshold(self):
        for i in range(5):
            self.past_feature(rework=2 if i == 0 else (1 if i == 1 else 0))
        fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 1)
        self.assertIn("3 rework rounds", out)
        self.assertEqual(self.history_of(fid)["triggered"][0]["triggers"], ["rework"])

    def test_two_rework_rounds_are_below_the_default_threshold(self):
        for i in range(5):
            self.past_feature(rework=2 if i == 0 else 0)
        fid, _ = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 0)

    def test_old_incidents_and_rework_stop_counting_after_the_window(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0, rework=3 if i == 1 else 0)
        later = metrics._now() + datetime.timedelta(days=91)
        with mock.patch("runtime.metrics._now", return_value=later):
            fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["bump"], 0)
        self.assertNotIn("history of", out)
        inside = metrics._now() + datetime.timedelta(days=80)
        with mock.patch("runtime.metrics._now", return_value=inside):
            fid2, _ = self.classify(risk=1)
        self.assertEqual(self.history_of(fid2)["bump"], 1)

    def test_thresholds_and_window_are_configurable(self):
        self.config("routing_history:\n  min_features: 2\n  window_days: 30\n  incidents: 2\n  rework_rounds: 1\n")
        self.past_feature(defects=1)
        self.past_feature(rework=1)
        fid, out = self.classify(risk=1)
        self.assertEqual(self.history_of(fid)["triggered"][0]["triggers"], ["rework"])
        self.assertIn("in the last 30 days", out)
        self.assertIn("at 2 escaped defects or intent mismatches, or 1 rework rounds", out)

    def test_a_bad_setting_falls_back_to_the_default(self):
        self.config("routing_history:\n  min_features: soon\n  window_days: 0\n")
        self.assertEqual(history.settings(self.ws)["min_features"], 5)
        self.assertEqual(history.settings(self.ws)["window_days"], 90)

    def test_risk_already_three_is_not_raised_further(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, out = self.classify(risk=3)
        h = self.history_of(fid)
        self.assertEqual((h["bump"], self.r.state(fid)["routing"]["effective_scores"]["risk"]), (0, 3))
        self.assertIn("risk is already 3", out)

    def test_reclassifying_does_not_add_a_second_bump(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, _ = self.classify(risk=1)
        code, out = self.r.hr("classify", "--axes", axes_json(risk=1), "--paths", "src/auth/new.py", *ONE)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.r.state(fid)["routing"]["effective_scores"]["risk"], 2)

    def test_the_feature_being_classified_does_not_count_itself(self):
        self.config("routing_history:\n  min_features: 1\n")
        fid, _ = self.classify(risk=1)
        f = Feature(self.ws, fid)
        f.emit("metric_recorded", kind="escaped_defect", value=1, note="", visible_at_approval="no")
        code, out = self.r.hr("classify", "--axes", axes_json(risk=1), "--paths", "src/auth/new.py", *ONE)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.history_of(fid)["bump"], 0)

    def test_there_is_no_way_to_skip_it_from_the_command_line(self):
        for flag in ("--no-history", "--skip-history", "--history", "--ignore-history"):
            with self.assertRaises(SystemExit):
                self.r.hr("classify", "--axes", axes_json(), flag)

    def test_a_pure_l0_change_in_a_troubled_module_is_no_longer_ungated(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, _ = self.classify()
        st = self.r.state(fid)
        self.assertEqual((st["mode"], st["routing"]["effective_scores"]["risk"]), ("L1", 1))

    def test_korean_output_follows_docs_language(self):
        self.config("docs:\n  language: ko\n")
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        _, out = self.classify(risk=1)
        self.assertIn("위험이 1 -> 2", out)

    def test_old_features_without_recorded_paths_use_the_declared_paths(self):
        f = Feature(self.ws, self.past_feature(done=True))
        events = [e for e in f.events() if e["event"] != history.PATHS_EVENT]
        f.events_path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        facts = [x for x in history.collect(self.ws) if x["id"] == f.id][0]
        self.assertEqual(facts["modules"], ["src/auth"])


class GuardTest(Base):
    def start_l1(self, paths):
        code, out = self.r.hr("new", "target change")
        fid = out.split()[0]
        args = ["classify", "--axes", axes_json(scope=1)] + (["--paths", paths] if paths else [])
        self.assertEqual(self.r.hr(*args)[0], 0)
        return fid

    def test_history_that_appeared_after_classification_blocks_the_next_transition(self):
        for _ in range(5):
            old = self.past_feature()
        fid = self.start_l1("src/auth/new.py")
        Feature(self.ws, old).emit("metric_recorded", kind="escaped_defect", value=1, note="", visible_at_approval="no")
        code, out = self.r.hr("transition", "executing", "-f", fid)
        self.assertEqual(code, 3, out)
        self.assertIn("[history]", out)
        self.assertIn("`src/auth`", out)
        self.assertEqual(self.r.hr("classify", "--axes", axes_json(scope=1), "--paths", "src/auth/new.py")[0], 0)
        self.assertEqual(self.r.hr("transition", "executing", "-f", fid)[0], 0)

    def test_not_declaring_the_paths_does_not_avoid_it_once_the_files_exist(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid = self.start_l1(None)
        self.assertEqual(self.history_of(fid)["bump"], 0)
        self.r.write("src/auth/new.py", "x = 1\n")
        code, out = self.r.hr("transition", "executing", "-f", fid)
        self.assertEqual(code, 3, out)
        self.assertIn("[history]", out)

    def test_nothing_is_blocked_when_the_classification_already_applied_it(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid = self.start_l1("src/auth/new.py")
        self.assertEqual(self.history_of(fid)["bump"], 1)
        self.assertIsNone(history.problem(Feature(self.ws, fid), self.r.state(fid)))


class CompletionTest(Base):
    def test_completing_a_feature_records_the_paths_it_touched(self):
        r = self.r
        code, out = r.hr("new", "tweak")
        fid = out.split()[0]
        self.assertEqual(r.hr("classify", "--axes", L0_AXES, "--paths", "src/login/card.css")[0], 0)
        self.assertEqual(r.hr("transition", "executing")[0], 0)
        r.write("src/login/card.css", ".card {}\n")
        self.assertEqual(r.hr("verify", "--adhoc", 'python -c "pass"', "--title", "lint")[0], 0)
        self.assertEqual(r.hr("transition", "verifying_tasks")[0], 0)
        code, out = r.hr("transition", "completed")
        self.assertEqual(code, 0, out)
        events = [e for e in Feature(self.ws, fid).events() if e["event"] == history.PATHS_EVENT]
        self.assertEqual(len(events), 1)
        self.assertIn("src/login/card.css", events[0]["paths"])
        facts = [x for x in history.collect(self.ws) if x["id"] == fid][0]
        self.assertTrue(facts["completed"])
        self.assertIn("src/login", facts["modules"])


class ByPathTest(Base):
    def test_report_has_every_count_and_says_which_incidents_it_counts(self):
        for i in range(5):
            self.past_feature(defects=2 if i == 0 else 0, mismatches=1 if i == 1 else 0, rework=1 if i == 2 else 0,
                              failures=1 if i == 3 else 0)
        self.past_feature(paths=("docs/a.md",))
        code, out = self.r.hr("metrics", "--by-path")
        self.assertEqual(code, 0, out)
        self.assertIn("whether or not it was visible at approval", out)
        self.assertIn("src/auth: 5 features (5 completed)", out)
        self.assertIn("rework rounds 1 (1 recent), failures 1, escaped defects 2 (2 recent), intent mismatches 1 (1 recent)", out)
        self.assertIn("-> raises risk by 1", out)
        self.assertIn("docs: 1 features (1 completed)", out)
        self.assertNotIn("docs: 1 features (1 completed), rework rate None, rework rounds 0 (0 recent), failures 0, "
                         "escaped defects 0 (0 recent), intent mismatches 0 (0 recent) ->", out)

    def test_old_incidents_show_in_the_totals_but_not_as_recent(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        later = metrics._now() + datetime.timedelta(days=200)
        with mock.patch("runtime.metrics._now", return_value=later):
            code, out = self.r.hr("metrics", "--by-path")
        self.assertIn("escaped defects 1 (0 recent)", out)
        self.assertNotIn("-> raises risk", out)

    def test_a_module_with_too_few_features_is_marked(self):
        for i in range(2):
            self.past_feature(defects=1 if i == 0 else 0)
        _, out = self.r.hr("metrics", "--by-path")
        self.assertIn("too few completed features to affect routing", out)

    def test_json_output(self):
        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        code, out = self.r.hr("metrics", "--by-path", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        row = data["modules"][0]
        self.assertEqual((row["module"], row["completed"], row["escaped_defects_recent"], row["raises_risk"]),
                         ("src/auth", 5, 1, True))
        self.assertEqual(data["settings"]["min_features"], 5)

    def test_no_features_prints_a_line(self):
        code, out = self.r.hr("metrics", "--by-path")
        self.assertEqual(code, 0, out)
        self.assertIn("no feature has touched a module yet", out)

    def clean(self, n, coverage=0.9, **kw):
        for _ in range(n):
            self.past_feature(**kw)
        return mock.patch("runtime.history.metrics.feature_metrics",
                          return_value={"rework_rate": 0.0, "verification_coverage": coverage})

    def test_a_long_clean_streak_with_high_coverage_suggests_relaxing_in_text_only(self):
        with self.clean(10):
            code, out = self.r.hr("metrics", "--by-path")
        self.assertIn("suggestions for the owner", out)
        self.assertIn("src/auth: the last 10 completed features were clean", out)
        self.assertIn("verification coverage 0.9 on average", out)
        self.assertNotIn("-> raises risk", out)
        self.assertFalse((self.r.root / ".human-rights" / "floor.yaml").exists())

    def test_a_short_streak_low_coverage_or_a_recent_incident_gives_no_suggestion(self):
        with self.clean(9):
            self.assertNotIn("suggestions", self.r.hr("metrics", "--by-path")[1])
        with self.clean(1, coverage=0.5):
            self.assertNotIn("suggestions", self.r.hr("metrics", "--by-path")[1])
        with self.clean(1, defects=1):
            self.assertNotIn("suggestions", self.r.hr("metrics", "--by-path")[1])

    def test_the_suggestion_never_changes_routing(self):
        with self.clean(10):
            fid, out = self.classify(risk=1)
        self.assertEqual((self.r.state(fid)["mode"], self.history_of(fid)["bump"]), ("L1", 0))
        self.assertNotIn("relax", out)


class SchemaTest(Base):
    def test_state_with_history_matches_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from runtime.schema_check import SCHEMAS_DIR

        for i in range(5):
            self.past_feature(defects=1 if i == 0 else 0)
        fid, _ = self.classify(risk=1)
        schema = json.loads((SCHEMAS_DIR / "state.schema.json").read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(self.r.state(fid)))
        self.assertEqual([e.message for e in errors], [])
        self.assertEqual(self.history_of(fid)["triggered"][0]["module"], "src/auth")


if __name__ == "__main__":
    unittest.main()
