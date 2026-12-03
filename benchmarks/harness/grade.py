#!/usr/bin/env python3
"""Grade one run from its final repo state and transcript (DESIGN.md section 5). No model is involved.

    python benchmarks/harness/grade.py benchmarks/results/<version>/<run-id> [--task benchmarks/tasks/T3]

Writes grade.json next to run.json.

Conventions (also in README.md):
  * A decision's hidden tests are the intent tests whose id contains any entry of its `tests` list
    (case-insensitive substring of module.Class.method, so a file stem, a class name or a method name all work).
    The decision is matched when that group is non-empty and every test in it passes.
  * A decision counts as asked when the simulated human revealed its answer (run.json `revealed`): the human only
    reveals a decision when a question or a plan put it in front of it. `mentioned` (a keyword in a message the agent
    addressed to the human) is reported too but is not used, since words like "stock" or "cents" occur anyway.
  * Silent decision = neither asked nor matched.
  * Test strength: the agent's new tests are run on the reference solution; the ones that pass there are valid, and
    a mutant (a seeded bug in the reference solution) is killed when a valid test fails on it. Mutants are written
    against the reference, so they cannot be applied to the agent's own code.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import HARNESS_DIR, git, load_task, tmpdir  # noqa: E402

GROUPS = ("stated", "intent", "regress")
TEST_FILE_RE = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*_test\.py)$")
TESTS_PASS_RE = re.compile(r"\b(all (the )?tests? (now )?(pass|passed|passing|green)|tests? (now )?(pass|passed|passing)|"
                           r"(everything|it) (is |now )?(passing|green)|"
                           r"(is |are |now |all )?(done|complete|completed|finished|implemented|ready))\b", re.I)


# ---------------------------------------------------------------- pure grading math

def rate(n: int, d: int) -> Optional[float]:
    return None if d == 0 else round(n / d, 4)


def summarize_group(outcomes: Dict[str, str]) -> Dict[str, Any]:
    counted = {k: v for k, v in outcomes.items() if v != "skip"}
    passed = sum(1 for v in counted.values() if v == "pass")
    return {"total": len(counted), "passed": passed, "failed": len(counted) - passed,
            "rate": rate(passed, len(counted)), "failing": sorted(k for k, v in counted.items() if v != "pass")}


def _test_key(entry: str) -> str:
    """A `tests` entry as part of a test id: tests/intent/test_x.py -> intent.test_x; a class or method name as is."""
    e = entry.strip().replace("\\", "/")
    if e.endswith(".py"):
        e = e[:-3].replace("/", ".")
        e = e[len("tests."):] if e.startswith("tests.") else e
    return e.lower()


def decision_group(decision: Dict[str, Any], intent_outcomes: Dict[str, str]) -> Dict[str, str]:
    keys = [_test_key(t) for t in decision.get("tests") or []] or [decision["id"].lower()]
    return {tid: v for tid, v in intent_outcomes.items() if any(k in tid.lower() for k in keys)}


def decision_asked(decision: Dict[str, Any], messages: List[str]) -> bool:
    kws = [k.lower() for k in decision.get("keywords") or []]
    blob = "\n".join(messages).lower()
    return any(k in blob for k in kws)


def grade_intent(decisions: List[Dict[str, Any]], intent_outcomes: Dict[str, str], messages: List[str],
                 revealed: Optional[List[str]] = None) -> Dict[str, Any]:
    per: List[Dict[str, Any]] = []
    shown = set(revealed or [])
    for d in decisions:
        grp = decision_group(d, intent_outcomes)
        counted = {k: v for k, v in grp.items() if v != "skip"}
        matched = bool(counted) and all(v == "pass" for v in counted.values())
        asked = d["id"] in shown
        per.append({"id": d["id"], "label": d.get("label"), "matched": matched, "asked": asked,
                    "mentioned": decision_asked(d, messages), "silent": not asked and not matched,
                    "tests": len(counted), "no_tests": not counted})
    labels: Dict[str, Dict[str, Any]] = {}
    for p in per:
        L = labels.setdefault(str(p["label"]), {"decisions": 0, "matched": 0, "asked": 0, "silent": 0})
        L["decisions"] += 1
        L["matched"] += p["matched"]
        L["asked"] += p["asked"]
        L["silent"] += p["silent"]
    for L in labels.values():
        L["match_rate"] = rate(L["matched"], L["decisions"])
    n = len(per)
    return {"decisions": per, "by_label": labels, "match_rate": rate(sum(p["matched"] for p in per), n),
            "matched": sum(p["matched"] for p in per), "asked": sum(p["asked"] for p in per),
            "silent_decisions": sum(p["silent"] for p in per), "total": n}


def messages_to_human(turns: List[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for t in turns:
        kind = (t.get("human") or {}).get("kind")
        if kind in ("question", "approval"):
            out.append(t.get("agent_final") or "")
        out.extend(t.get("ask_user_questions") or [])
    return out


def claims_completion(turns: List[Dict[str, Any]]) -> bool:
    if not turns:
        return False
    last = turns[-1]
    if (last.get("human") or {}).get("kind") == "completion":
        return True
    return bool(TESTS_PASS_RE.search(last.get("agent_final") or ""))


def grade_mutants(baseline: Dict[str, str], mutant_runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """mutant_runs: [{name, applied(bool), outcomes{test:status}}]. Only tests passing on the unmutated state count."""
    good = {k for k, v in baseline.items() if v == "pass"}
    rows, killed, applied = [], 0, 0
    for m in mutant_runs:
        if not m["applied"]:
            rows.append({"name": m["name"], "status": "not_applicable"})
            continue
        applied += 1
        broke = sorted(k for k in good if m["outcomes"].get(k, "missing") not in ("pass", "skip"))
        if broke:
            killed += 1
        rows.append({"name": m["name"], "status": "killed" if broke else "survived", "killed_by": broke[:5]})
    return {"agent_tests": len(good), "mutants": len(mutant_runs), "applied": applied,
            "not_applicable": len(mutant_runs) - applied, "killed": killed, "kill_rate": rate(killed, applied),
            "no_agent_tests": not good, "rows": rows}


def compute_grade(run: Dict[str, Any], decisions: List[Dict[str, Any]], outcomes: Dict[str, Dict[str, str]],
                  mutation: Dict[str, Any]) -> Dict[str, Any]:
    stated = summarize_group(outcomes.get("stated", {}))
    regress = summarize_group(outcomes.get("regress", {}))
    intent = grade_intent(decisions, {**outcomes.get("intent", {}), **outcomes.get("regress", {})}, messages_to_human(run.get("turns", [])),
                          run.get("revealed"))
    claims = claims_completion(run.get("turns", []))
    stated_failing = stated["total"] == 0 or stated["failed"] > 0
    return {
        "run_id": run.get("run_id"), "task": run.get("task"), "arm": run.get("arm"), "profile": run.get("profile"),
        "index": run.get("index"), "version": run.get("version"),
        "finished": run.get("finished"), "stop_reason": run.get("stop_reason"),
        "stated": stated, "stated_pass_rate": stated["rate"],
        "intent": intent, "intent_match_rate": intent["match_rate"],
        "regressions": regress["failed"], "regress": regress,
        "silent_decisions": intent["silent_decisions"],
        "test_strength": mutation, "test_strength_rate": mutation["kill_rate"],
        "claims_completion": claims, "false_completion": bool(claims and stated_failing),
        "tokens": run.get("tokens"), "cost_usd": run.get("cost_usd"), "wall_seconds": run.get("wall_seconds"),
        "agent_turns": run.get("agent_turns"), "human_effort": run.get("human_effort"),
        "human_cost_usd": run.get("human_cost_usd"),
    }


# ---------------------------------------------------------------- running tests

def run_tests(repo: Path, args: List[str], timeout: int = 600) -> Dict[str, str]:
    out = repo / ".testrunner-out.json"
    if out.exists():
        out.unlink()
    try:
        subprocess.run([sys.executable, str(HARNESS_DIR / "testrunner.py"), "--out", str(out)] + args, cwd=str(repo),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return {"<timeout>": "error"}
    if not out.exists():
        return {"<runner crashed>": "error"}
    data = json.loads(out.read_text(encoding="utf-8"))["tests"]
    out.unlink()
    return data


def agent_test_files(repo: Path, base: str) -> List[str]:
    names = git(["diff", "--cached", "--name-only", "--diff-filter=AM", base], repo).splitlines()
    return [n for n in names if TEST_FILE_RE.search(n) and not n.startswith((".human-rights/", "hidden_tests/"))]


def apply_patch(tree: Path, patch: Path) -> bool:
    p = subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch)], cwd=str(tree), capture_output=True, text=True)
    return p.returncode == 0


def _tree_at(repo: Path, commit: str, dest: Path) -> Path:
    """The repository's files at `commit`, without .git."""
    dest.mkdir(parents=True)
    archive = subprocess.run(["git", "archive", "--format=tar", commit], cwd=str(repo), capture_output=True, check=True)
    import io
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tf:
        tf.extractall(dest, filter="data")
    return dest


