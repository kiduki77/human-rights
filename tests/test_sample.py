import json
import random
import unittest
from unittest import mock

from helpers import L0_AXES, L3_AXES, ONE, Repo, no_terminal
from test_guard_and_docs import guard
from runtime import sample
from runtime.state import machine
from runtime.state.store import Workspace

L1_AXES = json.dumps({
    **{k: {"score": 0, "basis": "one stylesheet", "confirmed": True, "confidence": "high"}
       for k in ("ambiguity", "architecture", "risk", "verification", "dependency")},
    "scope": {"score": 1, "basis": "LoginCard.css, shared by two pages", "confirmed": True, "confidence": "high"},
})
PICK = mock.patch("runtime.sample.roll", return_value=True)
SKIP = mock.patch("runtime.sample.roll", return_value=False)


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")

    def tearDown(self):
        self.r.cleanup()

    def start(self, axes=L1_AXES, title="Center login card"):
        self.r.hr("new", title)
        code, out = self.r.hr("classify", "--axes", axes)
        self.assertEqual(code, 0, out)
        return out

    def finish(self, path="src/LoginCard.css"):
        r = self.r
        self.assertEqual(r.hr("transition", "executing")[0], 0)
        r.write(path, ".card { margin: 0 auto; }\n")
        self.assertEqual(r.hr("verify", "--adhoc", 'python -c "pass"', "--title", "lint")[0], 0)
        self.assertEqual(r.hr("transition", "verifying_tasks")[0], 0)
        code, out = r.hr("transition", "completed")
        self.assertEqual(code, 0, out)

    def internal(self, fid="FEAT-001"):
        return self.r.feature_dir(fid) / ".internal"

    def feat(self, n=1):
        return Workspace(self.r.root).resolve(f"FEAT-{n:03d}")

    def kinds(self, n=1):
        return [e["event"] for e in self.feat(n).events()]


class RollTest(Base):
    def test_roll_is_one_in_n_and_follows_the_seed(self):
        rng = random.Random(7)
        hits = sum(sample.roll(20, rng) for _ in range(4000))
        self.assertTrue(120 < hits < 280, hits)
        self.assertEqual([sample.roll(20, random.Random(3)) for _ in range(3)], [sample.roll(20, random.Random(3))] * 3)
        self.assertTrue(all(sample.roll(1) for _ in range(5)))

    def test_default_is_one_in_twenty_and_zero_turns_it_off(self):
        ws = Workspace(self.r.root)
        self.assertEqual(sample.one_in(ws), 20)
        self.r.write(".human-rights/config.yaml", "grading_sample:\n  one_in: 0\n")
        self.assertEqual(sample.one_in(Workspace(self.r.root)), 0)
        with PICK as roll:
            self.start()
        roll.assert_not_called()
        self.assertFalse((self.internal() / "grading-sample.json").exists())

    def test_an_ungated_grade_is_rolled_once_with_the_configured_n(self):
        self.r.write(".human-rights/config.yaml", "grading_sample:\n  one_in: 5\n")
        with PICK as roll:
            self.start()
        roll.assert_called_once_with(5, None)
        data = json.loads((self.internal() / "grading-sample.json").read_text(encoding="utf-8"))
        self.assertEqual((data["picked"], data["one_in"]), (True, 5))

    def test_a_gated_grade_is_not_rolled(self):
        with PICK as roll:
            self.start(L3_AXES)
        roll.assert_not_called()

    def test_classifying_again_cannot_roll_again(self):
        with SKIP as skip:
            self.start()
        with PICK as pick:
            for axes in (L1_AXES, L0_AXES, L1_AXES):
                self.assertEqual(self.r.hr("classify", "--axes", axes)[0], 0)
        skip.assert_called_once()
        pick.assert_not_called()
        data = json.loads((self.internal() / "grading-sample.json").read_text(encoding="utf-8"))
        self.assertFalse(data["picked"])

    def test_going_up_and_back_down_keeps_the_first_roll(self):
        with PICK:
            self.start()
        with SKIP as skip:
            self.r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
            self.r.hr("classify", "--axes", L1_AXES)
        skip.assert_not_called()
        self.assertTrue(json.loads((self.internal() / "grading-sample.json").read_text(encoding="utf-8"))["picked"])


