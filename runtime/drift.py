"""A feature against the repository-wide intent: conflicts with what the owner decided, and drift from it.

The store (`.human-rights/intent/`, see `intent.py`) is the owner's and nothing here writes to it. This module reads it
and answers four questions for one feature:

- which global invariants does the feature touch (its declared paths, the paths its tasks may change, and the concepts
  it names, matched against each entry's `paths` and `concepts`),
- is each of them backed by a test of the plan, waived with a reason, or replaced by a decision a human made,
- does a decision, constraint, invariant or forbidden item of the feature overlap a global decision or invariant
  without saying whether it replaces it (`supersedes`) or keeps to it (`consistent_with`),
- did the feature break a global invariant (a test that guards one failed) or have to revise one.

The checks themselves are in `verification/plan_check.py`; this module collects what they read and what the review
shows. A conflict is reported and refused until a human has decided it; it is never resolved here.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from runtime import intent
from runtime.state.store import Feature

CHECKED_MODES = ("L2", "L3")
AGAINST = ("invariants", "decisions")
LATE_TARGETS = ("integrating", "awaiting_final_approval")


def applies(st: Dict[str, Any]) -> bool:
    return st.get("mode") in CHECKED_MODES and st.get("kind") != "group"


def _paths(feature: Feature, st: Dict[str, Any], changed: bool) -> List[str]:
    declared = list((st.get("routing") or {}).get("declared_paths") or [])
    paths = list(declared)
    for t in feature.task_graph().get("tasks", []):
        if t.get("status") != "cancelled":
            paths += [p for p in (t.get("scope") or {}).get("paths") or [] if isinstance(p, str)]
    if changed:
        from runtime.routing import floor

        paths += floor.touched(feature.ws, st, declared)
    return list(dict.fromkeys(p for p in paths if p))


def _concepts(feature: Feature, st: Dict[str, Any]) -> List[str]:
    probe = (st.get("routing") or {}).get("probe") or {}
    impact = feature.requirements().get("impact")
    impact = impact if isinstance(impact, dict) else {}
    found = [probe.get("concept"), impact.get("concept"), *(probe.get("searched") or []), *(impact.get("searched") or [])]
    return list(dict.fromkeys(str(c).strip() for c in found if c and str(c).strip()))


def context(feature: Feature, st: Optional[Dict[str, Any]] = None, changed: bool = False) -> Dict[str, Any]:
    """What the plan checks read: the global entries that can be named (`active`), the invariants that match this
    feature (`matched`, with why), and the global entries each decision or bounded item of the feature overlaps."""
    from runtime.verification.plan_check import feature_items

    st = st if st is not None else feature.state()
    store = intent.load(feature.ws)
    # a test may name any active entry, so every kind is here; only decisions and invariants are looked for in prose
    active = {eid: {"kind": kind, **entry} for kind in intent.KINDS for eid, entry in store[kind]["active"].items()}
    paths, concepts = _paths(feature, st, changed), _concepts(feature, st)
    matched = intent.relevant(store, paths, concepts, ["invariants"])
    overlaps: Dict[str, List[Dict[str, str]]] = {}
    for x in feature_items(feature.requirements()):
        for eid in sorted(active, key=intent._order):
            if active[eid]["kind"] not in AGAINST:
                continue
            why = intent.mentions(active[eid], x["text"])
            if why:
                overlaps.setdefault(x["name"], []).append({"id": eid, "why": why})
    return {"paths": paths, "concepts": concepts, "active": active, "matched": matched, "overlaps": overlaps}


def plan_problems(feature: Feature) -> Tuple[List[str], List[str]]:
    """Hard failures and warnings for plan-check at L2 and L3. A store nobody recorded is not trusted: it could have
    been edited to drop an invariant, so the check stops at that."""
    st = feature.state()
    if not applies(st):
        return [], []
    tampered = intent.problem(feature.ws, st)
    if tampered:
        return [tampered], []
    from runtime.verification.plan_check import intent_conflict_problems, intent_coverage_problems

    ctx = context(feature, st)
    req = feature.requirements()
    tests = {t.get("id"): t for t in feature.test_plan().get("tests", [])}
    hard, warn = intent_coverage_problems(req, tests, ctx)
    return intent_conflict_problems(req, ctx) + hard, warn


def integration_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    """At integration and final approval: the invariants the code really reaches, which the plan may not have named.
    A path the plan never declared can pull in an invariant nobody planned a test for."""
    if target not in LATE_TARGETS or not applies(st) or intent.problem(feature.ws, st):
        return []
    from runtime.verification.plan_check import intent_coverage_problems

    ctx = context(feature, st, changed=True)
    tests = {t.get("id"): t for t in feature.test_plan().get("tests", [])}
    hard, _ = intent_coverage_problems(feature.requirements(), tests, ctx, late=True)
    return [f"[intent drift] {p}" for p in hard]


def covering(feature: Feature) -> Dict[str, List[str]]:
    """Test id -> the global invariants it guards: named in its `covers_intent`, or a test the entry's `checks` appear in
    the command of."""
    store = intent.load(feature.ws)
    inv = store["invariants"]["active"]
    out: Dict[str, List[str]] = {}
    if not inv:
        return out
    for t in feature.test_plan().get("tests", []):
        named = t.get("covers_intent")
        named = [named] if isinstance(named, str) else named if isinstance(named, list) else []
        ids = [i for i in named if i in inv]
        ids += [eid for eid, e in inv.items() if eid not in ids
                and any(ref and ref in str(t.get("command") or "") for ref in e.get("checks") or [])]
        if ids:
            out[str(t.get("id"))] = ids
    return out


def drift_of(feature: Feature, events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The invariants this feature broke (a test that guards one ended failed or error) and the global decisions or
    invariants it had to revise (the owner superseded one in this feature, `hr intent promote --supersedes`)."""
    guards = covering(feature)
    broke: List[str] = []
    for e in events:
        if (e.get("event") == "test_finished" and str(e.get("actor", "")).startswith("runner")
                and e.get("status") in ("failed", "error")):
            broke += guards.get(str(e.get("test_id")), [])
    revised = [str(e.get("supersedes")) for e in events
               if e.get("event") == "intent_changed" and e.get("action") == "promote" and e.get("supersedes")
               and e.get("kind") in AGAINST]
    broke, revised = sorted(set(broke)), sorted(set(revised))
    return {"linked": len({i for ids in guards.values() for i in ids}), "broke": broke, "revised": revised,
            "drifted": bool(broke or revised)}


