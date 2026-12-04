import json
import unittest

from helpers import L3_AXES, ONE, PLUGIN, Repo, install_example_plan, SetUpOnce
from runtime.approvals import gates
from runtime.config import set_section
from runtime.state.store import Workspace

BLOCK = "## Choices and trade-offs\n<!-- hr:choices:start -->\n<!-- hr:choices:end -->\n"

PLAN = ("choice", "add", "--stage", "plan", "--topic", "How the map takes position updates",
        "--priority", "60 fps with 4 vehicles at 50 Hz each: the operator steers by the map",
        "--chose", "Keep the latest position per vehicle and draw once per frame",
        "--over", "Redraw on every message :: 200 redraws/s, each lays out the whole marker layer",
        "--why", "Drawing work stops depending on the message rate", "--basis", "reasoned",
        "--gives-up", "Up to 16 ms of display delay; positions between frames are never drawn",
        "--revisit-if", "The map has to draw the full track")


def code(*extra, task="TASK-001", where="src/link/registry.py:3-5"):
    return ("choice", "add", "--stage", "code", "--task", task, "--topic", "Where a silent vehicle is dropped",
            "--chose", "A timestamp per vehicle, checked on the 1 Hz status tick",
            "--over", "A timer per vehicle :: one timer to create, reset and cancel per connection",
            "--why", "The status tick already owns the vehicle list", "--basis", "existing_pattern",
            "--gives-up", "A vehicle is marked lost up to 1 s late", "--where", where, *extra)


class Base(SetUpOnce, unittest.TestCase):
    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        r.write("src/link/registry.py", "".join(f"line {i}\n" for i in range(1, 11)))
        r.commit("registry")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        self.fdir = install_example_plan(r)
        r.hr("transition", "planning")

    def tearDown(self):
        self.r.cleanup()

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def ok(self, *argv, stdin=None):
        code_, out = self.r.hr(*argv, stdin=stdin)
        self.assertEqual(code_, 0, out)
        return out

    def refused(self, *argv, stdin=None):
        code_, out = self.r.hr(*argv, stdin=stdin)
        self.assertNotEqual(code_, 0, out)
        return out

    def stored(self):
        path = self.fdir / ".internal" / "choices.json"
        return json.loads(path.read_text(encoding="utf-8"))["choices"] if path.exists() else []

    def doc(self, name):
        self.ok("render")
        return (self.fdir / name).read_text(encoding="utf-8")

    def add_block(self, name="design.md"):
        p = self.fdir / name
        p.write_text(p.read_text(encoding="utf-8") + "\n" + BLOCK, encoding="utf-8")


