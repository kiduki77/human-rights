from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from runtime import metrics
from runtime.common import changed_files_since
from runtime.state.store import Feature, Workspace

SOURCE_ROOTS = ("src", "lib", "app", "packages")
INCIDENT_KINDS = ("escaped_defect", "intent_mismatch")
PATHS_EVENT = "touched_recorded"
MAX_PATHS = 2000
DEFAULTS: Dict[str, Any] = {"min_features": 5, "window_days": 90, "incidents": 1, "rework_rounds": 3,
                            "clean_streak": 10, "clean_coverage": 0.8}


def module_of(path: str) -> Optional[str]:
    """The module a path belongs to: its first segment, or its first two when the first is a common source root.
    A file at the top level of the repository belongs to no module."""
    parts = [p for p in path.replace("\\", "/").split("/") if p and p != "."]
    if len(parts) < 2 or parts[0].startswith(".human-rights"):
        return None
    if parts[0] in SOURCE_ROOTS and len(parts) >= 3:
        return "/".join(parts[:2])
    return parts[0]


def settings(ws: Workspace) -> Dict[str, Any]:
    raw = ws.config().get("routing_history") or {}
    out: Dict[str, Any] = {}
    for key, default in DEFAULTS.items():
        try:
            val = type(default)(raw.get(key, default))
        except (TypeError, ValueError):
            val = default
        out[key] = val if val >= (0 if key == "clean_coverage" else 1) else default
    return out


def on_completed(feature: Feature) -> None:
    """Keep the paths a finished feature touched, so the history of a module does not depend on a git
    range that a later rebase or squash can break."""
    from runtime.routing import floor

    st = feature.state()
    declared = list((st.get("routing") or {}).get("declared_paths") or [])
    feature.emit(PATHS_EVENT, paths=floor.touched(feature.ws, st, declared)[:MAX_PATHS])


def _paths(feature: Feature, st: Dict[str, Any], recorded: Optional[List[str]]) -> List[str]:
    if recorded is not None:
        return list(recorded)
    git = st.get("git") or {}
    seen = set((st.get("routing") or {}).get("declared_paths") or [])
    seen.update(changed_files_since(feature.ws.root, git.get("base_sha"), git.get("last_seen_head")) or [])
    return sorted(seen)


def collect(ws: Workspace) -> List[Dict[str, Any]]:
    out = []
    for fid in ws.list_features():
        feature = Feature(ws, fid)
        st = feature.state()
        rework, failures, incidents, recorded, done_at = [], [], [], None, None
        for e in feature.events():
            if not e.get("timestamp"):
                continue
            ts, kind = metrics._ts(e["timestamp"]), e["event"]
            if kind == "state_changed" and e.get("to") == "rework_required":
                rework.append(ts)
            elif kind == "state_changed" and e.get("to") == "completed":
                done_at = ts
            elif kind == "failure_recorded" and e.get("retry_count") == 1:
                failures.append(ts)
            elif kind == "metric_recorded" and e.get("kind") in INCIDENT_KINDS:
                incidents.append((ts, e["kind"], float(e.get("value") or 0)))
            elif kind == PATHS_EVENT:
                recorded = e.get("paths") or []
        paths = _paths(feature, st, recorded)
        out.append({"id": fid, "completed": st.get("state") == "completed", "completed_at": done_at,
                    "modules": sorted({m for m in map(module_of, paths) if m}), "rework": rework,
                    "failures": failures, "incidents": incidents})
    return out


def module_stats(facts: List[Dict[str, Any]], cfg: Dict[str, Any], now: datetime.datetime) -> Dict[str, Dict[str, Any]]:
    cutoff = now - datetime.timedelta(days=cfg["window_days"])
    mods: Dict[str, Dict[str, Any]] = {}
    for fa in facts:
        for m in fa["modules"]:
            s = mods.setdefault(m, {"module": m, "features": 0, "completed": 0, "rework_rounds": 0,
                                    "rework_rounds_recent": 0, "failures": 0, "escaped_defects": 0.0,
                                    "escaped_defects_recent": 0.0, "intent_mismatches": 0.0,
                                    "intent_mismatches_recent": 0.0, "done": []})
            s["features"] += 1
            if fa["completed"]:
                s["completed"] += 1
                s["done"].append(fa)
            s["rework_rounds"] += len(fa["rework"])
            s["rework_rounds_recent"] += sum(1 for ts in fa["rework"] if ts >= cutoff)
            s["failures"] += len(fa["failures"])
            for ts, kind, value in fa["incidents"]:
                key = "escaped_defects" if kind == "escaped_defect" else "intent_mismatches"
                s[key] += value
                if ts >= cutoff:
                    s[key + "_recent"] += value
    for s in mods.values():
        s["triggers"] = [name for name, hit in (
            ("incidents", s["escaped_defects_recent"] + s["intent_mismatches_recent"] >= cfg["incidents"]),
            ("rework", s["rework_rounds_recent"] >= cfg["rework_rounds"])) if hit]
        s["enough"] = s["completed"] >= cfg["min_features"]
    return mods


