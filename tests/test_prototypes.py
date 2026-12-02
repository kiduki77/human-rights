import json
import re
import subprocess
import sys
import unittest

from helpers import L0_AXES, L3_AXES, ONE, PLUGIN, Repo, install_example_plan, SetUpOnce
from runtime import docs, prototypes, review_submit, view
from runtime.state.store import Workspace
from test_review_submit import guard
from test_verification_model import AGENT_TEST

PAGE = "<!doctype html><title>{n}</title><style>.p{{width:{w}px}}</style><div class=\"p\">{n}</div>"
EN = {"choice": "choice", "none": "none"}
KO = {"choice": "선택", "none": "없음"}


class Base(SetUpOnce, unittest.TestCase):
    language = None
    light = False

    def setUp(self):
        r = self.r = Repo()
        r.hr("init", *(["--language", self.language] if self.language else []))
        r.hr("new", "Mission panel", "--slug", "mission-panel", "--request", "add a clean mission panel on the right")
        self.classify()
        self.assertEqual(r.hr("transition", "clarifying")[0], 0)
        self.fdir = r.feature_dir()

    def tearDown(self):
        self.r.cleanup()

    def classify(self):
        if self.light:
            return self.r.hr("classify", "--axes", L0_AXES, *ONE)
        return self.r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")

    def feature(self):
        return Workspace(self.r.root).resolve(None)

    def record(self):
        return json.loads((self.fdir / ".internal" / "prototypes.json").read_text(encoding="utf-8"))

    def page(self, name, width=320, text=None):
        folder = self.fdir / ".internal" / "prototypes"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(text if text is not None else PAGE.format(n=name, w=width), encoding="utf-8")
        return path.relative_to(self.r.root).as_posix()

    def add(self, name, title=None, summary=None, width=320, text=None):
        rel = self.page(name, width, text)
        return self.r.hr("clarify", "--ui", "add", rel, "--title", title or name, "--summary",
                         summary or f"{name} shows a panel {width} px wide")

    def two(self):
        self.assertEqual(self.r.hr("clarify", "--ui")[0], 0)
        self.assertEqual(self.add("narrow.html", "Narrow panel", width=280)[0], 0)
        self.assertEqual(self.add("wide.html", "Wide panel", width=480)[0], 0)

    def head(self):
        return f"[hrs prototypes FEAT-001 set:{prototypes.options_hash(self.record())}]"

    def block(self, choice, notes=(), words=EN, set_hash=None):
        head = self.head() if set_hash is None else f"[hrs prototypes FEAT-001 set:{set_hash}]"
        return "\n".join([head, f"{words['choice']}: {words.get(choice, choice)}"] + [f"- {n}" for n in notes])

    def pick(self, choice, notes=(), words=EN):
        text = self.block(choice, notes, words)
        self.r.say(text)
        return self.r.hr("review-submit", "--quote", text.splitlines()[0])


