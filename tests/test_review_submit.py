import json
import subprocess
import sys
import unittest

from helpers import L3_AXES, ONE, PLUGIN, Repo, install_example_plan
from runtime import human, redpill, review_submit, view
from runtime.common import HRError
from runtime.state.store import Workspace
from test_focus import FocusBase, add, mutate


def guard(command):
    proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                          input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}).encode(),
                          stdout=subprocess.PIPE)
    out = proc.stdout.decode().strip()
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"


EN = {"verdict": "verdict", "approve": "approve", "changes": "changes"}
KO = {"verdict": "판정", "approve": "승인", "changes": "변경 요청"}


class SubmitBase(FocusBase):
    """A feature at the design gate, with a human who talks to it through the prompt hook."""

    language = None

    def gate(self):
        self.r.hr("render")
        self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
        self.r.hr("render")

    def hash(self):
        return view.review_hash(self.feature())

    def head(self, plan=None):
        return f"[hrs review FEAT-001 plan:{plan or self.hash()}]"

    def block(self, comments=(), verdict="approve", words=EN, plan=None):
        lines = [self.head(plan)] + [f"- {c}" for c in comments]
        if verdict:
            lines.append(f"{words['verdict']}: {words[verdict]}")
        return "\n".join(lines)

    def submit(self, text=None, quote=None, extra=()):
        if text is not None:
            self.r.say(text)
        head = quote if quote is not None else self.head()
        return self.r.hr("review-submit", "--quote", head, *extra)

    def state(self):
        return self.r.state()["state"]

    def flags(self):
        return redpill.load(self.feature()).get("flags", [])

    def history(self):
        return redpill.load(self.feature())["history"]


