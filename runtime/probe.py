"""The pre-probe: what the runtime can find about a change without a model, before the agent scores it.

Four deterministic signals, from `git log` and the owner's files only:

    cochange    files that were committed together with the target paths often enough (last N commits)
    policy      the rules of `floor.yaml` and `policy.yaml` the paths hit
    invariants  paths an invariant in `.human-rights/intent/invariants.yaml` links to, besides the ones touched
    sensitive   paths that look like authentication, secrets, payments or migrations

It does not change the mode and is not read by the router (the history bump in `history.py` is a separate
thing). At L2 and L3 the plan check and `hr impact --recheck` ask that each co-change candidate and each
linked invariant surface appears in `impact.consumers` of `requirements.json` with a relation.
"""
from __future__ import annotations

import fnmatch
import re
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import EXCLUDED_DIRS, HRError, git, head_sha, now, path_matches
from runtime.config import SIZE_LOCKFILES
from runtime.state.store import Feature, Workspace

STRICT_MODES = ("L2", "L3")
DEFAULTS: Dict[str, Any] = {"lookback_commits": 200, "min_cochanges": 3, "min_rate": 0.3, "max_files_per_commit": 50,
                            "ignore": [], "sensitive": []}
# files nobody edits by hand: a lockfile or a build product says nothing about what belongs together
GENERATED = [*SIZE_LOCKFILES, "*.lock", "*.min.js", "*.min.css", "*.map", "*_pb2.py", "*.generated.*",
             "dist/**", "build/**", "node_modules/**", "__pycache__/**", "**/dist/**", "**/node_modules/**"]
SENSITIVE: List[Tuple[str, "re.Pattern[str]"]] = [
    ("secrets", re.compile(r"(^|/)(\.env[^/]*|[^/]*\.(pem|key|p12|pfx|jks)|[^/]*secrets?[^/]*|[^/]*credentials?[^/]*"
                           r"|id_rsa[^/]*)$", re.I)),
    ("authentication", re.compile(r"(^|/)(auth|authn|authz|oauth|login|sessions?|permissions?|rbac|acl)([/._-]|$)", re.I)),
    ("payment", re.compile(r"(^|/)(payments?|billing|checkout|invoices?)([/._-]|$)", re.I)),
    ("migration", re.compile(r"(^|/)(migrations?|alembic)(/|$)|\.sql$", re.I)),
    ("cryptography", re.compile(r"(^|/)(crypto|encryption|signing)([/._-]|$)", re.I)),
]


def settings(ws: Workspace) -> Dict[str, Any]:
    raw = ws.config().get("impact_probe") or {}
    out: Dict[str, Any] = {}
    for key, default in DEFAULTS.items():
        val = raw.get(key, default)
        if isinstance(default, list):
            out[key] = [str(x) for x in val if str(x).strip()] if isinstance(val, list) else list(default)
            continue
        try:
            val = type(default)(val)
        except (TypeError, ValueError):
            val = default
        ok = (0 < val <= 1) if key == "min_rate" else val >= 1
        out[key] = val if ok else default
    return out


def _glob(path: str, patterns: List[str]) -> bool:
    """A glob that holds no `/` names a file wherever it is (`*.lock`); one that does is read from the root."""
    path = path.replace("\\", "/")
    base = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or ("/" not in p and fnmatch.fnmatch(base, p)) for p in patterns)


def _is_target(path: str, targets: List[str]) -> bool:
    return any(path_matches(path, [t]) or path_matches(path.rstrip("/") + "/", [t]) for t in targets)


def _clean(paths: List[str]) -> List[str]:
    out = []
    for p in paths:
        p = p.replace("\\", "/").strip()
        while p.startswith("./"):
            p = p[2:]
        if p and not any(p == d or p.startswith(d + "/") for d in EXCLUDED_DIRS):
            out.append(p)
    return sorted(set(out))


def _commits(root, limit: int) -> List[List[Tuple[str, str]]]:
    """The last `limit` non-merge commits, each as (status, path) pairs. A rename reads as its new path, with the
    status `R100` when the content did not change."""
    out = git(root, "-c", "core.quotepath=off", "log", f"-n{limit}", "--no-merges", "-M", "--name-status",
              "--format=%x01%H")
    commits: List[List[Tuple[str, str]]] = []
    for chunk in (out or "").split("\x01")[1:]:
        rows = []
        for line in chunk.splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) >= 2:
                rows.append((parts[0], parts[-1]))
        commits.append(rows)
    return commits


