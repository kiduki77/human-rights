from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from runtime.common import GateError, HRError, canonical, now, sha256_bytes, write_text_atomic
from runtime.routing import floor
from runtime.routing.router import MODES
from runtime.state.store import Feature, Workspace

Policy = Dict[str, Any]

FILENAME = "policy.yaml"
SEAL = "policy.seal"
ACCEPT = ("The owner checks the file and runs `hr policy accept` (a human decision: `--quote` in chat, or `--by` at "
          "a terminal)")
HEADER = (
    "# The change boundary: what an agent may not do on its own, whatever level it chose.\n"
    "# Changed only by the owner (by hand or `hr policy set|add|remove --quote`).\n"
)
LEVEL_SECTIONS = ("paths", "triggers")
SECTIONS = LEVEL_SECTIONS + ("deny_paths", "limits")
LIMIT_KEYS = ("max_files", "max_code_lines", "max_deleted_test_files", "allow_new_dependencies")


def path(ws: Workspace):
    return ws.wf / FILENAME


def check_pattern(pattern: str) -> str:
    pattern = floor.check_pattern(pattern)
    if "," in pattern:
        raise HRError(f"policy pattern {pattern!r}: no commas (use one rule per glob)")
    return pattern


def _limit(p, key: str, value: Any) -> Any:
    if key == "allow_new_dependencies":
        if not isinstance(value, bool):
            raise HRError(f"{p}: limits.{key} must be true or false, not {value!r}")
    elif isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise HRError(f"{p}: limits.{key} must be a whole number of 0 or more, not {value!r}")
    return value


def normalize(data: Any, p: Any = FILENAME) -> Policy:
    if not isinstance(data, dict):
        raise HRError(f"{p}: expected a mapping with the sections {', '.join(SECTIONS)}")
    unknown = [k for k in data if k not in SECTIONS]
    if unknown:
        raise HRError(f"{p}: unknown section {unknown[0]!r} (a misspelled rule would silently not apply; "
                      f"sections: {', '.join(SECTIONS)})")
    out: Policy = {}
    for name in LEVEL_SECTIONS:
        rules = data.get(name) or {}
        if not isinstance(rules, dict):
            raise HRError(f"{p}: {name} must map a glob to a level (L0..L3)")
        for key, level in rules.items():
            if not isinstance(key, str) or level not in MODES:
                raise HRError(f"{p}: {name}: {key!r}: the level must be one of {', '.join(MODES)}, not {level!r}")
        if rules:
            out[name] = dict(rules)
    deny = data.get("deny_paths") or []
    if isinstance(deny, str) or not isinstance(deny, list) or not all(isinstance(x, str) and x for x in deny):
        raise HRError(f"{p}: deny_paths must be a list of globs")
    if deny:
        out["deny_paths"] = sorted(set(deny))
    limits = data.get("limits") or {}
    if not isinstance(limits, dict):
        raise HRError(f"{p}: limits must map a name to a value ({', '.join(LIMIT_KEYS)})")
    for key in limits:
        if key not in LIMIT_KEYS:
            raise HRError(f"{p}: unknown limit {key!r} (limits: {', '.join(LIMIT_KEYS)})")
    if limits:
        out["limits"] = {k: _limit(p, k, limits[k]) for k in LIMIT_KEYS if k in limits}
    return out


def load(ws: Workspace) -> Policy:
    p = path(ws)
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8")
    try:
        import yaml

        data = yaml.safe_load(text) or {}
    except ImportError:
        from runtime.config import parse_simple_yaml

        try:
            data = parse_simple_yaml(text)
        except ValueError as exc:
            raise HRError(f"{p}: not valid YAML ({exc})")
    except Exception as exc:
        raise HRError(f"{p}: not valid YAML ({exc})")
    return normalize(data, p)


def _scalar(v: Any) -> str:
    return "true" if v is True else "false" if v is False else str(v)


def save(ws: Workspace, policy: Policy) -> None:
    lines: List[str] = []
    for name in LEVEL_SECTIONS:
        if policy.get(name):
            lines.append(f"{name}:")
            lines += [f'  "{check_pattern(k)}": {policy[name][k]}' for k in sorted(policy[name])]
    if policy.get("deny_paths"):
        lines.append("deny_paths: [" + ", ".join(f'"{check_pattern(x)}"' for x in sorted(policy["deny_paths"])) + "]")
    if policy.get("limits"):
        lines.append("limits:")
        lines += [f"  {k}: {_scalar(policy['limits'][k])}" for k in LIMIT_KEYS if k in policy["limits"]]
    write_text_atomic(path(ws), HEADER + "\n".join(lines) + ("\n" if lines else ""))


def seal_path(ws: Workspace):
    return ws.wf / SEAL


def policy_hash(policy: Policy) -> str:
    return sha256_bytes(canonical(policy))


