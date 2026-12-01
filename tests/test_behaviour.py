import json
import unittest
from pathlib import Path

from helpers import PY
from runtime import docs, redpill
from runtime.common import HRError
from runtime.state.store import Workspace
from runtime.verification import behaviour
from runtime.verification.plan_check import check_plan
from test_fidelity import VALUE, Fixture

TEST_FILE = "x = 1\n"
# prints the value the code under test returns, with the time. Exit 0 only once the code returns 2
CHANGING = (f'{PY} -c "import datetime, sys; from src import feature; v = feature.value(); '
            "print('value', v, 'at', datetime.datetime.now().isoformat()); sys.exit(0 if v == 2 else 1)\"")
# prints the same lines every time, apart from a UUID, a port and a duration
STABLE = (f'{PY} -c "import random, time, uuid; print(\'stable output\'); print(\'id\', uuid.uuid4()); '
          "print('listening on http://localhost:' + str(random.randint(10000, 60000))); "
          "print('done in ' + str(round(random.random(), 3)) + 's')\"")


def norm(text, cfg=None):
    return behaviour.normalize(text.encode(), behaviour.rules(cfg or {}))


class NormalizeTest(unittest.TestCase):
    def test_each_nondeterministic_part_becomes_a_placeholder(self):
        cases = {
            "2026-12-01T10:20:30.123456+09:00 up": "<TIME> up",
            "2026-12-01T10:20:30Z up": "<TIME> up",
            "2026-12-01 10:20:30,456 INFO": "<TIME> INFO",
            "Tue, 01 Dec 2026 10:20:30 GMT": "<TIME>",
            "at 10:20:30 sharp": "at <TIME> sharp",
            "id 123e4567-e89b-12d3-a456-426614174000 end": "id <UUID> end",
            "Ran 3 tests in 0.002s": "Ran 3 tests in <DURATION>",
            "3 passed in 12.5 seconds": "3 passed in <DURATION>",
            "took 15ms": "took <DURATION>",
            "http://localhost:54321/api and 127.0.0.1:8000": "http://localhost:<PORT>/api and 127.0.0.1:<PORT>",
            "object at 0x7f3a9c1d2b40": "object at <ADDR>",
        }
        for raw, want in cases.items():
            self.assertEqual(norm(raw)[0], want, raw)

    def test_what_is_not_nondeterministic_is_left_alone(self):
        for raw in ("3 tests passed", "version 1.2.3", "mask 0xff", "5 sessions", "port 8080 is the default",
                    "localhost is up", "line 10:20", "value 12"):
            self.assertEqual(norm(raw)[0], raw)

    def test_the_replacements_are_counted_by_name(self):
        text, counts = norm("a 10:00:01 b 10:00:02 c 123e4567-e89b-12d3-a456-426614174000 d 0.5s")
        self.assertEqual(counts, {"TIME": 2, "UUID": 1, "DURATION": 1})

    def test_line_endings_are_not_a_difference(self):
        self.assertEqual(norm("a\r\nb\r\n")[0], norm("a\nb\n")[0])

    def test_the_directory_the_test_ran_in_is_replaced(self):
        rules = behaviour.rules({}, Path("/work/repo"))
        self.assertEqual(behaviour.normalize(b"File /work/repo/tests/x.py", rules)[0], "File <ROOT>/tests/x.py")
        base = behaviour.normalize(b"File /tmp/hr-base-ab12_cd/tree/tests/x.py", behaviour.rules({}))[0]
        self.assertEqual(base, "File <ROOT>/tests/x.py")

    def test_the_owner_adds_regexes_and_a_bad_one_is_refused(self):
        cfg = {"verification": {"compare_normalize": [r"token [0-9a-f]{8}"]}}
        text, counts = norm("token deadbeef", cfg)
        self.assertEqual((text, counts), ("<CUSTOM-1>", {"CUSTOM-1": 1}))
        self.assertEqual(behaviour.names(cfg)[-1], "CUSTOM-1: token [0-9a-f]{8}")
        self.assertEqual(behaviour.names({})[:2], ["ROOT", "UUID"])
        with self.assertRaises(HRError):
            behaviour.rules({"verification": {"compare_normalize": ["(unclosed"]}})


