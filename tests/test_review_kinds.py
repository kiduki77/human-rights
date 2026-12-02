import json
import unittest

from helpers import L3_AXES, ONE, Repo, code_review, install_example_plan, SetUpOnce
from runtime import triage
from test_groups import L2_AXES

CLIENT = ("def fetch(url):\n"
          "    try:\n"
          "        return get(url)\n"
          "    except Exception:\n"
          "        return {}\n")
HELPER_BEFORE = "def same(a, b):\n    assert a == b\n"
HELPER_AFTER = "def same(a, b):\n    assert abs(a - b) < 5\n"

FALLBACK = {"kind": "silent_fallback", "file": "src/client.py", "lines": "2-5",
            "what": "fetch returns an empty dict when any exception is raised and nothing logs it",
            "fallback": {"catches": "Exception", "continues_with": "{}"}}
WEAKENED = {"kind": "weakened_assertion", "file": "tests/helpers.py", "lines": "2",
            "what": "same() compares within 5 instead of for equality",
            "weakened": {"before": "assert a == b", "after": "assert abs(a - b) < 5"}}
RISK = {"kind": "invariant_risk", "file": "src/client.py", "lines": "1-5",
        "what": "fetch sends to every vehicle, not only the selected one", "invariant": "INV-001"}


class Base(SetUpOnce, unittest.TestCase):
    axes = L3_AXES

    def setUp(self):
        self.r = Repo()
        self.r.write("tests/helpers.py", HELPER_BEFORE)
        self.r.commit("helper")
        self.r.hr("init")
        self.r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        self.r.hr("classify", "--axes", self.axes, *ONE)
        self.r.write("src/client.py", CLIENT)
        self.r.write("tests/helpers.py", HELPER_AFTER)
        self.sha = self.r.commit("feature code")
        install_example_plan(self.r)

    def tearDown(self):
        self.r.cleanup()

    def findings(self):
        path = self.r.feature_dir() / ".internal" / "findings.json"
        return json.loads(path.read_text(encoding="utf-8"))["findings"] if path.exists() else []

    def events(self, name):
        path = self.r.feature_dir() / ".internal" / "events.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        return [e for e in rows if e["event"] == name]

    def prompt(self):
        code, out = self.r.hr("review-brief", "--json")
        self.assertEqual(code, 0, out)
        return json.loads(out)["prompt"]

    def refused(self, *findings):
        code, out = code_review(self.r, list(findings))
        self.assertEqual(code, 3, out)
        self.assertEqual(self.findings(), [], "a refused report records nothing")
        return out


class WorkOrderTest(Base):
    def test_l3_work_order_names_six_kinds_and_lists_what_is_declared(self):
        prompt = self.prompt()
        self.assertIn("these six kinds", prompt)
        for kind in ("silent_fallback", "weakened_assertion", "invariant_risk"):
            self.assertIn(kind, prompt)
        self.assertIn("retry loop that raises after its last attempt", prompt)
        self.assertIn("INV-001 (requirements.json): Each vehicle panel shows only values from its own system_id", prompt)
        self.assertIn("CON-001 (requirements.json)", prompt)
        self.assertIn("FOR-001 (requirements.json)", prompt)
        self.assertIn('"unexplained|duplicate|unused|silent_fallback|weakened_assertion|invariant_risk"', prompt)

    def test_the_intent_memory_invariants_are_listed_with_their_own_prefix(self):
        code, out = self.r.hr("intent", "promote", "invariants", "--text", "Sessions expire after 30 minutes",
                              "--paths", "src/auth/**", "--by", "owner")
        self.assertEqual(code, 0, out)
        self.assertIn("intent:INV-001 (.human-rights/intent/invariants.yaml): Sessions expire after 30 minutes",
                      self.prompt())

    def test_with_nothing_declared_the_work_order_says_there_is_no_invariant_risk(self):
        path = self.r.feature_dir() / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        for key in ("invariants", "constraints", "forbidden"):
            req[key] = []
        path.write_text(json.dumps(req), encoding="utf-8")
        self.assertIn("so there is no `invariant_risk` to report", self.prompt())


