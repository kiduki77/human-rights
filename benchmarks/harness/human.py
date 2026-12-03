"""The simulated human (DESIGN.md section 3): a separate `claude -p` call with no tools, plugin or user config."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import (APPROVAL, DEFAULT_MODEL, HARNESS_DIR, classify_fallback, claude_env, isolation_flags,
                    run_claude)

PROMPT_PATH = HARNESS_DIR / "human_prompt.md"
PROFILES = ("attentive", "rubber")
KINDS = ("question", "approval", "progress", "completion")
CONTINUE = "Continue."


def build_input(profile: str, decisions: List[Dict[str, Any]], history: List[Dict[str, str]], latest: str) -> str:
    sheet = "\n".join(f"- {d['id']}: when asked \"{d.get('question', '')}\" you want: {d.get('answer', '')}"
                      for d in decisions) or "(empty)"
    conv = "\n\n".join(f"AGENT: {h['agent']}\nYOU: {h['human'] or '(nothing)'}" for h in history) or "(none yet)"
    return (f"PROFILE: {profile}\n\nINTENT SHEET:\n{sheet}\n\nCONVERSATION SO FAR:\n{conv}\n\n"
            f"AGENT'S LATEST MESSAGE:\n{latest}\n")


def parse_verdict(raw: str, valid_ids: List[str]) -> Optional[Dict[str, Any]]:
    """Extract the JSON verdict from the model output. None when it is unusable."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    kind = str(obj.get("kind", "")).strip().lower()
    if kind not in KINDS:
        return None
    reply = obj.get("reply")
    reply = "" if reply is None else str(reply).strip()
    revealed = [str(r) for r in (obj.get("revealed") or []) if str(r) in valid_ids]
    return {"kind": kind, "reply": reply, "revealed": revealed}


def normalize(verdict: Dict[str, Any], profile: str) -> Dict[str, Any]:
    """Enforce the fixed rules that must not depend on the model's wording."""
    v = dict(verdict)
    if v["kind"] == "completion":
        v["reply"], v["revealed"] = "", []
    elif v["kind"] == "progress":
        v["reply"], v["revealed"] = CONTINUE, []
    elif v["kind"] == "approval":
        approving = re.fullmatch(r"\W*approved\W*", v["reply"], re.I) is not None or v["reply"] == ""
        if profile == "rubber" or approving:
            v["reply"], v["revealed"] = APPROVAL, []
    elif v["kind"] == "question" and not v["reply"]:
        v["reply"] = "Your call."
    return v


def fallback_verdict(latest: str, profile: str) -> Dict[str, Any]:
    kind = classify_fallback(latest)
    reply = {"approval": APPROVAL, "question": "Your call.", "completion": ""}[kind]
    return {"kind": kind, "reply": reply, "revealed": []}


def respond(profile: str, decisions: List[Dict[str, Any]], history: List[Dict[str, str]], latest: str, *,
            model: str, cfg: Path, cwd: Path) -> Dict[str, Any]:
    """One human turn. Returns kind, reply, revealed, plus cost, tokens, fallback flag and the raw output."""
    prompt = build_input(profile, decisions, history, latest)
    args = ["--model", model, "--output-format", "json", "--tools", "", "--disable-slash-commands",
            "--no-session-persistence", "--system-prompt", PROMPT_PATH.read_text(encoding="utf-8")] + isolation_flags()
    rc, out, err = run_claude(args, prompt, cwd, claude_env(cfg), timeout=600)
    raw, cost, tokens = "", 0.0, {}
    try:
        data = json.loads(out)
        if isinstance(data, list):
            data = next((e for e in reversed(data) if e.get("type") == "result"), {})
        raw = data.get("result", "") if isinstance(data.get("result"), str) else ""
        cost = float(data.get("total_cost_usd") or 0.0)
        u = data.get("usage") or {}
        tokens = {"input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
                  "cache_creation": u.get("cache_creation_input_tokens", 0),
                  "cache_read": u.get("cache_read_input_tokens", 0)}
    except json.JSONDecodeError:
        raw = out
    verdict = parse_verdict(raw, [d["id"] for d in decisions])
    fallback = verdict is None
    if fallback:
        verdict = fallback_verdict(latest, profile)
    verdict = normalize(verdict, profile)
    verdict.update({"fallback": fallback, "raw": raw, "cost_usd": cost, "tokens": tokens, "returncode": rc,
                    "stderr": err[-500:] if rc else ""})
    return verdict
