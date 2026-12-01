from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from runtime.common import GateError, HRError, now
from runtime.state.store import Feature, Workspace

GATES = ("design", "final")
DEFAULT_HOURS = 24.0
MIN_REASON = 10
BEFORE_GATES = ("triaging", "clarifying", "investigating", "planning")
REVIEW_STATES = ("executing", "verifying_tasks", "integrating", "ready_to_merge", "rework_required")
GATE_TARGETS = ("awaiting_design_approval", "awaiting_final_approval")
DOCUMENT_TARGETS = ("executing", "ready_to_merge")
DROPPED = ("cancelled", "failed")
FMT = "%Y-%m-%dT%H:%M:%SZ"


def review_hours(ws: Workspace) -> float:
    raw = (ws.config().get("hotfix") or {}).get("review_within_hours", DEFAULT_HOURS)
    try:
        hours = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_HOURS
    return hours if hours > 0 else DEFAULT_HOURS


def _at(ts: str) -> datetime.datetime:
    return datetime.datetime.strptime(ts, FMT)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)


def is_open(st: Dict[str, Any]) -> bool:
    h = st.get("hotfix")
    return bool(h) and not h.get("reviewed_at") and st.get("state") not in DROPPED


def is_overdue(st: Dict[str, Any]) -> bool:
    h = st.get("hotfix") or {}
    return is_open(st) and bool(h.get("due_at")) and _utcnow() > _at(h["due_at"])


def status_of(st: Dict[str, Any]) -> Optional[str]:
    h = st.get("hotfix")
    if not h:
        return None
    if h.get("reviewed_at"):
        return "reviewed"
    if st.get("state") in DROPPED:
        return "dropped"
    return "overdue" if is_overdue(st) else "unreviewed"


def pending_gates(feature: Feature, st: Dict[str, Any]) -> List[str]:
    from runtime.approvals.gates import design_status, final_status

    out = []
    if st["required_gates"].get("design") and not design_status(feature, st)["valid"]:
        out.append("design")
    if st["required_gates"].get("final") and not final_status(feature, st)["valid"]:
        out.append("final")
    return out


def refusal(target: str) -> str:
    if target == "awaiting_design_approval":
        return ("this feature is a hotfix: its design review is deferred, so there is no design approval to wait "
                "for. Go on to executing")
    return ("this feature is a hotfix: its final review is deferred, so there is no final approval to wait for. "
            "Go on to ready_to_merge")


def declare(feature: Feature, st: Dict[str, Any], reason: str, who: Dict[str, Any]) -> Dict[str, Any]:
    from runtime import redpill

    if st.get("kind") == "group":
        raise GateError("a hotfix is one feature. A group has a split approval, which is not deferred")
    h = st.get("hotfix")
    if h:
        raise GateError(f"{feature.id} is already a hotfix (declared {h.get('declared_at')})")
    if st["state"] not in BEFORE_GATES:
        raise GateError(f"a hotfix is declared before the design goes to the human (current: {st['state']}). "
                        f"Allowed in: {', '.join(BEFORE_GATES)}")
    if not st.get("mode"):
        raise GateError("classify first (`hr classify`): the hotfix defers the approval gates the grade requires")
    gates = [g for g in GATES if st["required_gates"].get(g)]
    if not gates:
        raise GateError(f"{st['mode']} requires no approval gate, so there is nothing to defer")
    if st["approvals"].get("design"):
        raise GateError("the design is already approved: this is not a hotfix, it goes on as it is")
    reason = (reason or "").strip()
    if len(reason) < MIN_REASON:
        raise HRError(f"the reason must be the human's own words, at least {MIN_REASON} characters: why this "
                      "cannot wait for the review before the change")
    drills = redpill.settings(feature.ws)
    skipped = [g for g in gates if drills["enabled"] and g in drills["gates"]]
    hours = review_hours(feature.ws)
    proof = {k: who[k] for k in ("quote", "prompt_sha256") if k in who}
    record = {
        "reason": reason,
        "by": who["by"],
        "via": who["via"],
        **proof,
        "declared_at": now(),
        "deferred_gates": gates,
        "drills_skipped": skipped,
        "review_hours": hours,
        "review_started_at": None,
        "due_at": None,
        "reviewed_at": None,
        "reviewed_by": None,
    }
    st["hotfix"] = record
    feature.emit("hotfix_declared", reason=reason, deferred_gates=gates, drills_skipped=skipped,
                 review_hours=hours, via=who["via"], actor=f"human:{who['by']}", **proof)
    return record


def start_review(feature: Feature, st: Dict[str, Any]) -> None:
    h = st["hotfix"]
    if h.get("due_at"):
        return
    started = _utcnow()
    h["review_started_at"] = started.strftime(FMT)
    h["due_at"] = (started + datetime.timedelta(hours=h["review_hours"])).strftime(FMT)
    feature.emit("hotfix_review_due", due_at=h["due_at"], review_hours=h["review_hours"])


