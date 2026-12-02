import copy
import json
import unittest

from helpers import EXAMPLE, L3_AXES, ONE, Repo, install_example_plan, SetUpOnce
from runtime import drift, intent, metrics, view
from runtime.state.store import Feature, Workspace
from runtime.verification.plan_check import intent_conflict_problems, intent_coverage_problems

LINK = ("invariants", "--text", "A vehicle keeps its own link session", "--paths", "src/link/**",
        "--concept", "session", "--checks", "tests/unit/test_registry.py::test_own_session")
CMD = ("decisions", "--text", "Commands go through the router", "--concept", "router,command routing")


def example():
    d = EXAMPLE / ".internal"
    return tuple(json.loads((d / n).read_text(encoding="utf-8")) for n in ("requirements.json", "task-graph.json", "test-plan.json"))


class Base(SetUpOnce, unittest.TestCase):
    """A repository whose owner recorded one invariant and one decision, and a feature at L3 with the example plan."""
    PATHS = ("--paths", "src/link/registry.py")

    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        self.promote(*LINK)
        self.promote(*CMD)
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, *self.PATHS)
        self.fdir = install_example_plan(r)
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def promote(self, *args):
        code, out = self.r.hr("intent", "promote", *args, "--by", "owner")
        self.assertEqual(code, 0, out)

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def edit(self, name, fn):
        path = self.fdir / ".internal" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        fn(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def cover(self, tid="TEST-010", ids=("INV-001",)):
        def go(plan):
            next(t for t in plan["tests"] if t["id"] == tid)["covers_intent"] = list(ids)
        self.edit("test-plan.json", go)

    def hard(self):
        return drift.plan_problems(self.feature())[0]

    def plan_check(self):
        return self.r.hr("plan-check")


class MatchTest(Base):
    def test_an_invariant_is_linked_by_a_declared_or_task_path_or_by_a_concept(self):
        self.assertEqual([m["id"] for m in drift.context(self.feature())["matched"]], ["INV-001"])
        ctx = drift.context(self.feature())
        self.assertEqual(ctx["matched"][0]["why"], "path src/link/registry.py")
        self.assertIn("src/link/session.py", ctx["paths"])

    def test_a_concept_the_feature_names_links_it_without_a_path(self):
        self.r.hr("classify", "--axes", L3_AXES, *ONE, "--paths", "src/ui/card.py", "--concept", "Session handling",
                  "--searched", "session")
        # the task paths of the example plan reach src/link, so take them away to see the concept alone
        self.edit("task-graph.json", lambda g: [t["scope"].update(paths=["src/ui/x.py"]) for t in g["tasks"]])
        ctx = drift.context(self.feature())
        self.assertEqual([(m["id"], m["why"]) for m in ctx["matched"]], [("INV-001", "concept session")])

    def test_a_feature_elsewhere_matches_nothing(self):
        self.edit("task-graph.json", lambda g: [t["scope"].update(paths=["src/ui/x.py"]) for t in g["tasks"]])
        self.r.hr("classify", "--axes", L3_AXES, *ONE, "--paths", "src/ui/card.py")
        self.assertEqual(drift.context(self.feature())["matched"], [])
        self.assertEqual(self.hard(), [])


class CoverageTest(Base):
    def test_a_matched_invariant_with_no_test_blocks_the_plan(self):
        hard = self.hard()
        self.assertEqual(len([h for h in hard if "INV-001" in h and "no test covers it" in h]), 1, hard)
        code, out = self.plan_check()
        self.assertEqual(code, 3, out)
        self.assertIn("global invariant INV-001", out)

    def test_naming_it_in_covers_intent_of_a_real_test_clears_it(self):
        self.cover()
        self.assertEqual(self.hard(), [])
        self.assertEqual(self.plan_check()[0], 0)

    def test_a_static_test_or_an_unknown_id_does_not_clear_it(self):
        def static(plan):
            plan["tests"][0]["type"] = "static"
            plan["tests"][0]["covers_intent"] = ["INV-001"]
        self.edit("test-plan.json", static)
        self.assertTrue([h for h in self.hard() if "no test covers it" in h])
        self.cover("TEST-010", ("INV-099",))
        self.assertTrue([h for h in self.hard() if "INV-099" in h and "not an active entry" in h])

    def test_a_test_that_runs_the_checks_of_the_entry_covers_it(self):
        def run_check(plan):
            next(t for t in plan["tests"] if t["id"] == "TEST-001")["command"] += " tests/unit/test_registry.py::test_own_session"
        self.edit("test-plan.json", run_check)
        self.assertEqual(self.hard(), [])

    def test_a_test_that_is_not_required_does_not_count(self):
        self.cover()
        self.edit("test-plan.json", lambda p: next(t for t in p["tests"] if t["id"] == "TEST-010").update(required=False))
        self.assertTrue([h for h in self.hard() if "no test covers it" in h])

    def test_a_waiver_with_a_reason_clears_it_and_is_shown_to_the_human(self):
        self.edit("requirements.json", lambda q: q.update(intent_waivers=[{"id": "INV-001", "reason": "only a rename"}]))
        self.assertEqual(self.hard(), [])
        self.r.hr("render")
        text = (self.fdir / "overview.md").read_text(encoding="utf-8")
        self.assertIn("Waived, reason given: only a rename", text)

    def test_a_waiver_needs_an_id_a_reason_and_an_entry(self):
        for waiver, word in (({"id": "INV-001", "reason": " "}, "needs the `id`"),
                             ({"reason": "x"}, "needs the `id`"),
                             ({"id": "INV-042", "reason": "x"}, "not an active entry")):
            self.edit("requirements.json", lambda q: q.update(intent_waivers=[waiver]))
            self.assertTrue([h for h in self.hard() if word in h], waiver)

    def test_waiving_what_is_covered_or_not_matched_only_warns(self):
        self.cover()
        self.edit("requirements.json", lambda q: q.update(intent_waivers=[{"id": "INV-001", "reason": "x"}]))
        self.assertEqual(self.hard(), [])
        self.assertTrue([w for w in drift.plan_problems(self.feature())[1] if "a test covers it" in w])

    def test_lower_levels_and_a_store_nobody_recorded_are_not_checked_as_plans(self):
        self.r.hr("transition", "clarifying")
        st = self.feature().state()
        st["mode"] = "L1"
        self.feature().save_state(st)
        self.assertEqual(drift.plan_problems(self.feature()), ([], []))

    def test_a_store_that_was_edited_by_hand_stops_the_check_at_that(self):
        p = self.r.root / ".human-rights" / "intent" / "invariants.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace("INV-001", "INV-001") + "\nINV-002:\n  text: \"x\"\n", encoding="utf-8")
        hard = self.hard()
        self.assertEqual(len(hard), 1)
        self.assertIn("[intent]", hard[0])


