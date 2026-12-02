"""Verified checkpoints, and the rollback of a task worktree to one (issue 54).

A checkpoint is a commit where the tests of a task, or the integration tests, passed on committed code. It is kept
in `state.json`: `checkpoint` for the feature (the last verified commit of the feature branch) and
`parallel.worktrees.<task>.checkpoint` for each task worktree. Recording one changes nothing else.

Rollback is opt-in (`rollback.enabled` in `config.yaml`) and only ever touches an isolated task worktree. The feature
branch is never reset. Two things trigger it: a test failing as many times in a row as `verification.max_same_failure_retries`
allows, and a task whose `hr task <id> verified` is refused by the change boundary (`policy.yaml`). Either way the
feature then goes to `blocked`, with a report for the human.

Nothing is discarded before it is saved. The failed state, uncommitted and untracked files included, is committed to a
side branch `hr/failed/<FEAT-id>/<TASK-id>/<attempt>` through a temporary index, so the worktree is not touched while
it is saved. The branch is checked to hold the worktree's tree before anything is reset. The diff against the
checkpoint and a report go to `.internal/logs/`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import HRError, current_branch, dirty_paths, git, git_changed, head_sha, now
from runtime.i18n import lang_of, t
from runtime.state.store import Feature
from runtime.verification import worktree_env

SIDE_PREFIX = "hr/failed"
IDENTITY = {"GIT_AUTHOR_NAME": "human-rights", "GIT_AUTHOR_EMAIL": "human-rights@localhost",
            "GIT_COMMITTER_NAME": "human-rights", "GIT_COMMITTER_EMAIL": "human-rights@localhost"}


def enabled(feature: Feature) -> bool:
    return (feature.ws.config().get("rollback") or {}).get("enabled") is True


def _run(cwd: Path, *args: str, env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    git_changed()
    return subprocess.run(["git", *args], cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env={**os.environ, **env} if env else None)


def _err(proc: subprocess.CompletedProcess) -> str:
    return (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()


def _worktrees(st: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return (st.get("parallel") or {}).get("worktrees", {})


def record_task(feature: Feature, task_id: str, sha: Optional[str], run_ids: List[str]) -> Optional[Dict[str, Any]]:
    """The task's tests all passed on committed code at `sha`. In an active worktree the checkpoint is the
    worktree's; otherwise it is the feature's. Skipped without a commit (no git, or uncommitted changes)."""
    if not sha:
        return None
    st = feature.state()
    rec = _worktrees(st).get(task_id)
    entry = {"sha": sha, "kind": "task", "task_id": task_id, "run_ids": list(run_ids), "at": now()}
    in_worktree = bool(rec and rec.get("status") == "active")
    old = (rec if in_worktree else st).get("checkpoint") or {}
    if old.get("sha") == sha and old.get("kind") == "task" and old.get("task_id") == task_id:
        return old
    (rec if in_worktree else st)["checkpoint"] = entry
    feature.save_state(st)
    feature.emit("checkpoint_recorded", sha=sha, kind="task", task_id=task_id, worktree=in_worktree,
                 run_ids=list(run_ids))
    return entry


def record_integration(feature: Feature, sha: Optional[str], run_ids: List[str]) -> Optional[Dict[str, Any]]:
    """Every required integration test passed on committed code at `sha` of the feature branch."""
    if not sha:
        return None
    st = feature.state()
    old = st.get("checkpoint") or {}
    if old.get("sha") == sha and old.get("kind") == "integration":
        return old
    entry = {"sha": sha, "kind": "integration", "task_id": None, "run_ids": list(run_ids), "at": now()}
    st["checkpoint"] = entry
    feature.save_state(st)
    feature.emit("checkpoint_recorded", sha=sha, kind="integration", task_id=None, worktree=False,
                 run_ids=list(run_ids))
    return entry


def after_verify(feature: Feature) -> Optional[Dict[str, Any]]:
    """Called after `hr verify`: when every required integration test now passes on clean committed code of the
    feature branch, that commit is a checkpoint."""
    from runtime.common import fingerprint
    from runtime.verification import evidence

    st = feature.state()
    if st.get("kind") == "group" or st.get("state") == "blocked":
        return None
    fp = fingerprint(feature.ws.root)
    if not fp["git"] or fp["dirty"]:
        return None
    plan = feature.test_plan()
    tests = evidence.required_tests(plan, level="integration")
    if not tests:
        return None
    summ = evidence.summarize(plan, feature.test_results(), fp, tests=tests, mode=st.get("mode"))
    if not summ["all_passed"]:
        return None
    return record_integration(feature, fp["commit_sha"], [r["run"]["run_id"] for r in summ["rows"] if r.get("run")])


def _rel(feature: Feature, p: Path) -> str:
    try:
        return p.relative_to(feature.ws.root).as_posix()
    except ValueError:
        return str(p)


def _snapshot(path: Path, ref: str, shared: List[str], message: str) -> Tuple[str, str]:
    """Commit everything in the worktree (tracked changes, deletions, untracked files that git does not ignore) to
    the new branch `ref`, on top of HEAD, using a temporary index. The worktree and its own index are not
    touched. Returns (commit, tree). Raises HRError, and leaves no branch, when it cannot be done or checked."""
    head = head_sha(path)
    tmp = tempfile.mkdtemp(prefix="hr-rollback-")
    try:
        env = {**IDENTITY, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        steps = [("read-tree", "HEAD"), ("add", "-A", "--", ".")]
        if shared:
            steps.append(("rm", "-r", "--cached", "-q", "--ignore-unmatch", "--", *shared))
        for args in steps:
            proc = _run(path, *args, env=env)
            if proc.returncode != 0:
                raise HRError(f"git {args[0]} failed: {_err(proc)}")
        proc = _run(path, "write-tree", env=env)
        if proc.returncode != 0:
            raise HRError(f"git write-tree failed: {_err(proc)}")
        tree = proc.stdout.decode().strip()
        proc = _run(path, "commit-tree", tree, "-p", head, "-m", message, env=env)
        if proc.returncode != 0:
            raise HRError(f"git commit-tree failed: {_err(proc)}")
        commit = proc.stdout.decode().strip()
        proc = _run(path, "update-ref", f"refs/heads/{ref}", commit, "")
        if proc.returncode != 0:
            raise HRError(f"git update-ref failed: {_err(proc)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    saved = git(path, "rev-parse", "--verify", "-q", f"refs/heads/{ref}^{{tree}}")
    if saved != tree or git(path, "rev-parse", "--verify", "-q", f"refs/heads/{ref}") != commit:
        _run(path, "update-ref", "-d", f"refs/heads/{ref}")
        raise HRError(f"the saved branch {ref} does not hold the worktree's state; nothing was reset")
    return commit, tree


def _refuse(task_id: str, lang: str, key: str, **kw: Any) -> Dict[str, Any]:
    return {"done": False, "task_id": task_id, "why": t(lang, key, **kw)}


def roll_back(feature: Feature, task_id: str, trigger: str, failure: Optional[Dict[str, Any]] = None,
              problems: Optional[List[str]] = None) -> Dict[str, Any]:
    """Save the task worktree's current state, then reset it to its last verified checkpoint (the commit it started
    from when it has none). `trigger` is `failure_limit`, `boundary` or `manual`. Returns `done` (False with a `why`
    when nothing was reset), and when done the checkpoint, the side branch, the diff and report paths and a `note`."""
    from runtime import redact
    from runtime.scheduler import worktrees

    lang = lang_of(feature.ws)
    st = feature.state()
    rec = _worktrees(st).get(task_id)
    if not rec or rec.get("status") != "active":
        return _refuse(task_id, lang, "rollback_why_no_worktree", task=task_id)
    path = Path(rec["path"])
    if not path.is_dir():
        return _refuse(task_id, lang, "rollback_why_missing", path=str(path))
    on = current_branch(path)
    if on != rec["branch"]:
        return _refuse(task_id, lang, "rollback_why_branch", branch=rec["branch"], on=on or "-")
    checkpoint = rec.get("checkpoint")
    kind = "checkpoint" if checkpoint else "base"
    sha = (checkpoint or {}).get("sha") or rec.get("base_sha")
    head = head_sha(path)
    if (not sha or not head or not git(path, "rev-parse", "--verify", "-q", f"{sha}^{{commit}}")
            or _run(path, "merge-base", "--is-ancestor", sha, head).returncode != 0):
        return _refuse(task_id, lang, "rollback_why_history", sha=(sha or "-")[:10])
    if head == sha and not dirty_paths(path):
        return _refuse(task_id, lang, "rollback_why_nothing", sha=sha[:10])

    attempt = len(rec.get("rollbacks") or []) + 1
    ref = f"{SIDE_PREFIX}/{feature.id}/{task_id}/{attempt}"
    while git(path, "rev-parse", "--verify", "-q", f"refs/heads/{ref}"):
        attempt += 1
        ref = f"{SIDE_PREFIX}/{feature.id}/{task_id}/{attempt}"
    shared = [s["path"] for s in (rec.get("env") or {}).get("shared", [])]
    try:
        snap, _ = _snapshot(path, ref, shared, f"{feature.id} {task_id}: failed state before rollback #{attempt} "
                                               f"({trigger})")
    except HRError as exc:
        return _refuse(task_id, lang, "rollback_why_save", error=str(exc))

    redactor = redact.for_feature(feature)
    feature.logs_dir.mkdir(parents=True, exist_ok=True)
    stem = f"rollback-{task_id}-{attempt}"
    diff_path, report_path = feature.logs_dir / f"{stem}.diff", feature.logs_dir / f"{stem}.log"
    diff = _run(path, "diff", sha, snap)
    stat = _run(path, "diff", "--stat", sha, snap).stdout.decode("utf-8", errors="replace").strip()
    diff_path.write_bytes(redactor.data(diff.stdout)[0])

    cfg = feature.ws.config()
    reset_error = None
    worktree_env.release(path, rec.get("env"))
    try:
        proc = _run(path, "reset", "--hard", sha)
        if proc.returncode != 0:
            reset_error = _err(proc)
        else:
            proc = _run(path, "clean", "-fd", *[a for p in shared for a in ("-e", f"/{p}")])
            if proc.returncode != 0:
                reset_error = _err(proc)
    finally:
        prep = worktree_env.prepare(feature.ws.root, path, cfg.get("worktree"),
                                    int(cfg.get("verification", {}).get("default_timeout_seconds", 900)), hide=True)
        rec["env"] = worktree_env.record(prep)
        if not rec["env"]:
            rec.pop("env", None)
    if reset_error:
        feature.save_state(st)
        return {"done": False, "task_id": task_id, "saved": ref,
                "why": t(lang, "rollback_why_reset", error=reset_error, ref=ref)}

    entry = {"attempt": attempt, "at": now(), "trigger": trigger, "checkpoint": sha, "checkpoint_kind": kind,
             "head_before": head, "failed_ref": ref, "failed_sha": snap, "diff": _rel(feature, diff_path),
             "report": _rel(feature, report_path)}
    if failure:
        entry.update(failure_id=failure["id"], test_id=failure["test_id"], failed_runs=failure["retry_count"])
    rec.setdefault("rollbacks", []).append(entry)
    rec["status_note"] = t("en", "rollback_status_note", sha=sha[:10], ref=ref)
    feature.save_state(st)
    prev = worktrees._task(feature, task_id).get("status", "planned")
    worktrees._set_task_status(feature, task_id, "rework_required")

    text = report(feature, lang, task_id, rec, entry, failure, problems, stat, prep)
    report_path.write_bytes(redactor.data(text.encode("utf-8"))[0])
    feature.emit("worktree_rolled_back", task_id=task_id, trigger=trigger, checkpoint=sha, checkpoint_kind=kind,
                 failed_ref=ref, failed_sha=snap, diff=entry["diff"], report=entry["report"],
                 failure_id=entry.get("failure_id"))
    feature.emit("task_status", task_id=task_id, **{"from": prev, "to": "rework_required"},
                 note=f"rolled back to {sha[:10]}")
    return {"done": True, "task_id": task_id, **entry,
            "note": t(lang, "rollback_note_done", task=task_id, sha=sha[:10], what=t(lang, f"rollback_kind_{kind}"),
                      ref=ref, diff=entry["diff"], report=entry["report"])}


def _failure_logs(feature: Feature, failure: Optional[Dict[str, Any]]) -> List[str]:
    if not failure:
        return []
    runs = {r["run_id"]: r for r in feature.test_results().get("runs", [])}
    logs = [runs[i]["log_ref"] for i in failure.get("run_ids", []) if i in runs and runs[i].get("log_ref")]
    return logs or [e for e in failure.get("evidence", []) if isinstance(e, str)]


def report(feature: Feature, lang: str, task_id: str, rec: Dict[str, Any], entry: Dict[str, Any],
           failure: Optional[Dict[str, Any]], problems: Optional[List[str]], stat: str,
           prep: Optional[Dict[str, Any]]) -> str:
    """What the human reads: why, where the worktree is now, what was saved and where, and how to get it back."""
    kind = entry["checkpoint_kind"]
    lines = [t(lang, "rollback_title", feature=feature.id, task=task_id, attempt=entry["attempt"]), ""]
    if entry["trigger"] == "failure_limit" and failure:
        lines.append(t(lang, "rollback_trigger_failure", test=failure["test_id"], n=failure["retry_count"],
                       failure=failure["id"]))
        lines.append(t(lang, "rollback_attempts", n=failure["retry_count"]))
    elif entry["trigger"] == "boundary":
        lines.append(t(lang, "rollback_trigger_boundary"))
        lines += [f"  - {p}" for p in (problems or [])]
    else:
        lines.append(t(lang, "rollback_trigger_manual"))
    lines += [
        t(lang, "rollback_checkpoint", sha=entry["checkpoint"], what=t(lang, f"rollback_kind_{kind}")),
        t(lang, "rollback_head_before", sha=entry["head_before"]),
        t(lang, "rollback_saved", ref=entry["failed_ref"], sha=entry["failed_sha"]),
        t(lang, "rollback_diff", path=entry["diff"]),
    ]
    logs = _failure_logs(feature, failure)
    lines.append(t(lang, "rollback_logs", paths=", ".join(logs)) if logs else t(lang, "rollback_logs_none"))
    if stat:
        lines += ["", t(lang, "rollback_changed"), *[f"  {x}" for x in stat.splitlines()]]
    if prep and prep.get("configured"):
        lines += ["", t(lang, "rollback_env", line=worktree_env.describe(prep))]
    lines += ["", t(lang, "rollback_restore", worktree=rec["path"], ref=entry["failed_ref"],
                    sha=entry["checkpoint"][:10]),
              t(lang, "rollback_next", task=task_id)]
    return "\n".join(lines) + "\n"


def _block(feature: Feature, reason: str) -> None:
    from runtime.state import machine

    machine.force_block(feature, reason)


def _not_done(feature: Feature, lang: str, why: str) -> str:
    cp = feature.state().get("checkpoint")
    last = t(lang, "rollback_feature_checkpoint", sha=cp["sha"][:10], kind=cp.get("kind") or "") if cp else ""
    return t(lang, "rollback_note_not_done", why=why) + last


def on_failure_limit(feature: Feature, failure: Dict[str, Any], run: Dict[str, Any]) -> Optional[str]:
    """The failure limit was reached. Returns the text to add to the block reason, or None when rollback is off.
    A failing run outside a task worktree is not rolled back: the feature branch is never reset."""
    if not enabled(feature):
        return None
    lang = lang_of(feature.ws)
    task_id = run.get("worktree_task")
    if not task_id:
        return _not_done(feature, lang, t(lang, "rollback_why_feature_branch"))
    res = roll_back(feature, task_id, "failure_limit", failure=failure)
    return res["note"] if res["done"] else _not_done(feature, lang, res["why"])


def on_boundary_breach(feature: Feature, st: Dict[str, Any], task_id: str, message: str) -> Optional[str]:
    """`hr task <id> verified` was refused by the change boundary. With rollback on and the task in an active
    worktree: roll the worktree back, block the feature, and return the text to add to the refusal. Otherwise None
    (the refusal stands alone). A policy file nobody recorded is not the task's doing, so it never rolls back."""
    from runtime.routing import policy

    rec = _worktrees(st).get(task_id)
    if not enabled(feature) or not rec or rec.get("status") != "active" or policy.problem(feature.ws, st):
        return None
    lang = lang_of(feature.ws)
    problems = [ln.strip()[2:] if ln.strip().startswith("- ") else ln.strip()
                for ln in message.splitlines()[1:] if ln.strip()]
    res = roll_back(feature, task_id, "boundary", problems=problems)
    note = res["note"] if res["done"] else _not_done(feature, lang, res["why"])
    first = problems[0] if problems else message
    _block(feature, t(lang, "rollback_block_boundary", task=task_id, problem=first) + " | " + note)
    return note
