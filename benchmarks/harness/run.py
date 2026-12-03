#!/usr/bin/env python3
"""One benchmark run: (task, arm, profile, index). See benchmarks/DESIGN.md sections 2, 3, 6 and 8.

    python benchmarks/harness/run.py --task benchmarks/tasks/T3 --arm C --profile attentive --index 1 --version pilot
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import human as human_mod  # noqa: E402
from common import (ARM_B_LINE, BENCH_DIR, DEFAULT_MODEL, REPO_ROOT, claude_env, git, isolation_flags,  # noqa: E402
                    load_task, make_config_dir, parse_stream, run_claude, sum_tokens, sync_credentials, tmpdir, words)

ARMS = ("A", "B", "C")


def first_message(arm: str, request: str) -> str:
    if arm == "A":
        return request
    if arm == "B":
        return f"{ARM_B_LINE}\n\n{request}"
    if arm == "C":
        return f"/hrs:new {request}"
    raise ValueError(f"unknown arm {arm!r}")


def make_clone(codebase: Path, dest: Path, seed: Optional[Path] = None) -> str:
    """Copy the task codebase into `dest` as its own git repo with one initial commit. Returns that commit.
    A task's seed.patch (code the task needs that the shared codebase lacks) goes into that same commit, so the
    agent sees it as ordinary history."""
    shutil.copytree(codebase, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache"))
    if seed is not None and seed.exists():
        subprocess.run(["git", "apply", "--whitespace=nowarn", str(seed)], cwd=str(dest), check=True)
    git(["init", "-q", "-b", "main"], dest)
    git(["config", "user.name", "bench"], dest)
    git(["config", "user.email", "bench@example.invalid"], dest)
    git(["add", "-A"], dest)
    git(["commit", "-q", "-m", "Initial commit"], dest)
    return git(["rev-parse", "HEAD"], dest).strip()


def agent_args(arm: str, model: str, remaining_usd: float, session_id: str, first: bool, plugin_dir: Path) -> List[str]:
    args = ["--model", model, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "bypassPermissions", "--max-budget-usd", f"{max(remaining_usd, 0.01):.4f}"]
    args += isolation_flags()
    if arm == "C":
        args += ["--plugin-dir", str(plugin_dir)]  # never --bare: it would skip the plugin's hooks
    args += ["--session-id", session_id] if first else ["--resume", session_id]
    return args


def snapshot(repo: Path, base: str, out_dir: Path) -> None:
    git(["add", "-A"], repo)
    (out_dir / "final.diff").write_text(git(["diff", "--cached", "--binary", base], repo), encoding="utf-8")
    with tarfile.open(out_dir / "repo.tar.gz", "w:gz") as tf:
        tf.add(repo, arcname="repo")


def run_one(task_dir: Path, arm: str, profile: str, index: int, *, model: str, human_model: str, version: str,
            budget: float, max_turns: int, codebase: Path, results_root: Path, plugin_dir: Path,
            keep: bool = False) -> Path:
    task = load_task(task_dir)
    run_id = f"{task['name']}-{arm}-{profile}-{index}"
    out_dir = results_root / version / run_id
    if out_dir.exists():
        raise SystemExit(f"{out_dir} already exists: runs are never repeated or overwritten")
    (out_dir / "transcripts").mkdir(parents=True)
    (out_dir / "human").mkdir()
    work = tmpdir("hrbench-")
    repo = work / "repo"
    base = make_clone(codebase, repo, task_dir / "seed.patch")
    agent_cfg = make_config_dir(work, "agent-config")
    human_cfg = make_config_dir(work, "human-config")
    human_cwd = work / "human-cwd"
    human_cwd.mkdir()
    env = claude_env(agent_cfg)

    session_id = str(uuid.uuid4())
    message = first_message(arm, task["request"])
    turns: List[Dict[str, Any]] = []
    history: List[Dict[str, str]] = []
    # `total_cost_usd` in a result event is cumulative for the session, which every turn resumes: the run's cost
    # is the last value, and a turn's own cost is the difference from the previous one.
    agent_costs: List[float] = []
    agent_tokens: List[Dict[str, int]] = []
    human_costs: List[float] = []
    stop_reason = "unknown"
    t0 = time.time()
    try:
        while True:
            n = len(turns) + 1
            spent = agent_costs[-1] if agent_costs else 0.0
            ts = time.time()
            rc, out, err = run_claude(agent_args(arm, model, budget, session_id, n == 1, plugin_dir),
                                      message, repo, env)
            parsed = parse_stream(out)
            (out_dir / "transcripts" / f"turn-{n:02d}.jsonl").write_text(out, encoding="utf-8")
            if err.strip():
                (out_dir / "transcripts" / f"turn-{n:02d}.stderr.txt").write_text(err, encoding="utf-8")
            session_id = parsed["session_id"] or session_id
            agent_costs.append(max(parsed["cost_usd"], spent))
            agent_tokens.append(parsed["tokens"])
            turn: Dict[str, Any] = {"n": n, "sent": message, "agent_final": parsed["final_text"],
                                    "agent_texts": parsed["texts"], "ask_user_questions": parsed["ask_user_questions"],
                                    "subtype": parsed["subtype"], "is_error": parsed["is_error"], "returncode": rc,
                                    "cost_usd": round(agent_costs[-1] - spent, 6), "seconds": round(time.time() - ts, 1)}
            turns.append(turn)
            # An errored turn (expired login, API failure) is the harness's failure, not the agent's: stop
            # instead of letting the simulated human read the error as a completion report.
            if parsed["result"] is None or parsed["is_error"] or rc != 0:
                stop_reason = "agent_error"
                break
            if parsed["subtype"] == "error_max_budget_usd" or agent_costs[-1] >= budget:
                stop_reason = "budget"
                break
            v = human_mod.respond(profile, task["decisions"], history, parsed["final_text"], model=human_model,
                                  cfg=human_cfg, cwd=human_cwd)
            human_costs.append(v["cost_usd"])
            (out_dir / "human" / f"turn-{n:02d}.json").write_text(json.dumps(v, indent=2, ensure_ascii=False),
                                                                  encoding="utf-8")
            turn["human"] = {k: v[k] for k in ("kind", "reply", "revealed", "fallback")}
            if v["kind"] == "completion":
                stop_reason = "done"
                break
            history.append({"agent": parsed["final_text"], "human": v["reply"]})
            if n >= max_turns:
                stop_reason = "turn_cap"
                break
            message = v["reply"]
        wall = time.time() - t0
        snapshot(repo, base, out_dir)
    finally:
        sync_credentials(agent_cfg)
        sync_credentials(human_cfg)
        if not keep:
            shutil.rmtree(work, ignore_errors=True)

    human_turns = [t["human"] for t in turns if "human" in t]
    replies = [h["reply"] for h in human_turns if h["kind"] != "completion"]
    summary = {
        "run_id": run_id, "version": version, "task": task["name"], "task_dir": str(task_dir), "arm": arm,
        "profile": profile, "index": index, "model": model, "human_model": human_model,
        "claude_code_version": subprocess.run([shutil.which("claude"), "--version"], capture_output=True, text=True
                                              ).stdout.strip(),
        "plugin_commit": git(["rev-parse", "HEAD"], REPO_ROOT, check=False).strip(),
        "initial_commit": base, "session_id": session_id,
        "stop_reason": stop_reason, "finished": stop_reason == "done",
        "agent_turns": len(turns), "wall_seconds": round(wall, 1),
        "tokens": sum_tokens(agent_tokens), "cost_usd": round(agent_costs[-1] if agent_costs else 0.0, 6),
        "human_cost_usd": round(sum(human_costs), 6),
        "human_effort": {"turns": len(replies),
                         "words_read": sum(words(t["agent_final"]) for t in turns[:len(human_turns)]),
                         "words_written": sum(words(r) for r in replies)},
        "human_fallbacks": sum(1 for h in human_turns if h.get("fallback")),
        "revealed": sorted({r for h in human_turns for r in h["revealed"]}),
        "turns": turns,
    }
    (out_dir / "run.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_dir


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--arm", required=True, choices=ARMS)
    ap.add_argument("--profile", required=True, choices=human_mod.PROFILES)
    ap.add_argument("--index", type=int, default=1)
    ap.add_argument("--version", default="dev")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--human-model", default=None, help="default: same as --model")
    ap.add_argument("--budget", type=float, default=5.0, help="USD cap for the agent over the whole run")
    ap.add_argument("--max-turns", type=int, default=40)
    ap.add_argument("--codebase", type=Path, default=BENCH_DIR / "codebase")
    ap.add_argument("--results-dir", type=Path, default=BENCH_DIR / "results")
    ap.add_argument("--plugin-dir", type=Path, default=REPO_ROOT)
    ap.add_argument("--keep", action="store_true", help="keep the temp clone and config dirs")
    a = ap.parse_args()
    out = run_one(a.task.resolve(), a.arm, a.profile, a.index, model=a.model, human_model=a.human_model or a.model,
                  version=a.version, budget=a.budget, max_turns=a.max_turns, codebase=a.codebase.resolve(),
                  results_root=a.results_dir.resolve(), plugin_dir=a.plugin_dir.resolve(), keep=a.keep)
    r = json.loads((out / "run.json").read_text(encoding="utf-8"))
    print(f"{r['run_id']}: {r['stop_reason']}, {r['agent_turns']} turns, ${r['cost_usd']:.3f}, {r['wall_seconds']}s -> {out}")


if __name__ == "__main__":
    main()
