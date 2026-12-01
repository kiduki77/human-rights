import json
import unittest

from helpers import PLUGIN, code_review
from runtime import triage
from test_tester_findings import Base

UNUSED = {"kind": "unused", "file": "src/task-004.py", "lines": "1", "what": "nothing imports this module"}
SEARCHED = {"symbol": "task_004", "scope": "src/ and tests/"}
EXTRA = {"kind": "unexplained", "file": "src/task-003.py", "lines": "1", "what": "a helper that no task names"}


class GuessWordsTest(unittest.TestCase):
    def test_english_guesses_are_found(self):
        for text in ("This could theoretically fail", "It might fail if the list is empty", "may fail on retry",
                     "The helper appears unused", "I think it is dead", "possibly a duplicate", "it seems unused"):
            self.assertTrue(triage.guesses(text), text)

    def test_korean_guesses_are_found(self):
        for text in ("비어 있으면 실패할 수도 있다", "쓰이지 않는 것 같다", "아마 중복이다", "이론적으로 문제가 된다",
                     "사용되지 않는 것으로 보입니다", "쓰이지 않는 듯하다"):
            self.assertTrue(triage.guesses(text), text)

    def test_plain_observation_is_not_a_guess(self):
        for text in ("the server could not connect and returned 502", "no file imports task_004 outside its own test",
                     "화면에 오류가 보입니다", "저장 버튼을 두 번 누르면 요청이 두 번 간다", "the may 3 report is empty"):
            self.assertEqual(triage.guesses(text), [], text)

    def test_wording_inside_quotes_or_code_is_not_the_reviewers_own(self):
        for text in ('the page shows "Error: value might be empty" in a red banner',
                     "the log says `retry might fail` and the request is sent twice",
                     "the banner reads “아마 실패할 수도 있다” after the click"):
            self.assertEqual(triage.guesses(text), [], text)

    def test_a_guess_next_to_a_quote_is_still_a_guess(self):
        self.assertEqual(triage.guesses('it shows "Saved" but might lose the value'), ["might"])


class Helpers(Base):
    def events(self, name):
        path = self.fdir / ".internal" / "events.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        return [e for e in rows if e["event"] == name]

    def refused_review(self, *findings):
        code, out = code_review(self.r, list(findings))
        self.assertEqual(code, 3, out)
        self.assertEqual(self.findings(), [])
        return out

    def write(self, findings):
        self.report([])
        path = self.fdir / "evidence" / "TEST-020" / "report.json"
        body = json.loads(path.read_text(encoding="utf-8"))
        body["findings"] = findings
        path.write_text(json.dumps(body), encoding="utf-8")

    def evidence(self, name="f.txt", text="captured output\n"):
        path = self.fdir / "evidence" / "TEST-020" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return self.rel(path)

    def good(self, **kw):
        return {"what": "double click on start sends two requests", "observed": "two POST /start in the log",
                "evidence": self.evidence(), **kw}

    def refused(self, *findings):
        self.write(list(findings))
        code, out = self.r.hr("record-agent", "TEST-020")
        self.assertEqual(code, 3, out)
        self.assertEqual(self.findings(), [])
        self.assertEqual(self.agent_runs(), 0)
        return out

    def agent_runs(self):
        path = self.fdir / ".internal" / "test-results.json"
        runs = json.loads(path.read_text(encoding="utf-8")).get("runs", []) if path.exists() else []
        return len([x for x in runs if x["test_id"] == "TEST-020"])


