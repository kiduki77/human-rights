import copy
import json
import re
import unittest

from helpers import EXAMPLE
from runtime import redpill
from runtime.verification.plan_check import check_plan
from test_focus import add
from test_redpill_levels import DROPPED
from test_view_sheet import SheetBase, block, ids, rows

START, END = "<!-- hr:bounds:start -->", "<!-- hr:bounds:end -->"


def load():
    d = EXAMPLE / ".internal"
    return tuple(json.loads((d / n).read_text(encoding="utf-8")) for n in ("requirements.json", "task-graph.json", "test-plan.json"))


def bounds_of(text):
    return text.split(START)[1].split(END)[0]


class BoundsPlanTest(unittest.TestCase):
    def setUp(self):
        self.req, self.graph, self.plan = load()

    def hard(self, req, mode="L3", plan=None):
        return [h for h in check_plan(req, self.graph, plan or self.plan, mode)["hard_fail"]
                if re.search(r"constraint|invariant|forbidden|CON-|INV-|FOR-", h)]

    def without(self, *keys):
        req = copy.deepcopy(self.req)
        for k in keys:
            req.pop(k, None)
        return req

    def test_the_example_states_all_three_lists(self):
        for mode in ("L2", "L3"):
            self.assertEqual(self.hard(self.req, mode), [], mode)
        self.assertEqual(check_plan(self.req, self.graph, self.plan, "L3")["hard_fail"], [])

    def test_l3_requires_each_list_or_a_reason(self):
        for key in ("constraints", "invariants", "forbidden"):
            req = self.without(key)
            hard = self.hard(req)
            self.assertTrue(any(f"`{key}`" in h and f"{key}_none_reason" in h for h in hard), (key, hard))
            req[key] = []
            self.assertTrue(self.hard(req), key)
            req[key + "_none_reason"] = "nothing here has a number to hold to"
            self.assertEqual(self.hard(req), [], key)

    def test_a_blank_reason_is_not_a_reason(self):
        req = self.without("invariants")
        req["invariants_none_reason"] = "  "
        self.assertTrue(self.hard(req))

    def test_l2_leaves_the_lists_optional(self):
        req = self.without("constraints", "invariants", "forbidden")
        self.assertEqual(self.hard(req, "L2"), [])
        req["invariants"] = []
        self.assertEqual(self.hard(req, "L2"), [])

    def test_small_changes_are_not_checked(self):
        req = self.without("constraints", "invariants", "forbidden")
        req["invariants"] = [{"id": "INV-009", "text": "nothing tests this"}]
        for mode in ("L0", "L1"):
            self.assertEqual(self.hard(req, mode), [], mode)

    def test_an_item_with_no_test_is_refused_at_l2_and_l3(self):
        for key, item in (("constraints", {"id": "CON-009", "text": "Map width", "target": "640 px"}),
                          ("invariants", {"id": "INV-009", "text": "Pins keep their numbers"}),
                          ("forbidden", {"id": "FOR-009", "text": "Do not resize the map"})):
            req = copy.deepcopy(self.req)
            req[key].append(item)
            for mode in ("L2", "L3"):
                hard = self.hard(req, mode)
                self.assertTrue(any(item["id"] in h and "would fail if this broke" in h for h in hard), (key, mode, hard))
            item["tests"] = []
            self.assertTrue(self.hard(req), key)
            item["tests"] = ["TEST-012"]
            self.assertEqual(self.hard(req), [], key)

    def test_an_unknown_or_static_test_does_not_count(self):
        req = copy.deepcopy(self.req)
        req["invariants"][0]["tests"] = ["TEST-404"]
        hard = self.hard(req)
        self.assertTrue(any("INV-001" in h and "unknown test TEST-404" in h for h in hard), hard)
        self.assertTrue(any("INV-001" in h and "static" in h for h in hard), hard)
        plan = copy.deepcopy(self.plan)
        next(t for t in plan["tests"] if t["id"] == "TEST-010")["type"] = "static"
        req = copy.deepcopy(self.req)
        req["invariants"][0]["tests"] = ["TEST-010"]
        self.assertTrue(any("INV-001" in h and "static" in h for h in self.hard(req, plan=plan)))
        req["invariants"][0]["tests"] = ["TEST-010", "TEST-012"]
        self.assertEqual([h for h in self.hard(req, plan=plan) if "INV-001" in h], [])

    def test_a_constraint_needs_a_target(self):
        req = copy.deepcopy(self.req)
        del req["constraints"][0]["target"]
        self.assertTrue(any("CON-001" in h and "`target`" in h for h in self.hard(req)))
        req["constraints"][0]["target"] = " "
        self.assertTrue(any("CON-001" in h and "`target`" in h for h in self.hard(req)))

    def test_an_item_needs_text_and_a_unique_id(self):
        req = copy.deepcopy(self.req)
        req["forbidden"][0]["text"] = ""
        req["forbidden"][1]["id"] = "FOR-001"
        hard = self.hard(req)
        self.assertTrue(any("FOR-001: needs `text`" in h for h in hard), hard)
        self.assertTrue(any("FOR-001: duplicate id" in h for h in hard), hard)

    def test_a_list_that_is_not_a_list_is_refused(self):
        req = copy.deepcopy(self.req)
        req["invariants"] = "pins keep their numbers"
        self.assertTrue(any("`invariants` must be a list" in h for h in self.hard(req)))

    def test_clarified_from_is_text(self):
        req = copy.deepcopy(self.req)
        req["constraints"][0]["clarified_from"] = ["several vehicles"]
        self.assertTrue(any("`clarified_from` must be text" in h for h in self.hard(req)))