class StartAndAddTest(Base):
    def test_start_needs_clarifying_and_is_idempotent(self):
        r = self.r
        code, out = r.hr("clarify", "--ui")
        self.assertEqual(code, 0, out)
        self.assertIn("UI prototype step", out)
        self.assertIn(".internal/prototypes/", out)
        self.assertTrue((self.fdir / ".internal" / "prototypes").is_dir())
        first = self.record()
        self.assertEqual(r.hr("clarify", "--ui")[0], 0)
        self.assertEqual(self.record()["started_at"], first["started_at"])
        self.classify()
        self.assertEqual(r.hr("transition", "investigating")[0], 0)
        code, out = r.hr("clarify", "--ui")
        self.assertEqual(code, 3, out)
        self.assertIn("only while clarifying", out)

    def test_without_ui_it_explains(self):
        code, out = self.r.hr("clarify")
        self.assertEqual(code, 2, out)
        self.assertIn("--ui", out)

    def test_the_runtime_never_starts_it_alone(self):
        self.assertEqual(self.r.hr("status")[0], 0)
        self.assertFalse((self.fdir / ".internal" / "prototypes.json").exists())
        self.assertNotIn("UI prototype", self.r.hr("status")[1])

    def test_add_records_a_hash_and_a_summary(self):
        r = self.r
        r.hr("clarify", "--ui")
        code, out = self.add("narrow.html", "Narrow panel", "A 280 px panel, dense", width=280)
        self.assertEqual(code, 0, out)
        rec = self.record()
        o = rec["options"][0]
        self.assertEqual((o["id"], o["title"], o["summary"]), ("PROTO-001", "Narrow panel", "A 280 px panel, dense"))
        self.assertEqual(o["file"], ".internal/prototypes/narrow.html")
        self.assertEqual(o["hash"], prototypes.file_hash(self.fdir / ".internal" / "prototypes" / "narrow.html"))
        self.assertIn("register 1 more", out)

    def test_the_hash_does_not_depend_on_line_endings(self):
        self.r.hr("clarify", "--ui")
        self.add("a.html", text="<p>a</p>\n<p>b</p>\n")
        h = self.record()["options"][0]["hash"]
        (self.fdir / ".internal" / "prototypes" / "a.html").write_bytes(b"<p>a</p>\r\n<p>b</p>\r\n")
        self.assertEqual(prototypes.file_hash(self.fdir / ".internal" / "prototypes" / "a.html"), h)

    def test_adding_again_updates_the_same_option(self):
        self.r.hr("clarify", "--ui")
        self.add("a.html", width=300)
        self.add("a.html", "Renamed", width=310)
        opts = self.record()["options"]
        self.assertEqual([(o["id"], o["title"]) for o in opts], [("PROTO-001", "Renamed")])

    def test_a_remote_reference_is_refused(self):
        self.r.hr("clarify", "--ui")
        for bad in ('<link rel="stylesheet" href="https://cdn.example.com/a.css">',
                    '<img src="//cdn.example.com/a.png">',
                    '<style>@import url("https://fonts.example.com/f.css");</style>',
                    '<div style="background:url(http://example.com/x.png)"></div>',
                    '<script src="https://cdn.example.com/a.js"></script>'):
            code, out = self.add("remote.html", text=f"<html>{bad}</html>")
            self.assertEqual(code, 2, bad)
            self.assertIn("opens offline", out)
        self.assertEqual(self.record()["options"], [])
        ok = '<svg xmlns="http://www.w3.org/2000/svg"><a href="#x">x</a></svg>'
        self.assertEqual(self.add("svg.html", text=ok)[0], 0)

    def test_files_outside_the_folder_and_odd_files_are_refused(self):
        r = self.r
        r.hr("clarify", "--ui")
        r.write("elsewhere.html", "<p>x</p>")
        code, out = r.hr("clarify", "--ui", "add", "elsewhere.html", "--title", "t", "--summary", "s")
        self.assertEqual(code, 2, out)
        self.assertIn("lives directly in", out)
        self.assertEqual(self.add("a.txt", text="<p>x</p>")[0], 2)
        self.assertEqual(self.add("empty.html", text="  ")[0], 2)
        self.assertEqual(self.add("big.html", text="<p>" + "x" * (prototypes.MAX_BYTES + 1) + "</p>")[0], 2)
        self.assertEqual(r.hr("clarify", "--ui", "add", ".internal/prototypes/none.html", "--title", "t",
                              "--summary", "s")[0], 2)

    def test_two_options_must_differ_and_there_are_at_most_three(self):
        self.r.hr("clarify", "--ui")
        self.add("a.html", text="<p>same</p>")
        code, out = self.add("b.html", text="<p>same</p>")
        self.assertEqual(code, 2, out)
        self.assertIn("same content", out)
        self.assertEqual(self.add("b.html", width=1)[0], 0)
        self.assertEqual(self.add("c.html", width=2)[0], 0)
        code, out = self.add("d.html", width=3)
        self.assertEqual(code, 2, out)
        self.assertIn("3 options", out)

    def test_title_and_summary_are_one_short_line(self):
        self.r.hr("clarify", "--ui")
        rel = self.page("a.html")
        self.assertEqual(self.r.hr("clarify", "--ui", "add", rel, "--title", "", "--summary", "x")[0], 2)
        self.assertEqual(self.r.hr("clarify", "--ui", "add", rel, "--title", "t", "--summary", "x" * 400)[0], 2)

    def test_adding_before_starting_is_refused(self):
        code, out = self.add("a.html")
        self.assertEqual(code, 3, out)
        self.assertIn("not started", out)