class RecordingTest(Base):
    def test_a_plan_choice_needs_what_it_puts_first_an_alternative_and_a_cost(self):
        no_priority = tuple(a for i, a in enumerate(PLAN) if a != "--priority" and PLAN[i - 1] != "--priority")
        self.assertIn("`priority` is empty", self.refused(*no_priority))
        no_over = tuple(a for i, a in enumerate(PLAN) if a != "--over" and PLAN[i - 1] != "--over")
        self.assertIn("name at least one alternative", self.refused(*no_over))
        self.assertIn("`gives_up` is empty", self.refused(*PLAN[:-6], "--revisit-if", "x"))
        half = PLAN + ("--over", "Use a Web Worker")
        self.assertIn("needs both the option and why it lost", self.refused(*half))
        self.assertEqual(self.stored(), [])

    def test_the_default_stage_follows_the_state(self):
        args = tuple(a for i, a in enumerate(PLAN) if a != "--stage" and PLAN[i - 1] != "--stage")
        self.assertIn("CH-001 [plan]", self.ok(*args))

    def test_a_code_choice_needs_a_task_and_code_that_exists(self):
        no_task = tuple(a for i, a in enumerate(code()) if a != "--task" and code()[i - 1] != "--task")
        self.assertIn("name the task", self.refused(*no_task))
        self.assertIn("no such task", self.refused(*code(task="TASK-099")))
        self.assertIn("no such file", self.refused(*code(where="src/link/nowhere.py")))
        self.assertIn("the file has 10 lines", self.refused(*code(where="src/link/registry.py:9-12")))
        self.assertIn("not at the workflow's own files", self.refused(*code(where=".human-rights/config.yaml")))
        self.assertEqual(self.stored(), [])
        self.assertIn("CH-001 [code TASK-001]", self.ok(*code()))
        entry = self.stored()[0]
        self.assertEqual(entry["where"], ["src/link/registry.py:3-5"])
        self.assertEqual(entry["basis"], "existing_pattern")
        self.assertTrue(entry["commit_sha"])

    def test_nothing_to_choose_is_one_line_with_a_reason(self):
        self.refused("choice", "add", "--stage", "code", "--task", "TASK-002", "--none", "")
        self.ok("choice", "add", "--stage", "code", "--task", "TASK-002", "--none", "follows the router's existing dispatch")
        self.assertEqual(self.stored()[0]["none"], "follows the router's existing dispatch")

    def test_a_worker_report_is_recorded_all_or_nothing(self):
        good = {"topic": "t", "chose": "c", "over": [{"option": "o", "why_not": "w"}], "why": "y",
                "basis": "default", "gives_up": "g", "where": ["src/link/registry.py:1"]}
        bad = dict(good, where=["src/link/registry.py:40"])
        out = self.refused("choice", "add", "--stage", "code", "--task", "TASK-001", "--from", "-",
                           stdin=json.dumps([good, bad]))
        self.assertIn("entry 2:", out)
        self.assertEqual(self.stored(), [])
        self.ok("choice", "add", "--stage", "code", "--task", "TASK-001", "--from", "-",
                stdin=json.dumps({"choices": [good, {"none": "nothing else"}]}))
        self.assertEqual([x["id"] for x in self.stored()], ["CH-001", "CH-002"])
        self.assertTrue(all(x["task"] == "TASK-001" for x in self.stored()))

    def test_list_and_drop(self):
        self.ok(*PLAN)
        self.ok(*code())
        self.assertIn("CH-002 [code TASK-001]", self.ok("choice", "--stage", "code"))
        self.ok("choice", "drop", "CH-002")
        self.assertIn("no such choice", self.refused("choice", "drop", "CH-002"))
        self.assertEqual([x["id"] for x in self.stored()], ["CH-001"])


class RenderTest(Base):
    def setUp(self):
        super().setUp()
        self.add_block("overview.md")

    def test_design_shows_the_plan_choices_and_overview_the_code_choices(self):
        self.add_block()
        self.ok(*PLAN, "--where", "src/link/registry.py")
        self.ok(*code())
        design = self.doc("design.md")
        self.assertIn("**CH-001 · How the map takes position updates** (reasoned, not measured)", design)
        self.assertIn("- Puts first: 60 fps with 4 vehicles", design)
        self.assertIn("- Instead of: Redraw on every message: 200 redraws/s", design)
        self.assertIn("- Gives up: Up to 16 ms of display delay", design)
        self.assertIn("- Would change if: The map has to draw the full track", design)
        self.assertIn("- Builds on: `src/link/registry.py`", design)
        self.assertNotIn("CH-002", design)
        overview = self.doc("overview.md")
        self.assertIn("**CH-002 · TASK-001 · Where a silent vehicle is dropped** (follows existing code)", overview)
        self.assertIn("- Code: `src/link/registry.py:3-5`", overview)
        self.assertIn("The 1 choice(s) the design made are in [design](design.md).", overview)
        self.assertNotIn("CH-001 ·", overview)

    def test_a_reference_the_code_no_longer_has_is_marked(self):
        self.ok(*code())
        self.r.write("src/link/registry.py", "line 1\nline 2\n")
        self.r.commit("shrink")
        self.assertIn("`src/link/registry.py:3-5` (not there in the current code)", self.doc("overview.md"))

    def test_an_implemented_task_with_no_code_choice_is_named(self):
        def implemented(g):
            g["tasks"][0]["status"] = "implemented"
        path = self.fdir / ".internal" / "task-graph.json"
        g = json.loads(path.read_text(encoding="utf-8"))
        implemented(g)
        path.write_text(json.dumps(g, indent=2), encoding="utf-8")
        self.assertIn("No choice recorded yet for TASK-001.", self.doc("overview.md"))
        code_, out = self.r.hr("doc-check")
        self.assertIn("no choice recorded for TASK-001", out)
        self.ok("choice", "add", "--stage", "code", "--task", "TASK-001", "--none", "follows registry.add")
        self.assertNotIn("no choice recorded for TASK-001", self.r.hr("doc-check")[1])

    def test_korean(self):
        set_section(self.r.root / ".human-rights" / "config.yaml", "docs", {"language": "ko"})
        self.add_block()
        self.ok(*PLAN)
        design = self.doc("design.md")
        self.assertIn("(추론함, 측정은 안 함)", design)
        self.assertIn("- 우선한 것: 60 fps", design)
        self.assertIn("- 대가: Up to 16 ms", design)


