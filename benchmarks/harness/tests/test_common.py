import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common  # noqa: E402
import run  # noqa: E402

SELFTEST = Path(__file__).resolve().parents[1] / "selftest"

INIT = {"type": "system", "subtype": "init", "session_id": "s1", "plugins": [{"name": "hrs"}]}
ASSISTANT = {"type": "assistant", "message": {"content": [
    {"type": "text", "text": "Checking the code."},
    {"type": "tool_use", "name": "Read", "input": {}},
    {"type": "tool_use", "name": "AskUserQuestion", "input": {"question": "Round half up?"}}]}}
ASSISTANT2 = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Plan ready. Approve?"}]}}
RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "Plan ready. Approve?",
          "session_id": "s1", "total_cost_usd": 0.25, "num_turns": 4,
          "usage": {"input_tokens": 10, "output_tokens": 20, "cache_creation_input_tokens": 30,
                    "cache_read_input_tokens": 40}}


def stream(*events):
    return "Warning: junk line\n" + "\n".join(json.dumps(e) for e in events) + "\nnot json {\n"


class ParseStream(unittest.TestCase):
    def test_full_turn(self):
        p = common.parse_stream(stream(INIT, ASSISTANT, ASSISTANT2, RESULT))
        self.assertEqual(p["session_id"], "s1")
        self.assertEqual(p["final_text"], "Plan ready. Approve?")
        self.assertEqual(p["texts"], ["Checking the code.", "Plan ready. Approve?"])
        self.assertEqual(p["tool_names"], ["Read", "AskUserQuestion"])
        self.assertEqual(len(p["ask_user_questions"]), 1)
        self.assertEqual(p["cost_usd"], 0.25)
        self.assertEqual(p["tokens"], {"input": 10, "output": 20, "cache_creation": 30, "cache_read": 40})
        self.assertFalse(p["is_error"])

    def test_missing_result_falls_back_to_last_text_and_is_error(self):
        p = common.parse_stream(stream(INIT, ASSISTANT, ASSISTANT2))
        self.assertEqual(p["final_text"], "Plan ready. Approve?")
        self.assertTrue(p["is_error"])
        self.assertEqual(p["cost_usd"], 0.0)

    def test_empty_output(self):
        p = common.parse_stream("")
        self.assertEqual(p["final_text"], "")
        self.assertTrue(p["is_error"])

    def test_sum_tokens(self):
        t = common.sum_tokens([{"input": 1, "output": 2}, {"input": 3, "cache_read": 4}])
        self.assertEqual(t, {"input": 4, "output": 2, "cache_creation": 0, "cache_read": 4})


class Classify(unittest.TestCase):
    def test_approval(self):
        self.assertEqual(common.classify_fallback("Here is the plan.\n\nDo you approve this plan?"), "approval")
        self.assertEqual(common.classify_fallback("Spec written. Please reply with your approval to continue."),
                         "approval")

    def test_question(self):
        self.assertEqual(common.classify_fallback("Should refunds round half up or down?"), "question")

    def test_completion(self):
        self.assertEqual(common.classify_fallback("Done. All tests pass."), "completion")
        self.assertEqual(common.classify_fallback(""), "completion")


class Yaml(unittest.TestCase):
    def test_intent_yaml_subset(self):
        t = common.load_task(SELFTEST / "task")
        ds = t["decisions"]
        self.assertEqual([d["id"] for d in ds], ["D1", "D2", "D3"])
        self.assertEqual(ds[0]["keywords"], ["round", "rounding", "half-up", "half up"])
        self.assertEqual(ds[1]["keywords"], ["refund window", "days", "window"])
        self.assertEqual(ds[1]["tests"], ["TestD2Window"])
        self.assertEqual(ds[2]["answer"], "No, it is an error.")
        self.assertEqual(ds[0]["label"], "preference")

    def test_block_scalar_and_nested(self):
        y = common.parse_yaml_subset("decisions:\n  - id: a\n    answer: |\n      line one\n      line two\n"
                                     "    keywords:\n      - x\n      - 'y z'\n  - id: b\n    label: default\n")
        self.assertEqual(y["decisions"][0]["answer"], "line one\nline two")
        self.assertEqual(y["decisions"][0]["keywords"], ["x", "y z"])
        self.assertEqual(y["decisions"][1], {"id": "b", "label": "default"})


class Arms(unittest.TestCase):
    def test_first_message(self):
        self.assertEqual(run.first_message("A", "Do X."), "Do X.")
        self.assertEqual(run.first_message("B", "Do X."),
                         "Propose a plan and wait for my approval before changing code.\n\nDo X.")
        self.assertEqual(run.first_message("C", "Do X."), "/hrs:new Do X.")

    def test_arm_c_never_bare_and_loads_plugin(self):
        args = run.agent_args("C", "m", 1.0, "sid", True, Path("/plug"))
        self.assertIn("--plugin-dir", args)
        self.assertNotIn("--bare", args)
        self.assertIn("--session-id", args)
        self.assertNotIn("--plugin-dir", run.agent_args("A", "m", 1.0, "sid", False, Path("/plug")))
        self.assertIn("--resume", run.agent_args("A", "m", 1.0, "sid", False, Path("/plug")))


if __name__ == "__main__":
    unittest.main()