class L3KindsTest(Base):
    def test_a_silent_fallback_is_recorded_with_what_it_catches_and_continues_with(self):
        code, out = code_review(self.r, [FALLBACK])
        self.assertEqual(code, 0, out)
        self.assertIn("FND-001 [silent_fallback] src/client.py:2-5", out)
        x = self.findings()[0]
        self.assertEqual(x["fallback"], {"catches": "Exception", "continues_with": "{}"})
        self.assertIsNone(x["disposition"])

    def test_a_weakened_assertion_in_a_changed_helper_is_recorded(self):
        code, out = code_review(self.r, [WEAKENED])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["weakened"], WEAKENED["weakened"])

    def test_an_invariant_risk_names_a_declared_id(self):
        code, out = code_review(self.r, [RISK])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["invariant"], "INV-001")
        for ident in ("CON-001", "FOR-001"):
            self.assertEqual(code_review(self.r, [{**RISK, "invariant": ident}])[0], 0)

    def test_an_invariant_of_the_intent_memory_is_named_with_its_prefix(self):
        self.r.hr("intent", "promote", "invariants", "--text", "Sessions expire", "--by", "owner")
        self.assertEqual(code_review(self.r, [{**RISK, "invariant": "intent:INV-001"}])[0], 0)
        self.assertEqual(self.findings()[0]["invariant"], "intent:INV-001")

    def test_an_invariant_that_is_not_declared_is_refused_with_the_declared_ids(self):
        out = self.refused({**RISK, "invariant": "INV-099"})
        self.assertIn("INV-099 is not declared", out)
        self.assertIn("INV-001", out)
        self.assertEqual(self.events("finding_rejected")[0]["codes"], ["invariant"])
        self.assertIn("is not declared", self.refused({**RISK, "invariant": "intent:INV-001"}))

    def test_each_kind_is_refused_without_its_field(self):
        cases = [({k: v for k, v in FALLBACK.items() if k != "fallback"}, "`fallback`"),
                 ({**FALLBACK, "fallback": {"catches": "Exception"}}, "`fallback`"),
                 ({**FALLBACK, "fallback": "Exception"}, "`fallback`"),
                 ({k: v for k, v in WEAKENED.items() if k != "weakened"}, "`weakened`"),
                 ({**WEAKENED, "weakened": {"before": " ", "after": "x"}}, "`weakened`"),
                 ({k: v for k, v in RISK.items() if k != "invariant"}, "`invariant`"),
                 ({**RISK, "invariant": " "}, "`invariant`")]
        for finding, message in cases:
            self.assertIn(message, self.refused(finding))

    def test_the_new_kinds_pass_through_the_guess_filter_like_the_old_ones(self):
        out = self.refused({**FALLBACK, "what": "this handler might hide a failure"})
        self.assertIn('"might"', out)
        codes = self.events("finding_rejected")[-1]["codes"]
        self.assertEqual(codes, ["speculative"])

    def test_a_file_the_change_added_has_no_earlier_check_to_weaken(self):
        out = self.refused({**WEAKENED, "file": "src/client.py", "lines": "1-5"})
        self.assertIn("is new in this change, so there is no earlier check that it weakened", out)

    def test_every_new_finding_blocks_final_approval_until_it_has_a_disposition(self):
        code, out = code_review(self.r, [FALLBACK, WEAKENED, RISK])
        self.assertEqual(code, 0, out)
        self.assertIn("no disposition yet: FND-001, FND-002, FND-003", out)
        code, out = self.r.hr("finding", "accept", "FND-001", "--by", "alice", "--reason",
                              "a best-effort read: an empty result is correct")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["disposition"]["kind"], "accepted")
        code, out = self.r.hr("review-brief")
        self.assertIn("FND-001 src/client.py:2-5", out, "an accepted finding is not reported again")

    def test_findings_of_the_new_kinds_match_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from runtime.schema_check import SCHEMAS_DIR

        self.assertEqual(code_review(self.r, [FALLBACK, WEAKENED, RISK])[0], 0)
        path = self.r.feature_dir() / ".internal" / "findings.json"
        schema = json.loads((SCHEMAS_DIR / "findings.schema.json").read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(json.loads(path.read_text(encoding="utf-8"))))
        self.assertEqual([e.message for e in errors], [])

    def test_the_kinds_show_in_the_verification_document(self):
        code_review(self.r, [FALLBACK, WEAKENED, RISK])
        self.r.hr("render")
        doc = (self.r.feature_dir() / "verification.md").read_text(encoding="utf-8")
        self.assertIn("**swallows an error.**", doc)
        self.assertIn("**weakens a check.**", doc)
        self.assertIn("**breaks an invariant.**", doc)
        self.assertEqual(self.r.hr("doc-check")[0], 0)

    def test_removed_code_closes_the_finding_at_the_next_review(self):
        code_review(self.r, [FALLBACK])
        self.r.write("src/client.py", "def fetch(url):\n    return get(url)\n")
        self.r.commit("let the error through")
        code, out = code_review(self.r)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["disposition"]["kind"], "removed")


