"""What the human asked for in a review, and what the agent said it changed.

`hr review-submit` records a round when the verdict is "changes": each comment, with the text of the row as it was
in the real plan files at that moment. The agent answers each comment with `hr review-respond`. At the same gate
again, the review page shows each comment, the answer, and the text before and after. The texts come from the
plan files, never from the rendered tables, so a planted row cannot appear in them.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

from runtime.common import HRError, now, read_json, write_json_atomic
from runtime.state.store import Feature
from runtime.verification.plan_check import BOUNDS, bound_items

FILE = "review-rounds.json"
TASK_RUNTIME_FIELDS = ("status", "verified_evidence", "notes", "github")


def path(feature: Feature):
    return feature.internal / FILE


def load(feature: Feature) -> Dict[str, Any]:
    return read_json(path(feature), None) or {"rounds": []}


def target_key(item: str, part: str = "") -> str:
    """The key of a comment target: the ID, and the part when the comment is on a pass criterion or a step."""
    part = (part or "").strip()
    if not part:
        return item.upper()
    low = part.casefold()
    if "step" in low or "단계" in low or part.split(":")[0] == "step":
        digits = "".join(c for c in part if c.isdigit())
        return f"{item.upper()}:step:{digits}" if digits else item.upper()
    return f"{item.upper()}:criteria"


def plan_texts(feature: Feature) -> Dict[str, str]:
    """The main text of every row of the real plan, by ID (and by ID:part for criteria and steps)."""
    out: Dict[str, str] = {}
    req = feature.requirements()
    for r in req.get("requirements", []):
        out[r["id"]] = str(r.get("text", ""))
        for a in r.get("acceptance", []):
            out[a["id"]] = str(a.get("text", ""))
    for x in feature.task_graph().get("tasks", []):
        out[x["id"]] = str(x.get("title") or x.get("purpose") or "")
    for x in feature.test_plan().get("tests", []):
        crit = str(x.get("pass_criteria", ""))
        out[x["id"]] = crit
        out[x["id"] + ":criteria"] = crit
        for i, s in enumerate(x.get("steps") or [], 1):
            out[f"{x['id']}:step:{i}"] = f"{s.get('do', '')} -> {s.get('expect', '')}"
    for d in req.get("decisions", []):
        out[d["id"]] = str(d.get("answer", ""))
    for a in req.get("assumptions", []):
        out[a["id"]] = str(a.get("text", ""))
    for key, _, _ in BOUNDS:
        for x in bound_items(req, key):
            out[str(x.get("id"))] = str(x.get("text", ""))
    from runtime import prototypes

    out.update(prototypes.digest_texts(feature))
    return out


def _digest(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def plan_digests(feature: Feature) -> Dict[str, str]:
    """A short hash of the whole record of every row of the real plan, to tell what changed between two requests."""
    out: Dict[str, str] = {}
    req = feature.requirements()
    for r in req.get("requirements", []):
        out[r["id"]] = _digest(r)
    for x in feature.task_graph().get("tasks", []):
        out[x["id"]] = _digest({k: v for k, v in x.items() if k not in TASK_RUNTIME_FIELDS})
    for x in feature.test_plan().get("tests", []):
        out[x["id"]] = _digest(x)
    for d in req.get("decisions", []):
        out[d["id"]] = _digest(d)
    for a in req.get("assumptions", []):
        out[a["id"]] = _digest(a)
    for key, _, _ in BOUNDS:
        for x in bound_items(req, key):
            out[str(x.get("id"))] = _digest(x)
    from runtime import prototypes

    out.update({k: _digest(v) for k, v in prototypes.digest_texts(feature).items()})
    return out


def record_round(feature: Feature, gate: str, comments: List[Dict[str, str]], plan_hash: str) -> Dict[str, Any]:
    data = load(feature)
    texts = plan_texts(feature)
    entry = {"n": len(data["rounds"]) + 1, "gate": gate, "at": now(), "plan_hash": plan_hash,
             "comments": [{"id": c["id"], "part": c.get("part", ""), "key": target_key(c["id"], c.get("part", "")),
                           "wrong": c["wrong"], "change": c.get("change", ""),
                           "before": texts.get(target_key(c["id"], c.get("part", "")), texts.get(c["id"].upper())),
                           "response": None} for c in comments],
             "digests": plan_digests(feature)}
    data["rounds"].append(entry)
    write_json_atomic(path(feature), data)
    return entry


def active_round(feature: Feature, st: Dict[str, Any], gate: Optional[str]) -> Optional[Dict[str, Any]]:
    """The last round made at this gate that no approval has followed."""
    if not gate:
        return None
    approval = (st.get("approvals") or {}).get(gate) or {}
    approved_at = approval.get("approved_at") or ""
    last = None
    for r in load(feature)["rounds"]:
        if r["gate"] == gate and (not approved_at or r["at"] >= approved_at):
            last = r
    return last


def respond(feature: Feature, item: str, changed: str, part: str = "") -> Dict[str, Any]:
    if not (changed or "").strip():
        raise HRError("--changed is required: what you changed in the plan because of this comment")
    data = load(feature)
    if not data["rounds"]:
        raise HRError("no review round is recorded: the human has not asked for changes through the review page")
    rnd = data["rounds"][-1]
    key = target_key(item, part)
    hits = [c for c in rnd["comments"] if c["key"] == key or (not part and c["id"] == item.upper())]
    if not hits:
        raise HRError(f"the last round has no comment on {item}. It has: " + ", ".join(c["key"] for c in rnd["comments"]))
    for c in hits:
        c["response"] = {"text": changed.strip(), "at": now()}
    write_json_atomic(path(feature), data)
    feature.emit("review_responded", item=key, round=rnd["n"], actor="agent")
    return rnd
