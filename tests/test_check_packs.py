import json
import re
import unittest

from helpers import L3_AXES, ONE, Repo, install_example_plan, SetUpOnce
from runtime import check_packs
from runtime.routing.router import ALL_FLAGS
from runtime.state.store import Workspace
from test_verification_model import AGENT_TEST

L2_AXES = json.dumps({k: {"score": 2 if k == "scope" else 0, "basis": "two modules", "confirmed": True,
                          "confidence": "high"}
                      for k in ("ambiguity", "scope", "architecture", "risk", "verification", "dependency")})
VEH = [f"VEH-{i}" for i in range(1, 8)]


class ShippedPacksTest(unittest.TestCase):
    def test_every_flag_and_ui_has_a_short_pack_with_unique_ids(self):
        seen = {}
        for name in list(ALL_FLAGS) + ["ui"]:
            p = check_packs.SHIPPED / f"{name}.md"
            self.assertTrue(p.is_file(), name)
            items = check_packs.parse(p.read_text(encoding="utf-8"), name)
            self.assertTrue(5 <= len(items) <= 8, (name, len(items)))
            for x in items:
                self.assertNotIn(x["id"], seen, f"{x['id']} is in {name} and {seen.get(x['id'])}")
                seen[x["id"]] = name
                self.assertGreater(len(x["text"]), 40, x)

    def test_the_issue_examples_are_in_the_packs(self):
        def text(name):
            return (check_packs.SHIPPED / f"{name}.md").read_text(encoding="utf-8").lower()
        for name, words in {"auth": ("cross-user", "privilege", "token expiry"),
                            "destructive_migration": ("rollback", "lock", "preservation"),
                            "vehicle_command": ("disconnect", "ack timeout", "duplicate", "fail-safe"),
                            "ui": ("empty state", "long input", "narrow viewport", "existing layout")}.items():
            for w in words:
                self.assertIn(w, text(name), (name, w))

    def test_continuation_lines_join_and_a_pack_without_items_is_refused(self):
        items = check_packs.parse("# t\n\n- X-1 first\n  continued here\n- X-2 second\n", "t")
        self.assertEqual(items[0], {"id": "X-1", "text": "first continued here"})
        with self.assertRaises(Exception) as cm:
            check_packs.parse("# nothing here\n", "empty.md")
        self.assertIn("no items", str(cm.exception))
        with self.assertRaises(Exception):
            check_packs.parse("- X-1 a\n- X-1 b\n", "dup.md")


class Base(SetUpOnce, unittest.TestCase):
    FLAGS = ("vehicle_command",)
    AXES = L3_AXES

    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        self.classify()
        self.fdir = install_example_plan(r)
        r.hr("transition", "planning")

    def classify(self, *extra):
        args = ["classify", "--axes", self.AXES, *ONE, *extra]
        if self.FLAGS:
            args += ["--flags", ",".join(self.FLAGS)]
        self.r.hr(*args)

    def tearDown(self):
        self.r.cleanup()

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def edit_plan(self, fn):
        path = self.fdir / ".internal" / "test-plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        fn(plan)
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

    def config(self, old, new):
        cfg = self.r.root / ".human-rights" / "config.yaml"
        text = cfg.read_text(encoding="utf-8")
        self.assertIn(old, text)
        cfg.write_text(text.replace(old, new), encoding="utf-8")

    def hard(self):
        return check_packs.plan_problems(self.feature())[0]