class HiddenUntilDoneTest(Base):
    def test_nothing_the_agent_sees_before_it_scores_shows_the_pick(self):
        with PICK:
            out = self.start()
        r = self.r
        seen = [out, r.hr("status")[1], r.hr("status", "--json")[1], r.hr("log")[1], r.hr("sample")[1],
                r.hr("sample", "--json")[1], r.hr("metrics")[1], r.hr("metrics", "--json")[1],
                r.hr("metrics", "--all")[1], r.hr("list")[1],
                (self.internal() / "state.json").read_text(encoding="utf-8"),
                (self.internal() / "events.jsonl").read_text(encoding="utf-8")]
        for text in seen:
            self.assertNotIn("grading_sampled", text)
            self.assertNotIn("picked", text)
            self.assertNotIn("ungated decisions to review", text)
        self.assertEqual(self.kinds().count("grading_sampled"), 0)
        code, out = r.hr("sample", "show", "FEAT-001")
        self.assertEqual(code, 2)
        self.assertIn("no sampled decision", out)

    def test_a_picked_and_a_passed_over_feature_look_the_same_until_done(self):
        def trace(roll):
            r = Repo()
            try:
                r.hr("init")
                with roll:
                    r.hr("new", "Center login card")
                    r.hr("classify", "--axes", L1_AXES)
                    r.hr("transition", "executing")
                parts = [r.hr("status", "--json")[1], r.hr("sample", "--json")[1], r.hr("log")[1]]
                return [[e["event"] for e in Workspace(r.root).resolve("FEAT-001").events()]] + [
                    p.replace(r.state()["created_at"], "T") for p in parts[1:2]]
            finally:
                r.cleanup()
        self.assertEqual(trace(PICK), trace(SKIP))

    def test_the_agent_may_not_read_or_write_the_pick(self):
        for cmd in ("cat .human-rights/groups/GRP-1/features/FEAT-001/.internal/grading-sample.json",
                    "echo '{}' > FEAT-001/.internal/grading-sample.json", "rm FEAT-001/.internal/grading-sample.json"):
            self.assertEqual(guard("Bash", command=cmd), "deny", cmd)
        self.assertEqual(guard("Read", file_path="x/.internal/grading-sample.json"), "deny")
        self.assertEqual(guard("Grep", path="x/.internal/grading-sample.json", pattern="picked"), "deny")
        self.assertEqual(guard("Write", file_path="x/.internal/grading-sample.json"), "deny")
        self.assertEqual(guard("Bash", command=".human-rights/hr sample show FEAT-001"), "allow")

    def test_the_answer_is_a_human_decision(self):
        self.assertEqual(guard("Bash", command=".human-rights/hr sample answer FEAT-001 yes"), "deny")
        self.assertEqual(guard("PowerShell", command=".human-rights\\hr.cmd sample answer FEAT-001 no"), "deny")
        self.assertEqual(guard("Bash", command='.human-rights/hr sample answer FEAT-001 yes --quote "yes"'), "allow")


