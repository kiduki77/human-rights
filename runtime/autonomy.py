from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import GateError, HRError, now, write_text_atomic
from runtime.state.store import Workspace

# Strictest first. A profile is a named preset over settings that already exist (`routing.*`, `oracle.*`), not a
# second mechanism: `apply` writes the preset's values into the loaded config, and every reader of the config
# (the router, the design gate, the oracle) sees them without knowing profiles exist.
PROFILES = ("plan-reviewed", "risk-autonomous", "intent-driven")
DEFAULT = PROFILES[0]
SEAL = "autonomy.seal"
LOG = "autonomy-log.jsonl"
GATED = ["L2", "L3"]

# "add": the modes join what the owner already listed. "set": the value replaces it.
PRESETS: Dict[str, Dict[str, Tuple[str, Any]]] = {
    "plan-reviewed": {},
    "risk-autonomous": {
        "routing.intent_only_modes": ("add", GATED),
        "routing.final_gate_modes": ("add", GATED),
    },
    "intent-driven": {
        "routing.intent_only_modes": ("add", GATED),
        "routing.final_gate_modes": ("set", []),
        "oracle.enabled": ("set", True),
        "oracle.modes": ("add", GATED),
    },
}


def rank(profile: str) -> int:
    return PROFILES.index(profile)


def seal_path(ws: Workspace):
    return ws.wf / SEAL


def log_path(ws: Workspace):
    return ws.wf / LOG


def read_seal(ws: Workspace) -> Optional[Dict[str, Any]]:
    p = seal_path(ws)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def owner(ws: Workspace) -> str:
    """The profile the owner last decided. No record, or one that cannot be read, is the strictest profile."""
    profile = (read_seal(ws) or {}).get("profile")
    return profile if profile in PROFILES else DEFAULT


def requested(cfg: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    raw = (cfg.get("autonomy") or {}).get("profile")
    if raw is None or raw == "":
        return DEFAULT, None
    return (raw, None) if raw in PROFILES else (DEFAULT, str(raw))


def boundary_problem(ws: Workspace) -> Optional[str]:
    """Why the permissive profiles have nothing to work inside, as an i18n key, or None. They act on their own
    only inside the owner's sealed `limits`, so without them there is no inside."""
    from runtime.routing import policy

    try:
        if policy.problem(ws):
            return "autonomy_boundary_unsealed"
        limits = policy.load(ws).get("limits")
    except HRError:
        return "autonomy_boundary_unsealed"
    return None if limits else "autonomy_boundary_no_limits"


def resolve(ws: Workspace, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """The profile in force: what `config.yaml` asks for, held down to the owner's last recorded decision and to
    what the repository can support. Editing `config.yaml` can only tighten. Notes are i18n keys with values."""
    want, unknown = requested(cfg)
    decided = owner(ws)
    notes: List[Dict[str, Any]] = []
    if unknown:
        notes.append({"key": "autonomy_note_unknown", "value": unknown})
    effective = want
    if rank(want) > rank(decided):
        effective = decided
        notes.append({"key": "autonomy_note_loosened", "want": want, "decided": decided})
    if effective != DEFAULT:
        missing = boundary_problem(ws)
        if missing:
            notes.append({"key": "autonomy_note_fallback", "profile": effective, "why": missing})
            effective = DEFAULT
    return {"requested": want, "owner": decided, "effective": effective, "notes": notes}


def _modes(value: Any) -> List[str]:
    return [value] if isinstance(value, str) else list(value or [])


def apply(ws: Workspace, cfg: Dict[str, Any]) -> Dict[str, Any]:
    state = resolve(ws, cfg)
    cfg["autonomy"] = {**(cfg.get("autonomy") or {}), **state}
    for dotted, (how, value) in PRESETS[state["effective"]].items():
        section, key = dotted.split(".")
        into = cfg.setdefault(section, {})
        if how == "set":
            into[key] = list(value) if isinstance(value, list) else value
        else:
            have = _modes(into.get(key))
            into[key] = have + [v for v in value if v not in have]
    return cfg


def active(cfg: Dict[str, Any]) -> bool:
    """True when a profile other than the default is in force."""
    return (cfg.get("autonomy") or {}).get("effective", DEFAULT) != DEFAULT


def is_loosening(ws: Workspace, profile: str) -> bool:
    return rank(profile) > rank(owner(ws))


def set_profile(ws: Workspace, profile: str, who: Dict[str, Any]) -> Dict[str, Any]:
    """Write the profile into `config.yaml` and the owner's record, and log it. The caller has already settled
    who may decide this (`hr autonomy set`): loosening needs the human, tightening does not."""
    from runtime.config import set_section

    if profile not in PROFILES:
        raise HRError(f"unknown profile {profile!r} (choose from: {', '.join(PROFILES)})")
    before = owner(ws)
    proof = {k: who[k] for k in ("quote", "prompt_sha256") if k in who}
    set_section(ws.config_path, "autonomy", {"profile": profile})
    record = {"profile": profile, "at": now(), "by": who["by"], "via": who["via"], **proof}
    write_text_atomic(seal_path(ws), json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    action = "loosen" if rank(profile) > rank(before) else "tighten" if rank(profile) < rank(before) else "keep"
    entry = {"at": record["at"], "action": action, "from": before, "to": profile, "by": who["by"],
             "via": who["via"], **proof}
    with open(log_path(ws), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return entry


def refuse_without_boundary(ws: Workspace, lang: str, profile: str) -> None:
    from runtime.i18n import t

    key = boundary_problem(ws)
    if key:
        raise GateError(t(lang, "autonomy_cannot_set", profile=profile, why=t(lang, key)))