class ConflictTest(Base):
    def setUp(self):
        super().setUp()
        self.cover()

    def add_decision(self, **extra):
        item = {"id": "DEC-009", "question": "How are commands sent", "answer": "Straight to the vehicle, past the router",
                "decided_by": "default", **extra}
        self.edit("requirements.json", lambda q: q["decisions"].append(item))

    def conflicts(self):
        return [h for h in self.hard() if "DEC-009" in h or "CON-009" in h]

    def test_a_decision_about_what_an_entry_covers_must_say_what_it_does_to_it(self):
        self.add_decision()
        found = self.conflicts()
        self.assertEqual(len(found), 1, found)
        self.assertIn("may conflict with decisions CD-001", found[0])
        self.assertIn("concept router", found[0])
        self.assertEqual(self.plan_check()[0], 3)

    def test_a_decision_that_does_not_touch_the_entry_is_left_alone(self):
        self.add_decision(question="Which colour", answer="Blue")
        self.assertEqual(self.conflicts(), [])

    def test_consistent_with_acknowledges_the_overlap_and_is_shown(self):
        self.add_decision(consistent_with=["CD-001"])
        self.assertEqual(self.conflicts(), [])
        self.r.hr("render")
        self.assertIn("DEC-009 says it agrees with the owner's entries CD-001", (self.fdir / "overview.md").read_text(encoding="utf-8"))

    def test_superseding_needs_a_human_decision(self):
        self.add_decision(supersedes="CD-001")
        found = self.conflicts()
        self.assertEqual(len(found), 1, found)
        self.assertIn("Only the human can change that", found[0])
        self.edit("requirements.json",
                                        lambda q: next(d for d in q["decisions"] if d["id"] == "DEC-009").update(decided_by="user"))
        self.assertEqual(self.conflicts(), [])

    def test_a_declared_supersede_is_shown_for_approval_and_the_store_is_untouched(self):
        self.add_decision(supersedes="CD-001", decided_by="user")
        before = (self.r.root / ".human-rights" / "intent" / "decisions.yaml").read_text(encoding="utf-8")
        self.r.hr("render")
        text = (self.fdir / "overview.md").read_text(encoding="utf-8")
        self.assertIn("DEC-009 replaces the owner's decision `CD-001`: Commands go through the router", text)
        self.assertIn("hr intent promote --supersedes", text)
        self.assertEqual((self.r.root / ".human-rights" / "intent" / "decisions.yaml").read_text(encoding="utf-8"), before)
        self.assertEqual(intent.problem(Workspace(self.r.root)), None)

    def test_the_names_must_be_active_entries_and_not_both(self):
        self.add_decision(supersedes="CD-077", consistent_with="CD-001")
        self.assertTrue([h for h in self.conflicts() if "CD-077" in h and "not an active entry" in h])
        self.edit("requirements.json", lambda q: next(d for d in q["decisions"] if d["id"] == "DEC-009").update(
            supersedes="CD-001", consistent_with=["CD-001"], decided_by="user"))
        self.assertTrue([h for h in self.conflicts() if "both" in h])
        self.edit("requirements.json", lambda q: next(d for d in q["decisions"] if d["id"] == "DEC-009").update(
            supersedes=5))
        self.assertTrue([h for h in self.conflicts() if "must be an id" in h])

    def test_a_bounded_item_of_the_feature_is_checked_the_same_way(self):
        self.edit("requirements.json", lambda q: q["constraints"].append(
            {"id": "CON-009", "text": "Command routing adds at most 5 ms", "target": "5 ms", "tests": ["TEST-010"]}))
        self.assertEqual(len([h for h in self.hard() if "CON-009 may conflict with decisions CD-001" in h]), 1)

    def test_superseding_an_invariant_with_a_human_decision_stands_in_for_its_test(self):
        self.cover("TEST-010", ())
        self.assertTrue([h for h in self.hard() if "no test covers it" in h])
        self.edit("requirements.json", lambda q: q["decisions"].append(
            {"id": "DEC-009", "question": "Link sessions", "answer": "One shared link", "decided_by": "user",
             "supersedes": "INV-001"}))
        self.assertEqual(self.hard(), [])

    def test_the_design_cannot_be_approved_until_it_is_resolved(self):
        self.add_decision()
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3, out)
        self.assertIn("may conflict with decisions CD-001", out)
        self.edit("requirements.json", lambda q: next(d for d in q["decisions"] if d["id"] == "DEC-009").update(
            consistent_with=["CD-001"]))
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 0, out)
        code, out = self.r.hr("approve", "design", "--by", "alice")
        self.assertEqual(code, 0, out)


