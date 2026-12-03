"""The run.py turn loop with the Claude CLI and the simulated human replaced by scripts. No model calls."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run  # noqa: E402

SELFTEST = Path(__file__).resolve().parents[1] / "selftest"


def agent_output(text, cost=0.1, subtype="success", is_error=False):
    return "\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "session_id": "sid"},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}},
        {"type": "result", "subtype": subtype, "is_error": is_error, "result": text, "session_id": "sid",
         "total_cost_usd": cost, "usage": {"input_tokens": 1, "output_tokens": 1}}])


class Loop(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hrlooptest-"))
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def go(self, agent_texts, verdicts, arm="C", **kw):
        agent_iter, human_iter = iter(agent_texts), iter(verdicts)

        spent = [0.0]

        def fake_claude(args, prompt, cwd, env, timeout=0):
            # like the CLI: total_cost_usd is cumulative over the resumed session
            self.calls.append((args, prompt))
            item = next(agent_iter)
            text, cost = item if isinstance(item, tuple) else (item, 0.1)
            spent[0] += cost
            if text == "LOGIN_EXPIRED":
                return 1, agent_output("Failed to authenticate: OAuth session expired", spent[0], is_error=True), ""
            return 0, agent_output(text, spent[0]), ""

        def fake_human(profile, decisions, history, latest, **k):
            v = next(human_iter)
            return {"revealed": [], "fallback": False, "cost_usd": 0.01, "raw": "", **v}

        opts = dict(model="m", human_model="m", version="t", budget=5.0, max_turns=40,
                    codebase=SELFTEST / "codebase", results_root=self.tmp / "res", plugin_dir=Path("/plug"))
        opts.update(kw)
        with mock.patch.object(run, "run_claude", fake_claude), mock.patch.object(run.human_mod, "respond", fake_human), \
                mock.patch.object(run, "make_config_dir", lambda parent, name="x": parent / name), \
                mock.patch.object(run, "sync_credentials", lambda cfg: None):
            out = run.run_one(SELFTEST / "task", arm, "attentive", 1, **opts)
        return out, json.loads((out / "run.json").read_text(encoding="utf-8"))

    def test_question_then_approval_then_done(self):
        out, r = self.go(["Which rounding?", "Plan. Approve?", "Done."],
                         [{"kind": "question", "reply": "Half up.", "revealed": ["D1"]},
                          {"kind": "approval", "reply": "Approved."},
                          {"kind": "completion", "reply": ""}])
        self.assertEqual(r["stop_reason"], "done")
        self.assertTrue(r["finished"])
        self.assertEqual(r["agent_turns"], 3)
        self.assertEqual(r["revealed"], ["D1"])
        self.assertEqual(r["human_effort"]["turns"], 2)
        self.assertEqual(r["human_effort"]["words_written"], 3)
        self.assertAlmostEqual(r["cost_usd"], 0.3)
        self.assertTrue(self.calls[0][1].startswith("/hrs:new "))
        self.assertEqual(self.calls[1][1], "Half up.")
        self.assertIn("--session-id", self.calls[0][0])
        self.assertIn("--resume", self.calls[1][0])
        for f in ("run.json", "final.diff", "repo.tar.gz", "transcripts/turn-03.jsonl", "human/turn-01.json"):
            self.assertTrue((out / f).exists(), f)

    def test_errored_turn_stops_the_run_without_asking_the_human(self):
        _, r = self.go(["Which rounding?", "LOGIN_EXPIRED"], [{"kind": "question", "reply": "Half up."}])
        self.assertEqual(r["stop_reason"], "agent_error")
        self.assertFalse(r["finished"])
        self.assertNotIn("human", r["turns"][-1])

    def test_turn_cap(self):
        _, r = self.go(["q"] * 3, [{"kind": "question", "reply": "Your call."}] * 3, max_turns=3)
        self.assertEqual(r["stop_reason"], "turn_cap")
        self.assertFalse(r["finished"])
        self.assertEqual(r["agent_turns"], 3)

    def test_budget_cap_stops_before_asking_the_human(self):
        _, r = self.go([("expensive", 6.0)], [], budget=5.0)
        self.assertEqual(r["stop_reason"], "budget")
        self.assertEqual(r["agent_turns"], 1)

    def test_arm_a_sends_request_unchanged(self):
        self.go(["Done."], [{"kind": "completion", "reply": ""}], arm="A")
        request = (SELFTEST / "task" / "request.md").read_text(encoding="utf-8").strip()
        self.assertEqual(self.calls[0][1], request)

    def test_existing_run_dir_is_never_overwritten(self):
        self.go(["Done."], [{"kind": "completion", "reply": ""}])
        with self.assertRaises(SystemExit):
            self.go(["Done."], [{"kind": "completion", "reply": ""}])


if __name__ == "__main__":
    unittest.main()
