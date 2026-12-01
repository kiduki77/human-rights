from __future__ import annotations

import random
from typing import Any, Dict, List, Optional

from runtime.common import EXCLUDE_SPECS, HRError, fingerprint, git, now, read_json, write_json_atomic
from runtime.state.store import Feature, Workspace

UNGATED = ("L0", "L1")
DEFAULT_ONE_IN = 20
SMALL_SAMPLE = 20
MAX_DIFF_CHARS = 200_000


def one_in(ws: Workspace) -> int:
    """About one in N ungated decisions is sampled. 0 turns the sample off."""
    raw = (ws.config().get("grading_sample") or {}).get("one_in", DEFAULT_ONE_IN)
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return DEFAULT_ONE_IN


def _path(feature: Feature):
    return feature.internal / "grading-sample.json"


def load(feature: Feature) -> Dict[str, Any]:
    return read_json(_path(feature), None) or {}


def save(feature: Feature, data: Dict[str, Any]) -> None:
    write_json_atomic(_path(feature), data)


def roll(n: int, rng: Optional[random.Random] = None) -> bool:
    return (rng or random.SystemRandom()).randrange(n) == 0


def on_classified(feature: Feature, rng: Optional[random.Random] = None) -> None:
    """Roll once per feature, the first time its grade is ungated. The result is written to a file the agent
    does not read, and nothing is printed or logged until the feature is done, so the model does not know
    before it scores and a second `hr classify` cannot roll again."""
    st = feature.state()
    if st.get("kind") == "group" or st.get("mode") not in UNGATED:
        return
    data = load(feature)
    n = one_in(feature.ws)
    if "picked" in data or n == 0:
        return
    save(feature, {"rolled_at": now(), "one_in": n, "picked": roll(n, rng)})


def _patch(feature: Feature, base: str, head: Optional[str]) -> str:
    root = feature.ws.root
    tail = ["--", ".", *EXCLUDE_SPECS]
    out = git(root, "-c", "core.quotepath=false", "diff", "--no-renames", base, *([head] if head else []), *tail) or ""
    if not head:
        others = git(root, "-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard", *tail) or ""
        for rel in (x.strip() for x in others.splitlines() if x.strip()):
            p = root / rel
            body = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
            lines = body.splitlines()
            out += (f"\ndiff --git a/{rel} b/{rel}\nnew file\n--- /dev/null\n+++ b/{rel}\n@@ -0,0 +1,{len(lines)} @@\n"
                    + "\n".join("+" + x for x in lines))
    if len(out) > MAX_DIFF_CHARS:
        out = out[:MAX_DIFF_CHARS] + f"\n... diff cut after {MAX_DIFF_CHARS} characters"
    return out


def on_completed(feature: Feature) -> None:
    """The feature is done. If it was picked and its final grade was ungated, keep what the human needs to
    answer later (the scores with their evidence, and the diff, which may be uncommitted now) and log it."""
    st = feature.state()
    data = load(feature)
    if not data.get("picked") or data.get("ready") or st.get("mode") not in UNGATED or st.get("kind") == "group":
        return
    base = (st.get("git") or {}).get("base_sha")
    fp = fingerprint(feature.ws.root)
    head = None if fp.get("dirty") else fp.get("commit_sha")
    patch = _patch(feature, base, head) if fp.get("git") and base else None
    routing = st.get("routing") or {}
    data["ready"] = {
        "at": now(), "mode": st["mode"], "title": st.get("title"), "base": base, "head": fp.get("commit_sha"),
        "uncommitted": bool(fp.get("dirty")), "axes": routing.get("axes"),
        "effective_scores": routing.get("effective_scores"), "reasons": routing.get("reasons"), "diff": patch,
    }
    save(feature, data)
    feature.emit("grading_sampled", mode=st["mode"], base=base, head=fp.get("commit_sha"),
                 uncommitted=bool(fp.get("dirty")), one_in=data.get("one_in"))


def _events(feature: Feature) -> Dict[str, Any]:
    out: Dict[str, Any] = {"sampled": None, "answer": None}
    for e in feature.events():
        if e.get("event") == "grading_sampled":
            out["sampled"] = e
        elif e.get("event") == "grading_sample_answered":
            out["answer"] = e
    return out


def _features(ws: Workspace) -> List[Feature]:
    return [Feature(ws, fid) for fid in ws.list_features()]


def pending(ws: Workspace) -> List[str]:
    """Finished, sampled and not yet answered, oldest first."""
    out = []
    for f in _features(ws):
        ev = _events(f)
        if ev["sampled"] and not ev["answer"]:
            out.append(f.id)
    return out


def get(feature: Feature) -> Dict[str, Any]:
    ready = load(feature).get("ready")
    if not ready:
        raise HRError(f"{feature.id} has no sampled decision to review (`hr sample` lists the ones waiting)")
    return {"feature_id": feature.id, "answer": _events(feature)["answer"], **ready}


def answer(feature: Feature, would_gate: bool, by: str, proof: Dict[str, Any]) -> Dict[str, Any]:
    item = get(feature)
    if item["answer"]:
        raise HRError(f"{feature.id}: already answered ({'yes' if item['answer']['under_graded'] else 'no'})")
    return feature.emit("grading_sample_answered", under_graded=would_gate, mode=item["mode"],
                        actor=f"human:{by}", **proof)


def stats(features: List[Feature]) -> Dict[str, Any]:
    sampled = answered = under = 0
    by_mode: Dict[str, Dict[str, int]] = {m: {"answered": 0, "under_graded": 0} for m in UNGATED}
    for f in features:
        ev = _events(f)
        if not ev["sampled"]:
            continue
        sampled += 1
        if ev["answer"]:
            answered += 1
            yes = bool(ev["answer"].get("under_graded"))
            under += yes
            row = by_mode.setdefault(str(ev["answer"].get("mode") or ev["sampled"].get("mode")), {"answered": 0, "under_graded": 0})
            row["answered"] += 1
            row["under_graded"] += yes
    return {"sampled": sampled, "answered": answered, "pending": sampled - answered, "under_graded": under,
            "rate": round(under / answered, 3) if answered else None, "small_sample": answered < SMALL_SAMPLE,
            "by_mode": by_mode}


def workspace_stats(ws: Workspace) -> Dict[str, Any]:
    return {"one_in": one_in(ws), **stats(_features(ws))}


def fmt(s: Dict[str, Any]) -> str:
    if not s["answered"]:
        return f"no answer yet ({s['pending']} waiting)" if s["pending"] else "no ungated decision has been sampled yet"
    note = f", small sample: fewer than {SMALL_SAMPLE} answers" if s["small_sample"] else ""
    return (f"{s['under_graded']} of {s['answered']} sampled ungated decisions were ones the human would have "
            f"gated (rate {s['rate']}{note}); {s['pending']} waiting for an answer")