class Flow(Fixture):
    """An L3 feature. TEST-001 prints the value of the code under test (1 at the start, 2 once implemented) and is a
    fail-first test. TEST-012 is a regression test that prints the same thing every time."""

    def setUp(self):
        super().setUp()
        r = self.r
        r.write("tests/test_new.py", TEST_FILE)
        r.commit("the files the plan names")

        def plan(p):
            self.find(p, "TEST-001").update(command=CHANGING, compare_base=True)
            self.find(p, "TEST-012").update(command=STABLE, compare_base=True)
        self.edit_plan(plan)
        self.approve_design()

    def implement(self):
        self.r.write("src/feature.py", VALUE.format(2))
        self.r.commit("implement")

    def verify(self, *ids):
        return self.r.hr("verify", "--test", *(ids or ("TEST-001", "TEST-012")))

    def last(self, tid):
        return [x for x in self.results()["runs"] if x["test_id"] == tid][-1]

    def block(self, name="verification.md"):
        self.r.hr("render")
        text = (self.fdir / name).read_text(encoding="utf-8")
        return text.split("<!-- hr:behaviour:start -->")[1].split("<!-- hr:behaviour:end -->")[0]


class RunTest(Flow):
    def test_a_changed_and_a_preserved_behaviour_with_the_nondeterministic_parts_replaced(self):
        self.verify()
        self.implement()
        code, out = self.verify()
        self.assertEqual(code, 0, out)
        c1, c12 = self.last("TEST-001")["compare"], self.last("TEST-012")["compare"]
        self.assertEqual((c1["state"], c1["exit_before"], c1["exit_after"]), ("changed", 1, 0))
        self.assertEqual((c1["added"], c1["removed"]), (1, 1))
        self.assertEqual(c1["normalized"], {"TIME": 2})
        self.assertEqual((c12["state"], c12["added"], c12["removed"]), ("preserved", 0, 0))
        self.assertEqual(c12["normalized"], {"UUID": 2, "PORT": 2, "DURATION": 2})
        self.assertIn("behaviour changed since the starting commit", out)
        self.assertIn("exit 1 → 0; +1 −1 lines", out)
        self.assertIn("behaviour preserved since the starting commit", out)
        evidence = self.fdir / "evidence" / "TEST-001"
        self.assertRegex((evidence / "before.txt").read_text(encoding="utf-8"), r"^value 1 at <TIME>\s*$")
        self.assertRegex((evidence / "after.txt").read_text(encoding="utf-8"), r"^value 2 at <TIME>\s*$")
        self.assertIn("<UUID>", (self.fdir / "evidence" / "TEST-012" / "after.txt").read_text(encoding="utf-8"))

    def test_a_test_that_is_fail_first_and_compared_runs_at_the_base_once(self):
        self.verify("TEST-001")
        self.implement()
        self.verify("TEST-001")
        self.verify("TEST-001")
        base = [x for x in self.results()["base_runs"] if x["test_id"] == "TEST-001"]
        self.assertEqual(len(base), 1)
        self.assertEqual(self.last("TEST-001")["compare"]["base_run"], base[0]["run_id"])
        self.assertEqual(self.last("TEST-001")["compare"]["state"], "changed")
        self.assertEqual(self.status(), "passed")

    def test_a_compared_test_that_need_not_fail_first_still_gets_one_base_run_and_no_early_lock(self):
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(command=CHANGING.replace("sys.exit(0 if v == 2 else 1)",
                                                                                            "sys.exit(0)")))
        self.verify("TEST-012")
        self.verify("TEST-012")
        self.assertEqual(len([x for x in self.results()["base_runs"] if x["test_id"] == "TEST-012"]), 1)
        lock = self.results()["locks"]["TEST-012"]
        self.assertEqual(lock["via"], "first_pass")
        self.assertNotIn("[BASE", self.verify("TEST-012")[1])

    def test_a_base_run_that_fails_does_not_lock_a_test_that_need_not_fail_first(self):
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(command=CHANGING))
        self.verify("TEST-012")
        self.assertNotIn("TEST-012", self.results().get("locks", {}))

    def test_a_test_without_the_setting_is_not_compared_and_has_no_base_run_unless_it_fails_first(self):
        self.edit_plan(lambda p: self.find(p, "TEST-012").pop("compare_base"))
        self.verify("TEST-012")
        self.assertNotIn("compare", self.last("TEST-012"))
        self.assertEqual([x for x in self.results().get("base_runs", []) if x["test_id"] == "TEST-012"], [])

    def test_the_starting_commit_cannot_be_checked_out(self):
        path = self.fdir / ".internal" / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["git"]["base_sha"] = "0" * 40
        path.write_text(json.dumps(state), encoding="utf-8")
        self.verify("TEST-012")
        c = self.last("TEST-012")["compare"]
        self.assertEqual(c["state"], "unavailable")
        self.assertIn("could not run at the starting commit", c["reason"])
        block = self.block()
        self.assertIn("**Not compared**", block)
        self.assertIn("- TEST-012", block)
        self.assertNotIn("**Preserved behaviour**", block)

    def test_an_invalid_normalizer_stops_the_run_before_anything_runs(self):
        cfg = self.r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("compare_normalize: []", 'compare_normalize: ["(oops"]'),
                       encoding="utf-8")
        code, out = self.verify("TEST-012")
        self.assertNotEqual(code, 0)
        self.assertIn("compare_normalize entry 1", out)
        self.assertEqual(self.results().get("runs", []), [])

    def test_the_owner_adds_a_regex_for_a_part_that_changes_from_run_to_run(self):
        token = (f'{PY} -c "import secrets; print(\'token\', secrets.token_hex(4))"')
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(command=token))
        self.verify("TEST-012")
        self.assertEqual(self.last("TEST-012")["compare"]["state"], "changed")
        cfg = self.r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("compare_normalize: []",
                                                                'compare_normalize: ["token [0-9a-f]{8}"]'),
                       encoding="utf-8")
        self.verify("TEST-012")
        c = self.last("TEST-012")["compare"]
        self.assertEqual((c["state"], c["normalized"]), ("preserved", {"CUSTOM-1": 2}))
        self.assertIn("`CUSTOM-1: token [0-9a-f]{8}`", self.block())

    def test_the_kept_files_pass_their_schemas(self):
        try:
            import jsonschema  # noqa: F401
        except ImportError:
            self.skipTest("jsonschema is not installed")
        from test_schemas import check

        self.verify()
        self.implement()
        self.verify()
        check(self, self.r.root)