class AskLaterTest(Base):
    def picked_and_done(self):
        with PICK:
            self.start()
        self.finish()

    def test_a_picked_decision_is_logged_and_listed_when_the_feature_is_done(self):
        self.picked_and_done()
        self.assertIn("grading_sampled", self.kinds())
        code, out = self.r.hr("status")
        self.assertIn("ungated decisions to review: FEAT-001", out)
        self.assertEqual(json.loads(self.r.hr("status", "--json")[1])["grading_samples"], [self.feat().id])
        self.assertIn(f"{self.feat().id}  waiting", self.r.hr("sample")[1])

    def test_a_passed_over_decision_is_never_listed(self):
        with SKIP:
            self.start()
        self.finish()
        self.assertNotIn("grading_sampled", self.kinds())
        self.assertEqual(sample.pending(Workspace(self.r.root)), [])

    def test_a_feature_regraded_above_l1_is_not_asked(self):
        with PICK:
            self.start()
        self.r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        sample.on_completed(self.feat())
        self.assertEqual(sample.pending(Workspace(self.r.root)), [])

    def test_the_next_gate_the_human_sees_names_the_waiting_decisions(self):
        self.picked_and_done()
        ws = Workspace(self.r.root)
        f = ws.resolve("FEAT-001")
        for state in ("awaiting_design_approval", "awaiting_final_approval", "awaiting_split_approval"):
            text = machine.next_human_decision(f, {"state": state})
            self.assertIn("FEAT-001", text, state)
            self.assertIn("hr sample show", text)
        self.assertIsNone(machine.next_human_decision(f, {"state": "executing"}))
        self.assertIn("게이트", machine.next_human_decision(f, {"state": "awaiting_final_approval"}, "ko"))

    def test_show_puts_the_six_scores_and_evidence_next_to_the_diff(self):
        self.picked_and_done()
        code, out = self.r.hr("sample", "show", "FEAT-001")
        self.assertEqual(code, 0, out)
        for label in ("intent ambiguity", "change scope", "architecture impact", "risk", "verification difficulty",
                      "dependency complexity"):
            self.assertIn(label, out)
        self.assertIn("LoginCard.css, shared by two pages", out)
        self.assertIn("+.card { margin: 0 auto; }", out)
        self.assertIn("src/LoginCard.css", out)
        self.assertIn("not committed", out)
        self.assertIn("Would you have wanted a gate here?", out)
        data = json.loads(self.r.hr("sample", "show", "FEAT-001", "--json")[1])
        self.assertEqual(data["mode"], "L1")
        self.assertIn("+.card", data["diff"])

    def test_the_diff_is_kept_when_the_work_is_committed_later(self):
        self.picked_and_done()
        self.r.commit("center the login card")
        self.assertIn("+.card { margin: 0 auto; }", self.r.hr("sample", "show", "FEAT-001")[1])

    def test_working_files_of_the_runtime_are_not_in_the_diff(self):
        self.picked_and_done()
        self.assertNotIn(".human-rights", json.loads(self.r.hr("sample", "show", "FEAT-001", "--json")[1])["diff"])


class AnswerTest(Base):
    def picked_and_done(self, title="Center login card", path="src/LoginCard.css"):
        with PICK:
            self.start(title=title)
        self.finish(path)

    def test_the_answer_needs_the_humans_own_words(self):
        self.picked_and_done()
        with no_terminal():
            code, out = self.r.hr("sample", "answer", "FEAT-001", "yes", "--by", "alice")
            self.assertEqual(code, 3, out)
            code, out = self.r.hr("sample", "answer", "FEAT-001", "yes", "--quote", "yes please")
            self.assertEqual(code, 3, out)
        self.assertNotIn("grading_sample_answered", self.kinds())

    def test_a_reply_from_before_the_decision_was_ready_does_not_count(self):
        self.r.say("yes, I would have wanted a gate")
        self.picked_and_done()
        data = json.loads((self.internal() / "grading-sample.json").read_text(encoding="utf-8"))
        data["ready"]["at"] = "2999-01-01T00:00:00Z"
        (self.internal() / "grading-sample.json").write_text(json.dumps(data), encoding="utf-8")
        with no_terminal():
            code, out = self.r.hr("sample", "answer", "FEAT-001", "yes", "--quote", "yes, I would have wanted a gate")
        self.assertEqual(code, 3, out)
        self.assertIn("predates", out)

    def test_yes_is_recorded_with_the_quote_and_counted_as_an_under_grade(self):
        self.picked_and_done()
        self.r.say("Yes, this one should have had a gate")
        with no_terminal():
            code, out = self.r.hr("sample", "answer", "FEAT-001", "yes", "--quote", "this one should have had a gate")
        self.assertEqual(code, 0, out)
        self.assertIn("under-grade", out)
        ev = [e for e in self.feat().events() if e["event"] == "grading_sample_answered"]
        self.assertEqual(len(ev), 1)
        self.assertTrue(ev[0]["under_graded"])
        self.assertEqual((ev[0]["via"], ev[0]["quote"]), ("chat", "this one should have had a gate"))
        self.assertTrue(ev[0]["actor"].startswith("human:"))
        self.assertEqual(self.feat().verify_chain(), [])
        self.assertNotIn("ungated decisions to review", self.r.hr("status")[1])
        self.assertEqual(sample.pending(Workspace(self.r.root)), [])

    def test_an_answer_is_final(self):
        self.picked_and_done()
        self.assertEqual(self.r.hr("sample", "answer", "FEAT-001", "no", "--by", "alice")[0], 0)
        code, out = self.r.hr("sample", "answer", "FEAT-001", "yes", "--by", "alice")
        self.assertEqual(code, 2)
        self.assertIn("already answered", out)

    def test_answer_must_be_yes_or_no_and_the_decision_must_be_ready(self):
        self.picked_and_done()
        self.assertEqual(self.r.hr("sample", "answer", "FEAT-001", "maybe", "--by", "alice")[0], 2)
        self.assertEqual(self.r.hr("sample", "answer", "FEAT-001", "--by", "alice")[0], 2)
        self.assertEqual(self.r.hr("sample", "answer", "--by", "alice")[0], 2)
        self.r.hr("new", "Another", "--slug", "another")
        self.assertEqual(self.r.hr("sample", "answer", "FEAT-002", "yes", "--by", "alice")[0], 2)