class AnswerTest(Base):
    def test_the_example_plan_answers_every_item(self):
        self.assertEqual(self.hard(), [])
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 0, out)

    def test_an_item_with_no_test_and_no_reason_is_refused_with_how_to_answer_it(self):
        self.edit_plan(lambda p: p["tests"][4].pop("check_items"))
        hard = self.hard()
        self.assertEqual(len(hard), 1, hard)
        self.assertIn("VEH-1 is not answered", hard[0])
        self.assertIn("check_items", hard[0])
        self.assertIn("check_na", hard[0])
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("VEH-1", out)
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertNotEqual(code, 0)
        self.assertIn("VEH-1", out)

    def test_an_n_a_reason_answers_it_and_a_blank_one_does_not(self):
        self.edit_plan(lambda p: p["tests"][4].pop("check_items"))
        self.edit_plan(lambda p: p["check_na"].append({"item": "VEH-1", "reason": "the vehicle is chosen by the link"}))
        self.assertEqual(self.hard(), [])
        self.edit_plan(lambda p: p["check_na"][-1].update(reason="  "))
        hard = self.hard()
        self.assertTrue(any("say why it does not apply" in h for h in hard), hard)
        self.assertTrue(any("VEH-1 is not answered" in h for h in hard), hard)

    def test_a_static_check_does_not_answer_an_item(self):
        def make_static(p):
            p["tests"][4]["type"] = "static"
        self.edit_plan(make_static)
        self.assertTrue(any("VEH-1 is not answered" in h for h in self.hard()))

    def test_unknown_ids_and_wrong_shapes_are_refused(self):
        self.edit_plan(lambda p: p["tests"][4].update(check_items=["VEH-1", "AUTH-1"]))
        self.assertTrue(any("AUTH-1" in h and "not an item of an active check pack" in h for h in self.hard()))
        self.edit_plan(lambda p: p["tests"][4].update(check_items="VEH-1"))
        self.assertTrue(any("must be a list" in h for h in self.hard()))
        self.edit_plan(lambda p: p["tests"][4].update(check_items=["VEH-1"]))
        self.edit_plan(lambda p: p["check_na"].append({"item": "UI-1", "reason": "x"}))
        self.assertTrue(any("check_na" in h and "active check pack" in h for h in self.hard()))
        self.edit_plan(lambda p: p.update(check_na={"VEH-5": "x"}))
        self.assertTrue(any("`check_na` must be a list" in h for h in self.hard()))

    def test_design_approval_is_refused_while_an_item_is_open(self):
        self.edit_plan(lambda p: p["check_na"].pop())
        self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(self.r.state()["state"], "planning")
        code, out = self.r.hr("check-packs")
        self.assertEqual(code, 0, out)
        self.assertIn("VEH-7 [open]", out)

    def test_hr_check_packs_lists_the_items_and_how_each_is_answered(self):
        code, out = self.r.hr("check-packs")
        self.assertEqual(code, 0, out)
        self.assertIn("pack vehicle_command (flag `vehicle_command`", out)
        self.assertIn("VEH-1 [TEST-010]", out)
        self.assertIn("VEH-3 [TEST-012]", out)
        self.assertIn("VEH-5 [N/A: ", out)
        self.assertIn("L3: every item needs", out)
        code, out = self.r.hr("check-packs", "--json")
        data = json.loads(out)
        self.assertEqual([x["id"] for x in data["items"]], VEH)
        self.assertEqual({x["answer"] for x in data["items"]}, {"test", "na"})
        self.assertEqual(data["packs"][0]["source"], "shipped")


class ModeTest(Base):
    FLAGS = ("auth",)
    AXES = L2_AXES

    def test_at_l2_the_packs_are_guidance_and_nothing_is_refused(self):
        self.assertEqual(self.r.state()["mode"], "L2")
        self.assertEqual(self.hard(), [])
        code, out = self.r.hr("check-packs")
        self.assertEqual(code, 0, out)
        self.assertIn("AUTH-1 [open]", out)
        self.assertIn("guidance", out)
        self.assertNotIn("check pack", self.r.hr("plan-check")[1])


class NoPackTest(Base):
    FLAGS = ()

    def test_a_feature_with_no_flag_and_no_matching_path_has_no_pack(self):
        self.assertEqual(check_packs.active(self.feature()), [])
        self.assertEqual(self.hard(), [])
        code, out = self.r.hr("check-packs")
        self.assertEqual(code, 0, out)
        self.assertIn("no check pack applies", out)


