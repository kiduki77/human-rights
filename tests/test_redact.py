import json
import unittest

from helpers import Repo, code_review
from runtime import redact
from runtime.common import HRError, sha256_bytes
from runtime.config import parse_simple_yaml
from runtime.verification import fidelity
from test_fidelity import ASSERTS_TWO, HEAD, PY, VALUE, Fixture
from test_tester_findings import Base as AgentBase, HINT

SHA = "2cc0c6b0a1b2c3d4e5f60718293a4b5c6d7e8f90"
SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
KEY = "ghp_" + "A1b2C3d4" * 5
SECRETS = {
    "Authorization: Bearer abcdefgh12345678": ("Authorization: Bearer [REDACTED:bearer_token]", "bearer_token"),
    "curl -H 'Authorization: Basic dXNlcjpwYXNz'": ("curl -H 'Authorization: Basic [REDACTED:basic_auth]'", "basic_auth"),
    "postgres://app:pw123@db/main": ("postgres://app:[REDACTED:url_credentials]@db/main", "url_credentials"),
    "Cookie: sid=abc123; theme=dark": ("Cookie: [REDACTED:cookie]", "cookie"),
    "DB_PASSWORD=hunter2xx": ("DB_PASSWORD=[REDACTED:secret]", "secret"),
    '{"api_key": "abcdef123456"}': ('{"api_key": "[REDACTED:secret]"}', "secret"),
    "AWS_ACCESS_KEY_ID=AKIAABCDEFGHIJKLMNOP": ("AWS_ACCESS_KEY_ID=[REDACTED:aws_access_key]", "aws_access_key"),
    f"token {KEY}": ("token [REDACTED:github_token]", "github_token"),
    "key sk-" + "x" * 30: ("key [REDACTED:api_key]", "api_key"),
    "eyJhbGciOiJI.eyJzdWIiOiIx.SflKxwRJSMeKKF2QT4": ("[REDACTED:jwt]", "jwt"),
}
NORMAL = [
    f"commit {SHA} on main",
    f"commit_sha={SHA}",
    f"sha256: {SHA256}",
    f"tree {SHA} parent {SHA256[:40]}",
    "max_tokens=100000",
    "token_type: bearer",
    "token: abc",
    "password = os.environ['DB_PASSWORD']",
    "self.token = self.get_token()",
    "secret=false",
    "password: <your password>",
    "Bearer authentication-scheme-description",
    "disk-usage-statistics-report-long",
    "http://localhost:8080/path@x",
    "git@github.com:owner/repo.git",
    "Basic configuration loaded",
    "AssertionError: assert 1 == 2",
]


class PatternTest(unittest.TestCase):
    def setUp(self):
        self.red = redact.Redactor()

    def test_each_kind_is_replaced_by_its_mark_and_counted(self):
        for text, (want, kind) in SECRETS.items():
            got, counts = self.red.text(text)
            self.assertEqual((got, counts), (want, {kind: 1}), text)

    def test_redacting_text_again_finds_nothing_more(self):
        for text in SECRETS:
            once, _ = self.red.text(text)
            self.assertEqual(self.red.text(once), (once, {}), text)

    def test_a_long_hex_commit_sha_and_other_normal_output_are_left_alone(self):
        for text in NORMAL:
            self.assertEqual(self.red.text(text), (text, {}), text)

    def test_a_private_key_block_goes_whole_and_an_unterminated_one_goes_to_the_end(self):
        body = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk\nAAAA\n-----END OPENSSH PRIVATE KEY-----"
        self.assertEqual(self.red.text(f"before\n{body}\nafter"), ("before\n[REDACTED:private_key]\nafter",
                                                                    {"private_key": 1}))
        cut = "x\n-----BEGIN RSA PRIVATE KEY-----\nMIIEow"
        self.assertEqual(self.red.text(cut), ("x\n[REDACTED:private_key]", {"private_key": 1}))

    def test_output_that_is_not_utf8_keeps_its_bytes_and_unchanged_bytes_come_back_identical(self):
        raw = b"caf\xe9 \xff\xfe ok\n"
        self.assertIs(self.red.data(raw)[0], raw)
        out, counts = self.red.data(b"\xff password=hunter2xx \xfe\n")
        self.assertEqual((out, counts), (b"\xff password=[REDACTED:secret] \xfe\n", {"secret": 1}))

    def test_the_tail_is_cut_from_the_redacted_output(self):
        output = (b"x" * 1480) + b"\nAPI_KEY=abcdefghijklmnop12345678\n"
        log, tail, counts = self.red.log(b"# TEST-001 cmd\n", output)
        self.assertEqual(counts, {"secret": 1})
        self.assertNotIn("abcdefghij", tail)
        self.assertIn("[REDACTED:secret]", tail)
        self.assertTrue(log.startswith(b"# TEST-001 cmd\n"))

    def test_a_json_value_is_redacted_string_by_string_and_skipped_keys_are_kept(self):
        got, counts = self.red.obj({"a": ["password=hunter2xx", 3], "quote": "token=abcdefgh1234"},
                                   frozenset({"quote"}))
        self.assertEqual(got, {"a": ["password=[REDACTED:secret]", 3], "quote": "token=abcdefgh1234"})
        self.assertEqual(counts, {"secret": 1})