class RateTest(Base):
    def run_one(self, title, path, picked=True):
        with PICK if picked else SKIP:
            self.r.hr("new", title)
            self.r.hr("classify", "--axes", L1_AXES)
        self.r.hr("transition", "executing")
        self.r.write(path, f"{title}\n")
        self.r.hr("verify", "--adhoc", 'python -c "pass"', "--title", "lint")
        self.r.hr("transition", "verifying_tasks")
        code, out = self.r.hr("transition", "completed")
        self.assertEqual(code, 0, out)
        self.r.commit(title)

    def test_metrics_report_the_rate_with_the_sample_size(self):
        self.run_one("one", "src/a.css")
        self.run_one("two", "src/b.css")
        self.run_one("three", "src/c.css")
        self.run_one("four", "src/d.css", picked=False)
        ws = Workspace(self.r.root)
        self.assertEqual(sample.pending(ws), [ws.resolve(f"FEAT-00{n}").id for n in (1, 2, 3)])
        out = self.r.hr("metrics", "--all")[1]
        self.assertIn("no answer yet (3 waiting)", out)
        for fid, verdict in (("FEAT-001", "yes"), ("FEAT-002", "no"), ("FEAT-003", "yes")):
            self.assertEqual(self.r.hr("sample", "answer", fid, verdict, "--by", "alice")[0], 0)
        s = sample.workspace_stats(ws)
        self.assertEqual((s["sampled"], s["answered"], s["under_graded"], s["pending"]), (3, 3, 2, 0))
        self.assertEqual(s["rate"], 0.667)
        self.assertTrue(s["small_sample"])
        self.assertEqual(s["by_mode"]["L1"], {"answered": 3, "under_graded": 2})
        out = self.r.hr("metrics", "--all")[1]
        self.assertIn("2 of 3 sampled ungated decisions", out)
        self.assertIn("rate 0.667, small sample", out)
        data = json.loads(self.r.hr("metrics", "--all", "--json")[1])
        self.assertEqual((data["grading_sample"]["answered"], data["grading_sample"]["rate"]), (3, 0.667))
        one = json.loads(self.r.hr("metrics", "-f", "FEAT-001", "--json")[1])
        self.assertEqual((one["grading_sample"]["answered"], one["grading_sample"]["rate"]), (1, 1.0))

    def test_a_no_answer_counts_in_the_sample_and_not_as_an_under_grade(self):
        self.run_one("one", "src/a.css")
        self.r.hr("sample", "answer", "FEAT-001", "no", "--by", "alice")
        s = sample.workspace_stats(Workspace(self.r.root))
        self.assertEqual((s["answered"], s["under_graded"], s["rate"]), (1, 0, 0.0))

    def test_a_yes_changes_nothing_else(self):
        self.run_one("one", "src/a.css")
        before = (self.r.state()["mode"], self.r.state()["required_gates"])
        self.r.hr("sample", "answer", "FEAT-001", "yes", "--by", "alice")
        self.assertEqual((self.r.state()["mode"], self.r.state()["required_gates"]), before)
        self.r.hr("new", "next")
        out = self.r.hr("classify", "--axes", L1_AXES)[1]
        self.assertIn("mode: L1", out)

    def test_a_large_sample_is_not_called_small(self):
        s = sample.stats([])
        self.assertIsNone(s["rate"])
        self.assertIn("no ungated decision", sample.fmt(s))
        big = {"sampled": 30, "answered": 25, "pending": 5, "under_graded": 5, "rate": 0.2, "small_sample": False}
        self.assertNotIn("small sample", sample.fmt(big))


if __name__ == "__main__":
    unittest.main()
