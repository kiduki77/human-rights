"""Whether a passing command test can be trusted: it failed before the change, and its test files were not weakened.

Two rules, both decided with the design:

* fail first (issue 9). At L2 and L3 a command test that checks new behaviour runs against the commit the feature
  started from, with the test files of the current tree. A later pass counts only when that run failed.
* bound test files (issue 8). A test names the files that decide its result (`test_files`). The runtime keeps their
  hashes and a copy of their content when the test is locked. A later change is listed at final approval, and the
  human accepts it or the file goes back.

Only the files named in `test_files` are bound. A helper, fixture or conftest the test imports is not.
"""
from __future__ import annotations

import difflib
import glob as globlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime import redact
from runtime.common import EXCLUDED_DIRS, HRError, canonical, code_tree, git_changed, now, run_shell, sha256_bytes
from runtime.state.store import Feature
from runtime.verification import worktree_env

BIND_MODES = ("L2", "L3")
EXEMPT_TYPES = ("regression", "static")
SNAPSHOT_MAX = 512 * 1024
DIFF_LINES = 60
NOT_FOUND = (127, 9009)
PYTEST = re.compile(r"(?:^|[\s/\\])(?:py\.test|pytest)(?:\.exe)?(?=\s|$)|-m\s+pytest\b")
SKIP_PARTS = {".git", "__pycache__", *EXCLUDED_DIRS}


def binds(test: Dict[str, Any], mode: Optional[str]) -> bool:
    from runtime.verification.evidence import runner_of

    return mode in BIND_MODES and runner_of(test) == "command"


def requires_fail_first(test: Dict[str, Any], mode: Optional[str]) -> bool:
    if not binds(test, mode):
        return False
    if test.get("fail_first") is True:
        return True
    if test.get("fail_first") is False:
        return False
    return test.get("type") not in EXEMPT_TYPES


def exemption(test: Dict[str, Any]) -> Optional[Dict[str, str]]:
    if test.get("fail_first") is False:
        return {"kind": "reason", "reason": str(test.get("fail_first_reason") or "").strip()}
    if test.get("fail_first") is not True and test.get("type") in EXEMPT_TYPES:
        return {"kind": test["type"]}
    return None


def patterns(test: Dict[str, Any]) -> List[str]:
    raw = test.get("test_files")
    if isinstance(raw, str):
        raw = [raw]
    out = []
    for p in raw if isinstance(raw, list) else []:
        text = str(p).strip().replace("\\", "/")
        text = text[2:] if text.startswith("./") else text
        if text:
            out.append(text)
    return out


def spec_hash(test: Dict[str, Any]) -> str:
    return sha256_bytes(canonical({"command": test.get("command"), "test_files": patterns(test)}))


def _digest(data: bytes) -> str:
    return sha256_bytes(data.replace(b"\r\n", b"\n"))


def _under(root: Path, found: Path) -> Optional[str]:
    try:
        rel = found.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    if SKIP_PARTS & set(rel.parts):
        return None
    return rel.as_posix()


def _files_of(root: Path, found: Path) -> List[str]:
    if found.is_file():
        rel = _under(root, found)
        return [rel] if rel else []
    if found.is_dir():
        return [r for r in (_under(root, p) for p in sorted(found.rglob("*")) if p.is_file()) if r]
    return []


def read_files(root: Path, pats: List[str]) -> Dict[str, Optional[bytes]]:
    """Every file the patterns name, with its content. A named path that does not exist is recorded as absent."""
    out: Dict[str, Optional[bytes]] = {}
    for pat in pats:
        if any(c in pat for c in "*?["):
            found = [Path(m) for m in sorted(globlib.glob(str(root / pat), recursive=True))]
            for p in found:
                for rel in _files_of(root, p):
                    out[rel] = (root / rel).read_bytes()
            continue
        rels = _files_of(root, root / pat)
        for rel in rels:
            out[rel] = (root / rel).read_bytes()
        if not rels:
            out[pat.rstrip("/")] = None
    return out