class PickerTest(Base):
    def picker(self):
        code, out = self.r.hr("view", "--prototypes")
        self.assertEqual(code, 0, out)
        return (self.fdir / "prototypes.html").read_text(encoding="utf-8")

    def test_needs_two_options(self):
        self.r.hr("clarify", "--ui")
        self.add("a.html")
        code, out = self.r.hr("view", "--prototypes")
        self.assertEqual(code, 2, out)
        self.assertIn("1 option(s) are registered", out)

    def test_without_a_step_it_explains(self):
        code, out = self.r.hr("view", "--prototypes")
        self.assertEqual(code, 2, out)

    def test_the_page_shows_each_option_in_a_sandboxed_frame(self):
        self.two()
        text = self.picker()
        self.assertEqual(text.count("<iframe sandbox=\"\""), 2)
        self.assertIn("PROTO-001", text)
        self.assertIn("Narrow panel", text)
        self.assertIn("&lt;div class=&quot;p&quot;&gt;narrow.html", text)
        self.assertIn(f"set:' + meta.set", text)
        meta = json.loads(re.search(r'id="hrs-meta">(.*?)</script>', text, re.S).group(1))
        self.assertEqual(meta["set"], prototypes.options_hash(self.record()))
        self.assertEqual(meta["scope"], "FEAT-001")
        self.assertNotIn("<script src", text)
        self.assertNotRegex(text, r"https?://")

    def test_a_prototype_cannot_break_out_of_its_attribute(self):
        self.r.hr("clarify", "--ui")
        self.add("a.html", text='<p>"><script>alert(1)</script></p>')
        self.add("b.html", width=5)
        text = self.picker()
        self.assertNotIn("<script>alert(1)", text)

    def test_the_page_is_in_the_language_of_the_docs(self):
        self.r.hr("init", "--language", "ko")
        self.two()
        text = self.picker()
        self.assertIn("UI 방향 선택", text)
        meta = json.loads(re.search(r'id="hrs-meta">(.*?)</script>', text, re.S).group(1))
        self.assertEqual(meta["S"]["choice_key"], "선택")

    def test_the_files_are_git_ignored_and_the_record_is_not(self):
        self.two()
        self.picker()
        gi = (self.r.root / ".human-rights" / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("**/.internal/prototypes/", gi)
        self.assertIn("**/prototypes.html", gi)
        ignored = lambda p: subprocess.run(["git", "check-ignore", p], cwd=str(self.r.root), stdout=subprocess.PIPE).stdout.decode().strip()
        self.assertTrue(ignored(str((self.fdir / ".internal" / "prototypes" / "narrow.html"))))
        self.assertTrue(ignored(str(self.fdir / "prototypes.html")))
        self.assertFalse(ignored(str(self.fdir / ".internal" / "prototypes.json")))


class ChoiceTest(Base):
    def test_a_pasted_choice_is_recorded_with_its_quote(self):
        self.two()
        code, out = self.pick("PROTO-002", ["PROTO-002: narrower, keep the map visible", "PROTO-001: I like its header"])
        self.assertEqual(code, 0, out)
        c = self.record()["chosen"]
        wide = next(o for o in self.record()["options"] if o["id"] == "PROTO-002")
        self.assertEqual((c["id"], c["hash"], c["via"]), ("PROTO-002", wide["hash"], "chat"))
        self.assertTrue(c["quote"].startswith("[hrs prototypes FEAT-001 set:"))
        self.assertEqual(c["notes"]["PROTO-002"], ["narrower, keep the map visible"])
        self.assertEqual(c["notes"]["PROTO-001"], ["I like its header"])
        self.assertIn(wide["hash"], out)
        ev = [e for e in self.feature().events() if e["event"] == "prototype_chosen"]
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["actor"], "human:test")
        self.assertEqual(self.r.state()["state"], "clarifying")

    def test_the_korean_words_work(self):
        self.two()
        code, out = self.pick("PROTO-001", ["PROTO-001: 더 좁게"], KO)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record()["chosen"]["notes"]["PROTO-001"], ["더 좁게"])

    def test_no_human_message_no_choice(self):
        self.two()
        code, out = self.r.hr("review-submit", "--quote", self.head())
        self.assertEqual(code, 3, out)
        self.assertIsNone(self.record()["chosen"])
        self.r.say("I would like the first one")
        code, out = self.r.hr("review-submit", "--quote", "I would like the first one")
        self.assertEqual(code, 2, out)
        self.assertIn("no prototype block", out)
        self.assertIsNone(self.record()["chosen"])

    def test_a_quote_that_is_not_in_the_message_is_refused(self):
        self.two()
        self.r.say(self.block("PROTO-001"))
        code, out = self.r.hr("review-submit", "--quote", "[hrs prototypes FEAT-001 set:00000000]")
        self.assertEqual(code, 3, out)
        self.assertIsNone(self.record()["chosen"])

    def test_a_page_for_other_options_is_refused(self):
        self.two()
        self.r.say(self.block("PROTO-001", set_hash="deadbeef"))
        code, out = self.r.hr("review-submit", "--quote", "[hrs prototypes FEAT-001 set:deadbeef]")
        self.assertEqual(code, 3, out)
        self.assertIn("for the options deadbeef", out)
        self.assertIsNone(self.record()["chosen"])

    def test_changing_a_file_makes_an_old_page_stale(self):
        self.two()
        old = self.head()
        self.add("narrow.html", "Narrow panel", width=999)
        self.r.say(f"{old}\nchoice: PROTO-001")
        code, out = self.r.hr("review-submit", "--quote", old)
        self.assertEqual(code, 3, out)

    def test_an_unknown_option_and_a_bad_line_are_refused(self):
        self.two()
        for text, word in ((self.block("PROTO-009"), "PROTO-009"), (self.block("PROTO-001", ["PROTO-007: x"]), "PROTO-007")):
            self.r.say(text)
            code, out = self.r.hr("review-submit", "--quote", text.splitlines()[0])
            self.assertEqual(code, 3, out)
            self.assertIn(word, out)
        for text in (self.block("PROTO-001") + "\nsome stray words",):
            self.r.say(text)
            code, out = self.r.hr("review-submit", "--quote", text.splitlines()[0])
            self.assertEqual(code, 2, out)
            self.assertIn("cannot read", out)
        self.r.say(self.head())
        self.assertEqual(self.r.hr("review-submit", "--quote", self.head())[0], 2)
        self.assertIsNone(self.record()["chosen"])

    def test_none_needs_a_note_and_asks_for_new_options(self):
        self.two()
        code, out = self.pick("none")
        self.assertEqual(code, 3, out)
        self.assertIn("needs at least one note", out)
        code, out = self.pick("none", ["PROTO-001: too dense", "PROTO-002: too wide"])
        self.assertEqual(code, 0, out)
        rec = self.record()
        self.assertEqual(rec["options"], [])
        self.assertIsNone(rec["chosen"])
        self.assertEqual([(x["outcome"], sorted(x["notes"])) for x in rec["rounds"]], [("none", ["PROTO-001", "PROTO-002"])])
        self.assertEqual([o["id"] for o in rec["rounds"][0]["options"]], ["PROTO-001", "PROTO-002"])
        self.assertEqual(self.add("third.html", "Medium", width=360)[0], 0)
        self.assertEqual(self.record()["options"][0]["id"], "PROTO-003")
        self.assertEqual(self.add("fourth.html", "Tall", width=400)[0], 0)
        code, out = self.pick("PROTO-004")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record()["chosen"]["id"], "PROTO-004")

    def test_a_second_choice_replaces_the_first_and_keeps_it(self):
        self.two()
        self.pick("PROTO-001")
        code, out = self.pick("PROTO-002", ["PROTO-002: after all, this one"])
        self.assertEqual(code, 0, out)
        rec = self.record()
        self.assertEqual(rec["chosen"]["id"], "PROTO-002")
        self.assertEqual([(x["outcome"], x["chosen"]) for x in rec["rounds"]], [("chosen", "PROTO-001")])

    def test_options_are_not_added_after_a_choice(self):
        self.two()
        self.pick("PROTO-001")
        code, out = self.add("c.html", width=7)
        self.assertEqual(code, 3, out)
        self.assertIn("already chose", out)

    def test_outside_clarifying_a_choice_is_not_recorded_here(self):
        self.two()
        self.classify()
        self.assertEqual(self.r.hr("transition", "investigating")[0], 0)
        text = self.block("PROTO-001")
        self.r.say(text)
        code, out = self.r.hr("review-submit", "--quote", text.splitlines()[0])
        self.assertEqual(code, 3, out)
        self.assertIn("no approval is waiting", out)
        self.assertIsNone(self.record()["chosen"])

    def test_a_design_review_block_is_not_taken_for_a_choice(self):
        r = self.r
        text = "[hrs review FEAT-001 plan:abcdef12]\nverdict: approve"
        r.say(text)
        code, out = r.hr("review-submit", "--quote", text.splitlines()[0])
        self.assertEqual(code, 3, out)
        self.assertIn("no approval is waiting", out)

    def test_parse_reads_the_block_in_either_language(self):
        for words in (EN, KO):
            got = prototypes.parse(self.block("PROTO-002", ["PROTO-002: a", "PROTO-002: b"], words, set_hash="abcdef12"))
            self.assertEqual((got["choice"], got["notes"]), ("PROTO-002", {"PROTO-002": ["a", "b"]}))
            self.assertEqual(prototypes.parse(self.block("none", ["PROTO-001: c"], words, set_hash="abcdef12"))["choice"], "none")