def _evidence(s: Dict[str, Any]) -> Dict[str, Any]:
    return {"module": s["module"], "completed": s["completed"], "escaped_defects": s["escaped_defects_recent"],
            "intent_mismatches": s["intent_mismatches_recent"], "rework_rounds": s["rework_rounds_recent"],
            "triggers": s["triggers"]}


def evaluate(ws: Workspace, paths: List[str], exclude: Optional[str] = None,
             now: Optional[datetime.datetime] = None) -> Dict[str, Any]:
    """What the history of the modules a feature touches says about its risk. Computed from the event logs only:
    nothing here is an input from the agent. The router adds at most 1 to `risk` when `triggered` is not empty."""
    cfg = settings(ws)
    touched = sorted({m for m in map(module_of, paths) if m})
    stats: Dict[str, Dict[str, Any]] = {}
    if touched:
        facts = [fa for fa in collect(ws) if fa["id"] != exclude]
        stats = module_stats(facts, cfg, now or metrics._now())
    seen = [stats[m] for m in touched if m in stats and stats[m]["triggers"]]
    return {"modules": touched, "settings": cfg,
            "triggered": [_evidence(s) for s in seen if s["enough"]],
            "ignored": [_evidence(s) for s in seen if not s["enough"]]}


def problem(feature: Feature, st: Dict[str, Any]) -> Optional[str]:
    """From `executing` onward: the paths touched now fall in a module whose history raises risk, and the last
    classification did not account for it (the paths were not declared, or the history changed since)."""
    from runtime.i18n import lang_of, t
    from runtime.routing import floor

    ws = feature.ws
    routing = st.get("routing") or {}
    declared = list(routing.get("declared_paths") or [])
    now = evaluate(ws, floor.touched(ws, st, declared), exclude=feature.id)
    known = {h["module"] for h in (routing.get("history") or {}).get("triggered", [])}
    new = [h for h in now["triggered"] if h["module"] not in known]
    if not new:
        return None
    paths = ",".join(declared) or "<the files you touch>"
    return t(lang_of(ws), "history_stale", modules=", ".join(f"`{h['module']}`" for h in new), paths=paths)


def by_path(ws: Workspace, now: Optional[datetime.datetime] = None) -> Dict[str, Any]:
    cfg = settings(ws)
    stats = module_stats(collect(ws), cfg, now or metrics._now())
    rows: Dict[str, Dict[str, Any]] = {}

    def row(fid: str) -> Dict[str, Any]:
        if fid not in rows:
            rows[fid] = metrics.feature_metrics(Feature(ws, fid))
        return rows[fid]

    out, suggestions = [], []
    for m in sorted(stats):
        s = stats[m]
        rates = [r["rework_rate"] for r in (row(fa["id"]) for fa in s["done"]) if r.get("rework_rate") is not None]
        streak = []
        if not s["triggers"]:
            for fa in sorted(s["done"], key=lambda x: (x["completed_at"] or datetime.datetime.min, x["id"]), reverse=True):
                cov = row(fa["id"]).get("verification_coverage")
                if fa["rework"] or fa["incidents"] or cov is None or cov < cfg["clean_coverage"]:
                    break
                streak.append(cov)
        if len(streak) >= max(cfg["clean_streak"], cfg["min_features"]):
            suggestions.append({"module": m, "streak": len(streak),
                                "mean_coverage": round(sum(streak) / len(streak), 3)})
        out.append({**{k: v for k, v in s.items() if k != "done"},
                    "rework_rate": round(sum(rates) / len(rates), 3) if rates else None,
                    "raises_risk": bool(s["triggers"]) and s["enough"]})
    return {"settings": cfg, "modules": out, "suggestions": suggestions}