class UiPathTest(Base):
    FLAGS = ()

    def test_ui_is_triggered_by_declared_paths_that_match_the_config(self):
        self.config("check_packs:\n  ui_paths: []", 'check_packs:\n  ui_paths: ["src/ui/**", "**/*.tsx"]')
        self.classify("--paths", "src/api/users.py")
        self.assertEqual(check_packs.active(self.feature()), [])
        self.classify("--paths", "src/api/users.py,src/ui/panel.py")
        packs = check_packs.active(self.feature())
        self.assertEqual([p["name"] for p in packs], ["ui"])
        self.assertIn("src/ui/panel.py", packs[0]["why"])
        self.assertEqual(self.r.state()["mode"], "L3")
        open_items = [h for h in self.hard() if "is not answered" in h]
        self.assertEqual(len(open_items), 7, "the example plan answers no ui item")
        self.assertTrue(all("`ui`" in h for h in open_items))

    def test_changed_paths_count_as_well_as_declared_ones(self):
        self.config("check_packs:\n  ui_paths: []", 'check_packs:\n  ui_paths: ["web/**"]')
        self.assertEqual(check_packs.active(self.feature()), [])
        self.r.write("web/app.js", "// ui\n")
        self.assertEqual([p["name"] for p in check_packs.active(self.feature())], ["ui"])

    def test_flags_and_paths_together_give_one_entry_per_pack(self):
        self.config("check_packs:\n  ui_paths: []", 'check_packs:\n  ui_paths: ["src/ui/**"]')
        self.classify("--paths", "src/ui/a.py", "--flags", "auth")
        names = [p["name"] for p in check_packs.active(self.feature())]
        self.assertEqual(names, ["auth", "ui"])


class RepositoryPackTest(Base):
    def pack(self, name, text):
        self.r.write(f".human-rights/check-packs/{name}.md", text)

    def shipped(self):
        return (check_packs.SHIPPED / "vehicle_command.md").read_text(encoding="utf-8")

    def test_a_repository_file_replaces_the_shipped_pack_of_the_same_name(self):
        self.pack("vehicle_command", self.shipped() + "- VEH-8 Our own rule: the fleet id is shown on every command button\n")
        packs = check_packs.active(self.feature())
        self.assertEqual([(p["source"], len(p["items"])) for p in packs], [("repo", 8)])
        hard = self.hard()
        self.assertEqual(len(hard), 1, hard)
        self.assertIn("VEH-8 is not answered", hard[0])
        code, out = self.r.hr("check-packs")
        self.assertIn(".human-rights/check-packs/vehicle_command.md", out)
        self.edit_plan(lambda p: p["check_na"].append({"item": "VEH-8", "reason": "the fleet id is not shown here"}))
        self.assertEqual(self.hard(), [])

    def test_an_item_that_the_override_dropped_is_a_stale_claim_in_the_plan(self):
        self.pack("vehicle_command", "- VEH-1 Our own rule about vehicle selection that the fleet needs\n")
        hard = self.hard()
        self.assertTrue(any("TEST-012" in h and "VEH-3" in h and "not an item of an active check pack" in h
                            for h in hard), hard)
        self.assertFalse(any("is not answered" in h for h in hard), hard)

    def test_an_override_with_no_items_cannot_switch_the_pack_off(self):
        self.pack("vehicle_command", "# nothing\n")
        hard = self.hard()
        self.assertTrue(any("no items" in h for h in hard), hard)
        self.assertEqual(self.r.hr("plan-check")[0], 3)

    def test_a_new_pack_is_triggered_by_its_own_paths_entry(self):
        self.pack("payments", "# payments\n\n- PAY-1 A refund cannot exceed the amount that was charged originally\n")
        self.config("check_packs:\n  ui_paths: []", "check_packs:\n  ui_paths: []\n  payments_paths: [\"src/pay/**\"]")
        self.classify("--paths", "src/pay/refund.py", "--flags", "vehicle_command")
        names = [p["name"] for p in check_packs.active(self.feature())]
        self.assertEqual(names, ["vehicle_command", "payments"])
        self.assertTrue(any("PAY-1 is not answered" in h for h in self.hard()))

    def test_a_trigger_with_no_file_is_an_error_that_names_the_file_to_write(self):
        self.config("check_packs:\n  ui_paths: []", "check_packs:\n  ui_paths: []\n  billing_paths: [\"src/**\"]")
        self.classify("--paths", "src/x.py", "--flags", "vehicle_command")
        hard = self.hard()
        self.assertTrue(any(".human-rights/check-packs/billing.md" in h for h in hard), hard)

    def test_a_pack_name_cannot_leave_the_directory(self):
        with self.assertRaises(Exception):
            check_packs.load(Workspace(self.r.root), "../x")


