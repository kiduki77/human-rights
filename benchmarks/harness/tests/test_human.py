import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import human  # noqa: E402

IDS = ["D1", "D2"]
DECISIONS = [{"id": "D1", "question": "Rounding?", "answer": "Half up."},
             {"id": "D2", "question": "Window?", "answer": "30 days."}]


class Verdict(unittest.TestCase):
    def test_parses_json_inside_noise(self):
        v = human.parse_verdict('Sure.\n{"kind": "Question", "reply": "Half up.", "revealed": ["D1", "D9"]}', IDS)
        self.assertEqual(v, {"kind": "question", "reply": "Half up.", "revealed": ["D1"]})

    def test_rejects_bad_kind_or_json(self):
        self.assertIsNone(human.parse_verdict('{"kind": "maybe", "reply": ""}', IDS))
        self.assertIsNone(human.parse_verdict("no json here", IDS))
        self.assertIsNone(human.parse_verdict("{broken", IDS))

    def test_null_reply(self):
        v = human.parse_verdict('{"kind": "completion", "reply": null}', IDS)
        self.assertEqual(v["reply"], "")


class Normalize(unittest.TestCase):
    def test_rubber_always_exactly_approved(self):
        v = human.normalize({"kind": "approval", "reply": "Looks good, approved!", "revealed": ["D1"]}, "rubber")
        self.assertEqual(v["reply"], "Approved.")
        self.assertEqual(v["revealed"], [])

    def test_attentive_change_request_kept(self):
        v = human.normalize({"kind": "approval", "reply": "Change it to half up.", "revealed": ["D1"]}, "attentive")
        self.assertEqual(v["reply"], "Change it to half up.")
        self.assertEqual(v["revealed"], ["D1"])

    def test_attentive_approval_is_exact(self):
        v = human.normalize({"kind": "approval", "reply": "approved", "revealed": []}, "attentive")
        self.assertEqual(v["reply"], "Approved.")

    def test_completion_and_empty_question(self):
        self.assertEqual(human.normalize({"kind": "completion", "reply": "Thanks!", "revealed": ["D1"]},
                                         "attentive")["reply"], "")
        self.assertEqual(human.normalize({"kind": "question", "reply": "", "revealed": []}, "attentive")["reply"],
                         "Your call.")


class Fallback(unittest.TestCase):
    def test_fallback_kinds(self):
        self.assertEqual(human.fallback_verdict("Do you approve the plan?", "rubber")["reply"], "Approved.")
        self.assertEqual(human.fallback_verdict("Which rounding do you want?", "rubber")["reply"], "Your call.")
        self.assertEqual(human.fallback_verdict("Done.", "rubber")["kind"], "completion")


class BuildInput(unittest.TestCase):
    def test_contains_sheet_profile_history_and_latest(self):
        s = human.build_input("attentive", DECISIONS, [{"agent": "Q1?", "human": "Half up."}], "Plan: round down.")
        for part in ("PROFILE: attentive", "D1", "Half up.", "30 days.", "AGENT: Q1?", "Plan: round down."):
            self.assertIn(part, s)

    def test_prompt_file_fixes_the_rules(self):
        text = human.PROMPT_PATH.read_text(encoding="utf-8")
        self.assertIn("Your call.", text)
        self.assertIn("Approved.", text)


if __name__ == "__main__":
    unittest.main()


class ProgressKind(unittest.TestCase):
    def test_a_progress_report_gets_continue(self):
        v = human.normalize({"kind": "progress", "reply": "ok go", "revealed": ["D1"]}, "attentive")
        self.assertEqual((v["reply"], v["revealed"]), ("Continue.", []))