class Helpers(SheetBase):
    def requirements(self, change):
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        change(req)
        path.write_text(json.dumps(req), encoding="utf-8")

    def overview_text(self):
        self.r.hr("render")
        return self.overview()


class BoundsDocumentTest(Helpers):
    def test_the_overview_lists_them_near_the_top_with_their_tests(self):
        text = self.overview_text()
        self.assertLess(text.index(START), text.index("## Key changes"))
        self.assertLess(text.index("## What changes and why"), text.index(START))
        body = bounds_of(text)
        self.assertIn("| ID | Kind | What must hold | Target | Checked by |", body)
        self.assertIn("| CON-002 | Constraint | Gap between heartbeats of one vehicle | at most 1 s | TEST-010 |", body)
        self.assertIn("| INV-003 | Invariant | A deselected vehicle keeps its mode and waypoint progress | - | TEST-013 |", body)
        self.assertIn("| FOR-001 | Forbidden | No command reaches a vehicle that is not selected | - | TEST-002, TEST-010 |", body)
        self.assertIn("Clarified from: \"several vehicles\": the user answered 4 (DEC-001)", body)

    def test_an_empty_list_shows_its_reason(self):
        def change(req):
            req["invariants"] = []
            req["invariants_none_reason"] = "a new screen, nothing existing to keep"
        self.requirements(change)
        body = bounds_of(self.overview_text())
        self.assertIn("- Invariant: none. a new screen, nothing existing to keep", body)
        self.assertNotIn("INV-001", body)

    def test_with_nothing_recorded_the_block_says_so(self):
        self.requirements(lambda req: [req.pop(k) for k in ("constraints", "invariants", "forbidden")])
        self.assertIn("no constraints, invariants or forbidden changes are recorded", bounds_of(self.overview_text()))

    def test_a_cell_cannot_break_the_table(self):
        self.requirements(lambda req: req["constraints"][0].update(text="a | b\nc", target="1 | 2"))
        self.assertIn("| CON-001 | Constraint | a \\| b c", bounds_of(self.overview_text()))

    def test_a_template_without_the_block_still_renders(self):
        path = self.fdir / "overview.md"
        path.write_text(path.read_text(encoding="utf-8").replace(START, "").replace(END, ""), encoding="utf-8")
        self.assertEqual(self.r.hr("render")[0], 0)
        code, out = self.r.hr("doc-check")
        self.assertNotIn("hr:bounds", out)

    def test_the_design_is_refused_without_the_lists_at_l3(self):
        self.requirements(lambda req: req.pop("forbidden"))
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3, out)
        self.assertIn("forbidden_none_reason", out)

    def test_the_design_is_refused_when_an_item_has_no_test(self):
        self.requirements(lambda req: req["invariants"][0].update(tests=[]))
        code, out = self.r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 3, out)
        self.assertIn("INV-001", out)

    def test_the_review_page_lists_them_with_the_scope(self):
        self.go()
        text = self.page()
        self.assertEqual(ids(text, "scope"), ["SCOPE-1", "CON-001", "CON-002", "CON-003", "INV-001", "INV-002", "INV-003",
                                              "FOR-001", "FOR-002", "FOR-003"])
        b = block(text, "FEAT-001:CON-002")
        self.assertIn("Target: at most 1 s", b)
        self.assertIn("TEST-010", b)
        self.assertIn("constraint", b)
        self.assertIn("Clarified from", block(text, "FEAT-001:CON-001"))
        self.assertIn("TEST-013", block(text, "FEAT-001:FOR-002"))
        self.assertNotIn("No test checks this.", block(text, "FEAT-001:INV-001"))

    def test_an_item_no_test_covers_is_marked_on_the_page(self):
        self.requirements(lambda req: req["invariants"].append({"id": "INV-009", "text": "Pins keep their numbers"}))
        self.r.hr("render")
        text = self.page()
        b = block(text, "FEAT-001:INV-009")
        self.assertIn("No test checks this.", b)
        self.assertIn('data-state="gap"', b)

    def test_every_row_can_be_commented_on(self):
        self.go()
        text = self.page()
        meta = json.loads(re.search(r'<script type="application/json" id="hrs-meta">(.*?)</script>', text, re.S).group(1))
        for r in rows(text, "scope"):
            for t in r["targets"]:
                self.assertIn(t, meta["targets"], t)