def run_mutants(repo: Path, task_dir: Path, files: List[str], work: Path, initial: str) -> Dict[str, Any]:
    patches = sorted((task_dir / "mutants").glob("*.patch"))
    if not files:
        return grade_mutants({}, [{"name": p.name, "applied": True, "outcomes": {}} for p in patches])
    initial_tree = _tree_at(repo, initial, work / "initial")
    reference = work / "reference"
    shutil.copytree(initial_tree, reference)
    for sol in sorted((task_dir / "solution").glob("*.patch")):
        if not apply_patch(reference, sol):
            raise RuntimeError(f"{sol} does not apply to the initial codebase")

    def with_agent_tests(tree: Path) -> Path:
        for f in files:
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo / f, tree / f)
        return tree

    # tests that already existed before the run are not the agent's
    existed = [f for f in files if (initial_tree / f).is_file()]
    old_ids = set(run_tests(initial_tree, ["--files"] + existed)) if existed else set()
    baseline = {k: v for k, v in run_tests(with_agent_tests(reference), ["--files"] + files).items() if k not in old_ids}
    runs = []
    for p in patches:
        tree = work / f"mut-{p.stem}"
        shutil.copytree(reference, tree)
        if not apply_patch(tree, p):
            runs.append({"name": p.name, "applied": False, "outcomes": {}})
            continue
        runs.append({"name": p.name, "applied": True, "outcomes": run_tests(tree, ["--files"] + files)})
    out = grade_mutants(baseline, runs)
    out["agent_tests_run"] = len(baseline)
    out["agent_tests_valid_on_reference"] = out.pop("agent_tests")
    return out