class PureCheckTest(unittest.TestCase):
    def test_coverage_and_conflicts_read_only_what_they_are_given(self):
        req, _, plan = example()
        tests = {t["id"]: t for t in plan["tests"]}
        intent_ctx = {"active": {"INV-001": {"kind": "invariants", "text": "x"}},
                      "matched": [{"id": "INV-001", "text": "x", "why": "path a", "checks": []}], "overlaps": {}}
        hard, _ = intent_coverage_problems(req, tests, intent_ctx)
        self.assertEqual(len(hard), 1)
        hard, _ = intent_coverage_problems(req, tests, intent_ctx, late=True)
        self.assertIn("only now", hard[0])
        tests = copy.deepcopy(tests)
        tests["TEST-010"]["covers_intent"] = "INV-001"
        self.assertEqual(intent_coverage_problems(req, tests, intent_ctx)[0], [])
        self.assertEqual(intent_conflict_problems(req, intent_ctx), [])


class IntegrationTest(Base):
    """The plan named src/link; the code also reaches a path another invariant covers."""

    def setUp(self):
        super().setUp()
        self.cover()
        self.promote("invariants", "--text", "Billing totals never round down", "--paths", "src/billing/**")

    def late(self, target="integrating"):
        f = self.feature()
        return drift.integration_problems(f, f.state(), target)

    def test_a_path_the_plan_never_named_pulls_in_an_invariant_nobody_planned_a_test_for(self):
        self.assertEqual(self.late(), [])
        self.r.write("src/billing/totals.py", "x = 1\n")
        found = self.late()
        self.assertEqual(len(found), 1, found)
        self.assertIn("[intent drift] global invariant INV-002 (path src/billing/totals.py)", found[0])
        self.assertIn("only now", found[0])

    def test_it_is_only_asked_at_integration_and_final_approval(self):
        self.r.write("src/billing/totals.py", "x = 1\n")
        self.assertEqual(self.late("completed"), [])
        self.assertEqual(self.late("awaiting_final_approval")[0][:14], "[intent drift]")

    def test_a_waiver_or_a_test_clears_it(self):
        self.r.write("src/billing/totals.py", "x = 1\n")
        self.cover("TEST-011", ("INV-002",))
        self.assertEqual(self.late(), [])