class BlockTest(Flow):
    def setUp(self):
        super().setUp()
        self.verify()
        self.implement()
        self.verify()

    def test_the_block_lists_changed_and_preserved_apart_and_names_the_normalizers(self):
        for name in ("verification.md", "overview.md"):
            block = self.block(name)
            self.assertLess(block.index("**Changed behaviour**"), block.index("**Preserved behaviour**"), name)
            changed, preserved = block.split("**Preserved behaviour**")
            self.assertIn("| TEST-001", changed, name)
            self.assertIn("| TEST-012", preserved, name)
            self.assertNotIn("TEST-012", changed.split("```")[0], name)
            self.assertIn("exit 1 → 0; +1 −1 lines", changed, name)
            self.assertIn("TIME x2", changed, name)
            self.assertIn("identical: exit 0, 4 lines", preserved, name)
            for n in ("ROOT", "UUID", "TIME", "DURATION", "PORT", "ADDR"):
                self.assertIn(f"`{n}`", block, name)
            self.assertIn("-value 1 at <TIME>", block, name)
            self.assertIn("+value 2 at <TIME>", block, name)
        self.assertEqual(self.r.hr("doc-check")[0], 0)

    def test_the_block_is_in_korean_when_the_documents_are(self):
        from runtime.i18n import TEXT

        self.assertEqual({k for k in TEXT["en"] if k.startswith("behaviour_") or k == "no_behaviour"},
                         {k for k in TEXT["ko"] if k.startswith("behaviour_") or k == "no_behaviour"})

    def test_a_delta_the_plan_did_not_expect_is_marked(self):
        # TEST-012 is a regression test, which expects no change, and now it changes
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(command=CHANGING.replace("sys.exit(0 if v == 2 else 1)",
                                                                                            "sys.exit(0)")))
        self.r.write("src/feature.py", VALUE.format(3))
        self.r.commit("change it again")
        code, out = self.verify()
        self.assertIn("UNEXPECTED: the plan expects it unchanged", out)
        block = self.block()
        row = next(l for l in block.splitlines() if l.startswith("| TEST-012"))
        self.assertIn("**unexpected**: the plan expects it unchanged", row)
        self.assertNotIn("unexpected", next(l for l in block.splitlines() if l.startswith("| TEST-001")))
        self.assertEqual(behaviour.rows(self.feature())[1]["unexpected"], True)

    def test_a_change_that_was_expected_and_did_not_happen_is_marked_too(self):
        self.edit_plan(lambda p: self.find(p, "TEST-012").update(compare_expect="changed"))
        self.verify()
        row = next(l for l in self.block().splitlines() if l.startswith("| TEST-012"))
        self.assertIn("**unexpected**: the plan expects it to change", row)
        self.assertEqual(behaviour.expectation({"type": "regression"}), "same")
        self.assertIsNone(behaviour.expectation({"type": "unit"}))

    def test_a_test_not_run_on_this_code_is_listed_as_not_compared(self):
        self.r.write("src/other.py", "y = 1\n")
        self.r.commit("more code")
        block = self.block()
        self.assertIn("**Not compared**", block)
        self.assertIn("not run again since the code changed", block)
        self.assertNotIn("**Changed behaviour**", block)

    def test_without_a_compared_test_the_block_says_so(self):
        self.edit_plan(lambda p: [t.pop("compare_base", None) for t in p["tests"]])
        self.assertIn("no test is set to compare its behaviour", self.block())

    def test_the_review_page_gets_a_section_with_a_row_per_test_and_the_counts(self):
        self.r.hr("transition", "verifying_tasks")
        f = self.feature()
        from runtime import view_sheet

        class Sh:
            S = view_sheet_strings()
            m = {"lang": "en"}
            feature = f

        table = view_sheet.behaviour_table(Sh)
        self.assertEqual([r[1] for r in table["rows"]], ["changed", "preserved"])
        self.assertEqual(table["rows"][0][2], "exit 1 → 0; +1 −1 lines")
        self.assertIn("1 changed · 1 preserved · 0 not compared", table["total"])


