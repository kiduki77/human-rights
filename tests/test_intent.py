import json
import subprocess
import sys
import unittest
from unittest import mock

from helpers import L0_AXES, PLUGIN, Repo, no_terminal

SESSION = ("invariants", "--text", "Sessions expire after 30 minutes", "--paths", "src/auth/**",
           "--concept", "session,login", "--checks", "tests/test_auth.py::test_expiry")


def hook(tool, **inp):
    proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                          input=json.dumps({"tool_name": tool, "tool_input": inp}).encode(), stdout=subprocess.PIPE)
    return "deny" if b'"deny"' in proc.stdout else "allow"


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")
        self.dir = self.r.root / ".human-rights" / "intent"

    def tearDown(self):
        self.r.cleanup()

    def promote(self, *args, by="owner"):
        code, out = self.r.hr("intent", "promote", *args, "--by", by)
        self.assertEqual(code, 0, out)
        return out

    def seal(self):
        return json.loads((self.dir / "intent.seal").read_text(encoding="utf-8"))

    def start(self):
        self.r.hr("new", "Tidy the login card")
        return self.r.hr("classify", "--axes", L0_AXES)

    def refused(self, result):
        code, out = result
        self.assertEqual(code, 3, out)
        self.assertIn("[intent]", out)
        self.assertIn("hr intent accept", out)


class PromoteTest(Base):
    def test_an_entry_gets_an_id_a_file_and_a_seal(self):
        out = self.promote(*SESSION)
        self.assertIn("INV-001 added to invariants.yaml", out)
        text = (self.dir / "invariants.yaml").read_text(encoding="utf-8")
        for part in ('INV-001:', 'text: "Sessions expire after 30 minutes"', 'paths: ["src/auth/**"]',
                     'concepts: ["session", "login"]', 'checks: ["tests/test_auth.py::test_expiry"]',
                     'provenance: "owner"'):
            self.assertIn(part, text)
        sealed = self.seal()
        self.assertEqual((sealed["by"], sealed["via"]), ("owner", "cli"))
        self.assertIn("invariants", sealed["files"])
        self.assertIn("INV-002", self.promote(*SESSION))

    def test_each_kind_has_its_own_id_and_fields(self):
        self.assertIn("PREF-001", self.promote("preferences", "--text", "Dense tables", "--rejected", "cards,wide gaps"))
        self.assertIn("CD-001", self.promote("decisions", "--text", "Events go through the bus", "--from", "FEAT-003/DEC-002"))
        self.assertIn("DLG-001", self.promote("delegation", "--text", "Rename private helpers freely"))
        self.assertIn('provenance: "FEAT-003 / DEC-002"', (self.dir / "decisions.yaml").read_text(encoding="utf-8"))
        self.assertIn('rejected: ["cards", "wide gaps"]', (self.dir / "preferences.yaml").read_text(encoding="utf-8"))

    def test_a_field_of_another_kind_or_a_bad_reference_is_refused(self):
        for extra in (["--checks", "t"], ["--rejected", "x"], ["--from", "somewhere"]):
            code, out = self.r.hr("intent", "promote", "decisions", "--text", "x", *extra, "--by", "owner")
            self.assertEqual(code, 2, out)
        self.assertFalse((self.dir / "decisions.yaml").exists())

    def test_quotes_and_backslashes_cannot_break_the_file(self):
        self.promote("decisions", "--text", 'Use "strict" mode in C:\\tools', "--paths", "a/**")
        entry = json.loads(self.r.hr("intent", "list", "decisions", "--json")[1])["decisions"]["active"]["CD-001"]
        self.assertEqual(entry["text"], "Use 'strict' mode in C:/tools")

    def test_promotion_needs_a_human(self):
        with no_terminal():
            code, out = self.r.hr("intent", "promote", *SESSION, "--by", "mallory")
        self.assertEqual(code, 3, out)
        code, out = self.r.hr("intent", "promote", *SESSION)
        self.assertEqual(code, 2, out)
        self.r.say("ship it")
        code, out = self.r.hr("intent", "promote", *SESSION, "--quote", "keep sessions at 30 minutes")
        self.assertEqual(code, 3, out)
        self.assertFalse(self.dir.exists())

    def test_a_chat_quote_is_recorded_in_the_entry_and_the_seal(self):
        self.r.say("Yes, remember it: sessions expire after 30 minutes.")
        code, out = self.r.hr("intent", "promote", *SESSION, "--quote", "sessions expire after 30 minutes")
        self.assertEqual(code, 0, out)
        self.assertIn("via chat", out)
        self.assertIn('quote: "sessions expire after 30 minutes"', (self.dir / "invariants.yaml").read_text(encoding="utf-8"))
        self.assertEqual(self.seal()["via"], "chat")