def hashes(blobs: Dict[str, Optional[bytes]]) -> Dict[str, Optional[str]]:
    return {k: (None if v is None else _digest(v)) for k, v in sorted(blobs.items())}


def current_hashes(root: Path, test: Dict[str, Any]) -> Dict[str, Optional[str]]:
    return hashes(read_files(root, patterns(test)))


def _store(feature: Feature) -> Path:
    return feature.logs_dir / "locks"


def _snapshot(feature: Feature, blobs: Dict[str, Optional[bytes]]) -> None:
    for data in blobs.values():
        if data is None or len(data) > SNAPSHOT_MAX:
            continue
        path = _store(feature) / _digest(data)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.replace(b"\r\n", b"\n"))


def locked_content(feature: Feature, sha: Optional[str]) -> Optional[bytes]:
    if not sha:
        return None
    path = _store(feature) / sha
    if not path.is_file():
        return None
    data = path.read_bytes()
    return data if _digest(data) == sha else None


# ---- the failing run before the change -------------------------------------------------------------------------

def classify(command: str, rc: Optional[int], cause: Optional[str] = None) -> Dict[str, Any]:
    """How a run before the change ended. An environment error (the command or interpreter is not there, or the
    worktree setup failed) says nothing about the test, so it is kept apart from every kind of failure. It is
    never accepted as the failing run. `cause` is `setup_failed` or `spawn_failed`, known by the caller. The
    exit codes 127 (POSIX command not found) and 9009 (Windows) are read here. No test framework is named."""
    if cause is None and rc in NOT_FOUND:
        cause = "command_not_found"
    if cause:
        return {"status": "error", "before": "environment", "cause": cause}
    if rc == 0:
        return {"status": "passed", "before": None}
    if rc == 124:
        return {"status": "error", "before": "error"}
    if PYTEST.search(command or ""):
        if rc == 1:
            return {"status": "failed", "before": "failure"}
        if rc in (2, 3, 4, 5):
            return {"status": "error", "before": "error"}
    return {"status": "failed", "before": "exit"}


def base_runs(results: Dict[str, Any], test: Dict[str, Any]) -> List[Dict[str, Any]]:
    spec = spec_hash(test)
    return [r for r in results.get("base_runs", []) if r.get("test_id") == test["id"] and r.get("spec") == spec]


def proof_state(results: Dict[str, Any], test: Dict[str, Any], root: Optional[Path],
                run: Optional[Dict[str, Any]] = None) -> str:
    """ok: a failing run before the change, with these test files, at an earlier code state.
    none, stale (the files changed since that run), passed (it passes before the change), environment (the run
    hit an environment error, so it proves nothing), same_code."""
    runs = base_runs(results, test)
    if not runs:
        return "none"
    last = runs[-1]
    if root is None or last.get("files") != current_hashes(root, test):
        return "stale"
    if last.get("status") == "passed":
        return "passed"
    if last.get("before") == "environment":
        return "environment"
    if run is not None and run.get("code_tree") and run.get("code_tree") == last.get("code_tree"):
        return "same_code"
    return "ok"


def needs_base(feature: Feature, test: Dict[str, Any], root: Path, force: bool) -> bool:
    runs = base_runs(feature.test_results(), test)
    if force or not runs or runs[-1].get("before") == "environment":
        return True
    return runs[-1].get("files") != current_hashes(root, test)