class CodeReviewTriageTest(Helpers):
    def test_a_finding_that_says_what_could_happen_is_refused_with_the_reason(self):
        out = self.refused_review({**EXTRA, "what": "this helper might be used later and could theoretically leak"})
        self.assertIn("the report was refused, nothing is recorded", out)
        self.assertIn("finding 1", out)
        self.assertIn('"might"', out)
        self.assertIn('"theoretically"', out)
        self.assertIn("1 finding(s) rejected", out)
        self.assertEqual(self.r.hr("finding")[1].strip(), "no findings and no review of the written code is recorded")

    def test_an_unused_claim_without_a_search_is_refused(self):
        out = self.refused_review({**UNUSED, "what": "this module appears unused"})
        self.assertIn('"appears unused"', out)
        self.assertIn("`searched`", out)
        self.assertIn("`searched`", self.refused_review(UNUSED))

    def test_searched_needs_a_symbol_and_a_scope(self):
        for bad in ("task_004", {"symbol": "task_004"}, {"symbol": " ", "scope": "src/"}, ["task_004", "src/"]):
            self.assertIn("`searched`", self.refused_review({**UNUSED, "searched": bad}))

    def test_an_unused_finding_with_a_search_is_recorded_with_it(self):
        code, out = code_review(self.r, [{**UNUSED, "searched": SEARCHED}])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["searched"], SEARCHED)
        self.assertEqual(self.events("finding_rejected"), [])

    def test_a_concrete_finding_that_quotes_output_with_might_in_it_is_recorded(self):
        what = 'the new check prints "this might fail" to the log on every call and nothing reads it'
        code, out = code_review(self.r, [{**EXTRA, "what": what}])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.findings()[0]["what"], what)

    def test_one_weak_finding_refuses_the_whole_report_and_each_is_counted(self):
        weak = {**EXTRA, "what": "probably a copy of something"}
        out = self.refused_review(weak, {**EXTRA, "what": "a second helper that no task names"}, weak)
        self.assertIn("finding 1", out)
        self.assertNotIn("finding 2", out)
        self.assertIn("finding 3", out)
        ev = self.events("finding_rejected")
        self.assertEqual([(e["reviewer"], e["index"], e["codes"]) for e in ev],
                         [("code_review", 1, ["speculative"]), ("code_review", 3, ["speculative"])])
        self.assertEqual(ev[0]["actor"], "agent:hr-code-reviewer")

    def test_a_korean_guess_is_refused_and_the_reasons_follow_docs_language(self):
        out = self.refused_review({**EXTRA, "what": "이 도우미는 쓰이지 않는 것 같다"})
        self.assertIn("finding 1", out)
        self.assertIn("the report was refused", out)
        cfg = self.r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8") + "\ndocs:\n  language: ko\n", encoding="utf-8")
        out = self.refused_review({**EXTRA, "what": "it might be unused"})
        self.assertIn("보고서를 거부했고", out)
        self.assertIn("`what`", out)

    def test_the_work_order_and_the_agent_prompt_state_the_rules(self):
        brief = json.loads(self.r.hr("review-brief", "--json")[1])["prompt"]
        self.assertIn("`searched`", brief)
        self.assertIn("could theoretically", brief)
        text = (PLUGIN / "agents" / "hr-code-reviewer.md").read_text(encoding="utf-8")
        for word in ("searched", "might", "것 같다", "hr metrics", "unused"):
            self.assertIn(word, text)