def read_seal(ws: Workspace) -> Optional[Dict[str, Any]]:
    p = seal_path(ws)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def seal(ws: Workspace, policy: Policy, who: Dict[str, Any]) -> Dict[str, Any]:
    record = {"rules_sha256": policy_hash(policy), "at": now(),
              **{k: who[k] for k in ("by", "via", "quote", "prompt_sha256") if k in who}}
    write_text_atomic(seal_path(ws), json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    return record


def _in_history(ws: Workspace) -> bool:
    from runtime.common import git

    rel = seal_path(ws).relative_to(ws.root).as_posix()
    return bool(git(ws.root, "log", "-1", "--format=%H", "--", rel))


def problem(ws: Workspace, st: Optional[Dict[str, Any]] = None, history: bool = False) -> Optional[str]:
    """Why the policy file cannot be trusted right now, or None. Mirrors `floor.problem`."""
    policy = load(ws)
    sealed = read_seal(ws)
    if sealed is None:
        if policy:
            return f"[policy] {FILENAME} holds rules that no owner decision recorded. {ACCEPT}"
        known = bool(((st or {}).get("routing") or {}).get("policy_seal")) or (history and _in_history(ws))
        if known:
            return (f"[policy] the policy and its record ({SEAL}) are gone, and there was a policy before. "
                    f"{ACCEPT}, or restores both files")
        return None
    if sealed.get("rules_sha256") != policy_hash(policy):
        gone = "" if path(ws).exists() else " (the file is missing)"
        since = f" by {sealed['by']} at {sealed['at']}" if sealed.get("by") and sealed.get("at") else ""
        return (f"[policy] {FILENAME} is not what the owner last decided{since}{gone}. Nothing recorded this "
                f"change. {ACCEPT}")
    return None


def hits(ws: Workspace, st: Dict[str, Any], declared: List[str]) -> List[Dict[str, Any]]:
    """Every rule that raises the mode: floor.yaml, policy `paths`, and policy `triggers`, strictest per glob."""
    seen = floor.touched(ws, st, declared)
    policy = load(ws)
    found = floor.hits(floor.load(ws), seen)
    found += [dict(h, source="policy") for h in floor.hits(policy.get("paths") or {}, seen)]
    found += [dict(h, source="trigger") for h in floor.hits(policy.get("triggers") or {}, seen)]
    best: Dict[str, Dict[str, Any]] = {}
    for h in found:
        if h["pattern"] not in best or MODES.index(h["level"]) > MODES.index(best[h["pattern"]]["level"]):
            best[h["pattern"]] = h
    return [best[k] for k in sorted(best)]


def overrides(st: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(st.get("policy_overrides") or [])


def _covered(globs: List[str], paths: List[str]) -> set:
    return {p for h in floor.hits({g: "L3" for g in globs}, paths) for p in h["paths"]}


def _numbers(feature: Feature) -> Optional[Dict[str, Any]]:
    from runtime import size

    data = size.totals(feature)
    if data is None:
        return None
    code, tests, deps = data["total"]["code"], data["total"]["tests"], data["dependencies"]
    files = sum(row[k] for row in (code, tests) for k in ("added", "changed", "deleted"))
    return {"max_files": files, "max_code_lines": code["plus"] + code["minus"],
            "max_deleted_test_files": tests["deleted"],
            "new_dependencies": [d["name"] for d in deps["added"]], "unread": list(deps["unread"])}


def _shown(items: List[str], n: int = 5) -> str:
    return ", ".join(items[:n]) + (f", ... ({len(items)} in all)" if len(items) > n else "")


def boundary_problems(feature: Feature, st: Dict[str, Any]) -> List[str]:
    """The boundary check: a tampered policy, a forbidden path, or a number over its limit. Empty when none."""
    ws = feature.ws
    tampered = problem(ws, st)
    if tampered:
        return [tampered]
    policy = load(ws)
    out: List[str] = []
    deny = policy.get("deny_paths") or []
    if deny:
        declared = (st.get("routing") or {}).get("declared_paths") or []
        seen = floor.touched(ws, st, declared)
        free = _covered([o["pattern"] for o in overrides(st)], seen)
        for h in floor.hits({g: "L3" for g in deny}, seen):
            left = sorted(set(h["paths"]) - free)
            if left:
                out.append(f"[policy] deny_paths `{h['pattern']}`: no agent edits these without a human override: "
                           f"{_shown(left)}. The human allows it for this feature only, in chat, with "
                           f"`hr policy override \"{h['pattern']}\" --quote`")
    limits = policy.get("limits") or {}
    if limits:
        got = _numbers(feature)
        if got is None:
            out.append("[policy] limits are set but the change cannot be measured (no git history or no start "
                       "commit for this feature)")
        else:
            for key, what in (("max_files", "changed files (code and tests)"),
                              ("max_code_lines", "changed code lines (added plus removed)"),
                              ("max_deleted_test_files", "deleted test files")):
                if key in limits and got[key] > limits[key]:
                    out.append(f"[policy] {key}: this change has {got[key]} {what}, the limit is {limits[key]}")
            if limits.get("allow_new_dependencies") is False and (got["new_dependencies"] or got["unread"]):
                names = _shown(got["new_dependencies"]) if got["new_dependencies"] else ""
                unread = (f" (could not read: {_shown(got['unread'])}, so none can be ruled out)"
                          if got["unread"] else "")
                out.append(f"[policy] allow_new_dependencies is false: this change adds {names or 'a dependency'}{unread}")
    if out:
        out.append("[policy] stop and show this to the human: split the work, or the owner changes the boundary "
                   "(`hr policy`). You cannot change policy.yaml")
    return out


def enforce(feature: Feature, st: Dict[str, Any]) -> None:
    problems = boundary_problems(feature, st)
    if problems:
        raise GateError("blocked by the change boundary:\n  - " + "\n  - ".join(problems))