class BoundsKoreanTest(Helpers):
    language = "ko"

    def test_the_block_is_in_korean(self):
        body = bounds_of(self.overview_text())
        self.assertIn("| ID | 종류 | 지켜야 할 것 | 목표값 | 확인하는 테스트 |", body)
        self.assertIn("| CON-002 | 제약 |", body)
        self.assertIn("| INV-001 | 불변 조건 |", body)
        self.assertIn("| FOR-001 | 금지 |", body)

    def test_an_empty_list_shows_its_reason_in_korean(self):
        def change(req):
            req["forbidden"] = []
            req["forbidden_none_reason"] = "새 화면이라 막을 것이 없음"
        self.requirements(change)
        self.assertIn("- 금지: 없음. 새 화면이라 막을 것이 없음", bounds_of(self.overview_text()))

    def test_the_review_page_is_in_korean(self):
        self.go()
        self.assertIn("목표값: at most 1 s", block(self.page(), "FEAT-001:CON-002"))


class BoundsRedPillTest(SheetBase):
    def test_red_pill_never_plants_into_the_block_and_names_none_of_the_items(self):
        self.assertNotIn("bounds", redpill.GATE_BLOCKS["design"])
        self.assertNotIn("bounds", redpill.BLOCK_FILES)
        self.r.hr("render")
        plain = bounds_of(self.overview())
        act = self.plant(add("tasks", "A step nobody asked for, written like the real ones"))
        self.assertIsNotNone(act)
        text = self.overview()
        self.assertIn(act["row"], text)
        self.assertEqual(bounds_of(text), plain)
        self.assertNotRegex(act["row"], r"\b(CON|INV|FOR)-\d+")
        shown = text.split(START)[0] + text.split(END)[1]
        for line in shown.splitlines():
            if line.startswith("|"):
                self.assertNotRegex(line, r"\b(CON|INV|FOR)-\d+")

    def test_a_test_a_drill_left_out_is_not_named_by_an_item(self):
        self.assertIn("TEST-011", json.dumps(json.loads((self.fdir / ".internal" / "requirements.json").read_text(
            encoding="utf-8"))["constraints"]))
        act = self.plant(DROPPED)
        self.assertEqual((act["op"], act["id"]), ("remove", "TEST-011"))
        text = self.overview()
        self.assertNotIn("TEST-011", text)
        self.assertIn("| CON-003 | Constraint | Command latency for a vehicle while another vehicle's link is cut | "
                      "single-vehicle baseline + 50 ms | - |", bounds_of(text))
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        page = (self.fdir / "review.html").read_text(encoding="utf-8")
        self.assertNotIn("TEST-011", page.split("<main")[1])
        self.assertNotIn("No test checks this.", block(page, "FEAT-001:CON-003"))


if __name__ == "__main__":
    unittest.main()
