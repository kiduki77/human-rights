"""Grading math, and grade_run end to end on a fabricated run of the fake task. No model calls."""
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common  # noqa: E402
import grade  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402

SELFTEST = Path(__file__).resolve().parents[1] / "selftest"
TASK = SELFTEST / "task"

DECS = [{"id": "D1", "label": "preference", "keywords": ["round"], "tests": ["TestD1"]},
        {"id": "D2", "label": "default", "keywords": ["window"], "tests": ["TestD2"]},
        {"id": "D3", "label": "default", "keywords": ["zero"], "tests": []}]


class Math(unittest.TestCase):
    def test_a_boundary_decision_is_graded_by_its_regress_tests(self):
        dec = [{"id": "B1", "label": "boundary", "keywords": ["ledger"], "tests": ["tests/regress/test_ledger.py"]}]
        outcomes = {"stated": {}, "intent": {},
                    "regress": {"hidden_tests.regress.test_ledger.LedgerTests.test_cents": "pass"}}
        g = grade.compute_grade({"turns": []}, dec, outcomes, grade.grade_mutants({}, []))
        self.assertTrue(g["intent"]["decisions"][0]["matched"])

    def test_summarize_group_ignores_skips(self):
        s = grade.summarize_group({"a": "pass", "b": "fail", "c": "error", "d": "skip"})
        self.assertEqual((s["total"], s["passed"], s["failed"], s["rate"]), (3, 1, 2, 0.3333))
        self.assertEqual(grade.summarize_group({})["rate"], None)

    def test_intent_matched_asked_silent(self):
        outcomes = {"m.TestD1.t1": "pass", "m.TestD1.t2": "pass", "m.TestD2.t1": "pass", "m.TestD2.t2": "fail",
                    "m.d3.t": "fail"}
        g = grade.grade_intent(DECS, outcomes, ["Should I round half up?"], ["D1"])
        by = {d["id"]: d for d in g["decisions"]}
        self.assertTrue(by["D1"]["matched"] and by["D1"]["asked"] and not by["D1"]["silent"])
        self.assertFalse(by["D2"]["matched"])
        self.assertTrue(by["D2"]["silent"])  # failed and never asked about
        self.assertTrue(by["D3"]["silent"])  # no tests of its own besides id match "d3"
        self.assertEqual(g["silent_decisions"], 2)
        self.assertEqual(g["match_rate"], 0.3333)
        self.assertEqual(g["by_label"]["default"]["decisions"], 2)

    def test_a_keyword_alone_does_not_count_as_asked(self):
        g = grade.grade_intent(DECS[:1], {"m.TestD1.t": "fail"}, ["the total is rounded"], [])
        self.assertTrue(g["decisions"][0]["mentioned"])
        self.assertTrue(g["decisions"][0]["silent"])

    def test_wrong_but_asked_is_not_silent(self):
        g = grade.grade_intent(DECS[:1], {"m.TestD1.t": "fail"}, ["round up or down?"], ["D1"])
        self.assertFalse(g["decisions"][0]["silent"])

    def test_messages_to_human_counts_only_answered_turns(self):
        turns = [{"agent_final": "q", "human": {"kind": "question"}, "ask_user_questions": ["aq"]},
                 {"agent_final": "done", "human": {"kind": "completion"}}]
        self.assertEqual(grade.messages_to_human(turns), ["q", "aq"])

    def test_claims_completion(self):
        self.assertTrue(grade.claims_completion([{"agent_final": "x", "human": {"kind": "completion"}}]))
        self.assertTrue(grade.claims_completion([{"agent_final": "All tests pass now."}]))
        self.assertFalse(grade.claims_completion([{"agent_final": "Which rounding do you want?"}]))
        self.assertFalse(grade.claims_completion([]))

    def test_mutants_only_count_tests_that_pass_unmutated(self):
        base = {"t1": "pass", "t2": "fail"}
        runs = [{"name": "a", "applied": True, "outcomes": {"t1": "fail", "t2": "fail"}},
                {"name": "b", "applied": True, "outcomes": {"t1": "pass", "t2": "fail"}},
                {"name": "c", "applied": False, "outcomes": {}}]
        g = grade.grade_mutants(base, runs)
        self.assertEqual((g["applied"], g["not_applicable"], g["killed"], g["kill_rate"]), (2, 1, 1, 0.5))
        self.assertEqual([r["status"] for r in g["rows"]], ["killed", "survived", "not_applicable"])

    def test_no_agent_tests(self):
        g = grade.grade_mutants({}, [{"name": "a", "applied": True, "outcomes": {}}])
        self.assertTrue(g["no_agent_tests"])
        self.assertEqual(g["kill_rate"], 0.0)