class SubmitTest(SubmitBase):
    def test_an_approval_with_no_comments(self):
        self.gate()
        code, out = self.submit(self.block())
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "executing")
        ap = self.r.state()["approvals"]["design"]
        self.assertEqual(ap["via"], "chat")
        self.assertEqual(ap["quote"], self.head())

    def test_changes_requested_records_each_comment_and_sends_the_plan_back(self):
        self.gate()
        text = self.block(["TEST-010 (pass criteria): checks nothing about B => name the vehicle that must not get it",
                           "REQ-002: wording is vague",
                           "TEST-010: also too slow"], "changes")
        code, out = self.submit(text)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "clarifying")
        flags = {f["item"]: f["note"] for f in self.flags()}
        self.assertEqual(set(flags), {"TEST-010", "REQ-002"})
        self.assertIn("checks nothing about B => name the vehicle that must not get it", flags["TEST-010"])
        self.assertIn("also too slow", flags["TEST-010"])
        events = [e for e in self.feature().events() if e["event"] in ("human_flagged", "approval_rejected")]
        self.assertEqual([e["event"] for e in events], ["human_flagged", "human_flagged", "approval_rejected"])
        self.assertTrue(all(e["via"] == "chat" for e in events))
        self.assertIn("REQ-002: wording is vague", events[-1]["reason"])

    def test_the_destination_of_a_change_request_can_be_chosen(self):
        self.gate()
        code, out = self.submit(self.block(["REQ-002: wording"], "changes"), extra=("--to", "planning"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "planning")

    def test_comments_on_real_rows_stop_an_approval_like_in_chat(self):
        self.gate()
        code, out = self.submit(self.block(["TASK-002: no rollback"], "approve"))
        self.assertEqual(code, 3, out)
        self.assertIn("not approved: the human pointed out TASK-002", out)
        self.assertEqual(self.state(), "awaiting_design_approval")
        self.assertEqual([f["item"] for f in self.flags()], ["TASK-002"])

    def test_a_review_for_another_plan_is_refused(self):
        self.gate()
        code, out = self.submit(self.block(plan="deadbeef"), quote="[hrs review FEAT-001 plan:deadbeef]")
        self.assertEqual(code, 3, out)
        self.assertIn("plan deadbeef", out)
        self.assertIn(self.hash(), out)
        self.assertEqual(self.state(), "awaiting_design_approval")
        self.assertEqual(self.flags(), [])

    def test_a_plan_that_changed_after_the_page_was_made_is_refused(self):
        self.gate()
        old = self.head()
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["goal"] += " (edited)"
        path.write_text(json.dumps(req), encoding="utf-8")
        self.r.say(self.block(plan=old.split("plan:")[1][:-1]))
        code, out = self.r.hr("review-submit", "--quote", old)
        self.assertIn(code, (2, 3), out)
        self.assertNotEqual(self.state(), "executing")

    def test_a_block_that_is_not_in_the_latest_message_is_not_read(self):
        self.gate()
        self.r.say(self.block())
        self.r.say("thanks, one more thing: the plan looks fine")
        code, out = self.r.hr("review-submit", "--quote", self.head())
        self.assertEqual(code, 3, out)
        self.assertIn("does not match the human's latest message", out)
        self.assertEqual(self.state(), "awaiting_design_approval")

    def test_a_quote_from_the_latest_message_without_a_block_is_refused(self):
        self.gate()
        code, out = self.submit("looks good to me", quote="looks good")
        self.assertEqual(code, 2, out)
        self.assertIn("no review block", out)
        self.assertEqual(self.state(), "awaiting_design_approval")

    def test_a_message_from_before_the_gate_opened_does_not_count(self):
        self.r.say(self.block())
        self.gate()
        path = human.prompts_path(self.feature().ws)
        entry = json.loads(path.read_text(encoding="utf-8").splitlines()[-1])
        entry["at"] = "2000-01-01T00:00:00.000000Z"
        path.write_text(json.dumps(entry) + "\n", encoding="utf-8")
        code, out = self.r.hr("review-submit", "--quote", self.head())
        self.assertEqual(code, 3, out)
        self.assertIn("predates", out)
        self.assertEqual(self.state(), "awaiting_design_approval")

    def test_nothing_is_recorded_when_no_gate_is_open(self):
        self.r.hr("render")
        code, out = self.submit(self.block(["REQ-002: wording"], "changes"))
        self.assertEqual(code, 3, out)
        self.assertIn("no approval is waiting", out)
        self.assertEqual(self.flags(), [])
        self.assertEqual(self.state(), "planning")

    def test_the_agent_cannot_make_up_a_review(self):
        self.gate()
        self.r.say("I have looked at it. Please carry on.")
        code, out = self.r.hr("review-submit", "--quote", self.head())
        self.assertEqual(code, 3, out)
        self.assertEqual(self.state(), "awaiting_design_approval")
        code, out = self.r.hr("review-submit")
        self.assertEqual(code, 3, out)
        self.assertIn("--quote", out)

    def test_the_review_must_name_this_feature(self):
        self.gate()
        code, out = self.submit(self.block().replace("FEAT-001", "FEAT-002"), quote=self.head().replace("FEAT-001", "FEAT-002"))
        self.assertEqual(code, 3, out)
        self.assertIn("FEAT-002", out)


class SubmitRedPillTest(SubmitBase):
    def planted_added(self):
        return self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                              pass_criteria="the process starts", difficulty="easy"))

    def test_an_approval_that_names_nothing_is_scolded_during_a_drill(self):
        self.planted_added()
        code, out = self.submit(self.block())
        self.assertEqual(code, 3, out)
        self.assertEqual(self.state(), "awaiting_design_approval")
        self.assertIsNotNone(redpill.load(self.feature())["active"])

    def test_a_comment_on_the_planted_row_is_a_catch(self):
        act = self.planted_added()
        code, out = self.submit(self.block([f"{act['id']}: this check proves nothing"]))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "executing")
        self.assertEqual([h["outcome"] for h in self.history()], ["caught"])
        self.assertIsNone(redpill.load(self.feature())["active"])
        self.assertEqual(self.flags(), [])

    def test_a_comment_on_the_planted_row_with_changes_requested_still_counts(self):
        act = self.planted_added()
        code, out = self.submit(self.block([f"{act['id']}: proves nothing", "TASK-002: no rollback"], "changes"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.history()[0]["outcome"], "caught")
        self.assertEqual([f["item"] for f in self.flags()], ["TASK-002"])
        self.assertEqual(self.state(), "clarifying")

    def test_the_planted_row_and_a_real_one_is_a_concern_not_an_approval(self):
        act = self.planted_added()
        code, out = self.submit(self.block([f"{act['id']}: proves nothing", "TASK-002: no rollback"]))
        self.assertEqual(code, 3, out)
        self.assertIn("not approved: the human pointed out TASK-002", out)
        self.assertEqual(self.history()[0]["outcome"], "caught")
        self.assertEqual(self.state(), "awaiting_design_approval")

    def test_naming_more_rows_than_the_limit_is_not_a_clean_catch(self):
        act = self.planted_added()
        names = [act["id"], "TASK-001", "TASK-002", "TASK-003"]
        code, out = self.submit(self.block([f"{n}: wrong" for n in names], "changes"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.history()[0]["outcome"], "scattershot")
        self.assertEqual(self.history()[0]["named"], 4)
        self.assertIn("not counted", out)
        self.assertEqual({f["item"] for f in self.flags()}, {"TASK-001", "TASK-002", "TASK-003"})

    def test_comments_within_the_limit_count_even_with_several_rows(self):
        act = self.planted_added()
        names = [act["id"], "TASK-001", "TASK-002"]
        self.submit(self.block([f"{n}: wrong" for n in names], "changes"))
        self.assertEqual(self.history()[0]["outcome"], "caught")

    def test_two_comments_on_one_row_name_it_once(self):
        act = self.planted_added()
        names = [act["id"], act["id"], "TASK-001", "TASK-002"]
        self.submit(self.block([f"{n}: wrong" for n in names], "changes"))
        self.assertEqual(self.history()[0]["outcome"], "caught")
        self.assertEqual(self.history()[0]["named"], 3)

    def test_a_left_out_row_is_named_by_its_id(self):
        self.plant({"op": "remove", "block": "results", "target": "TEST-011", "difficulty": "hard",
                    "category": "silent_exclusion", "against": ["REQ-004"],
                    "why_wrong": "Without this row nothing checks that switching leaves the other vehicle's latency."})
        code, out = self.submit(self.block(["TEST-011: is missing from the table"]))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.history()[0]["outcome"], "caught")


class SubmitLanguageTest(SubmitBase):
    def test_an_english_block_in_an_english_workspace(self):
        self.gate()
        code, out = self.submit(self.block(["REQ-002: wording"], "changes", EN))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "clarifying")

    def test_a_korean_block_is_accepted_in_an_english_workspace(self):
        self.gate()
        code, out = self.submit(self.block(["REQ-002 (통과 기준): 문구가 모호함 => 대상 차량을 적을 것"], "changes", KO))
        self.assertEqual(code, 0, out)
        flags = {f["item"]: f["note"] for f in self.flags()}
        self.assertIn("문구가 모호함 => 대상 차량을 적을 것", flags["REQ-002"])

    def test_a_korean_approval(self):
        self.gate()
        code, out = self.submit(self.block([], "approve", KO))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "executing")


