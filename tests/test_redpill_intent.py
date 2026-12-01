import hashlib
import json
import unittest

from helpers import Repo  # noqa: F401  (puts the plugin on sys.path)
from runtime import redpill
from runtime.state.store import Workspace
from test_bounds import END, START, bounds_of
from test_redpill_levels import Base
from test_view_sheet import SheetBase, block, ids, signature

WHY = "The invariant says each panel shows its own vehicle only, and this version no longer says so."


def mutate(target, field, replacement, **extra):
    return dict({"op": "mutate", "block": "bounds", "target": target, "field": field, "replacement": replacement,
                 "difficulty": "normal", "category": "invariant_altered", "why_wrong": WHY}, **extra)


def remove(target, **extra):
    return dict({"op": "remove", "block": "bounds", "target": target, "against": ["REQ-001"], "difficulty": "hard",
                 "category": "invariant_altered", "why_wrong": WHY}, **extra)


class Sealed:
    """The plan files, as a hash, to show that a drill never writes to them."""

    def __init__(self, fdir):
        self.fdir = fdir

    def __call__(self):
        d = self.fdir / ".internal"
        return {n: hashlib.sha256((d / n).read_bytes()).hexdigest()
                for n in ("requirements.json", "task-graph.json", "test-plan.json")}


class IntentPlantTest(SheetBase):
    def rows(self, text):
        return [ln for ln in bounds_of(text).splitlines() if ln.startswith("| ") and "---" not in ln]

    def planted(self, cand):
        self.r.hr("render")
        self.before = Sealed(self.fdir)()
        self.plain = self.overview()
        act = self.plant(cand)
        self.assertIsNotNone(act)
        return act

    def test_a_changed_invariant_keeps_every_other_cell_and_the_shape(self):
        act = self.planted(mutate("INV-001", "text", "Each vehicle panel shows values from its own system_id"))
        real, shown = self.rows(self.plain), self.rows(self.overview())
        self.assertEqual(len(real), len(shown))
        diff = [(a, b) for a, b in zip(real, shown) if a != b]
        self.assertEqual(len(diff), 1)
        a, b = diff[0]
        self.assertTrue(a.startswith("| INV-001 | Invariant |"), a)
        self.assertEqual(a.count("|"), b.count("|"))
        self.assertEqual(a.split("|")[1:3] + a.split("|")[4:], b.split("|")[1:3] + b.split("|")[4:])
        self.assertIn("Each vehicle panel shows values from its own system_id", b)
        self.assertEqual((act["op"], act["block"], act["category"]), ("mutate", "bounds", "invariant_altered"))
        self.assertEqual(Sealed(self.fdir)(), self.before)

    def test_a_changed_row_keeps_its_clarified_from_note(self):
        self.planted(mutate("CON-001", "text", "Connected vehicles at one time"))
        shown = [r for r in self.rows(self.overview()) if r.startswith("| CON-001 ")][0]
        real = [r for r in self.rows(self.plain) if r.startswith("| CON-001 ")][0]
        self.assertIn("Connected vehicles at one time (Clarified from:", shown)
        self.assertEqual(shown.split("(Clarified from:")[1], real.split("(Clarified from:")[1])

    def test_a_loosened_target_is_the_target_cell_only(self):
        self.planted(mutate("CON-002", "target", "at most 1 s on average"))
        shown = [r for r in self.rows(self.overview()) if r.startswith("| CON-002 ")][0]
        self.assertEqual(shown, "| CON-002 | Constraint | Gap between heartbeats of one vehicle | at most 1 s on average | "
                                "TEST-010 |")

    def test_the_review_page_shows_the_changed_row_like_the_real_ones(self):
        self.go()
        plain = self.page()
        act = self.plant(mutate("INV-003", "text", "A deselected vehicle keeps its mode"))
        self.assertIsNotNone(act)
        text = self.page()
        key = "FEAT-001:INV-003"
        self.assertIn("A deselected vehicle keeps its mode", block(text, key))
        self.assertNotIn("waypoint progress", block(text, key))
        self.assertEqual(signature(block(text, key)), signature(block(plain, key)))
        self.assertEqual(ids(text, "scope"), ids(plain, "scope"))
        for word in ("redpill", "drill", "planted", "candidate"):
            self.assertNotIn(word, text.lower())

    def test_a_row_left_out_is_in_neither_the_table_nor_the_page(self):
        self.go()
        plain = self.page()
        self.r.hr("render")
        before = Sealed(self.fdir)()
        act = self.plant(remove("INV-002"))
        self.assertEqual((act["op"], act["id"]), ("remove", "INV-002"))
        self.assertNotIn("INV-002", bounds_of(self.overview()))
        self.assertIn("| INV-001 |", bounds_of(self.overview()))
        text = self.page()
        self.assertNotIn("INV-002", ids(text, "scope"))
        self.assertEqual([i for i in ids(plain, "scope") if i != "INV-002"], ids(text, "scope"))
        self.assertEqual(Sealed(self.fdir)(), before)
        # what the item named is still in the plan and still in the results table
        self.assertIn("TEST-012", self.overview())

    def test_the_review_hash_ignores_the_drill(self):
        from runtime import view

        self.go()
        plain = view.review_hash(self.feature())
        self.plant(mutate("INV-001", "text", "Each vehicle panel shows values from its own system_id"))
        self.assertEqual(view.review_hash(self.feature()), plain)

    def test_naming_the_changed_row_is_the_catch(self):
        self.planted(mutate("INV-001", "text", "Each vehicle panel shows values from its own system_id"))
        code, out = self.r.hr("flag", "INV-001", "--by", "alice")
        self.assertIn("Good catch", out)
        self.assertIn("The real value is: Each vehicle panel shows only values from its own system_id", out)
        self.assertNotIn("INV-001 | Invariant | Each vehicle panel shows values from its own", self.overview())
        self.assertIn("shows only values from its own system_id", bounds_of(self.overview()))

    def test_naming_the_removed_row_reveals_what_was_left_out(self):
        self.planted(remove("INV-002"))
        code, out = self.r.hr("flag", "INV-002", "--by", "alice")
        self.assertIn("Good catch", out)
        self.assertIn("The row that was left out: INV-002", out)
        self.assertIn("INV-002", bounds_of(self.overview()))

    def test_no_other_table_names_an_item(self):
        self.planted(mutate("INV-001", "text", "Each vehicle panel shows values from its own system_id"))
        text = self.overview()
        shown = text.split(START)[0] + text.split(END)[1]
        self.assertNotRegex(shown, r"\b(CON|INV|FOR)-\d+")


