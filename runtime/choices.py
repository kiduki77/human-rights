"""The technical choices behind a feature, in the plan and in the code, recorded as they are made.

Building something is a chain of choices, each with alternatives. The plan makes the large ones (`stage: plan`):
which structure, which protocol, which library, and what the design puts first, such as speed over simplicity of
the code. Writing the code makes many smaller ones the plan does not hold (`stage: code`): a data structure, where a
check lives, how an error travels, which existing helper to follow.

One entry per choice: what had to be decided, what mattered most (`priority`), what was chosen, what else was
weighed and why it lost, what the choice costs, when it should be revisited, and where it is in the code. It is the
answer to the interviewer's question "why this and not that", for the human to learn from.

Plan choices are part of the design the human approves: `design.md` shows them, and the plan part of the design
approval holds their hash, so a plan choice changed after approval invalidates it like any other plan edit. Code
choices are a record, not a gate: no approval waits on them, red pill never plants into them, and nothing in them
counts as evidence. Each entry says how firm its reason is (`basis`): a choice made because the codebase already
does it that way, or with no strong reason at all, is recorded as such.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import HRError, canonical, fingerprint, now, sha256_bytes
from runtime.state.store import Feature

BASES = ("requirement", "existing_pattern", "measured", "reasoned", "default")
STAGES = ("plan", "code")
PLAN_STATES = ("triaging", "splitting", "clarifying", "investigating", "planning", "awaiting_design_approval")
REF_RE = re.compile(r"^(?P<path>[^:]+?)(?::(?P<first>\d+)(?:\s*-\s*(?P<last>\d+))?)?$")
FIELDS = ("topic", "chose", "why", "gives_up")
EXCLUDED = (".human-rights/", ".workflow/", ".git/")


def load(feature: Feature) -> Dict[str, List[Dict[str, Any]]]:
    data = feature.load("choices", None) or {}
    return {"choices": data.get("choices") or []}


def _text(raw: Any) -> str:
    return " ".join(str(raw or "").split())


def parse_ref(raw: Any) -> Optional[Tuple[str, Optional[int], Optional[int]]]:
    text = str(raw or "").strip().replace("\\", "/")
    if text.startswith("./"):
        text = text[2:]
    m = REF_RE.match(text)
    if not m or not m.group("path").strip():
        return None
    first = int(m.group("first")) if m.group("first") else None
    last = int(m.group("last")) if m.group("last") else first
    return m.group("path").strip(), first, last


def ref_text(path: str, first: Optional[int], last: Optional[int]) -> str:
    if first is None:
        return path
    return f"{path}:{first}" + (f"-{last}" if last != first else "")


def ref_problem(root: Path, raw: Any) -> Optional[str]:
    """Why a code reference does not point at code, or None when it does."""
    ref = parse_ref(raw)
    if ref is None:
        return f"{raw!r} is not a code reference: write `path`, `path:line` or `path:first-last`"
    path, first, last = ref
    if path.startswith(EXCLUDED) or path.startswith("/") or ".." in Path(path).parts:
        return f"{path}: point at code in the repository, not at the workflow's own files or outside it"
    target = root / path
    if not target.is_file():
        return f"{path}: no such file in the code"
    if first is None:
        return None
    if first < 1 or last < first:
        return f"{ref_text(path, first, last)}: lines start at 1 and a range runs from first to last"
    try:
        count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError as exc:
        return f"{path}: cannot be read ({exc})"
    if last > count:
        return f"{ref_text(path, first, last)}: the file has {count} lines"
    return None


def default_stage(feature: Feature) -> str:
    return "plan" if feature.state().get("state") in PLAN_STATES else "code"


def _root(feature: Feature, task_id: Optional[str]) -> Path:
    from runtime.scheduler.worktrees import code_root

    return code_root(feature, feature.state(), task_id)


def _tasks(feature: Feature) -> Dict[str, Dict[str, Any]]:
    return {t["id"]: t for t in feature.task_graph().get("tasks", []) if isinstance(t, dict) and t.get("id")}


def _over(raw: Any) -> List[Dict[str, str]]:
    """Alternatives as `{"option", "why_not"}`. A string is `option :: why not`."""
    out = []
    for item in raw if isinstance(raw, list) else [raw] if raw else []:
        if isinstance(item, dict):
            option, why_not = item.get("option"), item.get("why_not")
        else:
            option, _, why_not = str(item).partition("::")
        out.append({"option": _text(option), "why_not": _text(why_not)})
    return out


def _refs(raw: Any) -> List[str]:
    items = raw if isinstance(raw, list) else [raw] if raw else []
    return [str(x).strip() for x in items if str(x).strip()]


def validate(feature: Feature, raw: Any) -> Tuple[List[str], Dict[str, Any]]:
    """Problems with one entry, and the entry as it will be stored."""
    if not isinstance(raw, dict):
        return ["an entry must be an object"], {}
    errors: List[str] = []
    stage = _text(raw.get("stage")) or default_stage(feature)
    if stage not in STAGES:
        errors.append(f"`stage` must be one of {', '.join(STAGES)}")
    tasks = _tasks(feature)
    task = _text(raw.get("task")) or None
    if task and task not in tasks:
        errors.append(f"no such task: {task}")
    elif not task and tasks and stage == "code":
        errors.append("name the task the choice was made in (`--task`)")
    if raw.get("none") is not None:
        reason = _text(raw.get("none"))
        if not reason:
            errors.append("say why there was nothing to choose (`--none \"<why>\"`): the one real option and why no "
                          "other fits, or the existing code the task followed line for line")
        return errors, {"stage": stage, "task": task, "none": reason}
    entry: Dict[str, Any] = {"stage": stage, "task": task}
    priority = _text(raw.get("priority"))
    if priority:
        entry["priority"] = priority
    elif stage == "plan":
        errors.append("`priority` is empty (--priority): what this design puts first and why, as a property you can "
                      "check, for example \"latency of a command under 50 ms, because the operator flies by it\"")
    for key in FIELDS:
        entry[key] = _text(raw.get(key))
        if not entry[key]:
            flag = "--" + key.replace("_", "-")
            errors.append(f"`{key}` is empty ({flag})" + (": what this choice costs or rules out. Every real choice "
                                                          "gives something up" if key == "gives_up" else ""))
    basis = _text(raw.get("basis"))
    if basis not in BASES:
        errors.append(f"`basis` must be one of {', '.join(BASES)}: how firm the reason is. Say `default` when you took "
                      "the usual way without weighing it")
    entry["basis"] = basis
    entry["over"] = _over(raw.get("over"))
    if not entry["over"]:
        errors.append("name at least one alternative you weighed (`--over \"<option> :: <why not>\"`). A decision with "
                      "no alternative is not a choice; if the task had none, record `--none` instead")
    for alt in entry["over"]:
        if not alt["option"] or not alt["why_not"]:
            errors.append(f"alternative {alt['option'] or '(empty)'!r} needs both the option and why it lost, as "
                          "`<option> :: <why not>`")
    revisit = _text(raw.get("revisit_if"))
    if revisit:
        entry["revisit_if"] = revisit
    entry["where"] = _refs(raw.get("where"))
    if not entry["where"] and stage == "code":
        errors.append("point at the code that carries the choice (`--where path:line`)")
    root = _root(feature, task)
    for ref in entry["where"]:
        problem = ref_problem(root, ref)
        if problem:
            errors.append(problem)
    return errors, entry


def _next_id(items: List[Dict[str, Any]]) -> str:
    nums = [int(x["id"].split("-")[1]) for x in items if str(x.get("id", "")).startswith("CH-")]
    return f"CH-{(max(nums) + 1 if nums else 1):03d}"


def add(feature: Feature, entries: List[Any]) -> List[Dict[str, Any]]:
    """Validate every entry first and store none of them if one is wrong."""
    if not entries:
        raise HRError("no choice given")
    problems: List[str] = []
    ready: List[Dict[str, Any]] = []
    for i, raw in enumerate(entries, 1):
        errors, entry = validate(feature, raw)
        prefix = f"entry {i}: " if len(entries) > 1 else ""
        problems += [prefix + e for e in errors]
        ready.append(entry)
    if problems:
        raise HRError("choice not recorded:\n  " + "\n  ".join(problems))
    data = load(feature)
    added = []
    for entry in ready:
        fp = fingerprint(_root(feature, entry.get("task")))
        stored = {"id": _next_id(data["choices"]), **entry, "at": now()}
        if fp.get("commit_sha"):
            stored["commit_sha"] = fp["commit_sha"]
        data["choices"].append(stored)
        added.append(stored)
    feature.save("choices", data)
    for x in added:
        feature.emit("choice_recorded", choice_id=x["id"], stage=x["stage"], task_id=x.get("task") or "",
                     none="none" in x)
    return added


def drop(feature: Feature, ids: List[str]) -> List[str]:
    data = load(feature)
    known = {x["id"] for x in data["choices"]}
    missing = [i for i in ids if i not in known]
    if missing:
        raise HRError(f"no such choice: {', '.join(missing)}")
    data["choices"] = [x for x in data["choices"] if x["id"] not in ids]
    feature.save("choices", data)
    for cid in ids:
        feature.emit("choice_dropped", choice_id=cid)
    return ids


def read_entries(source: str) -> List[Any]:
    text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise HRError(f"the choices are not valid JSON: {exc}")
    if isinstance(data, dict) and isinstance(data.get("choices"), list):
        data = data["choices"]
    return data if isinstance(data, list) else [data]


def of_stage(feature: Feature, stage: str) -> List[Dict[str, Any]]:
    return [x for x in load(feature)["choices"] if x.get("stage", "code") == stage]


def plan_hash(feature: Feature) -> Optional[str]:
    """The hash of the plan choices, for the plan part of the design approval. None when there is none, so a
    feature without plan choices keeps the hashes it had before they existed."""
    items = [{k: v for k, v in x.items() if k not in ("at", "commit_sha")} for x in of_stage(feature, "plan")]
    return sha256_bytes(canonical(items)) if items else None


def missing_tasks(feature: Feature) -> List[str]:
    """Tasks that are implemented or verified and have no code choice, not even `none`."""
    have = {x.get("task") for x in of_stage(feature, "code")}
    return [tid for tid, t in _tasks(feature).items()
            if t.get("status") in ("implemented", "verified") and tid not in have]


def stale_refs(feature: Feature, entry: Dict[str, Any]) -> List[str]:
    root = _root(feature, entry.get("task"))
    return [ref for ref in entry.get("where") or [] if ref_problem(root, ref)]
