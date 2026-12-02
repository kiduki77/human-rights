"""Shared helpers for the benchmark harness: Claude CLI calls, stream-json parsing, YAML subset, isolation."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HARNESS_DIR = Path(__file__).resolve().parent
BENCH_DIR = HARNESS_DIR.parent
REPO_ROOT = BENCH_DIR.parent
DEFAULT_MODEL = "claude-sonnet-5-5"
ARM_B_LINE = "Propose a plan and wait for my approval before changing code."
APPROVAL = "Approved."


def find_claude() -> str:
    path = shutil.which("claude")
    if not path:
        raise SystemExit("`claude` is not on PATH")
    return path


# ---------------------------------------------------------------- isolation

def _creds_path() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / ".credentials.json"


def _expires(path: Path) -> int:
    try:
        return int(json.loads(path.read_text(encoding="utf-8"))["claudeAiOauth"]["expiresAt"])
    except Exception:
        return 0


def make_config_dir(parent: Path, name: str = "claude-config") -> Path:
    """A fresh, empty Claude Code config dir. Only authentication is carried over.

    No settings.json, CLAUDE.md, rules, memory, plugins or history exist in it, so nothing from the user's own
    setup reaches the agent. With ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN set, nothing is copied at all;
    otherwise the OAuth credentials file is copied (see sync_credentials for token rotation).
    """
    cfg = parent / name
    cfg.mkdir(parents=True, exist_ok=True)
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")):
        src = _creds_path()
        if src.exists():
            shutil.copy2(src, cfg / ".credentials.json")
    return cfg


def sync_credentials(cfg: Path) -> None:
    """A refresh inside the temp dir can rotate the refresh token. Hand a newer token file back to the origin."""
    mine, origin = cfg / ".credentials.json", _creds_path()
    if mine.exists() and origin.exists() and _expires(mine) > _expires(origin):
        shutil.copy2(mine, origin)


def claude_env(cfg: Path) -> Dict[str, str]:
    env = dict(os.environ)
    env["CLAUDE_CONFIG_DIR"] = str(cfg)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.pop("CLAUDECODE", None)
    return env


EMPTY_MCP = json.dumps({"mcpServers": {}})


def isolation_flags() -> List[str]:
    # project+local settings come from the clone only; user settings are excluded. No MCP servers (this also drops
    # the account-level claude.ai connectors).
    return ["--setting-sources", "project,local", "--strict-mcp-config", "--mcp-config", EMPTY_MCP]


def run_claude(args: List[str], prompt: str, cwd: Path, env: Dict[str, str], timeout: int = 3600) -> Tuple[int, str, str]:
    cmd = [find_claude(), "-p"] + args
    p = subprocess.run(cmd, input=prompt, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return p.returncode, p.stdout or "", p.stderr or ""


# ---------------------------------------------------------------- stream-json

def parse_stream(stdout: str) -> Dict[str, Any]:
    """Reduce one `--output-format stream-json` invocation to what the harness needs. Tolerates junk lines."""
    events: List[Dict[str, Any]] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    texts: List[str] = []
    questions: List[str] = []
    tools: List[str] = []
    init: Dict[str, Any] = {}
    result: Optional[Dict[str, Any]] = None
    for ev in events:
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init" and not init:
            init = ev
        elif t == "assistant":
            for block in (ev.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    texts.append(block["text"])
                elif block.get("type") == "tool_use":
                    tools.append(block.get("name", ""))
                    if block.get("name") == "AskUserQuestion":
                        questions.append(json.dumps(block.get("input"), ensure_ascii=False))
        elif t == "result":
            result = ev
    final = ""
    if result and isinstance(result.get("result"), str) and result["result"].strip():
        final = result["result"]
    elif texts:
        final = texts[-1]
    usage = (result or {}).get("usage") or {}
    return {
        "events": events,
        "session_id": (result or {}).get("session_id") or init.get("session_id"),
        "final_text": final,
        "texts": texts,
        "ask_user_questions": questions,
        "tool_names": tools,
        "init": init,
        "result": result,
        "is_error": bool((result or {}).get("is_error")) or result is None,
        "subtype": (result or {}).get("subtype"),
        "cost_usd": float((result or {}).get("total_cost_usd") or 0.0),
        "tokens": {
            "input": int(usage.get("input_tokens") or 0),
            "output": int(usage.get("output_tokens") or 0),
            "cache_creation": int(usage.get("cache_creation_input_tokens") or 0),
            "cache_read": int(usage.get("cache_read_input_tokens") or 0),
        },
        "num_turns": (result or {}).get("num_turns"),
    }


def sum_tokens(items: List[Dict[str, int]]) -> Dict[str, int]:
    keys = ("input", "output", "cache_creation", "cache_read")
    return {k: sum(int(i.get(k, 0)) for i in items) for k in keys}


# ---------------------------------------------------------------- question / approval / completion fallback

APPROVAL_RE = re.compile(r"\b(approve|approval|sign[- ]off|go ahead|ok to proceed|okay to proceed|proceed\?|"
                         r"shall i (proceed|continue|implement)|ready (for|to) (review|implement))\b", re.I)


def classify_fallback(text: str) -> str:
    """Used only when the simulated human's own verdict cannot be parsed: question, approval or completion."""
    tail = (text or "").strip()[-600:]
    if not tail:
        return "completion"
    last_para = tail.split("\n\n")[-1]
    asks = "?" in last_para or "?" in tail[-200:]
    if asks and APPROVAL_RE.search(tail):
        return "approval"
    if APPROVAL_RE.search(last_para) and re.search(r"\b(please|reply|confirm|waiting|await)", last_para, re.I):
        return "approval"
    if asks:
        return "question"
    return "completion"


