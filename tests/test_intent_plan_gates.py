import json
import unittest

from helpers import L3_AXES, ONE, Repo, install_example_plan, SetUpOnce
from runtime.approvals import gates
from runtime.config import set_section
from runtime.state.store import Workspace


class Base(SetUpOnce, unittest.TestCase):
    FLAGS = ()
    INTENT_ONLY = False

    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        if self.INTENT_ONLY:
            set_section(r.root / ".human-rights" / "config.yaml", "routing", {"intent_only_modes": ["L3"]})
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, *(("--flags", *self.FLAGS) if self.FLAGS else ()))
        self.fdir = install_example_plan(r)
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def fresh(self):
        self.tearDown()
        self.setUp()

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def status(self):
        f = self.feature()
        return gates.design_status(f, f.state())

    def approve(self):
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 0, out)
        code, out = self.r.hr("approve", "design", "--by", "alice")
        self.assertEqual(code, 0, out)
        return out

    def edit_json(self, name, fn):
        path = self.fdir / ".internal" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        fn(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def edit_design(self):
        p = self.fdir / "design.md"
        p.write_text(p.read_text(encoding="utf-8") + "\nA new paragraph about the internal design.\n", encoding="utf-8")

    def edit_task_graph(self):
        self.edit_json("task-graph.json", lambda g: g["tasks"][0].update(title="Another way to cut the work"))

    def add_test(self):
        def add(plan):
            t = dict(plan["tests"][0])
            t["id"] = "TEST-099"
            plan["tests"].append(t)
        self.edit_json("test-plan.json", add)

    def edit_requirements(self):
        self.edit_json("requirements.json", lambda q: q.update(summary="a different request"))

    def invalidated(self):
        self.r.hr("status")
        return self.r.state()["approvals"]["design"] is None

    def overview(self):
        self.r.hr("render")
        return (self.fdir / "overview.md").read_text(encoding="utf-8")


class TestBothByDefault(Base):
    FLAGS = ("vehicle_command",)

    def test_one_command_approves_both_parts_and_records_both_hashes(self):
        out = self.approve()
        rec = self.r.state()["approvals"]["design"]
        self.assertEqual(rec["parts"], ["intent", "plan"])
        self.assertIn("intent ", out)
        self.assertIn(" plan ", out)
        arts = gates.design_artifacts(self.feature())
        self.assertEqual(rec["intent_hash"], gates.intent_hash(arts))
        self.assertEqual(rec["plan_hash"], gates.plan_hash(arts))
        self.assertEqual(rec["bundle_hash"], gates.bundle_hash(arts))
        self.assertEqual(self.r.state()["state"], "executing")

    def test_each_artifact_still_invalidates_the_approval(self):
        for change in ("edit_design", "edit_task_graph", "add_test", "edit_requirements"):
            with self.subTest(change=change):
                self.fresh()
                self.approve()
                getattr(self, change)()
                self.assertTrue(self.invalidated())
                self.assertEqual(self.r.state()["state"], "planning")

    def test_status_and_overview_name_both_parts(self):
        self.approve()
        self.assertIn("intent approved, plan approved", self.r.hr("status")[1])
        self.assertIn("intent approved, plan approved", self.overview())


class TestIntentOnly(Base):
    INTENT_ONLY = True

    def test_plan_edits_keep_the_approval(self):
        self.approve()
        self.assertEqual(self.r.state()["approvals"]["design"]["parts"], ["intent"])
        self.edit_design()
        self.edit_task_graph()
        self.assertFalse(self.invalidated())
        self.assertEqual(self.r.state()["state"], "executing")
        ds = self.status()
        self.assertTrue(ds["valid"])
        self.assertFalse(ds["plan"])
        self.assertTrue(ds["intent"])

    def test_requirements_and_test_plan_edits_invalidate(self):
        for change in ("add_test", "edit_requirements"):
            with self.subTest(change=change):
                self.fresh()
                self.approve()
                getattr(self, change)()
                self.assertTrue(self.invalidated())
                self.assertEqual(self.r.state()["state"], "planning")

    def test_status_and_overview_say_the_plan_is_not_required(self):
        self.approve()
        self.assertIn("intent approved (plan not required here)", self.r.hr("status")[1])
        self.assertIn("intent approved (plan not required here)", self.overview())
        self.assertEqual(gates.design_parts(self.status()), "intent_only")


class TestSafetyFlagKeepsBoth(Base):
    INTENT_ONLY = True
    FLAGS = ("vehicle_command",)

    def test_a_safety_flag_requires_the_plan_too(self):
        self.approve()
        self.assertEqual(self.r.state()["approvals"]["design"]["parts"], ["intent", "plan"])
        self.edit_design()
        self.assertTrue(self.invalidated())


class TestOldApprovals(Base):
    FLAGS = ("vehicle_command",)

    def old_record(self):
        self.approve()
        path = self.fdir / ".internal" / "state.json"
        st = json.loads(path.read_text(encoding="utf-8"))
        for k in ("intent_hash", "plan_hash", "parts"):
            st["approvals"]["design"].pop(k)
        path.write_text(json.dumps(st, indent=2), encoding="utf-8")

    def test_a_single_bundle_approval_counts_as_both(self):
        self.old_record()
        ds = self.status()
        self.assertTrue(ds["valid"])
        self.assertEqual((ds["intent"], ds["plan"]), (True, True))
        self.assertEqual(gates.design_parts(ds), "both")
        self.assertFalse(self.invalidated())

    def test_a_changed_artifact_still_invalidates_it(self):
        self.old_record()
        self.edit_design()
        self.assertTrue(self.invalidated())


class TestOldApprovalsIntentOnly(TestOldApprovals):
    FLAGS = ()
    INTENT_ONLY = True

    def test_a_single_bundle_approval_counts_as_both(self):
        self.old_record()
        ds = self.status()
        self.assertTrue(ds["valid"])
        self.assertEqual(gates.design_parts(ds), "intent_only")

    def test_a_changed_artifact_still_invalidates_it(self):
        self.old_record()
        self.edit_requirements()
        self.assertTrue(self.invalidated())

    def test_a_plan_edit_is_allowed(self):
        self.old_record()
        self.edit_design()
        self.assertFalse(self.invalidated())


if __name__ == "__main__":
    unittest.main()