class KeepSmallTest(Base):
    def test_a_superseded_entry_is_archived_with_what_replaced_it(self):
        self.promote(*SESSION)
        self.promote("invariants", "--text", "Sessions expire after 15 minutes", "--paths", "src/auth/**",
                     "--supersedes", "INV-001")
        text = (self.dir / "invariants.yaml").read_text(encoding="utf-8")
        self.assertLess(text.index("INV-002:"), text.index("archived:"))
        self.assertIn('superseded_by: "INV-002"', text)
        self.assertIn("Sessions expire after 30 minutes", text.split("archived:")[1])
        self.assertNotIn("INV-001", text.split("archived:")[0])
        code, out = self.r.hr("intent", "relevant", "--paths", "src/auth/login.py")
        self.assertIn("INV-002", out)
        self.assertNotIn("INV-001", out)
        self.assertIn("INV-001", self.r.hr("intent", "list", "--archived")[1])
        self.assertNotIn("INV-001", self.r.hr("intent", "list")[1])

    def test_an_id_is_not_reused_after_it_is_archived(self):
        self.promote(*SESSION)
        self.r.hr("intent", "remove", "INV-001", "--by", "owner")
        self.assertIn("INV-002", self.promote(*SESSION))

    def test_superseding_something_that_is_not_active_is_refused(self):
        code, out = self.r.hr("intent", "promote", *SESSION, "--supersedes", "INV-009", "--by", "owner")
        self.assertEqual(code, 2, out)

    def test_remove_archives_and_deletes_nothing(self):
        self.promote(*SESSION)
        code, out = self.r.hr("intent", "remove", "INV-001", "--by", "owner")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing is deleted", out)
        text = (self.dir / "invariants.yaml").read_text(encoding="utf-8")
        self.assertIn("removed: true", text)
        self.assertIn('archived_by: "owner"', text)
        self.assertIn("Sessions expire", text)
        self.assertNotIn("INV-001", self.r.hr("intent", "relevant", "--paths", "src/auth/x.py")[1])
        code, out = self.r.hr("intent", "remove", "INV-001", "--by", "owner")
        self.assertEqual(code, 2, out)

    def test_remove_needs_a_human(self):
        self.promote(*SESSION)
        with no_terminal():
            self.assertEqual(self.r.hr("intent", "remove", "INV-001", "--by", "mallory")[0], 3)
        self.assertIn("INV-001:", (self.dir / "invariants.yaml").read_text(encoding="utf-8").split("archived:")[0])


class RelevantTest(Base):
    def setUp(self):
        super().setUp()
        self.promote(*SESSION)
        self.promote("preferences", "--text", "Dense tables", "--rejected", "cards", "--concept", "ui,layout")
        self.promote("delegation", "--text", "Rename private helpers freely")
        self.promote("decisions", "--text", "Money is integer cents", "--paths", "src/billing", "--from", "FEAT-004/DEC-001")

    def ids(self, *args):
        code, out = self.r.hr("intent", "relevant", *args, "--json")
        self.assertEqual(code, 0, out)
        return [e["id"] for e in json.loads(out)["entries"]]

    def test_a_path_matches_a_glob_and_a_directory(self):
        self.assertEqual(self.ids("--paths", "src/auth/login.py"), ["INV-001", "DLG-001"])
        self.assertEqual(self.ids("--paths", "src/billing/tax.py"), ["CD-001", "DLG-001"])
        self.assertEqual(self.ids("--paths", "docs/readme.md"), ["DLG-001"])

    def test_a_concept_matches_whole_words_in_a_phrase(self):
        self.assertEqual(self.ids("--concept", "the login page layout"), ["INV-001", "PREF-001", "DLG-001"])
        self.assertEqual(self.ids("--concept", "build pipeline"), ["DLG-001"])

    def test_everything_active_is_listed_without_a_filter(self):
        self.assertEqual(self.ids(), ["INV-001", "CD-001", "PREF-001", "DLG-001"])
        self.assertEqual(self.ids("preferences"), ["PREF-001"])

    def test_the_text_shows_the_checks_and_what_was_turned_down(self):
        out = self.r.hr("intent", "relevant", "--paths", "src/auth/x.py", "--concept", "ui")[1]
        self.assertIn("[invariant] INV-001: Sessions expire after 30 minutes", out)
        self.assertIn("tests/test_auth.py::test_expiry", out)
        self.assertIn("rejected: cards", out)

    def test_nothing_to_say_is_said(self):
        self.r.hr("intent", "remove", "DLG-001", "--by", "owner")
        self.assertIn("no prior intent", self.r.hr("intent", "relevant", "--paths", "docs/x.md")[1])

    def test_classify_loads_the_intent_that_applies(self):
        self.r.hr("new", "Tidy the login card")
        code, out = self.r.hr("classify", "--axes", L0_AXES, "--paths", "src/auth/login.py", "--concept", "login card",
                                "--searched", "login_card")
        self.assertEqual(code, 0, out)
        self.assertIn("Prior intent", out)
        self.assertIn("INV-001", out)
        self.assertNotIn("PREF-001", out)


