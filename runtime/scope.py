"""Task boundary check (issue 41).

A task declares `scope.paths`. The worker prompt says to stay inside them, and `hr schedule` uses them to avoid
parallel conflicts. This module compares the files the task really changed with those paths, so a change outside
the boundary is refused at `hr task <id> verified` and at `hr worktree merge <id>` instead of passing unseen.

Which files count as the task's change:

* a task in a worktree: everything between the point where its branch left the integration branch and its working
  tree (uncommitted lines included, so L0 and L1 work is seen too);
* any other task: everything since the deepest of the feature's base commit, the commit of another task already
  verified, and the merge of a worktree task. This is the same attribution `runtime/size.py` uses.

`.human-rights/` is never part of it. The files named in `test_files` by the task's own tests count as inside, because the
approved plan declares them and the fail-first rules lock them. A lockfile has no exception: list it in
`scope.paths` or request the change with `hr scope-change`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from runtime.common import GateError, git, head_sha
from runtime.size import _depth, _diff, _glob, _within
from runtime.state.store import Feature
from runtime.verification import fidelity

LENIENT_MODES = ("L0", "L1")
SHOWN = 10
GLOB_CHARS = "*?["


def _norm(pattern: str) -> str:
    p = str(pattern).replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def in_paths(path: str, patterns: List[str]) -> bool:
    """A plain entry covers the file itself and everything under it. An entry with `*`, `?`, `[` or `**` is a
    glob over the whole path (`*` stays inside one directory, `**` crosses them), and a match on a parent
    directory covers the files in it."""
    path = path.replace("\\", "/")
    parents = [path.rsplit("/", i)[0] for i in range(path.count("/") + 1)]
    for raw in patterns:
        pat = _norm(raw)
        if pat in ("", "."):
            return True
        if not any(c in pat for c in GLOB_CHARS):
            if path == pat or path.startswith(pat + "/"):
                return True
        elif any(_glob(pat).match(x) for x in parents):
            return True
    return False


def task_tests(feature: Feature, task: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The tests tied to the task: listed in its `verification`, or task-level tests that name it."""
    ids = set(task.get("verification", []))
    return [t for t in feature.test_plan().get("tests", [])
            if t.get("id") in ids or (t.get("level") == "task" and task.get("id") in (t.get("task_ids") or []))]


def test_file_patterns(feature: Feature, task: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for t in task_tests(feature, task):
        out += [p for p in fidelity.patterns(t) if p not in out]
    return out


def _start(feature: Feature, st: Dict[str, Any], task: Dict[str, Any], root: Path) -> Optional[str]:
    rec = ((st.get("parallel") or {}).get("worktrees") or {}).get(task["id"]) or {}
    if rec.get("status") == "active":
        return (git(root, "merge-base", rec["integration_branch"], "HEAD") if rec.get("integration_branch") else None) \
            or rec.get("base_sha")
    base = (st.get("git") or {}).get("base_sha")
    head = head_sha(root)
    if not base or not head:
        return None
    recs = (st.get("parallel") or {}).get("worktrees") or {}
    marks = [base]
    for x in feature.task_graph().get("tasks", []):
        ev = x.get("verified_evidence") or {}
        sha = ev.get("commit_sha")
        if x["id"] != task["id"] and x.get("status") == "verified" and sha and not ev.get("worktree") \
                and _within(root, base, sha) and _within(root, sha, head):
            marks.append(sha)
    marks += [r["merged_into"] for r in recs.values() if r.get("merged_into") and _within(root, base, r["merged_into"])
              and _within(root, r["merged_into"], head)]
    return max(marks, key=lambda m: _depth(root, m))


def changed_files(feature: Feature, st: Dict[str, Any], task: Dict[str, Any], root: Path) -> Optional[List[str]]:
    """The files the task changed, or None when they cannot be told (no git, no base commit)."""
    start = _start(feature, st, task, root)
    if not start:
        return None
    files = _diff(root, start, None)
    return None if files is None else sorted(files)


def outside(feature: Feature, st: Dict[str, Any], task: Dict[str, Any], root: Path) -> List[str]:
    files = changed_files(feature, st, task, root) or []
    allowed = list((task.get("scope") or {}).get("paths") or []) + test_file_patterns(feature, task)
    return [f for f in files if not in_paths(f, allowed)]


def enforce(feature: Feature, st: Dict[str, Any], task: Dict[str, Any], root: Path) -> None:
    """Refuse when the task changed a file outside its declared paths. No-op for a task without paths at L0/L1."""
    tid = task["id"]
    paths = [p for p in (task.get("scope") or {}).get("paths") or [] if str(p).strip()]
    if not paths:
        if st.get("mode") in LENIENT_MODES:
            return
        raise GateError(f"{tid} declares no scope.paths, so its change cannot be checked against a boundary. "
                        "At L2 and L3 a task needs them: add them in task-graph.json (a plan change, which needs "
                        "re-approval) and try again.")
    bad = outside(feature, st, task, root)
    if not bad:
        return
    shown = ", ".join(bad[:SHOWN]) + (f" (+{len(bad) - SHOWN} more)" if len(bad) > SHOWN else "")
    raise GateError(
        f"{tid} changed files outside its scope.paths ({', '.join(paths)}): {shown}. Revert those edits, or "
        f"record the boundary change with `hr scope-change --task {tid} --reason \"<what and why>\"` and re-plan. "
        "Files named in `test_files` by this task's tests count as inside; a lockfile is no exception and must "
        "be listed in scope.paths.")