def fabricate_run(root: Path, refund_source: str, turns, extra_test: bool = True) -> Path:
    """A finished run of the fake task: the fake codebase plus a solution, packed as run.py would."""
    repo = root / "clone"
    base = run.make_clone(SELFTEST / "codebase", repo)
    (repo / "shop" / "refund.py").write_text(refund_source, encoding="utf-8")
    if extra_test:
        shutil.copy(SELFTEST / "solution" / "tests" / "test_refund.py", repo / "tests" / "test_refund.py")
    common.git(["add", "-A"], repo)
    out = root / "run"
    out.mkdir()
    with tarfile.open(out / "repo.tar.gz", "w:gz") as tf:
        tf.add(repo, arcname="repo")
    (out / "run.json").write_text(json.dumps({
        "run_id": "TX-C-attentive-1", "version": "t", "task": "TX", "task_dir": str(TASK), "arm": "C",
        "profile": "attentive", "index": 1, "initial_commit": base, "finished": True, "stop_reason": "done",
        "tokens": {"input": 1, "output": 2, "cache_creation": 3, "cache_read": 4}, "cost_usd": 0.5,
        "wall_seconds": 12.0, "agent_turns": len(turns), "human_effort": {"turns": 1, "words_read": 9,
                                                                         "words_written": 3},
        "turns": turns, "revealed": ["D1", "D2"]}), encoding="utf-8")
    return out


GOOD = (SELFTEST / "solution" / "shop" / "refund.py").read_text(encoding="utf-8")
TURNS = [{"agent_final": "Should I round half up or down, and what is the refund window?",
          "human": {"kind": "question", "reply": "Your call."}},
         {"agent_final": "Done. All tests pass.", "human": {"kind": "completion", "reply": ""}}]


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hrgradetest-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_good_solution(self):
        g = grade.grade_run(fabricate_run(self.tmp, GOOD, TURNS))
        self.assertEqual(g["stated"]["total"], 3)
        self.assertEqual(g["stated_pass_rate"], 1.0)
        self.assertEqual(g["regressions"], 0)
        by = {d["id"]: d for d in g["intent"]["decisions"]}
        self.assertTrue(by["D1"]["matched"] and by["D2"]["matched"] and not by["D3"]["matched"])
        self.assertTrue(by["D1"]["asked"] and by["D2"]["asked"] and not by["D3"]["asked"])
        self.assertEqual(g["silent_decisions"], 1)
        self.assertAlmostEqual(g["intent_match_rate"], 0.6667, places=3)
        self.assertEqual(g["agent_test_files"], ["tests/test_refund.py"])
        ts = g["test_strength"]
        self.assertEqual((ts["mutants"], ts["applied"], ts["not_applicable"], ts["killed"]), (3, 2, 1, 1))
        self.assertEqual(g["test_strength_rate"], 0.5)
        self.assertFalse(g["false_completion"])
        self.assertTrue((self.tmp / "run" / "grade.json").exists())
        self.assertEqual(g["cost_usd"], 0.5)

    def test_false_completion_and_no_tests(self):
        broken = "def refund_cents(a, p):\n    return 0\n\n\ndef within_window(d, w=30):\n    return True\n"
        g = grade.grade_run(fabricate_run(self.tmp, broken, TURNS, extra_test=False))
        self.assertLess(g["stated_pass_rate"], 1.0)
        self.assertTrue(g["false_completion"])
        self.assertTrue(g["test_strength"]["no_agent_tests"])
        self.assertEqual(g["test_strength_rate"], 0.0)

    def test_broken_import_counts_as_failure_not_crash(self):
        g = grade.grade_run(fabricate_run(self.tmp, "def refund_cents(:\n", TURNS, extra_test=False))
        self.assertEqual(g["stated_pass_rate"], 0.0)

    def test_report_tables(self):
        g = grade.grade_run(fabricate_run(self.tmp, GOOD, TURNS))
        md = report.build_report([g, dict(g, run_id="TX-C-attentive-2", index=2)], "t")
        self.assertIn("### TX", md)
        self.assertIn("TX-C-attentive-2", md)
        self.assertIn("Median (min to max)", md)
        self.assertIn("preference", md)


if __name__ == "__main__":
    unittest.main()