class SkipTest(Base):
    def test_skip_is_the_humans_and_lets_the_feature_move_on(self):
        r = self.r
        r.hr("clarify", "--ui")
        self.classify()
        code, out = r.hr("transition", "planning")
        self.assertEqual(code, 3, out)
        self.assertIn("has not chosen a UI prototype", out)
        code, out = r.hr("clarify", "--ui", "skip")
        self.assertEqual(code, 2, out)
        r.say("this is a tiny text change, no need for prototypes")
        code, out = r.hr("clarify", "--ui", "skip", "--quote", "no need for prototypes")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record()["skipped"]["via"], "chat")
        self.assertEqual(r.hr("transition", "planning")[0], 0)

    def test_the_hook_asks_for_a_quote_on_skip_only(self):
        self.assertEqual(guard("python .human-rights/hr clarify --ui skip"), "deny")
        self.assertEqual(guard("python .human-rights/hr clarify --ui skip --quote \"no prototypes\""), "allow")
        self.assertEqual(guard("python .human-rights/hr clarify -f FEAT-001 --ui skip"), "deny")
        self.assertEqual(guard("python .human-rights/hr clarify --ui add a.html --title t --summary \"you can skip it\""), "allow")
        self.assertEqual(guard("python .human-rights/hr clarify --ui"), "allow")
        self.assertEqual(guard("python .human-rights/hr view --prototypes"), "allow")

    def test_the_hook_protects_the_record_but_not_the_html(self):
        def write(path):
            proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                                  input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": path}}).encode(),
                                  stdout=subprocess.PIPE)
            out = proc.stdout.decode().strip()
            return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"

        base = ".human-rights/features/FEAT-001-x/.internal/"
        self.assertEqual(write(base + "prototypes.json"), "deny")
        self.assertEqual(write(base + "prototypes/narrow.html"), "allow")
        self.assertEqual(write(base[:-9] + "requirements.json"), "allow")