class DesignApprovalTest(Base):
    def approve(self):
        self.ok("transition", "awaiting_design_approval")
        self.ok("approve", "design", "--by", "alice")

    def invalidated(self):
        self.r.hr("status")
        return self.r.state()["approvals"]["design"] is None

    def test_without_plan_choices_the_approved_artifacts_are_unchanged(self):
        self.assertNotIn(gates.CHOICES_ARTIFACT, gates.design_artifacts(self.feature()))

    def test_a_plan_choice_changed_after_approval_invalidates_it(self):
        self.ok(*PLAN)
        self.approve()
        self.assertIn(gates.CHOICES_ARTIFACT, self.r.state()["approvals"]["design"]["artifacts"])
        self.assertFalse(self.invalidated())
        out = self.ok(*PLAN)
        self.assertIn("design approval invalidated: choices.json(plan)", out)
        self.assertTrue(self.invalidated())
        self.assertEqual(self.r.state()["state"], "planning")

    def test_a_first_plan_choice_after_approval_invalidates_it(self):
        self.approve()
        self.ok(*PLAN)
        self.assertTrue(self.invalidated())

    def test_a_code_choice_keeps_the_approval(self):
        self.ok(*PLAN)
        self.approve()
        self.ok(*code())
        self.ok("choice", "add", "--task", "TASK-002", "--none", "follows the router")
        self.assertEqual(self.stored()[-1]["stage"], "code")
        self.assertFalse(self.invalidated())


class DocCheckTest(Base):
    def test_a_design_with_the_block_needs_a_plan_choice(self):
        self.add_block()
        code_, out = self.r.hr("doc-check")
        self.assertEqual(code_, 3, out)
        self.assertIn("design.md: no design choice is recorded", out)
        self.ok("choice", "add", "--stage", "plan", "--none", "one real option: the registry already keys by vehicle")
        self.ok("render")
        code_, out = self.r.hr("doc-check")
        self.assertEqual(code_, 0, out)

    def test_an_older_design_without_the_block_is_not_asked(self):
        code_, out = self.r.hr("doc-check")
        self.assertEqual(code_, 0, out)


class SchemaTest(Base):
    def test_the_file_matches_its_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        self.ok(*PLAN)
        self.ok(*code())
        self.ok("choice", "add", "--stage", "code", "--task", "TASK-002", "--none", "follows the router")
        schema = json.loads((PLUGIN / "schemas" / "choices.schema.json").read_text(encoding="utf-8"))
        data = json.loads((self.fdir / ".internal" / "choices.json").read_text(encoding="utf-8"))
        self.assertEqual([e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(data)], [])


class TemplateTest(unittest.TestCase):
    def test_overview_review_report_and_design_carry_the_block(self):
        for path in ("templates/overview.md", "templates/ko/overview.md", "templates/review-report.md",
                     "templates/ko/review-report.md", "templates/design.md", "templates/ko/design.md"):
            self.assertIn("<!-- hr:choices:start -->", (PLUGIN / path).read_text(encoding="utf-8"), path)

    def test_the_agent_records_through_the_runtime_not_by_hand(self):
        from test_guard_and_docs import guard

        self.assertEqual(guard("Write", file_path="C:/repo/.human-rights/features/FEAT-001-x/.internal/choices.json"),
                         "deny")
        self.assertEqual(guard("Bash", command='.human-rights/hr choice add --task TASK-001 --none "x"'), "allow")

    def test_the_worker_brief_and_agent_ask_for_choices(self):
        self.assertIn("`choices`", (PLUGIN / "agents" / "hr-task-worker.md").read_text(encoding="utf-8"))
        self.assertIn("hr choice add", (PLUGIN / "runtime" / "scheduler" / "worktrees.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