def shown(feature: Feature, lang: str) -> List[Dict[str, Any]]:
    """What the human is shown of the owner's intent for this change, one dict per line of text: each global invariant
    that matches (`invariant`, with what stands behind it), each global entry the feature replaces (`supersedes`) and
    each it says it keeps to (`consistent`). Built from the store and the plan, and reads no table or drill data. The
    test a removal drill left out of the results table is not named."""
    from runtime import redpill
    from runtime.i18n import t
    from runtime.verification.plan_check import feature_items, id_list

    st = feature.state()
    if not applies(st) or intent.problem(feature.ws, st):
        return []
    late = st.get("state") in ("integrating", "awaiting_final_approval", "ready_to_merge", "completed")
    ctx = context(feature, st, changed=late)
    req = feature.requirements()
    left_out = redpill.removed_id(feature)
    plan = {x.get("id"): x for x in feature.test_plan().get("tests", [])}
    by_inv: Dict[str, List[str]] = {}
    for tid, ids in covering(feature).items():
        if plan.get(tid, {}).get("type") == "static" or plan.get(tid, {}).get("required", True) is False:
            continue
        for i in ids:
            by_inv.setdefault(i, []).append(tid)
    raw = req.get("intent_waivers")
    waivers = {str(w.get("id")): str(w.get("reason") or "") for w in raw if isinstance(w, dict)} if isinstance(raw, list) else {}
    items = feature_items(req)
    replaced = {i: x["name"] for x in items if x["item"].get("decided_by") in ("user", "group")
                for i in (id_list(x["item"].get("supersedes")) or [])}
    out: List[Dict[str, Any]] = []
    for x in items:
        for i in id_list(x["item"].get("supersedes")) or []:
            old = ctx["active"].get(i)
            if old:
                out.append({"kind": "supersedes", "id": i, "text": old["text"], "open": False,
                            "note": t(lang, "owner_replaced_by", name=x["name"]),
                            "line": t(lang, "focus_intent_supersedes", name=x["name"], id=i, text=old["text"],
                                      what=t(lang, "intent_kind_" + old["kind"]))})
    for row in ctx["matched"]:
        i = row["id"]
        names = [x for x in by_inv.get(i, []) if x != left_out]
        if i in replaced:
            how, open_ = t(lang, "focus_intent_replaced", name=replaced[i]), False
        elif by_inv.get(i):
            how, open_ = (t(lang, "focus_intent_tests", tests=", ".join(names)) if names else t(lang, "focus_intent_tested")), False
        elif i in waivers:
            how, open_ = t(lang, "focus_intent_waived", reason=waivers[i]), False
        else:
            how, open_ = t(lang, "focus_intent_open"), True
        out.append({"kind": "invariant", "id": i, "text": row["text"], "open": open_, "note": f"{row['why']}. {how}",
                    "line": t(lang, "focus_intent_invariant", id=i, why=row["why"], text=row["text"], how=how)})
    for x in items:
        kept = [i for i in id_list(x["item"].get("consistent_with")) or [] if i in ctx["active"]]
        if kept:
            out.append({"kind": "consistent", "id": x["name"], "text": "", "open": False, "note": "",
                        "line": t(lang, "focus_intent_consistent", name=x["name"], ids=", ".join(kept))})
    return out


def focus_lines(feature: Feature, lang: str) -> List[str]:
    return [x["line"] for x in shown(feature, lang)]
