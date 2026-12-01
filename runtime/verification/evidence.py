from __future__ import annotations

from typing import Any, Dict, List, Optional

PASS = ("passed", "manual_passed", "agent_passed")
FAIL = ("failed", "error", "manual_failed", "agent_failed")
RUNNERS = ("command", "agent", "human")


def runner_of(test: Dict[str, Any]) -> str:
    if test.get("runner") in RUNNERS:
        return test["runner"]
    if test.get("command"):
        return "command"
    return "agent" if test.get("automation") == "agent" else "human"


def _carried(test: Optional[Dict[str, Any]], runs: List[Dict[str, Any]], fp: Dict[str, Any],
             results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    from pathlib import Path

    from runtime.common import changed_files_since, path_matches
    from runtime.verification import fidelity

    covers = (test or {}).get("covers") or []
    if not covers or not fp.get("root") or fp.get("dirty"):
        return None
    latest = runs[-1]
    if latest.get("dirty") or latest.get("status") not in PASS:
        return None
    changed = changed_files_since(Path(fp["root"]), latest.get("commit_sha"), fp.get("commit_sha"))
    if changed is None or any(path_matches(f, covers) for f in changed):
        return None
    if test and fidelity.changes(results, test, Path(fp["root"])):
        return None
    return latest


def runs_for(results: Dict[str, Any], test_id: str) -> List[Dict[str, Any]]:
    return [r for r in results.get("runs", []) if r.get("test_id") == test_id]


def _proven(result: Dict[str, Any], results: Dict[str, Any], fp: Dict[str, Any], test: Optional[Dict[str, Any]],
            mode: Optional[str]) -> Dict[str, Any]:
    """A pass of a fail-first test counts only after a failing run before the change, with the same test files."""
    from pathlib import Path

    from runtime.verification import fidelity

    if not test or result["status"] != "passed" or not fidelity.requires_fail_first(test, mode):
        return result
    state = fidelity.proof_state(results, test, Path(fp["root"]) if fp.get("root") else None, result["run"])
    if state == "ok":
        return result
    return {**result, "status": "passed_at_base" if state == "passed" else "no_base"}


def _substituted(result: Dict[str, Any], test: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """A pass in another environment than the test names is a substitute pass, not a pass."""
    from runtime.verification import environments

    if result["status"] not in ("passed", "passed_uncommitted") or not environments.is_substitute(test, result["run"]):
        return result
    return {**result, "status": environments.SUBSTITUTE + result["status"][len("passed"):]}


def status_at(results: Dict[str, Any], test_id: str, fp: Dict[str, Any],
              test: Optional[Dict[str, Any]] = None, mode: Optional[str] = None) -> Dict[str, Any]:
    return _substituted(_proven(_status(results, test_id, fp, test), results, fp, test, mode), test)


def _status(results: Dict[str, Any], test_id: str, fp: Dict[str, Any],
            test: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    runs = runs_for(results, test_id)
    if not runs:
        return {"status": "not_run", "run": None}
    if not fp.get("git"):
        latest = runs[-1]
        ok = latest.get("status") in PASS
        return {"status": "unbound_passed" if ok else "unbound_failed", "run": latest}
    if fp.get("dirty"):
        same = [r for r in runs if r.get("dirty") and r.get("worktree_hash") == fp.get("worktree_hash")
                and r.get("code_tree") == fp.get("code_tree")]
        suffix = "_uncommitted"
    else:
        same = [r for r in runs if not r.get("dirty") and r.get("code_tree") == fp.get("code_tree")]
        suffix = ""
    if not same:
        kept = _carried(test, runs, fp, results)
        if kept:
            return {"status": "passed", "run": kept, "carried": True}
        return {"status": "stale", "run": runs[-1]}
    latest = same[-1]
    if latest.get("status") in PASS:
        return {"status": "passed" + suffix, "run": latest}
    if latest.get("status") in FAIL:
        return {"status": "failed" + suffix, "run": latest}
    return {"status": latest.get("status", "unknown"), "run": latest}


def is_pass(status: str, lenient: bool) -> bool:
    if status in ("passed", "passed_in_substitute"):
        return True
    return lenient and status in ("passed_uncommitted", "unbound_passed", "passed_in_substitute_uncommitted")


def required_tests(plan: Dict[str, Any], level: Optional[str] = None, task_id: Optional[str] = None,
                   graph: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    tests = [t for t in plan.get("tests", []) if t.get("required", True)]
    if level:
        tests = [t for t in tests if t.get("level") == level]
    if task_id:
        ids = set()
        if graph:
            for t in graph.get("tasks", []):
                if t.get("id") == task_id:
                    ids.update(t.get("verification", []))
        tests = [t for t in tests if t["id"] in ids or (t.get("level") == "task" and task_id in t.get("task_ids", []))]
    return tests


def summarize(plan: Dict[str, Any], results: Dict[str, Any], fp: Dict[str, Any],
              level: Optional[str] = None, lenient: bool = False,
              tests: Optional[List[Dict[str, Any]]] = None, mode: Optional[str] = None) -> Dict[str, Any]:
    rows = []
    for t in (tests if tests is not None else required_tests(plan, level=level)):
        st = status_at(results, t["id"], fp, t, mode)
        rows.append({"test": t, **st})
    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {
        "rows": rows,
        "counts": counts,
        "all_passed": bool(rows) and all(is_pass(r["status"], lenient) for r in rows),
    }