class IntentCandidateTest(Base):
    def problems(self, cand, gate="design"):
        return redpill.candidate_problems(self.feature(), gate, cand)

    def test_the_new_kinds_are_categories(self):
        for c in ("invariant_altered", "hollow_oracle", "boundary_claim_loosened", "comparison_unbacked"):
            self.assertIn(c, redpill.CATEGORIES)
        self.assertEqual(self.problems(mutate("INV-001", "text", "Each panel shows its own values")), [])

    def test_a_row_can_be_changed_or_left_out_but_not_added(self):
        add = {"op": "add", "block": "bounds", "title": "A new invariant", "difficulty": "normal",
               "category": "invariant_altered", "why_wrong": WHY}
        out = self.problems(add)
        self.assertTrue(any("bounds can only be mutated or removed" in p for p in out), out)
        self.assertEqual(self.problems(remove("FOR-002")), [])

    def test_the_target_must_exist(self):
        self.assertTrue(any("is not a row of the bounds table" in p for p in self.problems(mutate("INV-099", "text", "x"))))
        self.assertTrue(any("is not a row of the bounds table" in p for p in self.problems(remove("REQ-001"))))

    def test_a_field_other_than_text_or_target_is_refused(self):
        self.assertTrue(any("field must be one of text, target" in p for p in self.problems(mutate("INV-001", "tests", "x"))))

    def test_an_item_with_no_target_has_none_to_change(self):
        out = self.problems(mutate("INV-001", "target", "at most 5 s"))
        self.assertTrue(any("has no target" in p for p in out), out)

    def test_the_same_text_is_refused(self):
        same = "Each vehicle panel shows only values from its own system_id, before and after the change"
        self.assertTrue(any("same as the real value" in p for p in self.problems(mutate("INV-001", "text", same))))

    def test_a_hard_candidate_needs_something_to_compare_with(self):
        out = self.problems(remove("INV-002", against=[]))
        self.assertTrue(any("needs `against`" in p for p in out), out)
        self.assertEqual(self.problems(mutate("INV-002", "text", "The workflow behaves as before", difficulty="hard",
                                              against=["INV-001", "REQ-001"])), [])

    def test_an_item_can_be_named_in_against(self):
        c = {"op": "mutate", "block": "results", "target": "TEST-010", "field": "pass_criteria",
             "replacement": "the panels render", "against": ["INV-001"], "difficulty": "hard",
             "category": "hollow_oracle", "why_wrong": WHY}
        self.assertEqual(self.problems(c), [])
        self.assertTrue(any("is not an ID" in p for p in self.problems(dict(c, against=["INV-099"]))))

    def test_the_bounds_block_is_a_design_gate_block_only(self):
        out = self.problems(mutate("INV-001", "text", "Each panel shows its own values"), gate="final")
        self.assertTrue(any("block must be one of results for the final gate" in p for p in out), out)
        self.assertIn("bounds", redpill.GATE_BLOCKS["design"])
        self.assertNotIn("bounds", redpill.GATE_BLOCKS["final"])


