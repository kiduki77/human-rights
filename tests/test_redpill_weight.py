import json
import random
import unittest

from helpers import Repo  # noqa: F401  (puts the plugin on sys.path)
from runtime import redpill
from runtime.state.store import Workspace
from test_redpill_levels import CANDIDATES, DROPPED, FILLERS, Base


class Records(Base):
    def record(self, kind="escaped_defect", visible="yes", category="wrong_thing_measured", *extra):
        args = ["metrics", "record", "--kind", kind, "--visible-at-approval", visible, *extra]
        if category:
            args += ["--category", category]
        return self.r.hr(*args)

    def weights(self):
        return redpill.category_weights(Workspace(self.r.root))

    def brief(self):
        return json.loads(self.r.hr("redpill", "brief", "--gate", "design", "--json")[1])["prompt"]


class RecordTest(Records):
    def test_a_visible_record_needs_a_category(self):
        for kind in ("escaped_defect", "intent_mismatch"):
            code, out = self.record(kind, "yes", None)
            self.assertEqual(code, 2, out)
            self.assertIn("--category", out)
            self.assertIn("wrong_thing_measured", out)
        self.assertEqual(self.weights(), {})

    def test_the_category_is_one_of_the_drill_categories(self):
        code, out = self.record("escaped_defect", "yes", "typo")
        self.assertEqual(code, 2, out)
        self.assertIn("--category must be one of", out)
        self.assertEqual(self.record("intent_mismatch", "yes", "safeguard_removed")[0], 0)

    def test_a_record_that_was_not_visible_may_leave_it_out(self):
        self.assertEqual(self.record("escaped_defect", "no", None)[0], 0)
        self.assertEqual(self.record("escaped_defect", "no", "order_wrong")[0], 0)

    def test_other_kinds_refuse_a_category(self):
        code, out = self.r.hr("metrics", "record", "--kind", "tokens", "--value", "5", "--category", "order_wrong")
        self.assertEqual(code, 2, out)

    def test_the_category_is_stored_on_the_event(self):
        self.record("escaped_defect", "yes", "order_wrong")
        e = [e for e in self.feature().events() if e["event"] == "metric_recorded"][-1]
        self.assertEqual((e["category"], e["visible_at_approval"]), ("order_wrong", "yes"))


class WeightTest(Records):
    def test_no_records_no_tilt(self):
        self.assertEqual(self.weights(), {})

    def test_records_not_visible_at_approval_do_not_count(self):
        for _ in range(8):
            self.record("escaped_defect", "no", "order_wrong")
        self.feature().emit("metric_recorded", kind="intent_mismatch", value=1, note="", actor="agent",
                            category="order_wrong")
        self.assertEqual(self.weights(), {})
        self.assertNotIn("missed for real", self.brief())

    def test_one_record_is_a_small_tilt(self):
        self.record("escaped_defect", "yes", "order_wrong")
        w = self.weights()
        self.assertEqual(list(w), ["order_wrong"])
        self.assertTrue(1 < w["order_wrong"] < 1.5, w)

    def test_a_record_counts_once_whatever_its_value(self):
        self.record("escaped_defect", "yes", "order_wrong", "--value", "40")
        self.assertTrue(self.weights()["order_wrong"] < 1.5)

    def test_the_weight_is_bounded_and_follows_the_share(self):
        for _ in range(30):
            self.record("escaped_defect", "yes", "order_wrong")
        for _ in range(10):
            self.record("intent_mismatch", "yes", "boundary_shifted")
        w = self.weights()
        self.assertTrue(w["order_wrong"] > w["boundary_shifted"] > 1)
        self.assertTrue(w["order_wrong"] < 1 + redpill.MISS_BOOST)

    def test_the_brief_lists_the_kinds_missed_for_real(self):
        for c in ("order_wrong", "order_wrong", "boundary_shifted"):
            self.record("escaped_defect", "yes", c)
        self.record("escaped_defect", "no", "safeguard_removed")
        line = [x for x in self.brief().splitlines() if "missed for real" in x][0]
        self.assertIn("order_wrong (2), boundary_shifted (1)", line)
        self.assertNotIn("safeguard_removed", line)


class PickTest(unittest.TestCase):
    A, B = {"category": "order_wrong"}, {"category": "boundary_shifted"}

    def share(self, weights, draws=2000):
        rng = random.Random(7)
        return sum(redpill._pick(rng, [self.A, self.B], weights) is self.A for _ in range(draws)) / draws

    def test_without_weights_it_is_the_old_choice(self):
        class Fixed:
            def choice(self, seq):
                return seq[-1]

        self.assertIs(redpill._pick(Fixed(), [self.A, self.B], {}), self.B)

    def test_one_record_does_not_decide_the_next_ten_drills(self):
        share = self.share({"order_wrong": 1 + redpill.MISS_BOOST / (1 + redpill.MISS_PRIOR)})
        self.assertTrue(0.5 < share < 0.6, share)

    def test_many_records_tilt_but_never_make_it_a_rule(self):
        share = self.share({"order_wrong": 1 + redpill.MISS_BOOST * 50 / (50 + redpill.MISS_PRIOR)})
        self.assertTrue(0.7 < share < 0.85, share)
        self.assertTrue(self.share({"order_wrong": 1 + redpill.MISS_BOOST}) < 0.85)


class SelectionTest(Records):
    def test_the_way_of_being_wrong_is_still_not_repeated(self):
        r = self.r
        for _ in range(40):
            self.record("escaped_defect", "yes", "contradicts_decision")
        r.hr("redpill", "on", "--one-in", "1", "--difficulty", "hard")
        payload = {"candidates": [CANDIDATES["candidates"][0], CANDIDATES["candidates"][1], DROPPED] + FILLERS}
        self.assertEqual(self.seed(payload)[0], 0)
        r.hr("transition", "awaiting_design_approval")
        self.seed(payload)
        first = self.arm(random.Random(3))
        r.hr("flag", first["id"], "--by", "alice")
        for seed in range(8):
            self.seed(payload)
            again = self.arm(random.Random(seed))
            self.assertNotEqual(again["category"], first["category"], seed)
            self.assertNotEqual(again["technique"], first["technique"], seed)

    def test_a_missed_kind_is_planted_more_often_but_not_always(self):
        r = self.r
        for _ in range(30):
            self.record("escaped_defect", "yes", "order_wrong")
        r.hr("redpill", "on", "--one-in", "1", "--difficulty", "hard")
        payload = {"candidates": [CANDIDATES["candidates"][0], CANDIDATES["candidates"][1]] + FILLERS}
        self.seed(payload)
        r.hr("transition", "awaiting_design_approval")
        seen = []
        for seed in range(40):
            self.seed(payload)
            seen.append(self.arm(random.Random(seed))["category"])
        self.assertTrue(20 < seen.count("order_wrong") < 40, seen.count("order_wrong"))


if __name__ == "__main__":
    unittest.main()
