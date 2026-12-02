import json
import re
import unittest
from unittest import mock

from helpers import EXAMPLE, L3_AXES, ONE, PLUGIN, Repo, code_review, install_example_plan, SetUpOnce
from runtime import i18n, redpill, review_rounds, view, view_sheet
from test_focus import FocusBase, add, mutate
from test_groups import GroupBase
from test_tester_findings import HINT, Base as TesterBase

TAG = re.compile(r'<article class="row (\w+)" ([^>]*)>')
META_RE = re.compile(r'<script type="application/json" id="hrs-meta">(.*?)</script>', re.S)
HANGUL = re.compile(r"[가-힣]")


def attr(tag, name):
    m = re.search(r"\b" + name + r'="([^"]*)"', tag)
    return m.group(1) if m else None


def main_of(text):
    return text.split("<main")[1].split("</main>")[0]


def meta_of(text):
    return json.loads(META_RE.search(text).group(1))


def rows(text, sec=None):
    out = []
    for m in TAG.finditer(main_of(text)):
        t = m.group(2)
        r = {"kind": m.group(1), "k": attr(t, "data-k"), "sec": attr(t, "data-sec"),
             "targets": (attr(t, "data-targets") or "").split(), "count": "data-count" in t,
             "decision": "data-decision" in t, "gap": "data-gap" in t, "folded": "data-folded" in t}
        r["id"] = r["k"].split(":", 1)[1]
        if sec is None or r["sec"] == sec:
            out.append(r)
    return out


def ids(text, sec, **want):
    return [r["id"] for r in rows(text, sec) if all(r[k] == v for k, v in want.items())]


def section_keys(text):
    return re.findall(r'<section class="sec[^"]*" id="sec-\w+" data-sec="(\w+)"', main_of(text))


def block(text, key):
    m = re.search(r'<article class="row[^>]*data-k="' + re.escape(key) + r'"[^>]*>.*?</article>', main_of(text), re.S)
    return m.group(0) if m else None


def sub_block(text, key):
    m = re.search(r'<div class="sub[^"]*" data-sub="' + re.escape(key) + r'">.*?</div></div>', main_of(text), re.S)
    return m.group(0) if m else None


def signature(html_block):
    """The markup of a block with its text and its IDs taken out."""
    s = re.sub(r'(data-[a-z]+|aria-label|href)="[^"]*"', r'\1=""', html_block)
    return re.sub(r">[^<]*<", "><", s)


def visible_text(text):
    import html

    body = re.sub(r"<(style|script)\b.*?</\1>", "", text, flags=re.S)
    attrs = re.findall(r'(?:title|aria-label|placeholder)="([^"]*)"', body)
    return html.unescape(re.sub(r"<[^>]+>", " ", body) + " " + " ".join(attrs))


# the requirements, and the constraint, invariant and forbidden rows, whose tests include TEST-010
CHANGED = ("REQ-001", "REQ-002", "REQ-003", "CON-001", "CON-002", "INV-001", "FOR-001")


class SheetBase(FocusBase):
    def go(self):
        self.r.hr("render")
        self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
        self.r.hr("render")

    def page(self):
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        return (self.fdir / "review.html").read_text(encoding="utf-8")