def view_sheet_strings():
    from runtime.i18n import page_strings

    return page_strings("en")


class RedPillTest(Flow):
    def test_the_block_takes_no_plants(self):
        self.verify()
        self.assertNotIn("behaviour", redpill.BLOCK_FILES)
        self.assertNotIn("behaviour", sum([list(v) for v in redpill.GATE_BLOCKS.values()], []))
        f = self.feature()
        data = redpill.load(f)
        row = "| REQ-009 | TEST-099 planted | command | planted | pass | - |"
        data["active"] = {"id": "TEST-099", "block": "results", "files": ["verification.md", "overview.md"],
                          "row": row, "position": 0.5, "gate": "final", "kind": "result"}
        redpill.save(f, data)
        text = docs.behaviour_block(f)
        self.assertEqual(redpill.inject(f, "verification.md", "behaviour", text), text)
        self.assertEqual(redpill.inject(f, "overview.md", "behaviour", text), text)
        table = "| a |\n|---|\n| b |"
        self.assertIn(row, redpill.inject(f, "verification.md", "results", table), "a block that takes plants does")


class PlanTest(Fixture):
    def problems(self):
        f = Workspace(self.r.root).resolve(None)
        res = check_plan(f.requirements(), f.task_graph(), f.test_plan(), "L3")
        return [h for h in res["hard_fail"] if "compare" in h]

    def test_compare_base_is_for_command_tests(self):
        self.assertEqual(self.problems(), [])
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(compare_base=True))
        self.assertEqual(self.problems(), [])
        self.edit_plan(lambda p: self.find(p, "TEST-013").update(compare_base=True))
        found = self.problems()
        self.assertEqual(len(found), 1)
        self.assertIn("TEST-013: `compare_base` covers command tests only", found[0])
        self.assertNotEqual(self.r.hr("plan-check")[0], 0)

    def test_the_values_are_checked(self):
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(compare_base="yes"))
        self.assertIn("TEST-001: `compare_base` must be true or false", self.problems())
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(compare_base=True, compare_expect="never"))
        self.assertIn("TEST-001: `compare_expect` must be one of: same, changed", self.problems())
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(compare_base=False, compare_expect="same"))
        self.assertIn("TEST-001: `compare_expect` only applies with `compare_base: true`", self.problems())


if __name__ == "__main__":
    unittest.main()