# ---------------------------------------------------------------- YAML subset

def load_yaml(path: Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except ImportError:
        return parse_yaml_subset(text)


def _scalar(s: str) -> Any:
    s = s.strip()
    if not s:
        return None
    if len(s) >= 2 and s[0] in "\"'" and s[-1] == s[0]:
        inner = s[1:-1]
        if s[0] == '"':
            try:
                return json.loads(s)
            except json.JSONDecodeError:
                return inner
        return inner.replace("''", "'")
    if s[0] == "[" and s[-1] == "]":
        return [_scalar(p) for p in _split_flow(s[1:-1])]
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _split_flow(s: str) -> List[str]:
    parts, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


def _strip_comment(line: str) -> str:
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


_KEY_RE = re.compile(r"""([^:"'\[\]]+|"[^"]*"|'[^']*'):(?:\s+(.*))?$""")


def parse_yaml_subset(text: str) -> Any:
    """Maps, block lists, flow lists, quoted/plain scalars, `|` and `>` block scalars, comments.

    Enough for intent.yaml. PyYAML is used instead when it is installed.
    """
    raw = text.splitlines()
    lines: List[Tuple[int, str, int]] = []  # indent, content, raw index
    for i, l in enumerate(raw):
        c = _strip_comment(l)
        if c.strip() and c.strip() != "---":
            lines.append((len(c) - len(c.lstrip(" ")), c.strip(), i))
    pos = [0]

    def block_scalar(parent_indent: int, style: str) -> str:
        start = lines[pos[0] - 1][2] + 1
        out: List[str] = []
        j = start
        base = None
        while j < len(raw):
            l = raw[j]
            if l.strip() == "":
                out.append("")
                j += 1
                continue
            ind = len(l) - len(l.lstrip(" "))
            if ind <= parent_indent:
                break
            base = ind if base is None else base
            out.append(l[base:])
            j += 1
        while pos[0] < len(lines) and lines[pos[0]][2] < j:
            pos[0] += 1
        while out and out[-1] == "":
            out.pop()
        return ("\n".join(out) if style.startswith("|") else " ".join(x for x in out if x)).strip()

    def parse_block() -> Any:
        if pos[0] >= len(lines):
            return None
        ind, content, _ = lines[pos[0]]
        if content.startswith("- ") or content == "-":
            return parse_list(ind)
        return parse_map(ind)

    def parse_value(rest: str, indent: int) -> Any:
        if rest in ("|", ">", "|-", ">-", "|+", ">+"):
            return block_scalar(indent, rest)
        if rest == "":
            if pos[0] < len(lines) and (lines[pos[0]][0] > indent or
                                        (lines[pos[0]][0] == indent and lines[pos[0]][1].startswith("- "))):
                return parse_block()
            return None
        return _scalar(rest)

    def parse_map(indent: int, first: Optional[str] = None) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        pending = first
        while True:
            if pending is not None:
                content = pending
                pending = None
            else:
                if pos[0] >= len(lines) or lines[pos[0]][0] != indent or lines[pos[0]][1].startswith("- "):
                    break
                content = lines[pos[0]][1]
                pos[0] += 1
            m = _KEY_RE.match(content)
            if not m:
                raise ValueError(f"cannot parse YAML line: {content!r}")
            out[str(_scalar(m.group(1)))] = parse_value((m.group(2) or "").strip(), indent)
        return out

    def parse_list(indent: int) -> List[Any]:
        out: List[Any] = []
        while pos[0] < len(lines) and lines[pos[0]][0] == indent and (lines[pos[0]][1].startswith("- ")
                                                                      or lines[pos[0]][1] == "-"):
            content = lines[pos[0]][1][1:].strip()
            item_indent = indent + (len(lines[pos[0]][1]) - len(lines[pos[0]][1][1:].lstrip()))
            pos[0] += 1
            if content == "":
                out.append(parse_block())
            elif _KEY_RE.match(content) and not content.startswith(("[", '"', "'")) or \
                    re.match(r"""("[^"]*"|'[^']*'):(\s|$)""", content):
                out.append(parse_map(item_indent, first=content))
            else:
                out.append(_scalar(content))
        return out

    return parse_block() if lines else None


# ---------------------------------------------------------------- task files

def load_task(task_dir: Path) -> Dict[str, Any]:
    task_dir = Path(task_dir)
    request = (task_dir / "request.md").read_text(encoding="utf-8").strip()
    intent = load_yaml(task_dir / "intent.yaml") or {}
    decisions = intent.get("decisions") if isinstance(intent, dict) else intent
    decisions = decisions or []
    for d in decisions:
        d["id"] = str(d.get("id"))
        d["keywords"] = [str(k) for k in (d.get("keywords") or [])]
        t = d.get("tests") or []
        d["tests"] = [t] if isinstance(t, str) else [str(x) for x in t]
    return {"name": task_dir.name, "dir": str(task_dir), "request": request, "decisions": decisions}


def words(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def git(args: List[str], cwd: Path, check: bool = True) -> str:
    p = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false"] + args, cwd=str(cwd),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def tmpdir(prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))