class FirstReviewTest(SheetBase):
    def setUp(self):
        super().setUp()
        self.go()
        self.text = self.page()

    def test_the_sections_in_the_order_of_the_questions(self):
        self.assertEqual(section_keys(self.text), ["scope", "decided", "criteria", "risky", "new"])
        main = main_of(self.text)
        self.assertIn("What is built and what is not", main)
        self.assertEqual(re.findall(r'<span class="sn">(\d)</span><h2>', main), ["1", "2", "3", "4", "5"])
        self.assertEqual(len(re.findall(r'class="step"', self.text)), 5)

    def test_the_lead_quotes_the_request_and_states_the_proposal(self):
        main = main_of(self.text)
        self.assertIn("&ldquo;Multi-vehicle control&rdquo;", main)
        self.assertIn("Replace the GCS", main)
        self.assertIn('class="big"', main)

    def test_scope_is_one_unit_with_two_lists(self):
        self.assertEqual(ids(self.text, "scope")[0], "SCOPE-1")
        b = block(self.text, "FEAT-001:SCOPE-1")
        self.assertIn("simultaneous connections (up to 4)", b)
        self.assertIn("swarm flight (one command to many vehicles)", b)

    def test_what_the_agent_decided(self):
        self.assertEqual(ids(self.text, "decided", folded=False), ["DEC-004", "ASM-001", "Q-002"])
        self.assertEqual(ids(self.text, "decided", count=True), ["DEC-004", "ASM-001", "Q-002"])
        self.assertEqual(ids(self.text, "decided", folded=True), ["DEC-001", "DEC-002", "DEC-003"])
        self.assertEqual(ids(self.text, "decided", folded=True, count=True), [])
        self.assertIn("3 decisions you made", self.text)
        self.assertIn("Proposed default", block(self.text, "FEAT-001:Q-002"))
        self.assertIn("existing code", block(self.text, "FEAT-001:DEC-004"))

    def test_requirements_with_their_tests_and_full_pass_criteria(self):
        self.assertEqual(ids(self.text, "criteria"), ["REQ-002", "REQ-004", "REQ-006", "REQ-001", "REQ-003", "REQ-005"])
        self.assertEqual(ids(self.text, "criteria", count=True), ["REQ-002", "REQ-004", "REQ-006", "REQ-001", "REQ-003", "REQ-005"])
        b = block(self.text, "FEAT-001:REQ-002")
        for tid in ("TEST-002", "TEST-004", "TEST-010"):
            self.assertIn(tid, b)
        self.assertIn("AC-001, AC-002 and AC-003 met", b)
        self.assertIn("Real: 4 SITL vehicles, MAVLink links, backend", b)
        self.assertIn("Replaced: ground-station UI (driven through its API)", b)
        human = block(self.text, "FEAT-001:REQ-006")
        self.assertIn("Start two SITL vehicles A and B in AUTO missions and begin screen recording", human)
        self.assertIn("human", human)

    def test_rows_open_by_a_rule_and_the_rest_fold(self):
        self.assertEqual(ids(self.text, "criteria", folded=False), ["REQ-002", "REQ-004", "REQ-006"])
        self.assertEqual(ids(self.text, "criteria", folded=True), ["REQ-001", "REQ-003", "REQ-005"])
        self.assertIn("3 other requirements · REQ-001, REQ-003, REQ-005", self.text)

    def test_a_requirement_with_no_test_is_open_and_says_so(self):
        req_path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(req_path.read_text(encoding="utf-8"))
        req["requirements"].append({"id": "REQ-007", "text": "Operators see a warning on link loss", "priority": "must",
                                    "acceptance": [{"id": "AC-007", "text": "A banner shows within 2 s"}]})
        req_path.write_text(json.dumps(req), encoding="utf-8")
        self.r.hr("render")
        text = self.page()
        self.assertIn("REQ-007", ids(text, "criteria", folded=False))
        b = block(text, "FEAT-001:REQ-007")
        self.assertIn("No test checks this requirement.", b)
        self.assertIn('data-state="gap"', b)

    def test_risky_places(self):
        self.assertEqual(ids(self.text, "risky", count=True), ["TASK-002", "TASK-003", "IMP-001", "IMP-002", "IMP-003"])
        b = block(self.text, "FEAT-001:TASK-002")
        self.assertIn("Risk high", b)
        self.assertIn("src/command/router.py", b)
        self.assertIn("a human reviews the code too", b)
        self.assertEqual(ids(self.text, "risky", folded=True), ["TASK-001", "TASK-004", "IMP-004"])
        self.assertIn("3 other rows · TASK-001, TASK-004, IMP-004", self.text)

    def test_what_is_new(self):
        self.assertEqual(ids(self.text, "new"), ["NEW-1", "NEW-2"])
        b = block(self.text, "FEAT-001:NEW-1")
        self.assertIn("VehicleRegistry", b)
        self.assertIn("Considered instead", b)
        self.assertIn("Why not used", b)

    def test_every_row_can_be_commented_on_with_an_id_the_runtime_reads(self):
        meta = meta_of(self.text)
        self.assertEqual(meta["mode"], "first")
        for r in rows(self.text):
            if r["kind"] == "static":
                continue
            for t in r["targets"]:
                self.assertIn(t, meta["targets"], t)
                self.assertRegex(meta["targets"][t]["id"], r"^[A-Za-z][A-Za-z0-9]*-[A-Za-z0-9]+$")
        self.assertEqual(meta["targets"]["FEAT-001:TEST-010:criteria"]["part"], "criteria")
        self.assertEqual(meta["targets"]["FEAT-001:TEST-013:step:2"]["part"], "step:2")

    def test_counts_come_from_the_rows(self):
        total = len([r for r in rows(self.text) if r["count"]])
        # scope, the bounds (3 constraints, 3 invariants, 3 forbidden), decisions, requirements, tasks, new parts
        self.assertEqual(total, 1 + 9 + 3 + 6 + 5 + 2)

    def test_the_bar_offers_both_copies_and_the_rail_has_keys(self):
        for needle in ('id="copy-approve"', 'id="copy-changes"', 'id="show-preview"', "data-bar-comments",
                       "data-bar-remaining", "data-show-graph", "Source document", "Structure"):
            self.assertIn(needle, self.text)
        self.assertIn("<kbd>j k</kbd>", self.text)
        self.assertIn("Copy as approval", self.text)
        self.assertIn("Copy as change request", self.text)

    def test_the_graph_stays_as_a_second_view(self):
        self.assertIn('id="graph-view" hidden', self.text)
        self.assertIn('id="world"', self.text)
        self.assertEqual(self.text.count('class="gnode'), len(meta_of(self.text)["graph"]["nodes"]))