class ConfigTest(unittest.TestCase):
    def cfg(self, *patterns):
        return {"verification": {"redact_patterns": list(patterns)}}

    def test_owner_patterns_replace_the_whole_match_or_only_the_group_named_secret(self):
        red = redact.from_config(self.cfg(r"ACME-[0-9]{4}", r"session=(?P<secret>[a-z]+)"))
        self.assertEqual(red.text("id ACME-1234 session=abcdef"),
                         ("id [REDACTED:custom] session=[REDACTED:custom]", {"custom": 2}))

    def test_an_invalid_pattern_is_refused_and_not_skipped(self):
        with self.assertRaises(HRError) as ctx:
            redact.from_config(self.cfg("(unclosed"))
        self.assertIn("redact_patterns", str(ctx.exception))
        self.assertEqual(redact.for_events(type("F", (), {"ws": type("W", (), {
            "config": lambda s: self.cfg("(unclosed")})()})()).text("password=hunter2xx")[1], {"secret": 1})

    def test_the_fallback_config_reader_keeps_a_regex_with_a_comma_whole(self):
        cfg = parse_simple_yaml("verification:\n  redact_patterns: ['ACME-[0-9]{2,4}', 'b']\n")
        self.assertEqual(cfg["verification"]["redact_patterns"], ["ACME-[0-9]{2,4}", "b"])