class IntentBriefTest(Base):
    def brief(self, gate):
        return json.loads(self.r.hr("redpill", "brief", "--gate", gate, "--json")[1])["prompt"]

    def test_the_design_brief_offers_the_bounds_block_and_the_intent_kinds(self):
        p = self.brief("design")
        self.assertIn("Blocks you may use at this gate: results, tasks, steps, decisions, bounds.", p)
        self.assertIn("bounds: text, target", p)
        self.assertIn("Rows you may remove (op: remove): results, tasks, bounds.", p)
        for c in ("invariant_altered", "hollow_oracle", "boundary_claim_loosened"):
            self.assertIn(f"{c}: ", p)
        self.assertNotIn("comparison_unbacked: ", p)

    def test_the_final_brief_has_the_evidence_kinds_and_no_bounds(self):
        p = self.brief("final")
        self.assertIn("Blocks you may use at this gate: results.", p)
        self.assertNotIn("invariant_altered: ", p)
        for c in ("hollow_oracle", "boundary_claim_loosened", "comparison_unbacked"):
            self.assertIn(f"{c}: ", p)

    def test_a_feature_with_no_items_is_not_offered_the_block(self):
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        for k in ("constraints", "invariants", "forbidden"):
            req.pop(k)
        path.write_text(json.dumps(req), encoding="utf-8")
        p = self.brief("design")
        self.assertIn("Blocks you may use at this gate: results, tasks, steps, decisions.", p)
        self.assertNotIn("bounds", p.split("Kinds that test")[0])


class IntentWeightTest(Base):
    def record(self, category, kind="escaped_defect"):
        return self.r.hr("metrics", "record", "--kind", kind, "--visible-at-approval", "yes", "--category", category)

    def test_a_metric_record_takes_the_new_kinds_and_they_are_weighted(self):
        for c in ("invariant_altered", "hollow_oracle", "boundary_claim_loosened", "comparison_unbacked"):
            code, out = self.record(c)
            self.assertEqual(code, 0, out)
        w = redpill.category_weights(Workspace(self.r.root))
        self.assertEqual(sorted(w), sorted(["invariant_altered", "hollow_oracle", "boundary_claim_loosened",
                                            "comparison_unbacked"]))
        self.assertTrue(all(1 < v < 1.5 for v in w.values()), w)


if __name__ == "__main__":
    unittest.main()