class NothingStoredTest(Base):
    def test_a_workspace_without_intent_is_unchanged(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertNotIn("Prior intent", out)
        self.assertEqual(self.r.hr("transition", "executing")[0], 0)
        self.assertFalse(self.dir.exists())

    def test_the_runtime_stores_nothing_when_a_feature_completes(self):
        self.start()
        self.r.write(".human-rights/features/FEAT-001-tidy-the-login-card/.internal/requirements.json", "{}")
        fdir = self.r.feature_dir()
        req = json.loads((fdir / ".internal" / "requirements.json").read_text(encoding="utf-8") or "{}")
        req["decisions"] = [
            {"id": "DEC-001", "question": "Card density?", "answer": "Dense", "decided_by": "user"},
            {"id": "DEC-002", "question": "Border?", "answer": "None", "decided_by": "default"},
        ]
        (fdir / ".internal" / "requirements.json").write_text(json.dumps(req), encoding="utf-8")
        self.assertEqual(self.r.hr("transition", "executing")[0], 0)
        self.assertEqual(self.r.hr("verify", "--adhoc", 'python -c "pass"', "--title", "lint")[0], 0)
        self.assertEqual(self.r.hr("transition", "verifying_tasks")[0], 0)
        code, out = self.r.hr("transition", "completed")
        self.assertEqual(code, 0, out)
        self.assertIn("FEAT-001 / DEC-001: Card density? -> Dense", out)
        self.assertNotIn("DEC-002", out)
        self.assertIn("Nothing is stored until the human says so", out)
        self.assertFalse(self.dir.exists())

    def test_a_decision_already_promoted_is_not_suggested_again(self):
        from runtime import intent
        from runtime.state.store import Workspace

        self.promote("decisions", "--text", "Dense", "--from", "FEAT-001/DEC-001")
        rows = intent.promotable(intent.load(Workspace(self.r.root)),
                                 {"decisions": [{"id": "DEC-001", "decided_by": "user"},
                                                {"id": "DEC-003", "decided_by": "user"}]}, "FEAT-001")
        self.assertEqual([x["ref"] for x in rows], ["FEAT-001 / DEC-003"])


class ChangedBehindTheOwnerTest(Base):
    def setUp(self):
        super().setUp()
        self.promote(*SESSION)
        self.file = self.dir / "invariants.yaml"

    def test_a_hand_edit_stops_classification_until_accepted(self):
        self.file.write_text(self.file.read_text(encoding="utf-8").replace("30 minutes", "9 hours"), encoding="utf-8")
        result = self.start()
        self.refused(result)
        self.assertIn("invariants.yaml", result[1])
        self.assertEqual(self.r.hr("intent", "accept", "--by", "owner")[0], 0)
        self.assertEqual(self.r.hr("classify", "--axes", L0_AXES)[0], 0)

    def test_layout_and_comments_are_not_a_change(self):
        text = self.file.read_text(encoding="utf-8").replace("\n", "\r\n")
        self.file.write_bytes(("# reviewed in March\r\n\r\n" + text).encode("utf-8"))
        self.assertEqual(self.start()[0], 0)

    def test_an_unrecorded_file_stops_classification(self):
        self.r.write(".human-rights/intent/preferences.yaml", 'PREF-001:\n  text: "Dense tables"\n')
        self.refused(self.start())

    def test_a_missing_file_stops_classification(self):
        self.file.unlink()
        self.refused(self.start())

    def test_a_change_during_the_feature_stops_the_next_step(self):
        self.assertEqual(self.start()[0], 0)
        self.file.write_text("", encoding="utf-8")
        self.refused(self.r.hr("transition", "executing"))

    def test_both_files_removed_during_the_feature_stop_the_next_step(self):
        self.assertEqual(self.start()[0], 0)
        for f in self.dir.iterdir():
            f.unlink()
        self.refused(self.r.hr("transition", "executing"))

    def test_the_store_removed_between_features_is_found_in_history(self):
        self.r.commit("add the intent")
        for f in self.dir.iterdir():
            f.unlink()
        self.r.commit("tidy")
        self.refused(self.start())

    def test_an_unreadable_record_counts_as_a_change(self):
        (self.dir / "intent.seal").write_text("{", encoding="utf-8")
        self.refused(self.start())

    def test_promote_and_remove_wait_for_the_owner_to_accept(self):
        self.file.write_text("", encoding="utf-8")
        before = (self.dir / "intent.seal").read_text(encoding="utf-8")
        self.refused(self.r.hr("intent", "promote", "decisions", "--text", "x", "--by", "owner"))
        self.refused(self.r.hr("intent", "remove", "INV-001", "--by", "owner"))
        self.assertEqual((self.dir / "intent.seal").read_text(encoding="utf-8"), before)

    def test_the_list_says_so(self):
        self.file.write_text("", encoding="utf-8")
        code, out = self.r.hr("intent")
        self.assertEqual(code, 0, out)
        self.assertIn("[intent]", out)

    def test_accepting_is_a_human_decision(self):
        self.file.write_text("", encoding="utf-8")
        before = (self.dir / "intent.seal").read_text(encoding="utf-8")
        self.assertEqual(self.r.hr("intent", "accept")[0], 2)
        with no_terminal():
            self.assertEqual(self.r.hr("intent", "accept", "--by", "mallory")[0], 3)
        self.r.say("ship it")
        self.assertEqual(self.r.hr("intent", "accept", "--quote", "I edited it")[0], 3)
        self.assertEqual((self.dir / "intent.seal").read_text(encoding="utf-8"), before)

    def test_accept_with_no_store_at_all_is_allowed(self):
        for f in self.dir.iterdir():
            f.unlink()
        code, out = self.r.hr("intent", "accept", "--by", "owner")
        self.assertEqual(code, 0, out)
        self.assertIn("0 invariants", out)
        self.assertEqual(self.start()[0], 0)


class ParserTest(Base):
    def test_the_two_readers_agree_on_what_the_file_holds(self):
        from runtime import intent
        from runtime.state.store import Workspace

        self.promote(*SESSION)
        self.promote("invariants", "--text", "Sessions: 15 min # not a comment", "--supersedes", "INV-001")
        self.promote("preferences", "--text", "Dense tables", "--rejected", "cards, wide gaps")
        ws = Workspace(self.r.root)
        with_yaml = intent.load(ws)
        with mock.patch.dict(sys.modules, {"yaml": None}):
            without = intent.load(ws)
            self.assertIsNone(intent.problem(ws))
        self.assertEqual(with_yaml, without)
        self.assertEqual(without["invariants"]["active"]["INV-002"]["text"], "Sessions: 15 min # not a comment")
        self.assertEqual(without["invariants"]["archived"]["INV-001"]["superseded_by"], "INV-002")

    def test_a_typo_in_a_field_name_is_refused(self):
        self.r.write(".human-rights/intent/decisions.yaml", 'CD-001:\n  text: "x"\n  path: ["a"]\n')
        code, out = self.r.hr("intent")
        self.assertEqual(code, 2, out)
        self.assertIn("unknown field 'path'", out)

    def test_text_is_required_and_ids_have_the_kinds_prefix(self):
        self.r.write(".human-rights/intent/decisions.yaml", 'CD-001:\n  paths: ["a"]\n')
        self.assertIn("text is required", self.r.hr("intent")[1])
        self.r.write(".human-rights/intent/decisions.yaml", 'INV-001:\n  text: "x"\n')
        self.assertIn("not an id like CD-001", self.r.hr("intent")[1])


class HookTest(unittest.TestCase):
    def test_the_files_and_the_record_are_the_owners(self):
        for name in ("invariants.yaml", "decisions.yaml", "preferences.yaml", "delegation.yaml", "intent.seal"):
            self.assertEqual(hook("Write", file_path=f"C:/repo/.human-rights/intent/{name}"), "deny", name)
            self.assertEqual(hook("Edit", file_path=f"C:\\repo\\.human-rights\\intent\\{name}"), "deny", name)
            self.assertEqual(hook("Bash", command=f"echo x >> .human-rights/intent/{name}"), "deny", name)
            self.assertEqual(hook("Bash", command=f"rm .human-rights/intent/{name}"), "deny", name)
            self.assertEqual(hook("Read", file_path=f"C:/repo/.human-rights/intent/{name}"), "allow", name)
            self.assertEqual(hook("Bash", command=f"cat .human-rights/intent/{name}"), "allow", name)

    def test_changing_the_store_is_a_human_decision(self):
        for sub in ("promote invariants --text x", "remove INV-001", "accept"):
            self.assertEqual(hook("Bash", command=f".human-rights/hr intent {sub}"), "deny", sub)
            self.assertEqual(hook("Bash", command=f'.human-rights/hr intent {sub} --quote "I decided"'), "allow", sub)
        self.assertEqual(hook("Bash", command=".human-rights/hr intent relevant --paths src/a.py"), "allow")
        self.assertEqual(hook("Bash", command=".human-rights/hr intent"), "allow")


if __name__ == "__main__":
    unittest.main()