class TesterTriageTest(Helpers):
    def test_a_bare_sentence_is_refused(self):
        out = self.refused("the hint is cut off")
        self.assertIn("TEST-020 finding 1 must be an object with `what`, `observed` and `evidence`", out)

    def test_a_finding_without_observed_output_is_refused(self):
        self.assertIn("has no `observed`", self.refused(self.good(observed=" ")))

    def test_a_finding_without_an_evidence_file_is_refused(self):
        bad = self.good()
        del bad["evidence"]
        self.assertIn("has no `evidence`", self.refused(bad))

    def test_the_evidence_file_must_be_non_empty_and_under_the_evidence_directory(self):
        empty = self.good(evidence=self.evidence("empty.txt", ""))
        self.assertIn("`evidence` must be a non-empty file under", self.refused(empty))
        outside = self.good(evidence="src/task-001.py")
        self.assertIn("`evidence` must be a non-empty file under", self.refused(outside))
        missing = self.good(evidence=self.rel(self.fdir / "evidence" / "TEST-020") + "/nope.txt")
        self.assertIn("(got ", self.refused(missing))

    def test_a_guess_with_evidence_attached_is_still_refused(self):
        out = self.refused(self.good(what="starting twice could theoretically create two records"))
        self.assertIn('"theoretically"', out)
        self.assertIn("what could happen", out)

    def test_every_reason_is_listed_and_every_weak_finding_is_counted(self):
        weak = {"what": "it might break", "observed": "", "evidence": ""}
        out = self.refused(weak, self.good(), "bare")
        for text in ("what could happen", "has no `observed`", "has no `evidence`", "finding 3 must be an object"):
            self.assertIn(text, out)
        self.assertNotIn("finding 2", out)
        ev = self.events("finding_rejected")
        self.assertEqual([(e["reviewer"], e["index"], e["codes"]) for e in ev],
                         [("tester", 1, ["speculative", "observed", "evidence"]), ("tester", 3, ["shape"])])
        self.assertEqual(ev[0]["actor"], "agent:hr-tester")

    def test_quoted_output_with_might_in_it_is_not_a_guess(self):
        good = self.good(what='submitting an empty form shows "Error: value might be empty" and still saves',
                         observed='banner text: "Error: value might be empty"; GET /items shows the new row')
        self.write([good])
        code, out = self.r.hr("record-agent", "TEST-020")
        self.assertEqual(code, 0, out)
        row = self.findings()[0]
        self.assertEqual((row["what"], row["observed"], row["evidence"]),
                         (good["what"], good["observed"], good["evidence"]))
        self.assertEqual(len(row["evidence_sha256"]), 64)
        self.assertEqual(self.events("finding_rejected"), [])

    def test_a_blank_entry_is_dropped_and_the_report_still_records(self):
        self.write([self.good(), "  ", {}])
        code, out = self.r.hr("record-agent", "TEST-020")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.findings()), 1)

    def test_the_brief_states_the_rules(self):
        brief = json.loads(self.r.hr("test-brief", "TEST-020", "--json")[1])["prompt"]
        self.assertIn('"observed": "<the output or text you saw>"', brief)
        self.assertIn("non-empty `evidence` file", brief)
        text = (PLUGIN / "agents" / "hr-tester.md").read_text(encoding="utf-8")
        for word in ("observed", "evidence", "might", "것 같다", "hr metrics"):
            self.assertIn(word, text)


class RejectionMetricsTest(Helpers):
    def metrics(self):
        code, out = self.r.hr("metrics", "--json")
        self.assertEqual(code, 0, out)
        return json.loads(out)["findings_triage"]

    def test_rejection_rate_is_reported_per_kind_of_reviewer(self):
        self.assertEqual(self.metrics()["tester"], {"recorded": 0, "rejected": 0, "rate": None})
        self.refused("bare")
        self.refused({**self.good(), "what": "it might fail"})
        self.write([self.good()])
        self.assertEqual(self.r.hr("record-agent", "TEST-020")[0], 0)
        code, out = code_review(self.r, [{**EXTRA, "what": "possibly a copy"}])
        self.assertEqual(code, 3, out)
        code, out = code_review(self.r, [EXTRA, {**UNUSED, "searched": SEARCHED}])
        self.assertEqual(code, 0, out)
        m = self.metrics()
        self.assertEqual(m["tester"], {"recorded": 1, "rejected": 2, "rate": 0.667})
        self.assertEqual(m["code_review"], {"recorded": 2, "rejected": 1, "rate": 0.333})
        out = self.r.hr("metrics")[1]
        self.assertIn("findings rejected before the human saw them (noise): code review 1 rejected, 2 recorded "
                      "(33% rejected); tester 2 rejected, 1 recorded (67% rejected)", out)
        code, out = self.r.hr("metrics", "--all", "--json")
        self.assertEqual(json.loads(out)["findings_triage"]["tester"]["rejected"], 2)
        self.assertIn("(noise): code review 1 rejected", self.r.hr("metrics", "--all")[1])


if __name__ == "__main__":
    unittest.main()
