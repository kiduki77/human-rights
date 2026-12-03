from __future__ import annotations

from typing import Any, Dict, List, Optional

from runtime.common import HRError
from runtime.i18n import t

AXES = ("ambiguity", "scope", "architecture", "risk", "verification", "dependency")
AXIS_LABELS = {
    "ambiguity": "intent ambiguity",
    "scope": "change scope",
    "architecture": "architecture impact",
    "risk": "risk",
    "verification": "verification difficulty",
    "dependency": "dependency complexity",
}
MODES = ("L0", "L1", "L2", "L3")

SAFETY_FLAGS = {
    "physical_safety": "physical safety impact",
    "vehicle_command": "vehicle command targeting / flight control change",
}
APPROVAL_FLAGS = {
    "auth": "authentication / authorization change",
    "secrets": "secret handling",
    "destructive_migration": "destructive data migration",
    "irreversible_external": "irreversible external action",
}
ALL_FLAGS = {**SAFETY_FLAGS, **APPROVAL_FLAGS}


def _effective(axis: Dict[str, Any]) -> int:
    score = int(axis["score"])
    if not axis.get("confirmed") and axis.get("confidence", "low") == "low":
        score = min(3, score + 1)
    return score


def validate_axes(axes: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    missing = [a for a in AXES if a not in axes]
    if missing:
        raise HRError(f"missing axes: {', '.join(missing)}")
    out = {}
    for name in AXES:
        ax = axes[name]
        if isinstance(ax, int):
            ax = {"score": ax}
        if not isinstance(ax, dict) or "score" not in ax:
            raise HRError(f"axis {name}: must be {{score, basis, confirmed, confidence}}")
        if int(ax["score"]) not in (0, 1, 2, 3):
            raise HRError(f"axis {name}: score must be 0..3")
        if not ax.get("basis"):
            raise HRError(f"axis {name}: basis (evidence for the estimate) is required")
        conf = ax.get("confidence", "low")
        if conf not in ("low", "medium", "high"):
            raise HRError(f"axis {name}: confidence must be low|medium|high")
        out[name] = {
            "score": int(ax["score"]),
            "basis": str(ax["basis"]),
            "confirmed": bool(ax.get("confirmed", False)),
            "confidence": conf,
        }
    return out


def floor_level(hits) -> Optional[str]:
    return max((h["level"] for h in hits), key=MODES.index, default=None)


def _history_bump(eff: Dict[str, int], history: Optional[Dict[str, Any]], lang: str):
    """The history of the touched modules adds 1 to `risk`, once, to at most 3. It never lowers a score."""
    if history is None:
        return None, []
    before = eff["risk"]
    notes: List[str] = []
    if history["triggered"]:
        eff["risk"] = min(3, before + 1)
        notes.append(t(lang, "history_risk_raised", before=before, after=eff["risk"]) if eff["risk"] > before
                     else t(lang, "history_risk_capped", score=before))
        notes += [t(lang, "history_module", **_numbers(h, history)) for h in history["triggered"]]
    notes += [t(lang, "history_ignored", **_numbers(h, history)) for h in history["ignored"]]
    return {**history, "risk_before": before, "risk_after": eff["risk"], "bump": eff["risk"] - before}, notes


def _numbers(h: Dict[str, Any], history: Dict[str, Any]) -> Dict[str, Any]:
    cfg = history["settings"]
    return {"module": h["module"], "defects": h["escaped_defects"], "mismatches": h["intent_mismatches"],
            "rework": h["rework_rounds"], "days": cfg["window_days"], "done": h["completed"],
            "min": cfg["min_features"], "t_inc": cfg["incidents"], "t_rw": cfg["rework_rounds"]}


def route(axes: Dict[str, Any], flags: List[str], config: Dict[str, Any], floor_hits=(),
          history: Optional[Dict[str, Any]] = None, lang: str = "en") -> Dict[str, Any]:
    axes = validate_axes(axes)
    unknown = [f for f in flags if f not in ALL_FLAGS]
    if unknown:
        raise HRError(f"unknown flags: {', '.join(unknown)} (allowed: {', '.join(ALL_FLAGS)})")

    eff = {k: _effective(v) for k, v in axes.items()}
    history, history_notes = _history_bump(eff, history, lang)
    reasons: List[str] = []
    high = [k for k, v in eff.items() if v >= 2]

    if eff["risk"] >= 3 or eff["architecture"] >= 3 or len(high) >= 4:
        mode = "L3"
        reasons.append(f"high-risk / core-structure axes: {', '.join(AXIS_LABELS[k] for k in high) or '-'}")
    elif any(eff[k] >= 2 for k in ("scope", "architecture", "risk", "dependency", "ambiguity")):
        mode = "L2"
        reasons.append(f"axes >= 2: {', '.join(AXIS_LABELS[k] for k in high)}")
    elif any(v >= 1 for v in eff.values()):
        mode = "L1"
        reasons.append("some axes at 1: short plan + targeted verification")
    else:
        mode = "L0"
        reasons.append("all axes 0: direct change")
    reasons.extend(history_notes)

    gates: List[Dict[str, Any]] = []
    safety = [f for f in flags if f in SAFETY_FLAGS]
    approval = [f for f in flags if f in APPROVAL_FLAGS]
    if safety:
        mode = "L3"
        for f in safety:
            gates.append({"gate": "design", "reason": SAFETY_FLAGS[f], "sticky": True, "flag": f})
            gates.append({"gate": "final", "reason": SAFETY_FLAGS[f], "sticky": True, "flag": f})
    if approval:
        if MODES.index(mode) < MODES.index("L2"):
            mode = "L2"
        if eff["risk"] >= 3:
            mode = "L3"
        for f in approval:
            gates.append({"gate": "design", "reason": APPROVAL_FLAGS[f], "sticky": True, "flag": f})
            gates.append({"gate": "final", "reason": APPROVAL_FLAGS[f], "sticky": True, "flag": f})

    # A clear, contained change that reaches L2 only because it sits on a risky path (risk 2, every other axis
    # at most 1, no flag, no raise from the module's history) stays at L1 with one human gate: the plan, approved
    # in chat before any edit. The owner's floor and policy below still raise it; `routing.risk_only_l1: false`
    # turns this off.
    plan_gate = False
    rc = config.get("routing", {})
    if (mode == "L2" and not flags and eff["risk"] == 2 and rc.get("risk_only_l1", True)
            and not (history or {}).get("bump") and all(v <= 1 for k, v in eff.items() if k != "risk")):
        mode, plan_gate = "L1", True
        reasons.append("only risk is 2 (a risky path, the change itself clear and contained): L1 with the plan "
                       "approved by the human in chat before any edit (`hr approve plan --quote`)")

    raised_from = None
    top = floor_level(floor_hits)
    if top and MODES.index(top) > MODES.index(mode):
        hit = next(h for h in floor_hits if h["level"] == top)
        shown = ", ".join(hit["paths"][:5]) + (", ..." if len(hit["paths"]) > 5 else "")
        label = "boundary trigger" if hit.get("source") == "trigger" else "floor"
        reasons.append(f"owner {label} `{hit['pattern']}` ({top}) raised {mode} -> {top}: {shown}")
        raised_from, mode = mode, top

    if (config.get("autonomy") or {}).get("effective", "plan-reviewed") != "plan-reviewed":
        # A profile that hands the plan or the final look to the agent never does so for a path the owner marked
        # L2 or L3 in the floor or the policy: that rule exists so a human reads the change.
        for hit in floor_hits:
            if hit["level"] in ("L2", "L3"):
                label = "boundary trigger" if hit.get("source") == "trigger" else "floor"
                for gate in ("design", "final"):
                    gates.append({"gate": gate, "reason": f"owner {label} `{hit['pattern']}`", "sticky": True})

    if MODES.index(mode) > MODES.index("L1"):
        plan_gate = False  # the floor or the policy raised it: the design gate takes over
    if mode in (rc.get("design_gate_modes") or []):
        gates.append({"gate": "design", "reason": f"{mode} policy", "sticky": False})
    if mode in (rc.get("final_gate_modes") or []):
        gates.append({"gate": "final", "reason": f"{mode} policy", "sticky": False})
    if mode == "L2" and eff["architecture"] >= int(rc.get("l2_design_gate_min_arch", 2)):
        gates.append({"gate": "design", "reason": "L2 architecture change", "sticky": False})

    return {
        "mode": mode,
        "axes": axes,
        "effective_scores": eff,
        "flags": sorted(set(flags)),
        "gates": gates,
        "plan_gate": plan_gate,
        "reasons": reasons,
        "floor": {"hits": list(floor_hits), "raised_from": raised_from},
        "history": history,
    }


def apply_route(state: Dict[str, Any], result: Dict[str, Any], ts: str) -> List[str]:
    notes = []
    prev_mode = state.get("mode")
    kept_sticky = [g for g in state.get("gate_reasons", []) if g.get("sticky")]
    merged = kept_sticky + [g for g in result["gates"] if g not in kept_sticky]
    state["gate_reasons"] = merged
    state["required_gates"] = {
        "design": any(g["gate"] == "design" for g in merged),
        "final": any(g["gate"] == "final" for g in merged),
    }
    state["plan_gate"] = bool(result.get("plan_gate")) and not kept_sticky
    mode = result["mode"]
    if kept_sticky and any(g.get("flag") in SAFETY_FLAGS for g in kept_sticky) and mode != "L3":
        notes.append("A safety flag was already triggered; staying at L3 (never auto-released).")
        mode = "L3"
    state["mode"] = mode
    state["routing"] = {k: result[k] for k in ("axes", "effective_scores", "flags", "reasons", "floor", "history")}
    state["routing"]["classified_at"] = ts
    if prev_mode != mode:
        state.setdefault("mode_history", []).append({"from": prev_mode, "to": mode, "at": ts})
        if prev_mode:
            notes.append(f"reclassified: {prev_mode} -> {mode}")
    return notes