class PlantedRowsTest(SheetBase):
    """A planted row is a row like any other: the same section, the same rules, the same markup."""

    def test_an_added_test_is_a_line_like_the_real_ones(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        key = "FEAT-001:" + act["id"]
        self.assertIn("the process starts", block(text, "FEAT-001:REQ-002"))
        self.assertEqual(signature(sub_block(text, key)), signature(sub_block(text, "FEAT-001:TEST-011")))
        for word in ("redpill", "drill", "planted", "candidate"):
            self.assertNotIn(word, text.lower())

    def test_an_added_high_risk_task_is_an_open_counted_row_in_the_risky_section(self):
        act = self.plant(add("tasks", "Send commands to every connected vehicle while switching",
                             depends_on="TASK-002", risk="high"))
        text = self.page()
        self.assertIn(act["id"], ids(text, "risky", count=True, folded=False))
        self.assertEqual(signature(block(text, "FEAT-001:" + act["id"])), signature(block(text, "FEAT-001:TASK-002")))
        self.assertIn("src/command/router.py", block(text, "FEAT-001:" + act["id"]))

    def test_an_added_low_risk_task_is_in_the_fold_with_the_other_calm_tasks(self):
        act = self.plant(add("tasks", "Skip the ACK wait while switching", depends_on="TASK-002", risk="low"))
        text = self.page()
        self.assertIn(act["id"], ids(text, "risky", folded=True))
        self.assertFalse([r for r in rows(text, "risky") if r["id"] == act["id"] and r["count"]])
        self.assertEqual(signature(block(text, "FEAT-001:" + act["id"])), signature(block(text, "FEAT-001:TASK-004")))

    def test_an_added_assumption_is_a_counted_row_like_the_real_one(self):
        act = self.plant(add("decisions", "Vehicles on the same link may share a system_id", risk="medium"))
        text = self.page()
        self.assertEqual(ids(text, "decided", count=True), ["DEC-004", "ASM-001", act["id"], "Q-002"])
        self.assertEqual(signature(block(text, "FEAT-001:" + act["id"])), signature(block(text, "FEAT-001:ASM-001")))

    def test_a_changed_criterion_shows_changed(self):
        self.plant(mutate("results", "TEST-010", "pass_criteria", "AC-001 met with 2 vehicles", against=["DEC-001"],
                          difficulty="hard"))
        text = self.page()
        self.assertIn("AC-001 met with 2 vehicles", block(text, "FEAT-001:REQ-002"))
        self.assertNotIn("AC-001, AC-002 and AC-003 met", text)

    def test_a_left_out_test_is_in_no_row_and_no_count(self):
        self.plant({"op": "remove", "block": "results", "target": "TEST-011", "difficulty": "hard",
                    "category": "silent_exclusion", "against": ["REQ-004"],
                    "why_wrong": "Without this row nothing checks that switching leaves the other vehicle's latency."})
        text = self.page()
        self.assertNotIn("TEST-011", text)
        self.assertEqual(ids(text, "criteria", folded=False), ["REQ-002", "REQ-004", "REQ-006"])
        self.assertNotIn("No test checks this requirement.", main_of(text))

    def test_the_counts_do_not_tell_a_drill_apart_except_by_the_row_itself(self):
        self.go()
        plain = self.page()
        data = redpill.load(self.feature())
        self.assertIsNone(data.get("active"))
        base = {s: len(ids(plain, s, count=True)) for s in section_keys(plain)}
        self.plant(add("decisions", "Vehicles on the same link may share a system_id", risk="low"))
        drilled = self.page()
        after = {s: len(ids(drilled, s, count=True)) for s in section_keys(drilled)}
        self.assertEqual({s: after[s] - base[s] for s in base}, {"scope": 0, "decided": 1, "criteria": 0, "risky": 0, "new": 0})


class SecondReviewTest(SheetBase):
    HEAD = "[hrs review FEAT-001 plan:{h}]"
    OLD = "AC-001, AC-002 and AC-003 met"
    NEW = "AC-001, AC-002 and AC-003 met, and a switch during an ACK wait is checked"

    def request_changes(self):
        self.go()
        h = view.review_hash(self.feature())
        head = self.HEAD.format(h=h)
        self.r.say(f"{head}\n- TEST-010 (pass criteria): checks nothing about a switch during an ACK wait => add that case\n"
                   "verdict: changes")
        code, out = self.r.hr("review-submit", "--quote", head, "--to", "planning")
        self.assertEqual(code, 0, out)
        path = self.fdir / ".internal" / "test-plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        for t in plan["tests"]:
            if t["id"] == "TEST-010":
                t["pass_criteria"] = self.NEW
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

    def respond(self):
        code, out = self.r.hr("review-respond", "TEST-010", "--part", "criteria", "--changed",
                              "The pass criterion now includes a switch during an ACK wait.")
        self.assertEqual(code, 0, out)

    def again(self, cand=None):
        self.request_changes()
        self.respond()
        if cand is None:
            self.r.hr("render")
            self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
            self.r.hr("render")
            return None
        return self.plant(cand)

    def test_the_round_is_recorded_from_the_real_plan(self):
        self.request_changes()
        data = review_rounds.load(self.feature())
        self.assertEqual(len(data["rounds"]), 1)
        c = data["rounds"][0]["comments"][0]
        self.assertEqual((c["id"], c["key"], c["before"]), ("TEST-010", "TEST-010:criteria", self.OLD))
        self.assertIsNone(c["response"])

    def test_the_agent_answers_one_comment(self):
        self.request_changes()
        self.respond()
        c = review_rounds.load(self.feature())["rounds"][0]["comments"][0]
        self.assertIn("switch during an ACK wait", c["response"]["text"])
        code, out = self.r.hr("review-respond", "REQ-009", "--changed", "x")
        self.assertEqual(code, 2, out)
        self.assertIn("no comment on REQ-009", out)
        code, out = self.r.hr("review-respond", "TEST-010", "--changed", " ")
        self.assertEqual(code, 2, out)

    def test_without_a_round_there_is_nothing_to_answer(self):
        self.go()
        code, out = self.r.hr("review-respond", "TEST-010", "--changed", "x")
        self.assertEqual(code, 2, out)
        self.assertIn("no review round", out)

    def test_a_comment_on_the_planted_row_is_not_a_round(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        h = view.review_hash(self.feature())
        head = self.HEAD.format(h=h)
        self.r.say(f"{head}\n- {act['id']}: proves nothing\n- TASK-002: no rollback\nverdict: changes")
        self.assertEqual(self.r.hr("review-submit", "--quote", head)[0], 0)
        comments = review_rounds.load(self.feature())["rounds"][0]["comments"]
        self.assertEqual([c["id"] for c in comments], ["TASK-002"])

    def test_the_second_sheet_opens_on_what_changed(self):
        self.again()
        text = self.page()
        self.assertEqual(section_keys(text), ["round", "again", "scope", "decided", "criteria", "risky", "new"])
        self.assertEqual(meta_of(text)["mode"], "again")
        self.assertIn("round 2", text)
        b = block(text, "FEAT-001:TEST-010:criteria")
        self.assertIn("My comment", b)
        self.assertIn("checks nothing about a switch during an ACK wait", b)
        self.assertIn("The pass criterion now includes a switch during an ACK wait.", b)
        self.assertIn(f'<div class="before">{self.OLD}</div>', b)
        self.assertIn(f'<div class="after">{self.NEW}</div>', b)
        self.assertIn("Addressed", b)
        self.assertIn("Comment again", b)

    def test_the_other_sections_fold_to_one_line_each(self):
        self.again()
        text = self.page()
        self.assertEqual(len(re.findall(r'class="sec foldsec"', text)), 5)
        for r in rows(text):
            if r["sec"] in ("scope", "decided", "risky", "new") or (r["sec"] == "criteria"):
                self.assertTrue(r["folded"], r)
                self.assertFalse(r["count"], r)

    def test_the_rows_to_look_at_again_are_the_changed_rows_and_three_more(self):
        self.again()
        text = self.page()
        again = ids(text, "again")
        self.assertLessEqual(set(CHANGED), set(again))
        self.assertEqual(len(again), len(CHANGED) + 3)
        self.assertEqual(len(set(again)), len(again))
        self.assertEqual(ids(text, "again", count=True), again)
        self.assertEqual(ids(self.page(), "again"), again)

    def test_a_drill_row_takes_one_of_the_three_places(self):
        self.again()
        plain = ids(self.page(), "again")
        act = self.again_with_plant(add("decisions", "Vehicles on the same link may share a system_id", risk="low"))
        drilled_text = self.page()
        drilled = ids(drilled_text, "again")
        self.assertEqual(len(drilled), len(plain))
        self.assertIn(act["id"], drilled)
        self.assertIn(act["id"], ids(drilled_text, "decided", folded=True))
        # the three places hold the drill row and two others
        extra = [i for i in drilled if i not in CHANGED]
        self.assertEqual(len(extra), 3)

    def again_with_plant(self, cand):
        # the first scenario already ran in this test: go back to planning and plant on the next entry
        self.r.hr("transition", "planning", "--reason", "again")
        return self.plant(cand)

    def test_a_drill_row_inside_a_changed_row_leaves_three_other_places(self):
        self.request_changes()
        self.respond()
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        again = ids(text, "again")
        self.assertEqual(len(again), len(CHANGED) + 3)
        self.assertIn("REQ-002", again)
        self.assertIn("the process starts", block(text, "FEAT-001:REQ-002"))
        self.assertNotIn(act["id"], block(text, "FEAT-001:TEST-010:criteria"))

    def test_a_planted_row_is_never_in_the_before_and_after(self):
        self.request_changes()
        self.respond()
        act = self.plant(add("decisions", "Vehicles on the same link may share a system_id", risk="low"))
        text = self.page()
        round_part = text.split('data-sec="again"')[0]
        self.assertNotIn(act["id"], round_part.split('data-sec="round"')[1])
        self.assertNotIn(act["id"], review_rounds.plan_digests(self.feature()))
        self.assertNotIn(act["id"], review_rounds.plan_texts(self.feature()))

    def test_the_agent_may_not_write_the_rounds_file(self):
        import subprocess
        import sys

        cmd = {"tool_name": "Bash", "tool_input": {"command": "echo {} > .human-rights/features/FEAT-001-x/.internal/review-rounds.json"}}
        proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")], input=json.dumps(cmd).encode(),
                              stdout=subprocess.PIPE)
        self.assertIn("deny", proc.stdout.decode())


class FinalSheetTest(SetUpOnce, unittest.TestCase):
    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r, task_files=True)
        path = fdir / ".internal" / "task-graph.json"
        graph = json.loads(path.read_text(encoding="utf-8"))
        graph["tasks"][3]["scope"]["paths"] = ["src/task-004.py"]
        path.write_text(json.dumps(graph), encoding="utf-8")
        r.hr("transition", "planning")
        r.hr("transition", "awaiting_design_approval")
        r.hr("approve", "design", "--by", "alice")
        for tid in ("TASK-001", "TASK-002", "TASK-003", "TASK-004"):
            r.hr("task", tid, "in_progress")
            r.write(f"src/{tid.lower()}.py", f"# {tid}\n")
            r.commit(f"FEAT-001 {tid}")
            r.hr("task", tid, "implemented")
            r.hr("verify", "--task", tid)
            r.hr("task", tid, "verified")
        r.hr("transition", "verifying_tasks")
        r.hr("transition", "integrating")
        r.hr("verify", "--level", "all")
        r.hr("impact", "--recheck", "--searched", "target_system")
        finding = {"kind": "unused", "file": "src/task-004.py", "lines": "1", "what": "nothing imports this module",
                 "searched": {"symbol": "task_004", "scope": "whole repository"}}
        self.assertEqual(code_review(r, [finding])[0], 0)
        r.hr("render")
        self.fdir = r.feature_dir()

    def tearDown(self):
        self.r.cleanup()

    def to_gate(self):
        """The human test passes, and the feature asks for final approval."""
        self.r.hr("record-manual", "TEST-013", "passed", "--by", "bob")
        code, out = self.r.hr("transition", "awaiting_final_approval")
        self.assertEqual(code, 0, out)
        self.r.hr("render")

    def page(self):
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        return (self.fdir / "review.html").read_text(encoding="utf-8")

    def test_the_sections_and_the_lead(self):
        self.to_gate()
        text = self.page()
        self.assertEqual(section_keys(text), ["approved", "unverified", "findings", "size"])
        self.assertEqual(meta_of(text)["mode"], "final")
        self.assertEqual(meta_of(text)["gate"], "final")
        self.assertIn("Approved design", text)
        self.assertIn("tests passed", main_of(text))
        self.assertIn("Final approval requested", text)
        self.assertIn("Copy as final approval", text)

    def test_the_lead_the_section_count_and_the_fold_agree_on_distinct_tests(self):
        # TEST-010 covers three requirements: it must be counted once everywhere
        self.to_gate()
        text = self.page()
        self.assertIn("8 of 8 tests passed", main_of(text))
        self.assertIn('data-keep="1">8 / 8 passed<', main_of(text))
        self.assertIn("6 other requirements · 8 tests passed", main_of(text))
        self.assertEqual(sum(1 for r in rows(text, "approved") for s in re.findall(r'data-sub="[^"]+:TEST-010"', block(text, r["k"]))), 3)

    def test_the_fold_counts_distinct_tests_while_a_human_test_is_waiting(self):
        text = self.page()
        self.assertIn("7 of 8 tests passed", main_of(text))
        self.assertIn("5 other requirements · 7 tests passed", main_of(text))

    def test_the_lead_gives_the_date_and_who_approved_without_repeating_its_label(self):
        self.to_gate()
        main = main_of(self.page())
        self.assertIn('<div class="cap">Approved design</div><blockquote>Approved on ', main)
        self.assertRegex(main, r"Approved on \d{4}-\d{2}-\d{2} by alice")
        self.assertIn("intent approved, plan approved", main)
        self.assertNotIn("Approved design ·", main)

    def test_each_requirement_with_the_result_of_its_tests(self):
        text = self.page()
        b = block(text, "FEAT-001:REQ-006")
        self.assertIn("TEST-013", b)
        self.assertIn("Enter result", b)
        self.assertIn('data-decision="1"', b)
        self.assertIn("A human runs this test", b)
        self.assertNotIn("REQ-004", ids(text, "approved", folded=False))
        self.assertIn("REQ-004", ids(text, "approved", folded=True))
        self.assertIn("other requirements", text)

    def test_findings_have_their_actions_and_count_as_open_decisions(self):
        text = self.page()
        self.assertEqual(ids(text, "findings"), ["FND-001"])
        b = block(text, "FEAT-001:FND-001")
        self.assertIn("nothing imports this module", b)
        self.assertIn("code review", b)
        self.assertIn("Keep", b)
        self.assertIn("Have it removed", b)
        self.assertIn('data-decision="1"', b)

    def test_the_size_table_has_a_row_per_task_and_a_total(self):
        text = self.page()
        sec = text.split('data-sec="size"')[-1]
        self.assertEqual(len(re.findall(r"<tr><td>TASK-00\d ", sec)), 4)
        self.assertIn('<tr class="total">', sec)
        self.assertIn("New dependencies", sec)

    def test_the_hook_for_tests_that_changed_after_passing_is_left_out_until_there_is_data(self):
        self.assertNotIn('data-sec="changed"', self.page())
        row = {"id": "TEST-011", "title": "link isolation", "meta": "5 failures, then the agent fixed the file"}
        with mock.patch.object(view_sheet, "changed_after_pass", return_value=[row]):
            text = self.page()
        self.assertIn('data-sec="changed"', text)
        self.assertEqual(section_keys(text), ["approved", "unverified", "changed", "findings", "size"])