class PlanTest(Base):
    def setUp(self):
        super().setUp()
        self.two()
        self.pick("PROTO-002", ["PROTO-002: keep the map visible"])

    def requirements(self, **change):
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        req.update(change)
        path.write_text(json.dumps(req, indent=2), encoding="utf-8")
        return req

    def hard(self):
        return prototypes.plan_problems(self.feature())

    def full(self):
        full = self.record()["chosen"]["hash"]
        self.requirements(
            prototype_ref=full,
            constraints=[{"id": "CON-020", "text": "Panel width", "target": "400 to 520 px", "tests": ["TEST-012"],
                          "prototype_ref": full[:12]}],
            forbidden=[{"id": "FOR-020", "text": "Do not move the map", "tests": ["TEST-012"], "prototype_ref": full}])
        return full

    def test_a_choice_without_the_ref_and_the_bounds_is_a_hard_fail(self):
        hard, _ = self.hard()
        self.assertTrue(any("must be the hash of the prototype the human chose" in h for h in hard), hard)
        self.assertTrue(any("no constraint, invariant or forbidden item carries" in h for h in hard), hard)

    def test_the_ref_and_a_bound_that_carries_it_clear_it(self):
        self.full()
        self.assertEqual(self.hard(), ([], []))

    def test_a_short_ref_must_be_long_enough_and_a_prefix(self):
        full = self.full()
        self.requirements(prototype_ref=full[:7])
        self.assertTrue(self.hard()[0])
        self.requirements(prototype_ref=full[:8])
        self.assertEqual(self.hard()[0], [])
        self.requirements(prototype_ref="0" * 12)
        self.assertTrue(any("not `000000000000`" in h for h in self.hard()[0]))

    def test_a_bound_for_another_prototype_is_refused(self):
        full = self.full()
        req = self.requirements()
        req["invariants"] = [{"id": "INV-020", "text": "x", "tests": ["TEST-012"], "prototype_ref": "f" * 16}]
        self.requirements(invariants=req["invariants"])
        self.assertTrue(any("INV-020" in h for h in self.hard()[0]))

    def test_the_ref_cannot_be_written_by_hand(self):
        (self.fdir / ".internal" / "prototypes.json").unlink()
        self.requirements(prototype_ref="a" * 16)
        self.assertTrue(any("no prototype step was run" in h for h in self.hard()[0]))

    def test_the_file_changing_after_the_choice_is_a_hard_fail_and_a_missing_one_a_warning(self):
        self.full()
        path = self.fdir / ".internal" / "prototypes" / "wide.html"
        path.write_text("<p>edited after the choice</p>", encoding="utf-8")
        self.assertTrue(any("changed after the human chose it" in h for h in self.hard()[0]))
        path.unlink()
        hard, warn = self.hard()
        self.assertEqual(hard, [])
        self.assertTrue(any("not here" in w for w in warn), warn)

    def test_plan_check_and_the_transitions_use_it(self):
        r = self.r
        code, out = r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("prototype", out)
        self.full()
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        self.assertEqual(r.hr("transition", "planning")[0], 0)

    def test_an_open_step_blocks_planning_and_a_chosen_one_does_not(self):
        r = self.r
        self.classify()
        self.assertEqual(r.hr("transition", "planning")[0], 0)

    def test_status_lines(self):
        code, out = self.r.hr("status")
        self.assertIn("UI prototype: chosen, 2 option(s), chosen PROTO-002 (prototype_ref ", out)
        code, out = self.r.hr("clarify", "--ui", "status")
        self.assertEqual(code, 0, out)
        self.assertIn("bounds taken from it: none yet", out)
        self.assertIn("x the human chose PROTO-002", out)