def review(feature: Feature, st: Dict[str, Any], gate: str, by: str, note: str, risks: str,
           proof: Dict[str, Any]) -> Dict[str, Any]:
    from runtime import redpill
    from runtime.approvals import gates

    h = st.get("hotfix")
    if not is_open(st):
        raise GateError(f"{feature.id} has no hotfix waiting for review")
    if st["state"] not in REVIEW_STATES:
        raise GateError(f"the deferred review happens after the change is made (current: {st['state']})")
    if gate not in pending_gates(feature, st):
        raise GateError(f"the {gate} gate has nothing to review (pending: {', '.join(pending_gates(feature, st)) or 'none'})")
    if gate == "final" and st["state"] != "ready_to_merge":
        raise GateError(f"the final review needs the change to be ready to merge (current: {st['state']})")
    if proof.get("prompt_sha256") and proof["prompt_sha256"] == h.get("prompt_sha256"):
        raise GateError("the review needs a new message from the human. The message that declared the hotfix "
                        "cannot also approve it")
    if gate == "design":
        record = gates.approve_design(feature, st, by, "", note, proof, deferred=True)
    else:
        record = gates.approve_final(feature, st, by, risks, note, proof, deferred=True)
    redpill.record_decision(feature, gate, by, 0, True, deferred=True)
    if not pending_gates(feature, st):
        close(feature, st, by, proof)
    return record


def close(feature: Feature, st: Dict[str, Any], by: str, proof: Dict[str, Any]) -> None:
    h = st["hotfix"]
    h["reviewed_at"] = now()
    h["reviewed_by"] = by
    feature.emit("hotfix_reviewed", reviewed_by=by, due_at=h.get("due_at"), overdue=bool(
        h.get("due_at") and _at(h["reviewed_at"]) > _at(h["due_at"])), actor=f"human:{by}", **proof)


def summary(feature: Feature, st: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    h = st.get("hotfix")
    if not h:
        return None
    status = status_of(st)
    left = None
    if h.get("due_at") and status in ("unreviewed", "overdue"):
        left = int((_at(h["due_at"]) - _utcnow()).total_seconds())
    return {
        "status": status,
        "reason": h.get("reason"),
        "declared_by": h.get("by"),
        "declared_at": h.get("declared_at"),
        "deferred_gates": h.get("deferred_gates", []),
        "pending_gates": pending_gates(feature, st) if status in ("unreviewed", "overdue") else [],
        "review_started_at": h.get("review_started_at"),
        "due_at": h.get("due_at"),
        "seconds_left": left,
        "reviewed_at": h.get("reviewed_at"),
        "drills_skipped": h.get("drills_skipped", []),
    }


def stats(st: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    h = st.get("hotfix")
    if not h:
        return None
    wait = None
    if h.get("review_started_at"):
        end = _at(h["reviewed_at"]) if h.get("reviewed_at") else _utcnow()
        wait = max(0, int((end - _at(h["review_started_at"])).total_seconds()))
    return {"status": status_of(st), "declared_at": h.get("declared_at"), "due_at": h.get("due_at"),
            "reviewed_at": h.get("reviewed_at"), "review_wait_s": wait,
            "drills_skipped": len(h.get("drills_skipped", []))}


def open_in(ws: Workspace) -> List[Dict[str, Any]]:
    out = []
    for fid in ws.list_features():
        st = Feature(ws, fid).load("state") or {}
        if is_open(st):
            out.append({"feature_id": fid, "title": st.get("title"), "overdue": is_overdue(st),
                        "due_at": (st.get("hotfix") or {}).get("due_at")})
    return out


def require_none_overdue(ws: Workspace) -> None:
    late = [h for h in open_in(ws) if h["overdue"]]
    if late:
        raise GateError(
            "no new feature starts while a hotfix is past its review deadline: "
            + ", ".join(f"{h['feature_id']} (due {h['due_at']})" for h in late)
            + ". The human reviews it first (`hr hotfix review design|final --quote \"<their words>\"`), "
              "then this works again")


def describe(sm: Dict[str, Any]) -> str:
    gates = " and ".join(sm["pending_gates"]) or "nothing"
    if sm["due_at"]:
        left = sm["seconds_left"]
        when = (f"{abs(left) // 3600}h{(abs(left) % 3600) // 60:02d}m {'left' if left >= 0 else 'overdue'}"
                f" (due {sm['due_at']})")
    else:
        when = "the review deadline starts when the change is ready to merge"
    head = "OVERDUE HOTFIX" if sm["status"] == "overdue" else "UNREVIEWED HOTFIX"
    return f"{head}: {gates} approval still to review, {when}. Reason: \"{sm['reason']}\""