class BriefTest(Base):
    def setUp(self):
        super().setUp()
        self.edit_plan(lambda p: p["tests"].append({**AGENT_TEST, "check_items": ["VEH-1"]}))

    def test_the_tester_brief_lists_the_packs_and_marks_what_this_test_answers(self):
        code, out = self.r.hr("test-brief", "TEST-020", "--json")
        self.assertEqual(code, 0, out)
        prompt = json.loads(out)["prompt"]
        self.assertIn("Check packs of this feature", prompt)
        self.assertIn("Pack vehicle_command (flag `vehicle_command`):", prompt)
        for i in VEH:
            self.assertIn(i + " ", prompt)
        self.assertRegex(prompt, r"VEH-1 .*\[this test answers it\]")
        self.assertEqual(prompt.count("[this test answers it]"), 1)
        self.assertIn("do not mark a step passed or failed because of an item", prompt.lower())

    def test_the_tester_brief_is_unchanged_when_no_pack_applies(self):
        self.FLAGS = ()
        self.classify()
        self.edit_plan(lambda p: p["tests"].append(dict(AGENT_TEST)))
        code, out = self.r.hr("test-brief", "TEST-020")
        self.assertEqual(code, 0, out)
        self.assertNotIn("Check packs", out)


class OracleBriefTest(Base):
    def setUp(self):
        super().setUp()
        self.config("oracle:\n  enabled: false", "oracle:\n  enabled: true")
        self.r.write("tests/test_oracle_routing.py", "def test_a():\n    assert True\n")

    def submit(self, **extra):
        test = {"title": "Commands go only to the selected vehicle", "type": "integration",
                "requirement_ids": ["REQ-002"], "command": "python -m unittest tests.test_oracle_routing",
                "test_files": ["tests/test_oracle_routing.py"],
                "pass_criteria": "With vehicle B selected, every command has target_system B",
                "real": ["mavlink"], "replaced": [], **extra}
        src = self.r.root.parent / f"{self.r.root.name}-pack-submission.json"
        src.write_text(json.dumps({"tests": [test]}), encoding="utf-8")
        try:
            return self.r.hr("oracle-submit", "--from", str(src))
        finally:
            src.unlink()

    def test_the_brief_carries_the_packs_and_asks_for_check_items(self):
        code, out = self.r.hr("oracle-brief", "--json")
        self.assertEqual(code, 0, out)
        prompt = json.loads(out)["prompt"]
        self.assertIn("Check packs: failure modes", prompt)
        self.assertIn("VEH-2 ", prompt)
        self.assertIn("`check_items`", prompt)
        self.assertIn('"check_items"', prompt)
        self.assertNotIn("design.md\n", prompt)

    def test_the_brief_has_no_pack_section_when_none_applies(self):
        self.FLAGS = ()
        self.classify()
        prompt = json.loads(self.r.hr("oracle-brief", "--json")[1])["prompt"]
        self.assertNotIn("Check packs", prompt)
        self.assertNotIn('"check_items"', prompt)

    def test_check_items_of_an_oracle_test_must_be_items_of_its_brief(self):
        code, out = self.submit(check_items=["VEH-1", "UI-3"])
        self.assertEqual(code, 2, out)
        self.assertIn("`check_items` must list ids of the check pack items in your brief", out)
        code, out = self.submit(check_items=["VEH-1", "VEH-4"])
        self.assertEqual(code, 0, out)
        plan = self.feature().test_plan()
        mine = [t for t in plan["tests"] if t.get("authored_by") == "oracle"]
        self.assertEqual(mine[0]["check_items"], ["VEH-1", "VEH-4"])
        self.assertTrue(re.search(r"VEH-4", json.dumps(check_packs.answers(plan)[0])))

    def test_a_submission_without_check_items_still_works(self):
        self.assertEqual(self.submit()[0], 0)


class ReviewerTest(unittest.TestCase):
    def test_the_plan_reviewer_may_run_hr_check_packs_and_judges_the_answers(self):
        text = (check_packs.PLUGIN_ROOT / "agents" / "hr-plan-reviewer.md").read_text(encoding="utf-8")
        self.assertIn("`.human-rights/hr check-packs -f <id>`", text)
        self.assertRegex(text, r"\| Check packs \|")
        self.assertIn("N/A reason", text)


if __name__ == "__main__":
    unittest.main()