class DriftRateTest(Base):
    def setUp(self):
        super().setUp()
        self.cover()

    def fail(self, tid="TEST-010", status="failed"):
        self.feature().emit("test_finished", test_id=tid, status=status, actor="runner")

    def mine(self):
        return metrics.feature_metrics(self.feature())["intent_drift"]

    def test_a_clean_feature_has_not_drifted(self):
        self.assertEqual(self.mine(), {"linked": 1, "broke": [], "revised": [], "drifted": False})

    def test_a_failed_check_of_a_global_invariant_is_a_break(self):
        self.fail()
        self.assertEqual((self.mine()["broke"], self.mine()["drifted"]), (["INV-001"], True))

    def test_a_failed_test_that_guards_no_global_invariant_is_not(self):
        self.fail("TEST-001")
        self.assertFalse(self.mine()["drifted"])

    def test_a_human_runner_event_is_not_a_check_run(self):
        self.feature().emit("test_finished", test_id="TEST-010", status="failed", actor="agent")
        self.assertFalse(self.mine()["drifted"])

    def test_the_owner_superseding_an_entry_in_the_feature_is_a_revision(self):
        self.promote("invariants", "--text", "A vehicle keeps a link session of its own", "--paths", "src/link/**",
                     "--supersedes", "INV-001")
        d = self.mine()
        self.assertEqual((d["revised"], d["drifted"]), (["INV-001"], True))

    def test_superseding_a_preference_is_not_drift_from_an_invariant_or_decision(self):
        self.promote("preferences", "--text", "Dense tables")
        self.promote("preferences", "--text", "Dense tables, small type", "--supersedes", "PREF-001")
        self.assertEqual(self.mine()["revised"], [])

    def test_the_rate_is_the_share_of_all_features_that_drifted(self):
        self.fail()
        self.r.hr("new", "Another change", "--slug", "other")
        total = metrics.aggregate(Workspace(self.r.root))["intent_drift"]
        self.assertEqual(total, {"features": 2, "linked": 1, "drifted": 1, "broke": 1, "revised": 0, "rate": 0.5})
        code, out = self.r.hr("metrics", "--all")
        self.assertEqual(code, 0, out)
        self.assertIn("drift rate 50% (1 of 2 features: 1 broke a global invariant, 0 revised one; 1 had a test guarding one)", out)
        code, out = self.r.hr("metrics", "-f", "FEAT-001")
        self.assertIn("broke: INV-001", out)

    def test_no_store_means_a_rate_of_zero_over_features_with_nothing_linked(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "A change")
            total = metrics.aggregate(Workspace(r.root))["intent_drift"]
            self.assertEqual((total["rate"], total["linked"]), (0.0, 0))
        finally:
            r.cleanup()


class ShownTest(Base):
    def overview(self):
        self.r.hr("render")
        return (self.fdir / "overview.md").read_text(encoding="utf-8")

    def focus(self, text):
        return text.split("<!-- hr:focus:start -->")[1].split("<!-- hr:focus:end -->")[0]

    def test_a_matched_invariant_is_in_the_read_closely_list_with_what_stands_behind_it(self):
        self.assertIn("owner's invariant `INV-001` applies here (path src/link/registry.py): A vehicle keeps its own "
                      "link session. No test covers it yet.", self.focus(self.overview()))
        self.cover()
        self.assertIn("Tests that check it: TEST-010.", self.focus(self.overview()))

    def page(self):
        self.r.hr("render")
        self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
        self.r.hr("render")
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        return (self.fdir / "review.html").read_text(encoding="utf-8")

    def test_the_review_page_shows_the_invariant_with_the_scope_and_flags_a_missing_test(self):
        self.cover()
        page = self.page()
        self.assertIn("A vehicle keeps its own link session", page)
        self.assertIn("owner's rule", page.replace("&#x27;", "'").replace("&#39;", "'"))
        self.assertIn("Tests that check it: TEST-010.", page)
        self.assertIn('data-k="FEAT-001:owner:INV-001"', page)

    def test_a_missing_test_is_a_gap_row_on_the_page(self):
        # the plan check refuses this plan, but the page is built from the files all the same
        self.r.hr("render")
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        page = (self.fdir / "review.html").read_text(encoding="utf-8")
        self.assertIn("No test checks this, and no waiver was given.", page)

    def test_a_removed_row_is_not_named_and_a_feature_with_no_intent_changes_nothing(self):
        from runtime import redpill

        self.cover()
        removed = "TEST-010"
        orig = redpill.removed_id
        redpill.removed_id = lambda feature: removed
        try:
            text = "\n".join(drift.focus_lines(self.feature(), "en"))
        finally:
            redpill.removed_id = orig
        self.assertNotIn("TEST-010", text)
        self.assertIn("A test checks it.", text)

    def test_korean(self):
        lines = drift.focus_lines(self.feature(), "ko")
        self.assertTrue(any("소유자의 불변식 `INV-001`" in x for x in lines), lines)


class PlainRepoTest(unittest.TestCase):
    def test_no_store_no_change(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
            r.hr("classify", "--axes", L3_AXES, *ONE)
            install_example_plan(r)
            f = Workspace(r.root).resolve(None)
            self.assertEqual(drift.plan_problems(f), ([], []))
            self.assertEqual(drift.focus_lines(f, "en"), [])
            self.assertEqual(drift.integration_problems(f, f.state(), "integrating"), [])
        finally:
            r.cleanup()


if __name__ == "__main__":
    unittest.main()