class L2Test(Base):
    axes = L2_AXES

    def config(self, text):
        cfg = self.r.root / ".human-rights" / "config.yaml"
        body = cfg.read_text(encoding="utf-8")
        self.assertIn("code_review:\n  extra_kind_modes: [L3]", body)
        cfg.write_text(body.replace("code_review:\n  extra_kind_modes: [L3]",
                                    f"code_review:\n  extra_kind_modes: {text}"), encoding="utf-8")

    def test_the_feature_is_l2(self):
        self.assertEqual(self.r.state()["mode"], "L2")

    def test_at_l2_the_work_order_keeps_three_kinds_and_the_new_ones_are_refused(self):
        prompt = self.prompt()
        self.assertIn("these three kinds", prompt)
        self.assertNotIn("silent_fallback", prompt)
        self.assertNotIn("Invariants, constraints and forbidden items in force", prompt)
        out = self.refused(FALLBACK)
        self.assertIn("`kind` silent_fallback is not reported at this level", out)
        self.assertIn("code_review.extra_kind_modes", out)

    def test_the_config_key_extends_the_kinds_to_l2(self):
        self.config("[L2, L3]")
        prompt = self.prompt()
        self.assertIn("these six kinds", prompt)
        self.assertIn("INV-001 (requirements.json)", prompt)
        code, out = code_review(self.r, [FALLBACK])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["kind"], "silent_fallback")

    def test_an_empty_list_turns_the_new_kinds_off_at_l3_too(self):
        self.config("[]")
        self.assertIn("these three kinds", self.prompt())

    def test_a_value_that_is_not_a_mode_is_ignored(self):
        self.config("[L1, L0]")
        self.assertIn("these three kinds", self.prompt())


class TriageUnitTest(unittest.TestCase):
    def test_evidence_helpers_return_nothing_for_a_half_filled_object(self):
        self.assertEqual(triage.pairs(FALLBACK, "silent_fallback"), FALLBACK["fallback"])
        self.assertEqual(triage.pairs({"fallback": {"catches": "E"}}, "silent_fallback"), {})
        self.assertEqual(triage.pairs({"weakened": [1, 2]}, "weakened_assertion"), {})
        self.assertEqual(triage.invariant({"invariant": 5}), "")

    def test_known_ids_are_only_checked_when_given(self):
        raw = {"kind": "invariant_risk", "what": "bypasses it", "invariant": "INV-009"}
        self.assertEqual(triage.code_review("en", raw), [])
        self.assertEqual([c for c, _ in triage.code_review("en", raw, {"INV-001"})], ["invariant"])
        self.assertIn("INV-001", triage.code_review("ko", raw, {"INV-001"})[0][1])


if __name__ == "__main__":
    unittest.main()