def cochange(root, targets: List[str], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Files that changed together with the targets. A commit that touched more than `max_files_per_commit`
    files, a rename that changed nothing else, and lockfiles and generated files do not count."""
    ignore = GENERATED + list(cfg["ignore"])
    history = {"commits": 0, "bulk": 0, "renames": 0, "with_target": 0}
    counts: Dict[str, int] = {}
    if not targets:
        return {"history": history, "candidates": []}
    for rows in _commits(root, cfg["lookback_commits"]):
        history["commits"] += 1
        if len(rows) > cfg["max_files_per_commit"]:
            history["bulk"] += 1
            continue
        kept = [p for s, p in rows if s != "R100"]
        if rows and not kept:
            history["renames"] += 1
            continue
        files = _clean([p for p in kept if not _glob(p, ignore)])
        if not any(_is_target(p, targets) for p in files):
            continue
        history["with_target"] += 1
        for p in files:
            if not _is_target(p, targets):
                counts[p] = counts.get(p, 0) + 1
    found = []
    for p, n in counts.items():
        rate = n / history["with_target"]
        if n >= cfg["min_cochanges"] and rate >= cfg["min_rate"] and (root / p).is_file():
            found.append({"path": p, "count": n, "commits": history["with_target"], "rate": round(rate, 3)})
    found.sort(key=lambda c: (-c["rate"], -c["count"], c["path"]))
    return {"history": history, "candidates": found}


def sensitive(targets: List[str], extra: List[str]) -> List[Dict[str, str]]:
    out = []
    for p in targets:
        why = next((name for name, rx in SENSITIVE if rx.search(p)), None)
        if why is None and extra and (_glob(p, extra) or path_matches(p, extra)):
            why = "configured"
        if why:
            out.append({"path": p, "kind": why})
    return out


def invariants(ws: Workspace, targets: List[str]) -> List[Dict[str, Any]]:
    """Active invariants whose `paths` the targets touch, with the other paths they list: the surfaces linked
    to the same rule. An invariant that lists no path, or only paths already touched, has no surface."""
    from runtime import intent

    out = []
    entries = intent.load_kind(ws, "invariants")["active"]
    for eid in sorted(entries, key=intent._order):
        entry = entries[eid]
        globs = entry.get("paths") or []
        via = [g for g in globs if _is_target_glob(targets, g)]
        if via:
            out.append({"id": eid, "text": entry["text"], "via": via, "checks": list(entry.get("checks") or []),
                        "surfaces": [g for g in globs if g not in via]})
    return out


def _is_target_glob(targets: List[str], glob: str) -> bool:
    return any(path_matches(t, [glob]) or path_matches(t.rstrip("/") + "/", [glob]) for t in targets)


def scan(ws: Workspace, st: Dict[str, Any], declared: List[str]) -> Dict[str, Any]:
    """All four signals for the paths this feature touches or declares. Never raises: a signal that cannot be
    read is named in `errors` and left empty."""
    from runtime.routing import floor, policy

    cfg = settings(ws)
    paths = _clean(floor.touched(ws, st, declared))
    errors: List[str] = []
    rules: List[Dict[str, Any]] = []
    surfaces: List[Dict[str, Any]] = []
    try:
        rules = policy.hits(ws, st, declared)
        deny = (policy.load(ws).get("deny_paths") or [])
        rules += [dict(h, source="deny_paths") for h in floor.hits({g: "L3" for g in deny}, paths)]
    except HRError as exc:
        errors.append(str(exc))
    try:
        surfaces = invariants(ws, paths)
    except HRError as exc:
        errors.append(str(exc))
    co = cochange(ws.root, paths, cfg)
    return {"at": now(), "commit_sha": head_sha(ws.root), "declared": list(declared), "paths": paths,
            "settings": cfg, "history": co["history"], "cochange": co["candidates"], "policy": rules,
            "invariants": surfaces, "sensitive": sensitive(paths, cfg["sensitive"]), "errors": errors}


def items(found: Dict[str, Any]) -> List[Dict[str, Any]]:
    """What a plan must answer in `impact.consumers`: each co-change candidate and each linked invariant surface."""
    out = [{"kind": "cochange", "path": c["path"], "count": c["count"], "commits": c["commits"], "rate": c["rate"]}
           for c in found.get("cochange") or []]
    for inv in found.get("invariants") or []:
        out += [{"kind": "invariant", "path": s, "invariant": inv["id"]} for s in inv.get("surfaces") or []]
    return out


def record(feature: Feature, found: Dict[str, Any]) -> None:
    st = feature.state()
    st["impact_scan"] = found
    feature.save_state(st)
    feature.emit("impact_scanned", commit_sha=found.get("commit_sha"), paths=found["paths"],
                 cochange=[c["path"] for c in found["cochange"]],
                 surfaces=[i["path"] for i in items(found) if i["kind"] == "invariant"])


def required(feature: Feature, st: Optional[Dict[str, Any]] = None, mode: Optional[str] = None) -> List[Dict[str, Any]]:
    """The items an L2 or L3 plan must answer: from the recorded scan when it was made for the paths declared
    now, otherwise from a scan made here (not recorded). Empty below L2 and when no path is known."""
    st = st or feature.state()
    if (mode or st.get("mode") or "L3") not in STRICT_MODES:
        return []
    declared = list((st.get("routing") or {}).get("declared_paths") or [])
    found = st.get("impact_scan")
    if not found or found.get("declared") != declared:
        found = scan(feature.ws, st, declared)
    return items(found)


def _covers(where: str, target: str) -> bool:
    where = re.sub(r"^(\./)+", "", where.replace("\\", "/").strip())
    return bool(where) and (path_matches(target, [where]) or path_matches(where, [target])
                            or path_matches(where.rstrip("/") + "/", [target]))


def unanswered(wanted: List[Dict[str, Any]], consumers: Any) -> List[Dict[str, Any]]:
    """The items no row of `consumers` is about. A row is about an item when its `where` is that path, a folder
    above it, or inside the glob. Whether the row is complete is the plan check's business."""
    rows = [c for c in consumers or [] if isinstance(c, dict) and c.get("relation") in ("change", "check", "unrelated")]
    return [w for w in wanted if not any(_covers(str(c.get("where") or ""), w["path"]) for c in rows)]


def describe(item: Dict[str, Any]) -> str:
    if item["kind"] == "cochange":
        return (f"`{item['path']}` changed together with these paths in {item['count']} of {item['commits']} "
                f"commits ({round(item['rate'] * 100)}%)")
    return f"`{item['path']}`, linked by invariant {item['invariant']}"


def problems(wanted: List[Dict[str, Any]], consumers: Any) -> List[str]:
    return [f"impact: {describe(w)}: add it to `impact.consumers` as change, check or unrelated (with a reason)"
            for w in unanswered(wanted, consumers)]