class Evidence(unittest.TestCase):
    def test_a_text_file_is_rewritten_and_hashed_as_it_is_on_disk_and_a_binary_one_is_listed(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            text, shot = Path(tmp) / "out.txt", Path(tmp) / "shot.png"
            text.write_text("password=hunter2xx\n", encoding="utf-8")
            shot.write_bytes(b"\x89PNG\r\n\x1a\n\0password=hunter2xx")
            before = shot.read_bytes()
            audit = redact.Audit(redact.Redactor())
            data = audit.file(text, "out.txt")
            self.assertEqual(data, text.read_bytes())
            self.assertEqual(text.read_text(encoding="utf-8"), "password=[REDACTED:secret]\n")
            self.assertEqual(audit.file(shot, "shot.png"), before)
            self.assertEqual(shot.read_bytes(), before)
            self.assertEqual(audit.unscanned, ["shot.png"])
            run = {}
            audit.stamp(run)
            self.assertEqual(run, {"redactions": {"count": 1, "kinds": {"secret": 1}},
                                   "unscanned_evidence": ["shot.png"]})


def every_text(root):
    """The committed runtime files and the logs: the places a secret must not reach."""
    internal = [p for p in root.rglob("*") if p.is_file() and ".internal" in p.parts and "locks" not in p.parts]
    return {p.name: p.read_text(encoding="utf-8", errors="replace") for p in internal}


SCRIPT = (HEAD + "PASSWORD = \"hunter2xx-in-the-test-file\"\n"
          "print('DB_PASSWORD=hunter2xx')\n"
          "print('Authorization: Bearer abcdefgh12345678')\n"
          f"print('commit {SHA}')\n"
          "from src import feature\n"
          "sys.exit(0 if feature.value() == 2 else 1)\n")


class RunnerTest(Fixture):
    def setUp(self):
        super().setUp()
        self.edit_plan(lambda p: self.find(p, "TEST-001").update(command=f"{PY} tests/test_new.py"))
        self.approve_design()
        self.r.write("tests/test_new.py", SCRIPT)

    def feature_text(self):
        return every_text(self.fdir)

    def test_the_log_the_tail_and_the_stored_hash_agree_and_hold_no_secret(self):
        r = self.r
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 1, out)
        self.assertIn("redacted 2 secret(s) from the output and log before saving (bearer_token x1, secret x1)", out)
        base = self.results()["base_runs"][0]
        self.assertEqual(base["redactions"], {"count": 2, "kinds": {"bearer_token": 1, "secret": 1}})
        log = (r.root / base["log_ref"]).read_bytes()
        self.assertEqual(base["log_sha256"], sha256_bytes(log))
        self.assertIn(b"DB_PASSWORD=[REDACTED:secret]", log)
        self.assertIn(SHA.encode(), log, "a commit SHA is not a secret")
        self.assertIn(SHA, base["output_tail"])

        r.write("src/feature.py", VALUE.format(2))
        r.commit("implement")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertEqual(code, 0, out)
        run = self.results()["runs"][-1]
        self.assertEqual(run["status"], "passed")
        self.assertEqual(run["redactions"]["count"], 2)
        log = (r.root / run["log_ref"]).read_bytes()
        self.assertEqual(run["log_sha256"], sha256_bytes(log))
        self.assertNotIn("hunter2xx", run["output_tail"])
        self.assertNotIn("abcdefgh12345678", run["output_tail"])
        for name, text in self.feature_text().items():
            self.assertNotIn("hunter2xx", text.replace("hunter2xx-in-the-test-file", ""), name)
            self.assertNotIn("abcdefgh12345678", text, name)

    def test_the_events_of_a_run_carry_the_count_and_the_chain_still_verifies(self):
        self.r.hr("verify", "--test", "TEST-001")
        events = self.feature().events()
        finished = [e for e in events if e["event"] == "base_test_finished"]
        self.assertEqual(finished[0]["redactions"], 2)
        self.assertEqual(self.feature().verify_chain(), [])

    def test_the_locked_copy_of_a_test_file_is_the_real_file_and_is_not_redacted(self):
        r = self.r
        r.hr("verify", "--test", "TEST-001")
        f = self.feature()
        lock = self.results()["locks"]["TEST-001"]
        sha = lock["files"]["tests/test_new.py"]
        kept = fidelity.locked_content(f, sha)
        self.assertEqual(kept, SCRIPT.encode("utf-8"))
        self.assertIn(b"hunter2xx-in-the-test-file", kept)
        self.assertEqual(fidelity.current_hashes(r.root, self.find(f.test_plan(), "TEST-001")), lock["files"])
        self.assertEqual(r.hr("status")[0], 0)

    def test_a_bad_owner_pattern_stops_the_run_before_anything_is_written(self):
        r = self.r
        cfg = r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("redact_patterns: []", "redact_patterns: ['(oops']"),
                       encoding="utf-8")
        code, out = r.hr("verify", "--test", "TEST-001")
        self.assertNotEqual(code, 0, out)
        self.assertIn("redact_patterns", out)
        self.assertEqual(self.results().get("runs", []) + self.results().get("base_runs", []), [])

    def test_an_owner_pattern_from_the_config_applies_to_the_output(self):
        r = self.r
        cfg = r.root / ".human-rights" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("redact_patterns: []",
                                                                "redact_patterns: ['commit [0-9a-f]{40}']"),
                       encoding="utf-8")
        r.hr("verify", "--test", "TEST-001")
        base = self.results()["base_runs"][0]
        self.assertEqual(base["redactions"]["kinds"]["custom"], 1)
        self.assertNotIn(SHA, (r.root / base["log_ref"]).read_text(encoding="utf-8"))


class EventTest(Fixture):
    def test_text_in_an_event_is_redacted_but_the_quote_of_a_human_is_not(self):
        f = self.feature()
        ev = f.emit("task_status", note="failed with password=hunter2xx", quote="my token=abcdefgh1234 is fine")
        self.assertEqual(ev["note"], "failed with password=[REDACTED:secret]")
        self.assertEqual(ev["quote"], "my token=abcdefgh1234 is fine")
        self.assertEqual(ev["redactions"], 1)
        self.assertEqual(f.verify_chain(), [])
        self.assertNotIn("hunter2xx", f.events_path.read_text(encoding="utf-8"))

    def test_an_event_with_nothing_to_redact_has_no_count(self):
        ev = self.feature().emit("task_status", note=f"at {SHA}")
        self.assertNotIn("redactions", ev)
        self.assertIn(SHA, ev["note"])