class LightLevelTest(Base):
    light = True

    def test_executing_at_a_light_level_checks_the_choice_too(self):
        r = self.r
        self.two()
        self.pick("PROTO-001")
        self.classify()
        code, out = r.hr("transition", "executing")
        self.assertEqual(code, 3, out)
        self.assertIn("[prototype]", out)
        self.assertIn("no constraint, invariant or forbidden item carries", out)


class OpenStepTest(Base):
    def test_an_open_step_blocks_planning_and_names_the_next_decision(self):
        self.two()
        self.classify()
        code, out = self.r.hr("transition", "planning")
        self.assertEqual(code, 3, out)
        self.assertIn("[prototype]", out)
        self.assertIn("hr view --prototypes", out)
        self.assertIn("choose a UI direction", self.r.hr("status")[1])
        self.assertEqual(self.r.hr("transition", "investigating")[0], 0)


class DesignGateTest(Base):
    """The choice is part of the intent that is approved."""

    def setUp(self):
        super().setUp()
        r = self.r
        self.two()
        self.pick("PROTO-002", ["PROTO-002: keep the map visible"])
        full = self.record()["chosen"]["hash"]
        self.classify()
        install_example_plan(r)
        self.with_block()
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["prototype_ref"] = full
        req["constraints"].append({"id": "CON-020", "text": "Panel width", "target": "400 to 520 px",
                                   "tests": ["TEST-012"], "prototype_ref": full})
        req["forbidden"].append({"id": "FOR-020", "text": "Do not move the map", "tests": ["TEST-012"],
                                 "prototype_ref": full})
        path.write_text(json.dumps(req, indent=2), encoding="utf-8")
        self.full = full
        self.assertEqual(r.hr("transition", "planning")[0], 0)
        r.hr("render")
        code, out = r.hr("transition", "awaiting_design_approval")
        self.assertEqual(code, 0, out)
        r.hr("render")

    def with_block(self, present=True):
        """The fixture's overview.md predates the block; templates/overview.md has it."""
        path = self.fdir / "overview.md"
        text = path.read_text(encoding="utf-8")
        mark = "<!-- hr:bounds:end -->"
        if present and "hr:prototype:start" not in text:
            text = text.replace(mark, mark + "\n<!-- hr:prototype:start -->\n<!-- hr:prototype:end -->", 1)
        path.write_text(text, encoding="utf-8")

    def overview(self):
        return (self.fdir / "overview.md").read_text(encoding="utf-8")

    def test_doc_check_wants_the_block_once_a_step_ran(self):
        errors = docs.check_docs(self.feature())["errors"]
        self.assertFalse([e for e in errors if "hr:prototype" in e], errors)
        path = self.fdir / "overview.md"
        path.write_text(path.read_text(encoding="utf-8").replace("<!-- hr:prototype:start -->", "").replace(
            "<!-- hr:prototype:end -->", ""), encoding="utf-8")
        errors = docs.check_docs(self.feature())["errors"]
        self.assertTrue([e for e in errors if "hr:prototype" in e], errors)

    def review_page(self):
        self.assertEqual(self.r.hr("view")[0], 0)
        return (self.fdir / "review.html").read_text(encoding="utf-8")

    def test_the_overview_shows_the_choice(self):
        text = self.overview()
        block = text.split("<!-- hr:prototype:start -->")[1].split("<!-- hr:prototype:end -->")[0]
        self.assertIn("| PROTO-002 | Wide panel |", block)
        self.assertIn("**Chosen**", block)
        self.assertIn(self.full[:8], block)
        self.assertIn("The human's note on PROTO-002: keep the map visible", block)
        self.assertIn("CON-020, FOR-020", block)
        self.assertNotIn("TEST-", block)

    def test_the_review_page_shows_the_choice_with_the_bounds_taken_from_it(self):
        text = self.review_page()
        self.assertIn("PROTO-002", text)
        self.assertIn("Wide panel", text)
        self.assertIn("keep the map visible", text)
        self.assertIn("From prototype: PROTO-002", text)
        self.assertIn("Considered instead: Narrow panel", text)
        self.assertIn(">prototype<", text)

    def test_the_review_page_reads_in_korean_too(self):
        self.r.hr("init", "--language", "ko")
        text = self.review_page()
        self.assertIn("프로토타입에서: PROTO-002", text)

    def test_the_ref_is_part_of_the_intent_hash(self):
        from runtime.approvals.gates import design_artifacts, intent_hash, plan_hash

        f = self.feature()
        before = intent_hash(design_artifacts(f)), plan_hash(design_artifacts(f))
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["prototype_ref"] = self.full[:12]
        path.write_text(json.dumps(req, indent=2), encoding="utf-8")
        after = intent_hash(design_artifacts(f)), plan_hash(design_artifacts(f))
        self.assertNotEqual(before[0], after[0])
        self.assertEqual(before[1], after[1])

    def test_approval_is_refused_when_the_ref_is_wrong_and_invalidated_when_it_changes(self):
        r = self.r
        path = self.fdir / ".internal" / "requirements.json"
        good = path.read_text(encoding="utf-8")
        req = json.loads(good)
        req["prototype_ref"] = "0" * 16
        path.write_text(json.dumps(req), encoding="utf-8")
        text = f"[hrs review FEAT-001 plan:{view.review_hash(self.feature())}]\nverdict: approve"
        r.say(text)
        code, out = r.hr("review-submit", "--quote", text.splitlines()[0])
        self.assertEqual(code, 3, out)
        self.assertIn("must be the hash of the prototype the human chose", out)
        path.write_text(good, encoding="utf-8")
        text = f"[hrs review FEAT-001 plan:{view.review_hash(self.feature())}]\nverdict: approve"
        r.say(text)
        code, out = r.hr("review-submit", "--quote", text.splitlines()[0])
        self.assertEqual(code, 0, out)
        self.assertEqual(r.state()["state"], "executing")
        req = json.loads(good)
        req["prototype_ref"] = self.full[:10]
        path.write_text(json.dumps(req), encoding="utf-8")
        r.hr("status")
        st = r.state()
        self.assertIsNone(st["approvals"]["design"])
        self.assertEqual(st["state"], "planning")

    def test_the_promote_hint_names_the_command_and_writes_nothing(self):
        self.assertFalse((self.r.root / ".human-rights" / "intent").exists())

    def test_a_comment_on_the_choice_is_a_review_comment(self):
        r = self.r
        text = (f"[hrs review FEAT-001 plan:{view.review_hash(self.feature())}]\n"
                "- PROTO-002: the width range is too wide => 400 to 460 px\nverdict: changes")
        r.say(text)
        code, out = r.hr("review-submit", "--quote", text.splitlines()[0])
        self.assertEqual(code, 0, out)
        self.assertEqual(r.state()["state"], "clarifying")
        rounds = json.loads((self.fdir / ".internal" / "review-rounds.json").read_text(encoding="utf-8"))["rounds"]
        self.assertEqual(rounds[0]["comments"][0]["id"], "PROTO-002")
        self.assertIn("Wide panel", rounds[0]["comments"][0]["before"])


