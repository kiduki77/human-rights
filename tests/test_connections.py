import copy
import json
import re
import unittest

from helpers import PLUGIN
from runtime import docs, redpill
from runtime.verification.plan_check import check_plan, connection_note
from test_fidelity import Fixture, cells
from test_focus import add
from test_plan_check import load


def problems(plan, mode="L3"):
    req, graph, _ = load()
    return [h for h in check_plan(req, graph, plan, mode)["hard_fail"] if "connects to for real" in h or "`real`" in h
            or "`replaced`" in h]


class PlanCheckTest(unittest.TestCase):
    def setUp(self):
        self.plan = load()[2]

    def test_the_example_states_both_lists(self):
        self.assertEqual(problems(self.plan), [])

    def test_an_integration_or_e2e_test_that_states_neither_is_refused_at_l2_and_l3(self):
        for tid in ("TEST-010", "TEST-011"):
            plan = copy.deepcopy(self.plan)
            t = next(x for x in plan["tests"] if x["id"] == tid)
            del t["real"], t["replaced"]
            for mode in ("L2", "L3"):
                found = problems(plan, mode)
                self.assertEqual(len(found), 1, (tid, mode, found))
                self.assertIn(tid, found[0])
                self.assertIn(t["type"], found[0])

    def test_it_is_not_required_at_l0_and_l1(self):
        plan = copy.deepcopy(self.plan)
        for t in plan["tests"]:
            t.pop("real", None)
            t.pop("replaced", None)
        for mode in ("L0", "L1"):
            self.assertEqual(problems(plan, mode), [], mode)

    def test_one_list_is_enough_and_an_empty_list_is_a_statement(self):
        plan = copy.deepcopy(self.plan)
        t = next(x for x in plan["tests"] if x["id"] == "TEST-010")
        del t["replaced"]
        self.assertEqual(problems(plan), [])
        t["real"] = []
        self.assertEqual(problems(plan), [])

    def test_a_list_that_is_not_a_list_of_names_is_refused(self):
        for bad in ("postgres", [1], [""], {"a": 1}):
            plan = copy.deepcopy(self.plan)
            next(x for x in plan["tests"] if x["id"] == "TEST-010")["real"] = bad
            found = problems(plan)
            self.assertTrue(any("`real` must be a list of names" in h for h in found), (bad, found))

    def test_other_types_are_not_asked(self):
        plan = copy.deepcopy(self.plan)
        for t in plan["tests"]:
            if t["type"] not in ("integration", "e2e"):
                self.assertNotIn("real", t)
        self.assertEqual(problems(plan), [])


class TableTest(Fixture):
    def row(self, tid):
        block = docs.results_block(self.feature())
        return cells(next(l for l in block.splitlines() if l.startswith("| ") and re.search(rf"\| {tid} ", l)))

    def test_the_lists_are_under_the_pass_criteria_and_the_table_keeps_its_width(self):
        row = self.row("TEST-010")
        self.assertEqual(len(row), 7)
        self.assertEqual(row[3], "AC-001, AC-002 and AC-003 met<br>Real: 4 SITL vehicles, MAVLink links, backend · "
                                 "Replaced: ground-station UI (driven through its API)")

    def test_an_empty_list_reads_nothing_and_a_missing_one_reads_not_stated(self):
        self.assertTrue(self.row("TEST-003")[3].endswith("Real: SITL vehicle, MAVLink link · Replaced: nothing"))
        self.assertEqual(connection_note("en", {"real": ["a"], "replaced": None}), "Real: a · Replaced: not stated")
        self.assertEqual(connection_note("en", {"real": None, "replaced": None}), "")

    def test_a_test_that_states_none_shows_nothing_extra(self):
        self.assertNotIn("<br>", self.row("TEST-004")[3])

    def test_korean(self):
        self.assertEqual(connection_note("ko", {"real": ["a|b"], "replaced": []}), "실제 연결: a\\|b · 대체: 없음")


class RedPillTest(Fixture):
    def real_notes(self):
        block = docs.results_block(self.feature())
        return {cells(l)[3].split("<br>", 1)[1] for l in block.splitlines()
                if l.startswith("| ") and "<br>" in cells(l)[3]}

    def test_a_planted_integration_row_carries_the_line_of_a_real_one(self):
        class Stub:
            def random(self):
                return 0.9

            def choice(self, seq):
                return seq[-1]

        f = self.feature()
        real = self.real_notes()
        self.assertTrue(real)
        for gate in ("design", "final"):
            act = redpill._easy_or_normal(f, gate, Stub(), "easy")
            criteria = cells(act["row"])[3]
            self.assertIn("<br>", criteria, act["row"])
            self.assertIn(criteria.split("<br>", 1)[1], real)
            self.assertEqual(len(cells(act["row"])), 7)

    def test_a_changed_criterion_keeps_the_lists_under_it(self):
        act = {"target": "TEST-010", "field": "pass_criteria", "replacement": "AC-001 met"}
        lines = redpill._mutate(act, "results", docs.results_block(self.feature()).splitlines())
        row = cells(next(l for l in lines if l.startswith("| ") and "TEST-010" in l))
        self.assertTrue(row[3].startswith("AC-001 met<br>Real: 4 SITL vehicles"), row[3])

    def test_a_candidate_for_an_added_integration_test_must_state_the_lists_at_l3(self):
        good = add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                   pass_criteria="the process starts", real=["GCS backend"], replaced=[])
        f = self.feature()
        self.assertEqual(redpill.candidate_problems(f, "design", good), [])
        for drop in (("real", "replaced"),):
            bad = {k: v for k, v in good.items() if k not in drop}
            found = redpill.candidate_problems(f, "design", bad)
            self.assertTrue(any("connects to for real" in p for p in found), found)
        unit = dict({k: v for k, v in good.items() if k not in ("real", "replaced")}, type="unit")
        self.assertEqual(redpill.candidate_problems(f, "design", unit), [])

    def test_the_agent_is_told(self):
        self.r.hr("redpill", "on", "--one-in", "1")
        code, out = self.r.hr("redpill", "brief", "--gate", "design", "--json")
        self.assertEqual(code, 0, out)
        self.assertIn("`real` and `replaced`", json.loads(out)["prompt"])
        text = (PLUGIN / "agents" / "hr-redpill-author.md").read_text(encoding="utf-8")
        self.assertIn("`real` and `replaced`", text)


class GuideTest(unittest.TestCase):
    def test_the_planning_guide_and_the_schema_name_the_lists(self):
        guide = (PLUGIN / "skills" / "human-rights" / "references" / "planning.md").read_text(encoding="utf-8")
        for word in ("`real`", "`replaced`", "does not check"):
            self.assertIn(word, guide)
        schema = json.loads((PLUGIN / "schemas" / "test-plan.schema.json").read_text(encoding="utf-8"))
        props = schema["properties"]["tests"]["items"]["properties"]
        self.assertEqual(props["real"]["items"], {"type": "string"})
        self.assertEqual(props["replaced"]["type"], "array")
        self.assertTrue(re.search(r"approved|shows", props["real"]["description"]))


if __name__ == "__main__":
    unittest.main()