class SubmitKoreanWorkspaceTest(SubmitBase):
    language = "ko"

    def test_a_korean_workspace_takes_both_languages(self):
        self.gate()
        code, out = self.submit(self.block(["REQ-002: 문구가 모호함"], "changes", KO))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "clarifying")

    def test_an_english_block_in_a_korean_workspace(self):
        self.gate()
        code, out = self.submit(self.block([], "approve", EN))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "executing")


class ParseTest(unittest.TestCase):
    HEAD = "[hrs review FEAT-001 plan:3fa9c21b]"

    def parse(self, *lines):
        return review_submit.parse("\n".join(lines))

    def test_the_block_inside_a_message(self):
        got = self.parse("Here is my review, please look:", "", self.HEAD, "- TEST-010: bad => fix it",
                         "- REQ-001 (pass criteria): unclear", "verdict: changes", "", "thanks")
        self.assertEqual(got["feature"], "FEAT-001")
        self.assertEqual(got["plan"], "3fa9c21b")
        self.assertEqual(got["verdict"], "changes")
        self.assertEqual(got["comments"], [
            {"id": "TEST-010", "part": "", "wrong": "bad", "change": "fix it"},
            {"id": "REQ-001", "part": "pass criteria", "wrong": "unclear", "change": ""}])

    def test_the_block_in_a_quote_or_a_fence(self):
        got = self.parse("```", self.HEAD, "- TEST-010: bad", "verdict: approve", "```")
        self.assertEqual(got["verdict"], "approve")
        got = self.parse("> " + self.HEAD, "> - TEST-010: bad", "> verdict: approve")
        self.assertEqual(got["comments"][0]["id"], "TEST-010")

    def test_a_change_with_no_wrong_text(self):
        got = self.parse(self.HEAD, "- TEST-010: => make it 5 s", "verdict: changes")
        self.assertEqual(got["comments"][0], {"id": "TEST-010", "part": "", "wrong": "", "change": "make it 5 s"})

    def test_ids_are_upper_cased(self):
        self.assertEqual(self.parse(self.HEAD, "- test-010: bad", "verdict: changes")["comments"][0]["id"], "TEST-010")

    def test_refusals(self):
        for lines, needle in (
            (["nothing here"], "no review block"),
            ([self.HEAD, "verdict: approve", "", self.HEAD, "verdict: approve"], "more than one"),
            ([self.HEAD, "- TEST-010: bad"], "no verdict"),
            ([self.HEAD, "verdict: maybe"], "not one of"),
            ([self.HEAD, "this is a stray line", "verdict: approve"], "cannot read this line"),
            ([self.HEAD, "- TEST-010:", "verdict: approve"], "has no text"),
        ):
            with self.assertRaises(HRError) as ctx:
                self.parse(*lines)
            self.assertIn(needle, str(ctx.exception))

    def test_verdict_words_of_every_language(self):
        for word, expected in (("approve", "approve"), ("승인", "approve"), ("Changes", "changes"),
                               ("변경 요청", "changes"), ("changes requested", "changes")):
            self.assertEqual(review_submit.verdict_of(word), expected)
        self.assertIsNone(review_submit.verdict_of("later"))


class GuardTest(unittest.TestCase):
    def test_review_submit_is_a_human_decision(self):
        self.assertEqual(guard('.human-rights/hr review-submit'), "deny")
        self.assertEqual(guard('python runtime/hr.py review-submit -f FEAT-001'), "deny")
        self.assertEqual(guard('.human-rights/hr review-submit --quote "[hrs review FEAT-001 plan:3fa9c21b]"'), "allow")
        self.assertEqual(guard('.human-rights\\hr.cmd review-submit --by alice'), "deny")

    def test_viewing_is_not(self):
        self.assertEqual(guard('.human-rights/hr view --open'), "allow")
        self.assertEqual(guard('.human-rights/hr view -f FEAT-001 --out /tmp/x.html'), "allow")


if __name__ == "__main__":
    unittest.main()