class TesterTest(AgentBase):
    def write_report(self, shot=b"\x89PNG\0password=hunter2xx"):
        ev = self.fdir / "evidence" / "TEST-020"
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "step-1.txt").write_text("GET /api\nAuthorization: Bearer abcdefgh12345678\nHTTP 200\n", encoding="utf-8")
        (ev / "step-2.png").write_bytes(shot)
        body = {"by": "hr-tester", "steps": [
            {"status": "passed", "observed": "saw 200 with API_KEY=abcdef123456", "evidence": f"{self.rel(ev)}/step-1.txt"},
            {"status": "passed", "observed": "the hint shows", "evidence": f"{self.rel(ev)}/step-2.png"}],
            "findings": [{"what": "login prints password=hunter2xx to the console",
                          "observed": "the console shows the line after login",
                          "evidence": f"{self.rel(ev)}/step-1.txt"}]}
        (ev / "report.json").write_text(json.dumps(body), encoding="utf-8")
        return ev

    def test_report_evidence_and_findings_are_redacted_and_the_stored_hash_is_of_the_file_on_disk(self):
        ev = self.write_report()
        shot_before = (ev / "step-2.png").read_bytes()
        code, out = self.r.hr("record-agent", "TEST-020")
        self.assertEqual(code, 0, out)
        run = self.feature_run()
        text_file = ev / "step-1.txt"
        self.assertNotIn("abcdefgh12345678", text_file.read_text(encoding="utf-8"))
        self.assertIn("Authorization: Bearer [REDACTED:bearer_token]", text_file.read_text(encoding="utf-8"))
        self.assertEqual(run["steps"][0]["evidence_sha256"], sha256_bytes(text_file.read_bytes()))
        self.assertEqual(run["steps"][1]["evidence_sha256"], sha256_bytes(shot_before))
        self.assertEqual((ev / "step-2.png").read_bytes(), shot_before)
        self.assertEqual(run["steps"][0]["observed"], "saw 200 with API_KEY=[REDACTED:secret]")
        self.assertEqual(run["findings"], ["login prints password=[REDACTED:secret] to the console"])
        self.assertEqual(self.findings()[0]["what"], "login prints password=[REDACTED:secret] to the console")
        self.assertEqual(run["redactions"]["count"], 3, run["redactions"])
        self.assertEqual(run["unscanned_evidence"], [f"{self.rel(ev)}/step-2.png"])
        self.assertIn("redacted 3 secret(s)", out)
        self.assertIn("1 binary evidence file(s) were not scanned for secrets", out)
        report = (ev / "report.json").read_text(encoding="utf-8")
        self.assertNotIn("hunter2xx", report)
        self.assertNotIn("abcdef123456", report)
        for name, text in every_text(self.fdir).items():
            self.assertNotIn("hunter2xx", text, name)

    def test_a_report_with_no_secret_records_no_count_and_no_reminder_without_binary_evidence(self):
        self.report([HINT], statuses=("passed", "passed"))
        code, out = self.r.hr("record-agent", "TEST-020")
        run = self.feature_run()
        self.assertNotIn("redactions", run)
        self.assertEqual(len(run["unscanned_evidence"]), 2)
        self.assertNotIn("redacted", out)
        self.assertIn("not scanned", out)

    def feature_run(self):
        from runtime.state.store import Workspace

        return Workspace(self.r.root).resolve(None).test_results()["runs"][-1]


class ReviewTest(AgentBase):
    def test_a_finding_of_the_code_review_is_redacted_with_its_report(self):
        code, out = code_review(self.r, [{"kind": "unused", "file": "src/task-001.py", "lines": "1-1",
                                          "what": "prints password=hunter2xx",
                                          "searched": {"symbol": "task_001", "scope": "src/"}}])
        self.assertEqual(code, 0, out)
        self.assertIn("redacted 1 secret(s) from the report", out)
        data = json.loads((self.fdir / ".internal" / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(data["findings"][-1]["what"], "prints password=[REDACTED:secret]")
        self.assertEqual(data["reviews"][-1]["redactions"], {"count": 1, "kinds": {"secret": 1}})
        report = (self.fdir / "evidence" / "code-review" / "report.json").read_text(encoding="utf-8")
        self.assertNotIn("hunter2xx", report)
        events = (self.fdir / ".internal" / "events.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("hunter2xx", events)


if __name__ == "__main__":
    unittest.main()
