import json
import unittest
from unittest import mock

from helpers import FAIL_CMD, L0_AXES, PASS_CMD, PY, Repo
import test_groups
import test_prototypes as tp
import test_tester_findings as tf

try:
    import jsonschema
except ImportError:
    raise unittest.SkipTest("jsonschema is not installed")

from runtime.schema_check import SCHEMA_FOR, SCHEMAS_DIR
from runtime.state.store import INTERNAL_FILES

SCHEMA_OF = {INTERNAL_FILES[key]: name for key, name in SCHEMA_FOR.items()}
SCHEMA_OF["events.jsonl"] = "event.schema.json"
NO_SCHEMA = {"redpill.json", "redpill-pool.json", "grading-sample.json"}
NOT_FILES = {"logs", "cache", "prototypes"}


def check(case, root):
    """Validate every file under .internal/ against its schema; return the names of the files checked."""
    problems, checked = [], set()
    for path in sorted((root / ".human-rights").rglob(".internal/*")):
        if path.name in NOT_FILES or path.name in NO_SCHEMA:
            continue
        name = SCHEMA_OF.get(path.name)
        if name is None:
            problems.append(f"{path.name}: no schema is listed for this file")
            continue
        validator = jsonschema.Draft202012Validator(json.loads((SCHEMAS_DIR / name).read_text(encoding="utf-8")))
        text = path.read_text(encoding="utf-8")
        docs = [json.loads(x) for x in text.splitlines() if x.strip()] if path.suffix == ".jsonl" else [json.loads(text)]
        for i, doc in enumerate(docs, 1):
            for err in validator.iter_errors(doc):
                where = "/".join(str(p) for p in err.path) or "(root)"
                problems.append(f"{path.parent.parent.name}/{path.name} #{i} {where}: {err.message}")
        checked.add(path.name)
    case.assertEqual(problems, [])
    return checked


def runs_of(fdir):
    return json.loads((fdir / ".internal" / "test-results.json").read_text(encoding="utf-8"))["runs"]


class SchemaTest(unittest.TestCase):
    def test_every_schema_is_a_valid_schema(self):
        for path in SCHEMAS_DIR.glob("*.schema.json"):
            jsonschema.Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))


class FeatureFilesTest(tf.Base):
    def test_files_of_a_feature_taken_through_every_kind_of_run(self):
        r = self.r
        self.report(statuses=("passed", "failed"))
        self.assertEqual(r.hr("record-agent", "TEST-020")[0], 1)
        self.report([tf.HINT, tf.CRASH])
        self.assertEqual(r.hr("record-agent", "TEST-020")[0], 0)
        r.write("src/hint.py", "# wrap the hint\n")
        fix = r.commit("wrap the range hint")
        self.report([], [self.gone("FND-001")])
        self.assertEqual(r.hr("record-agent", "TEST-020")[0], 0)
        self.assertEqual(r.hr("finding", "fix", "FND-001", "--commit", fix)[0], 0)
        self.assertEqual(r.hr("record-manual", "TEST-013", "failed", "--by", "bob")[0], 0)
        self.finish()
        self.assertEqual(r.hr("finding", "dismiss", "FND-002", "--by", "alice", "--reason", "by design")[0], 0)
        extra = {"kind": "unused", "file": "src/task-004.py", "lines": "1", "what": "nothing imports this module",
                 "searched": {"symbol": "task_004", "scope": "whole repository"}}
        tf.code_review(r, [extra])
        self.assertEqual(r.hr("finding", "accept", "FND-003", "--by", "alice", "--reason", "kept")[0], 0)
        self.assertEqual(r.hr("transition", "awaiting_final_approval")[0], 0)
        code, out = r.hr("approve", "final", "--by", "alice")
        self.assertEqual(code, 0, out)

        self.assertEqual({x["status"] for x in runs_of(self.fdir)},
                         {"passed", "agent_passed", "agent_failed", "manual_passed", "manual_failed"})
        self.assertEqual(check(self, r.root), {"state.json", "requirements.json", "task-graph.json",
                                               "test-plan.json", "test-results.json", "failures.json",
                                               "findings.json", "events.jsonl"})


class ScriptRunsTest(unittest.TestCase):
    def test_script_runs_and_failure_records(self):
        r = Repo()
        try:
            r.hr("init")
            r.hr("new", "Probe", "--slug", "probe")
            r.hr("classify", "--axes", L0_AXES)
            self.assertEqual(r.hr("transition", "executing")[0], 0)
            self.assertEqual(r.hr("verify", "--adhoc", PASS_CMD)[0], 0)
            self.assertEqual(r.hr("verify", "--adhoc", FAIL_CMD)[0], 1)
            r.hr("verify", "--adhoc", f'{PY} -c "open(\'src/app.py\', \'a\').write(\'x\')"')
            self.assertEqual([x["status"] for x in runs_of(r.feature_dir())], ["passed", "failed", "error"])
            self.assertIn("failures.json", check(self, r.root))
        finally:
            r.cleanup()


class GroupFilesTest(test_groups.GroupBase):
    def test_files_of_a_group_and_a_blocked_group(self):
        plan = {"tests": [dict(test_groups.GROUP_PLAN["tests"][0], id="TEST-001")]}
        with mock.patch.object(test_groups, "GROUP_PLAN", plan):
            self.approve()
        self.assertIn("split.json", check(self, self.r.root))
        code, out = self.r.hr("transition", "blocked", "--reason", "waiting for the owner")
        self.assertEqual(code, 0, out)
        check(self, self.r.root)


class PrototypeFilesTest(tp.Base):
    def test_the_record_through_options_a_rejection_a_choice_and_a_skip(self):
        self.two()
        self.assertIn("prototypes.json", check(self, self.r.root))
        self.assertEqual(self.pick("none", ["PROTO-001: too dense"])[0], 0)
        check(self, self.r.root)
        self.add("c.html", "Medium", width=360)
        self.add("d.html", "Tall", width=400)
        self.assertEqual(self.pick("PROTO-004", ["PROTO-004: keep the map"])[0], 0)
        check(self, self.r.root)
        self.r.say("never mind, no prototypes for this")
        self.assertEqual(self.r.hr("clarify", "--ui", "skip", "--quote", "no prototypes for this")[0], 0)
        self.assertIn("prototypes.json", check(self, self.r.root))