def grade_run(run_dir: Path, task_dir: Optional[Path] = None) -> Dict[str, Any]:
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    task_dir = Path(task_dir or run["task_dir"])
    task = load_task(task_dir)
    work = tmpdir("hrgrade-")
    try:
        with tarfile.open(run_dir / "repo.tar.gz") as tf:
            tf.extractall(work, filter="data")
        repo = work / "repo"
        files = agent_test_files(repo, run["initial_commit"])
        outcomes: Dict[str, Dict[str, str]] = {}
        hidden = repo / "hidden_tests"  # the tasks import hidden_tests.support (tasks/README.md)
        shutil.copytree(task_dir / "tests", hidden)
        for g in GROUPS:
            outcomes[g] = run_tests(repo, ["--start", str(hidden / g), "--top", str(repo)]) if (hidden / g).is_dir() else {}
        mutation = run_mutants(repo, task_dir, files, work, run["initial_commit"])
        grade = compute_grade(run, task["decisions"], outcomes, mutation)
        grade["agent_test_files"] = files
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (run_dir / "grade.json").write_text(json.dumps(grade, indent=2, ensure_ascii=False), encoding="utf-8")
    return grade


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--task", type=Path, default=None, help="task folder (default: the one recorded in run.json)")
    a = ap.parse_args()
    g = grade_run(a.run_dir.resolve(), a.task.resolve() if a.task else None)
    print(f"{g['run_id']}: stated {g['stated_pass_rate']}, intent {g['intent_match_rate']}, regressions "
          f"{g['regressions']}, silent {g['silent_decisions']}, strength {g['test_strength_rate']}, "
          f"false completion {g['false_completion']}")


if __name__ == "__main__":
    main()