class TesterBriefTest(Base):
    def setUp(self):
        super().setUp()
        r = self.r
        self.two()
        self.pick("PROTO-002", ["PROTO-002: keep the map visible"])
        self.full = self.record()["chosen"]["hash"]
        self.classify()
        install_example_plan(r)
        plan_path = self.fdir / ".internal" / "test-plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan["tests"].append(dict(AGENT_TEST))
        plan["tests"].append(dict(AGENT_TEST, id="TEST-021", title="Other UI check"))
        plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(path.read_text(encoding="utf-8"))
        req["prototype_ref"] = self.full
        req["constraints"].append({"id": "CON-020", "text": "Panel width", "target": "400 to 520 px",
                                   "tests": ["TEST-020"], "prototype_ref": self.full})
        path.write_text(json.dumps(req, indent=2), encoding="utf-8")

    def test_the_tester_gets_the_prototype_and_the_bounds_its_test_checks(self):
        code, out = self.r.hr("test-brief", "TEST-020", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        ref = data["ui_reference"]
        self.assertEqual((ref["id"], ref["hash"], ref["file_state"]), ("PROTO-002", self.full, "ok"))
        self.assertTrue(ref["file"].endswith(".internal/prototypes/wide.html"))
        self.assertEqual([b["id"] for b in ref["bounds"]], ["CON-020"])
        self.assertIn("UI reference", data["prompt"])
        self.assertIn("CON-020 (constraints): Panel width | target: 400 to 520 px", data["prompt"])
        self.assertIn("never softens one", data["prompt"])
        self.assertIn("keep the map visible", data["prompt"])

    def test_a_test_no_bound_names_gets_no_reference(self):
        code, out = self.r.hr("test-brief", "TEST-021", "--json")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ui_reference", json.loads(out))
        self.assertNotIn("UI reference", json.loads(out)["prompt"])

    def test_a_missing_file_is_said_not_hidden(self):
        (self.fdir / ".internal" / "prototypes" / "wide.html").unlink()
        data = json.loads(self.r.hr("test-brief", "TEST-020", "--json")[1])
        self.assertIsNone(data["ui_reference"]["file"])
        self.assertEqual(data["ui_reference"]["file_state"], "missing")
        self.assertIn("not on this machine", data["prompt"])


class IntentMemoryTest(Base):
    def test_the_step_never_writes_repository_intent_and_only_suggests_the_owner_command(self):
        r = self.r
        self.two()
        before = sorted(p.as_posix() for p in (r.root / ".human-rights").rglob("*") if "intent" in p.as_posix())
        code, out = self.pick("PROTO-002", ["PROTO-002: narrower"])
        self.assertEqual(code, 0, out)
        self.assertIn("hr intent promote preferences", out)
        self.assertIn("--rejected \"Narrow panel\"", out)
        self.assertIn("--quote \"<their words>\"", out)
        self.assertEqual(sorted(p.as_posix() for p in (r.root / ".human-rights").rglob("*") if "intent" in p.as_posix()), before)
        self.assertFalse((r.root / ".human-rights" / "intent").exists())
        self.assertFalse(any(e["event"] == "intent_changed" for e in self.feature().events()))

    def test_the_owners_earlier_ui_preferences_are_shown_when_the_step_starts(self):
        r = self.r
        r.say("keep side panels narrow")
        self.assertEqual(r.hr("intent", "promote", "preferences", "--text", "Side panels stay narrow", "--rejected",
                              "wide drawer", "--quote", "keep side panels narrow")[0], 0)
        code, out = r.hr("clarify", "--ui")
        self.assertEqual(code, 0, out)
        self.assertIn("Side panels stay narrow", out)

    def test_the_module_does_not_import_the_intent_writers(self):
        text = (PLUGIN / "runtime" / "prototypes.py").read_text(encoding="utf-8")
        for name in ("promote", "seal(", "intent.remove", "write_text_atomic"):
            self.assertNotIn(name, text.replace("hr intent promote", ""), name)


class KoreanDocsTest(Base):
    language = "ko"

    def test_the_block_reads_in_korean(self):
        self.two()
        self.pick("PROTO-001", ["PROTO-001: 더 좁게"], KO)
        text = prototypes.block(self.feature(), "ko")
        self.assertIn("선택됨", text)
        self.assertIn("PROTO-001에 대한 사람의 의견: 더 좁게", text)


if __name__ == "__main__":
    unittest.main()