def _git(root: Path, *args: str) -> "subprocess.CompletedProcess":
    git_changed()
    return subprocess.run(["git", *args], cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _run_base(command: str, tree: Path, timeout: int,
              prep: Dict[str, Any]) -> Tuple[Optional[int], bytes, float, Optional[str]]:
    """Run the test in the prepared tree: exit code, output, seconds and the cause of an environment error."""
    if not prep["ok"]:
        setup = prep["setup"]
        text = f"[human-rights] worktree.setup_command failed (exit={setup['exit_code']}): {setup['command']}\n"
        return setup["exit_code"], (text + setup["output_tail"]).encode("utf-8"), setup["duration_s"], "setup_failed"
    try:
        rc, output, dur = run_shell(command, tree, timeout)
    except OSError as exc:
        return None, f"[human-rights] the command could not be started: {exc}\n".encode("utf-8"), 0.0, "spawn_failed"
    return rc, output, dur, None


def ensure_base(feature: Feature, job: Dict[str, Any], timeout: int, environment: str,
                force: bool = False) -> Optional[Dict[str, Any]]:
    """Run the test against the feature's base commit unless a run with these test files is already recorded."""
    test, src = job["test"], Path(job["cwd"])
    if not needs_base(feature, test, src, force):
        return None
    root = feature.ws.root
    base = (feature.state().get("git") or {}).get("base_sha")
    if not base:
        return {"test_id": test["id"], "status": "base_unavailable",
                "note": "no starting commit is recorded for this feature, so the test cannot run before the change"}
    scratch = Path(tempfile.mkdtemp(prefix="hr-base-"))
    tree = scratch / "tree"
    added = _git(root, "worktree", "add", "--detach", str(tree), base)
    if added.returncode != 0:
        shutil.rmtree(scratch, ignore_errors=True)
        return {"test_id": test["id"], "status": "base_unavailable",
                "note": f"git could not check out the starting commit {base[:10]}: "
                        + added.stderr.decode("utf-8", errors="replace").strip()[-200:]}
    prep: Optional[Dict[str, Any]] = None
    try:
        base_tree = code_tree(tree)
        blobs = read_files(src, patterns(test))
        for rel, data in blobs.items():
            if data is not None:
                dest = tree / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        prep = worktree_env.prepare(root, tree, feature.ws.config().get("worktree"), timeout)
        started = now()
        rc, output, dur, cause = _run_base(test["command"], tree, timeout, prep)
        finished = now()
    finally:
        worktree_env.release(tree, prep)
        _git(root, "worktree", "remove", "--force", str(tree))
        _git(root, "worktree", "prune")
        shutil.rmtree(scratch, ignore_errors=True)
    results = feature.test_results()
    rid = f"BASE-{len(results.get('base_runs', [])) + 1:04d}"
    feature.logs_dir.mkdir(parents=True, exist_ok=True)
    log = feature.logs_dir / f"{rid}-{test['id']}.log"
    setup_line = worktree_env.describe(prep)
    header = (f"# {test['id']} {test['command']}\n# before the change: commit {base[:10]}, test files from the "
              f"current tree. exit={rc} started={started}\n"
              + (f"# worktree: {setup_line}\n" if setup_line else "")).encode()
    logged, tail, counts = redact.for_feature(feature).log(header, output)
    log.write_bytes(logged)
    verdict = classify(test["command"], rc, cause)
    run = {
        "run_id": rid, "test_id": test["id"], "spec": spec_hash(test), "status": verdict["status"],
        "before": verdict["before"], "exit_code": rc, "base_sha": base, "code_tree": base_tree,
        "files": hashes(blobs), "worktree_task": job.get("worktree_task"), "environment": environment,
        "recorded_by": "runner", "command": test["command"], "duration_s": round(dur, 2),
        "log_ref": log.relative_to(root).as_posix(), "log_sha256": sha256_bytes(logged),
        "output_tail": tail, "started_at": started, "finished_at": finished,
    }
    redact.stamp_counts(run, counts)
    if verdict.get("cause"):
        run["env_cause"] = verdict["cause"]
    if worktree_env.record(prep):
        run["worktree_env"] = worktree_env.record(prep)
    run.update(keep_output(root, log, redact.for_feature(feature).data(output)[0]))
    results.setdefault("base_runs", []).append(run)
    feature.save("test_results", results)
    feature.emit("base_test_finished", test_id=test["id"], status=run["status"], before=run["before"],
                 exit_code=rc, base_sha=base, run_id=rid, files=run["files"], artifact_ref=run["log_ref"],
                 **redact.event_fields(run))
    if (run["status"] != "passed" and run["before"] != "environment"
            and requires_fail_first(test, feature.state().get("mode"))):
        ensure_lock(feature, test, blobs, rid, "failed_before")
    return run


def keep_output(root: Path, log: Path, output: bytes) -> Dict[str, str]:
    """The raw output of a run before the change, next to its log, for the comparison with the run after it (issue 55)."""
    out = log.with_suffix(".out")
    out.write_bytes(output)
    return {"output_ref": out.relative_to(root).as_posix(), "output_sha256": sha256_bytes(output)}


def base_output(feature: Feature, test: Dict[str, Any], src: Path) -> Dict[str, Any]:
    """What the test printed at the starting commit, from the run `ensure_base` recorded with the current test
    files. `{"run": ..., "output": bytes}`, or `{"reason": ...}` when there is none to compare with."""
    runs = base_runs(feature.test_results(), test)
    if not runs:
        if not (feature.state().get("git") or {}).get("base_sha"):
            return {"reason": "no starting commit is recorded for this feature"}
        return {"reason": "the test could not run at the starting commit"}
    last = runs[-1]
    if last.get("before") == "environment":
        return {"reason": "the run at the starting commit failed on its environment, not on the test"}
    if last.get("files") != current_hashes(src, test):
        return {"reason": "the test files changed since the run at the starting commit"}
    path = feature.ws.root / str(last.get("output_ref") or "")
    if not last.get("output_ref") or not path.is_file():
        return {"reason": "the run at the starting commit kept no output"}
    data = path.read_bytes()
    if sha256_bytes(data) != last.get("output_sha256"):
        return {"reason": "the output kept from the run at the starting commit was changed"}
    return {"run": last, "output": data}


# ---- locked test files ------------------------------------------------------------------------------------------

def lock_of(results: Dict[str, Any], test: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    lock = (results.get("locks") or {}).get(test["id"])
    return lock if lock and lock.get("spec") == spec_hash(test) else None


def ensure_lock(feature: Feature, test: Dict[str, Any], blobs: Dict[str, Optional[bytes]], run_id: str,
                via: str) -> bool:
    results = feature.test_results()
    if lock_of(results, test):
        return False
    _snapshot(feature, blobs)
    results.setdefault("locks", {})[test["id"]] = {
        "spec": spec_hash(test), "patterns": patterns(test), "files": hashes(blobs), "locked_at": now(),
        "via": via, "run_id": run_id, "accepted": [],
    }
    feature.save("test_results", results)
    feature.emit("test_locked", test_id=test["id"], via=via, run_id=run_id, files=hashes(blobs))
    return True


def lock_on_pass(feature: Feature, test: Dict[str, Any], run: Dict[str, Any], root: Path) -> bool:
    mode = feature.state().get("mode")
    if not binds(test, mode) or requires_fail_first(test, mode) or run.get("dirty") or run.get("status") != "passed":
        return False
    return ensure_lock(feature, test, read_files(root, patterns(test)), run["run_id"], "first_pass")


def changes(results: Dict[str, Any], test: Dict[str, Any], root: Path) -> List[Dict[str, Any]]:
    lock = lock_of(results, test)
    if not lock:
        return []
    now_hashes = current_hashes(root, test)
    out = []
    for path in sorted(set(lock["files"]) | set(now_hashes)):
        before, after = lock["files"].get(path), now_hashes.get(path)
        if before == after:
            continue
        kind = "added" if before is None else ("deleted" if after is None else "modified")
        out.append({"path": path, "kind": kind, "locked": before, "current": after})
    return out


def pending(feature: Feature) -> List[Dict[str, Any]]:
    from runtime.verification import evidence

    results = feature.test_results()
    out = []
    for t in evidence.required_tests(feature.test_plan()):
        ch = changes(results, t, feature.ws.root)
        if ch:
            out.append({"test": t, "changes": ch, "lock": lock_of(results, t)})
    return out


def accept(feature: Feature, test_ids: List[str], by: str, proof: Dict[str, Any]) -> List[Dict[str, Any]]:
    waiting = {p["test"]["id"]: p for p in pending(feature)}
    done = []
    for tid in test_ids:
        item = waiting.get(tid.strip().upper())
        if item is None:
            raise HRError(f"{tid}: no locked test file has changed. Nothing to accept")
    for tid in test_ids:
        item = waiting[tid.strip().upper()]
        test = item["test"]
        blobs = read_files(feature.ws.root, patterns(test))
        _snapshot(feature, blobs)
        results = feature.test_results()
        lock = lock_of(results, test)
        lock["accepted"].append({"at": now(), "by": by, **proof,
                                 "changes": [{k: c[k] for k in ("path", "kind", "locked", "current")}
                                             for c in item["changes"]]})
        lock["files"] = hashes(blobs)
        feature.save("test_results", results)
        feature.emit("test_change_accepted", test_id=test["id"], files=[c["path"] for c in item["changes"]],
                     actor=f"human:{by}", **proof)
        done.append(item)
    return done


# ---- the human's decision on a test that passes before the change ---------------------------------------------

CHOICES = ("regression", "fix-test")


def decide_base_pass(feature: Feature, test_id: str, choice: str, by: str, proof: Dict[str, Any]) -> Dict[str, Any]:
    if choice not in CHOICES:
        raise HRError(f"the decision is one of: {', '.join(CHOICES)}")
    results = feature.test_results()
    test = next((t for t in feature.test_plan().get("tests", []) if t["id"] == test_id.strip().upper()), None)
    if test is None:
        raise HRError(f"no such test: {test_id}")
    runs = base_runs(results, test)
    if not runs or runs[-1].get("status") != "passed":
        raise HRError(f"{test['id']} has no run before the change that passed, so there is nothing to decide")
    record = {"test_id": test["id"], "choice": choice, "at": now(), "by": by, "base_run": runs[-1]["run_id"], **proof}
    results.setdefault("base_decisions", []).append(record)
    feature.save("test_results", results)
    feature.emit("base_pass_decided", test_id=test["id"], choice=choice, base_run=runs[-1]["run_id"],
                 actor=f"human:{by}", **proof)
    return record


def decision_for(results: Dict[str, Any], test: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    runs = base_runs(results, test)
    if not runs:
        return None
    mine = [d for d in results.get("base_decisions", []) if d.get("base_run") == runs[-1]["run_id"]]
    return mine[-1] if mine else None


# ---- what the human reads ---------------------------------------------------------------------------------------

def column_shown(feature: Feature) -> bool:
    st = feature.state()
    return st.get("kind") != "group" and st.get("mode") in BIND_MODES


def how_failed(run: Dict[str, Any]) -> str:
    before = run.get("before")
    if before == "failure":
        return "assertion/failure"
    if before == "error":
        return "error"
    return f"exit {run.get('exit_code')}"


def binding_cell(lang: str, test: Dict[str, Any], results: Dict[str, Any], root: Path, mode: Optional[str]) -> str:
    from runtime.i18n import t

    def esc(text: Any) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ")

    if not binds(test, mode):
        return "-"
    lines = []
    if requires_fail_first(test, mode):
        state = proof_state(results, test, root)
        runs = base_runs(results, test)
        if state in ("ok", "same_code"):
            lines.append(t(lang, "bind_failed", how=how_failed(runs[-1])))
        elif state == "passed":
            d = decision_for(results, test)
            lines.append(t(lang, {"regression": "bind_decided_regression", "fix-test": "bind_decided_fix"}.get(
                d["choice"] if d else "", "bind_passed_before")))
        elif state == "stale":
            lines.append(t(lang, "bind_changed"))
        elif state == "environment":
            lines.append(t(lang, "bind_environment", cause=t(lang, "env_cause_" + str(runs[-1].get("env_cause")))))
        else:
            lines.append(t(lang, "bind_must"))
    else:
        ex = exemption(test) or {}
        if ex.get("kind") == "reason":
            lines.append(t(lang, "bind_exempt_reason", reason=esc(ex.get("reason") or "-")))
        else:
            lines.append(t(lang, "bind_exempt_" + str(ex.get("kind") or "regression")))
    if test.get("authored_by") == "oracle":
        lines.insert(0, t(lang, "bind_oracle"))
    files = patterns(test)
    lines.append(t(lang, "bind_files", files=", ".join(f"`{esc(f)}`" for f in files)) if files else t(lang, "bind_files_none"))
    return "<br>".join(lines)


def plant_binding(feature: Feature, lang: str, passed: bool, rng: Any) -> Optional[str]:
    """The cell a planted row gets, taken from a real row in the same state, so it does not stand out."""
    if not column_shown(feature):
        return None
    from runtime.verification import evidence
    from runtime.common import fingerprint

    st = feature.state()
    mode = st.get("mode")
    results = feature.test_results()
    root = feature.ws.root
    rows = evidence.summarize(feature.test_plan(), results, fingerprint(root), mode=mode)["rows"]
    cells = [(binding_cell(lang, r["test"], results, root, mode), r["status"] == "passed")
             for r in rows if binds(r["test"], mode)]
    same = [c for c, p in cells if p == passed and c != "-"]
    pool = same or [c for c, _ in cells if c != "-"]
    if pool:
        return rng.choice(pool)
    from runtime.i18n import t

    return "<br>".join([t(lang, "bind_must"), t(lang, "bind_files", files="`tests/`")])


def _fence(text: str) -> str:
    ticks = max([len(m) for m in re.findall(r"`+", text)] + [2]) + 1
    return "`" * ticks


def _diff(feature: Feature, lang: str, change: Dict[str, Any]) -> List[str]:
    from runtime.i18n import t

    if change["kind"] == "deleted":
        old = locked_content(feature, change["locked"])
        new = b""
    elif change["kind"] == "added":
        old, new = b"", (feature.ws.root / change["path"]).read_bytes()
    else:
        old = locked_content(feature, change["locked"])
        new = (feature.ws.root / change["path"]).read_bytes()
    if old is None:
        return [t(lang, "diff_unavailable")]
    if b"\0" in old or b"\0" in new:
        return [t(lang, "diff_binary")]
    body = list(difflib.unified_diff(old.decode("utf-8", "replace").replace("\r\n", "\n").splitlines(),
                                     new.decode("utf-8", "replace").replace("\r\n", "\n").splitlines(),
                                     t(lang, "diff_locked"), t(lang, "diff_now"), lineterm="", n=2))
    more = len(body) - DIFF_LINES
    body = body[:DIFF_LINES]
    fence = _fence("\n".join(body))
    out = [fence + "diff", *body, fence]
    if more > 0:
        out.append(t(lang, "diff_more", n=more))
    return out


def changes_block(feature: Feature) -> str:
    from runtime.i18n import lang_of, t

    lang = lang_of(feature.ws)
    items = pending(feature)
    results = feature.test_results()
    accepted = [(tid, a) for tid, lock in sorted((results.get("locks") or {}).items())
                for a in lock.get("accepted", [])]
    if not items and not accepted:
        return t(lang, "no_test_changes")
    out: List[str] = []
    if items:
        out += [t(lang, "test_changes_intro"), ""]
        for it in items:
            test = it["test"]
            out.append(f"**{test['id']} {str(test.get('title') or '').replace(chr(10), ' ')}**")
            out.append("")
            for c in it["changes"]:
                out.append(f"- `{c['path']}` ({t(lang, 'change_' + c['kind'])})")
                out.append("")
                out += _diff(feature, lang, c)
                out.append("")
    else:
        out.append(t(lang, "test_changes_none_pending"))
    if accepted:
        out += ["", t(lang, "test_changes_accepted_head"), ""]
        for tid, a in accepted:
            files = ", ".join(f"`{c['path']}`" for c in a.get("changes", []))
            out.append("- " + t(lang, "test_changes_accepted_row", test=tid, files=files, who=a.get("by") or "-",
                                at=a.get("at") or "-"))
    return "\n".join(out).rstrip()
