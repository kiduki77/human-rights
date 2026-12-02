#!/usr/bin/env python3
"""DESIGN.md section 9 item 1: does the plugin's UserPromptSubmit hook fire in `claude -p` with --plugin-dir?

Runs a minimal arm-C session in a temp repo (two turns, cheapest model) and prints what the plugin captured.
    python benchmarks/harness/smoke_hooks.py [--model claude-haiku-5-5]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import REPO_ROOT, claude_env, make_config_dir, parse_stream, run_claude, sync_credentials, tmpdir  # noqa: E402
from run import agent_args, git  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--budget", type=float, default=0.5)
    ap.add_argument("--no-init", action="store_true", help="do not run `hr init` before the session")
    a = ap.parse_args()
    work = tmpdir("hrsmoke-")
    repo = work / "repo"
    repo.mkdir()
    (repo / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    git(["init", "-q", "-b", "main"], repo)
    git(["config", "user.name", "bench"], repo)
    git(["config", "user.email", "bench@example.invalid"], repo)
    git(["add", "-A"], repo)
    git(["commit", "-q", "-m", "Initial commit"], repo)
    if not a.no_init:
        subprocess.run([sys.executable, str(REPO_ROOT / "runtime" / "hr.py"), "init", "--language", "en"], cwd=repo,
                       capture_output=True, text=True, encoding="utf-8")
    cfg = make_config_dir(work)
    env = claude_env(cfg)
    sid = str(uuid.uuid4())
    spent = 0.0
    for i, msg in enumerate(["/hrs:new Change the greeting in hello.py from 'hi' to 'hello'.", "Approved."]):
        rc, out, err = run_claude(agent_args("C", a.model, a.budget - spent, sid, i == 0, REPO_ROOT), msg, repo, env)
        p = parse_stream(out)
        spent += p["cost_usd"]
        init = p["init"]
        print(f"--- turn {i + 1}: rc={rc} subtype={p['subtype']} cost=${p['cost_usd']:.4f} tools={p['tool_names'][:12]}")
        if i == 0:
            print("plugins loaded:", [x.get("name") for x in init.get("plugins", [])])
            print("hrs slash commands:", [c for c in init.get("slash_commands", []) if "hrs" in c])
            print("mcp_servers:", init.get("mcp_servers"), "permissionMode:", init.get("permissionMode"))
        print("final:", p["final_text"][:400].replace("\n", " | "))
    f = repo / ".human-rights" / ".local" / "prompts.jsonl"
    print("prompts.jsonl exists:", f.exists())
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            print("  captured:", json.dumps({"session_id": e.get("session_id"), "text": e["text"][:80]}))
    print(f"total spend ${spent:.4f}; workdir {work}")
    sync_credentials(cfg)
    if "--keep" not in sys.argv:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