class TesterFindingRowsTest(TesterBase):
    def test_tester_findings_are_rows_with_their_own_actions(self):
        self.report([HINT])
        self.assertEqual(self.r.hr("record-agent", "TEST-020")[0], 0)
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        text = (self.fdir / "review.html").read_text(encoding="utf-8")
        self.assertIn("FND-001", ids(text, "findings"))
        b = block(text, "FEAT-001:FND-001")
        self.assertIn("tester", b)
        self.assertIn("Accept as a risk", b)
        self.assertIn("Not a defect", b)
        self.assertIn("Have it fixed", b)
        self.assertIn(HINT, b)

    def test_a_decided_finding_shows_the_decision_and_is_no_longer_open(self):
        self.report([HINT])
        self.r.hr("record-agent", "TEST-020")
        self.r.hr("finding", "dismiss", "FND-001", "--by", "alice", "--reason", "the hint wraps by design")
        self.r.hr("view")
        text = (self.fdir / "review.html").read_text(encoding="utf-8")
        b = block(text, "FEAT-001:FND-001")
        self.assertIn("not a defect, by alice: the hint wraps by design", b)
        self.assertNotIn('data-decision="1"', b)


class LanguageTest(unittest.TestCase):
    def build(self, language):
        r = Repo()
        self.addCleanup(r.cleanup)
        r.hr("init", "--language", language)
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r)
        r.hr("transition", "planning")
        r.hr("render")
        r.hr("transition", "awaiting_design_approval")
        r.hr("render")
        self.assertEqual(r.hr("view")[0], 0)
        return (fdir / "review.html").read_text(encoding="utf-8")

    def strings(self, lang):
        return [v for v in i18n.VIEW[lang].values() if len(v) > 5 and "{" not in v]

    def test_an_english_page_has_no_korean_ui(self):
        text = self.build("en")
        self.assertIn('<html lang="en">', text)
        self.assertIsNone(HANGUL.search(text))
        body = visible_text(text)
        for s in self.strings("ko"):
            self.assertFalse(s in body, s)
        self.assertEqual(meta_of(text)["S"], i18n.VIEW["en"])

    def test_a_korean_page_has_the_screen_text_and_no_english_ui(self):
        text = self.build("ko")
        self.assertIn('<html lang="ko">', text)
        main = main_of(text)
        for needle in ("만들 것과 안 만들 것", "에이전트가 정한 것", "다 됐다고 판단하는 기준", "위험한 곳", "새로 만드는 것",
                       "괜찮음", "의견"):
            self.assertIn(needle, main)
        for needle in ("검토 순서", "구조 보기", "원문 문서", "승인으로 복사", "변경 요청으로 복사", "붙여 넣을 내용 보기",
                       "설계 승인 요청 · L3"):
            self.assertIn(needle, text)
        plan = "".join(p.read_text(encoding="utf-8") for p in EXAMPLE.rglob("*") if p.is_file())
        body = visible_text(text)
        for s in self.strings("en"):
            if s not in plan:
                self.assertFalse(s in body, s)
        self.assertEqual(meta_of(text)["S"], i18n.VIEW["ko"])
        self.assertNotIn("당신", text)

    def test_both_languages_have_every_string(self):
        self.assertEqual(set(i18n.VIEW["en"]), set(i18n.VIEW["ko"]))

    def test_the_script_holds_no_text_a_human_reads(self):
        from runtime import view_assets

        literals = re.findall(r"'((?:[^'\\\n]|\\.)*)'", view_assets.JS)
        words = [x for x in literals if re.search(r"[A-Za-z]{3,}\s+[A-Za-z]{3,}", x) and "hrs review" not in x
                 and x != "use strict" and x != x.lower()]
        self.assertEqual(words, [])

    def test_the_tokens_are_the_ones_of_the_design(self):
        from runtime import view_assets

        for token in ("#FFFFFF", "#1A1C1F", "#F6F6F7", "#E6E7EA", "#C9CED6", "#15171C", "#ECEDEF", "#525866", "#A9AEB7",
                      "#868C98", "#757A85", "#B4441C", "#E5713F", "#9A5B00", "#F2B84B"):
            self.assertIn(token, view_assets.CSS)
        self.assertIn("prefers-color-scheme:dark", view_assets.CSS)
        self.assertNotIn("box-shadow", view_assets.CSS)
        self.assertIn("word-break:keep-all", view_assets.CSS)


class GroupSheetTest(GroupBase):
    def test_a_group_page_lists_its_features_decisions_and_checks(self):
        self.to_splitting()
        self.assertEqual(self.r.hr("transition", "awaiting_split_approval")[0], 0)
        code, out = self.r.hr("view", "-f", "GRP-001")
        self.assertEqual(code, 0, out)
        text = (self.gdir / "review.html").read_text(encoding="utf-8")
        self.assertEqual(section_keys(text), ["features", "shared", "checks", "excluded"])
        self.assertEqual(ids(text, "shared"), ["GDEC-001"])
        self.assertEqual(ids(text, "checks"), ["GTEST-001"])
        self.assertIn("Social login", text)
        self.assertEqual(meta_of(text)["gate"], "split")


class KeysTest(unittest.TestCase):
    def test_the_script_handles_the_keys_of_the_design(self):
        from runtime import view_assets

        js = view_assets.JS
        for needle in ("e.key === 'j'", "e.key === 'k'", "e.key === 'o'", "e.key === 'c'", "e.key === 'g'",
                       "Escape", "localStorage", "navigator.clipboard", "function openForm(", "function showGraph(",
                       "function refreshAll(", "function blockText("):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
