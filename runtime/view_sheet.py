"""The review sheet: the plan as one page that is read top to bottom, with only the rows that need a judgment.

It is built from the same model as the graph, so from the rendered tables with the plant in them. Which rows are
open and which are folded, the counts, and the order come from rendered rows only. A planted row is a row like any
other. The few things that come from the real plan files alone (the text before and after a change, the rows that
changed since the previous request) cannot hold a planted row, because a plant is never in those files.
"""
from __future__ import annotations

import hashlib
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from runtime import docs, drift, redpill, review_rounds
from runtime.i18n import value
from runtime.verification.plan_check import BOUNDS, bound_items

RECHECK = 3
ID_ONLY = re.compile(r"[A-Za-z]+-\d+")
NOT_VERIFIED_RE = re.compile(r"^(?:Not verified|검증하지 못한 것)\s*[:：]\s*(.*)$", re.M)


# ---------------------------------------------------------------- the model's extra data

def _introduces(feature: Any) -> List[Dict[str, str]]:
    from runtime.view import _cells

    path = feature.dir / "design.md"
    if not path.is_file():
        return []
    m = docs.INTRODUCES_RE.search(path.read_text(encoding="utf-8"))
    if not m:
        return []
    rows = []
    for line in m.group(1).split("\n"):
        if line.startswith("|"):
            cells = _cells(line)
            if len(cells) >= 4 and not all(re.fullmatch(r":?-+:?", c) for c in cells):
                rows.append(cells[:4])
    rows = rows[1:]
    return [{"part": r[0].strip("` "), "for": r[1].strip("` "), "existing": r[2], "why": r[3]} for r in rows]


def _not_verified(feature: Any) -> List[str]:
    path = feature.dir / "overview.md"
    if not path.is_file():
        return []
    m = NOT_VERIFIED_RE.search(path.read_text(encoding="utf-8"))
    if not m:
        return []
    text = m.group(1).strip()
    if text.casefold() in ("", "none", "없음", "-") or text.startswith("[FILL"):
        return []
    return [p.strip() for p in re.split(r"[;\n]", text) if p.strip()]


def extend_model(feature: Any, m: Dict[str, Any], st: Dict[str, Any], lang: str) -> None:
    req = feature.requirements()
    m["request"] = str(st.get("request") or "").strip()
    sc = req.get("scope") or {}
    m["scope"] = {"in": [str(x) for x in sc.get("in") or []], "out": [str(x) for x in sc.get("out") or []]}
    m["questions"] = [{"id": q["id"], "text": str(q.get("proposed_default")), "question": str(q.get("text", ""))}
                      for q in req.get("open_questions", [])
                      if q.get("status", "open") == "open" and q.get("proposed_default")]
    imp = req.get("impact") or {}
    rows = []
    for i, c in enumerate(imp.get("consumers") or [], 1):
        if not isinstance(c, dict):
            continue
        covered = ", ".join(c.get("tasks") or c.get("tests") or []) or str(c.get("reason") or "")
        rows.append({"id": c.get("id") or f"IMP-{i:03d}", "where": str(c.get("where", "")), "uses": str(c.get("uses", "")),
                     "relation": c.get("relation"), "relation_label": value(lang, "relation", str(c.get("relation", "-"))),
                     "covered": covered})
    m["impact"] = rows
    plan = {x.get("id"): x for x in feature.test_plan().get("tests", [])}
    from runtime import prototypes

    m["prototype"] = prototypes.page_model(feature)
    # a drill on the bounds block changes or drops a row here as it does in the table (same rows, same cells)
    m["bounds"] = redpill.plant_bounds(feature, [
        {"id": str(x.get("id", "")), "kind": key, "text": str(x.get("text", "")),
         "target": str(x.get("target") or ""), "clarified": str(x.get("clarified_from") or ""),
         "prototype": bool(x.get("prototype_ref")),
         "tests": [i for i in x.get("tests") or [] if isinstance(i, str)],
         "checked": any(plan.get(i, {}).get("type") not in (None, "static") for i in x.get("tests") or [])}
        for key, _, _ in BOUNDS for x in bound_items(req, key)])
    m["owner"] = [x for x in drift.shown(feature, lang) if x["kind"] != "consistent"]
    m["introduces"] = _introduces(feature)
    m["not_verified"] = _not_verified(feature)
    ap = (st.get("approvals") or {}).get("design") or {}
    from runtime.approvals.gates import design_parts, design_status

    m["design_approval"] = ({"at": ap.get("approved_at"), "by": ap.get("approver"),
                             "parts": design_parts(design_status(feature, st))} if ap else None)
    m["round"] = review_rounds.active_round(feature, st, m["gate"]) if m.get("gate") in ("design", "final") else None
    m["round_texts"] = review_rounds.plan_texts(feature)
    m["digests"] = review_rounds.plan_digests(feature)


# ---------------------------------------------------------------- rows

class Sheet:
    def __init__(self, m: Dict[str, Any], ob: Any, S: Dict[str, str], feature: Any):
        self.m, self.ob, self.S, self.feature = m, ob, S, feature
        self.scope = m["id"]
        self.targets: Dict[str, Dict[str, str]] = {}

    def key(self, rid: str, part: str = "") -> str:
        return self.ob.key(self.scope, rid, part)

    def target(self, key: str, rid: str = "", part: str = "", title: str = "") -> str:
        node = self.ob.nodes.get(key)
        if node:
            self.targets[key] = {"id": node["id"], "part": node["part"], "title": node["title"]}
        else:
            self.targets[key] = {"id": rid, "part": part, "title": title or rid}
        return key


def _plain(text: Any) -> str:
    from runtime.view import _plain as plain

    return plain(text)


def _meta(*parts: Any) -> List[str]:
    return [str(p) for p in parts if p not in (None, "", "-")]


def _row(sh: Sheet, key: str, rid: str, text: str, meta: Optional[List[str]] = None, subs: Optional[List[Dict[str, Any]]] = None,
         gap: Optional[str] = None, state_gap: bool = False, actions: Optional[List[Tuple[str, str]]] = None,
         counted: bool = True, decision: bool = False, kind: str = "row", extra_targets: Optional[List[str]] = None,
         part: str = "", title: str = "", opened: bool = True, tag: str = "") -> Dict[str, Any]:
    sh.target(key, rid, part, title or text)
    targets = [key] + list(extra_targets or [])
    return {"k": key, "id": rid, "text": text, "meta": meta or [], "subs": subs or [], "gap": gap, "state_gap": state_gap,
            "actions": actions if actions is not None else [("ok", sh.S["act_ok"]), ("comment", sh.S["act_comment"])],
            "counted": counted, "decision": decision, "kind": kind, "targets": targets, "open": opened, "tag": tag}


def _test_sub(sh: Sheet, x: Dict[str, Any], final: bool = False) -> Dict[str, Any]:
    m = sh.m
    tk = sh.key(x["id"])
    steps = []
    for s in m["steps"].get(x["id"], []):
        sk = sh.key(x["id"], "step:" + s["n"])
        sh.target(sk, x["id"], "step:" + s["n"], f"{x['id']} {s['do']}")
        steps.append({"k": sk, "n": s["n"], "do": s["do"], "expect": s["expect"]})
    ck = sh.key(x["id"], "criteria")
    sh.target(ck, x["id"], "criteria", f"{x['id']} {x['criteria']}")
    sh.target(tk, x["id"], "", x["title"])
    return {"k": tk, "criterion_k": ck, "id": x["id"], "title": x["title"], "runner": _plain(x["runner"]),
            "criteria": x["criteria"], "connects": x.get("connects", ""), "steps": steps,
            "result": _plain(x["result"]), "result_class": x["result_class"],
            "evidence": _plain(x["evidence"]), "human": _is_human(sh, x)}


def _is_human(sh: Sheet, x: Dict[str, Any]) -> bool:
    return value(sh.m["lang"], "runner", "human") == _plain(x["runner"]).split(" (")[0]


def _section(n: int, key: str, title: str, hint: str, rows: List[Dict[str, Any]], fold: Optional[Dict[str, Any]] = None,
             table: Optional[Dict[str, Any]] = None, summary: str = "") -> Dict[str, Any]:
    return {"n": n, "key": key, "title": title, "hint": hint, "rows": rows, "fold": fold, "table": table,
            "summary": summary}


def _fold(label: str, rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return {"label": label, "rows": rows} if rows else None


def design_sections(sh: Sheet) -> List[Dict[str, Any]]:
    m, S = sh.m, sh.S
    out: List[Dict[str, Any]] = []
    # 1 what is built and what is not
    scope_rows: List[Dict[str, Any]] = []
    if m["scope"]["in"] or m["scope"]["out"]:
        k = sh.key("SCOPE-1")
        row = _row(sh, k, "SCOPE-1", "", kind="scope", title=S["sec_scope"])
        row["in"], row["out"] = m["scope"]["in"], m["scope"]["out"]
        scope_rows.append(row)
    # the UI prototype the human chose is part of the intent they approve: it leads the section, and the bounds
    # taken from it follow
    proto = m.get("prototype")
    if proto:
        meta = _meta(f"{S['fld_proto_hash']}: {proto['hash']}", S["fld_proto_chose"],
                     f"{S['fld_proto_notes']}: {' / '.join(proto['notes'])}" if proto["notes"] else "",
                     f"{S['fld_proto_others']}: {', '.join(proto['others'])}" if proto["others"] else "",
                     f"{S['fld_proto_bounds']}: {', '.join(proto['bounds'])}" if proto["bounds"] else "",
                     S["fld_proto_changed"] if proto["changed"] else "")
        scope_rows.append(_row(sh, sh.key(proto["id"]), proto["id"], f"{proto['title']}: {proto['summary']}", meta,
                               gap=S["fld_proto_changed"] if proto["changed"] else None, state_gap=proto["changed"],
                               tag="prototype"))
    # constraints, invariants and forbidden changes sit with the scope, each with the tests that check it
    by_test = {x["id"]: x for x in m.get("tests", [])}
    for b in m.get("bounds", []):
        subs = [_test_sub(sh, by_test[i]) for i in b["tests"] if i in by_test]
        extra = []
        for sb in subs:
            extra += [sb["k"], sb["criterion_k"]] + [s["k"] for s in sb["steps"]]
        gap = None if b["checked"] else S["no_test_bound"]
        meta = _meta(f"{S['fld_target']}: {b['target']}" if b["target"] else "",
                     f"{S['fld_clarified']}: {b['clarified']}" if b["clarified"] else "",
                     f"{S['fld_from_prototype']}: {proto['id']}" if b.get("prototype") and proto else "")
        scope_rows.append(_row(sh, sh.key(b["id"]), b["id"], b["text"], meta, subs=subs, gap=gap, state_gap=bool(gap),
                               extra_targets=extra, tag=b["kind"]))
    # what the owner decided for the paths and concepts this change touches: the invariants it must keep, and any entry
    # a decision of this feature replaces. Keyed apart from the feature's own ids, which may read alike (INV-001)
    for o in m.get("owner", []):
        scope_rows.append(_row(sh, sh.key("owner:" + o["id"]), o["id"], o["text"], _meta(o["note"]),
                               gap=S["owner_open"] if o["open"] else None, state_gap=o["open"], tag="owner"))
    if scope_rows:
        out.append(_section(1, "scope", S["sec_scope"], S["hint_scope"], scope_rows))
    # 2 what the agent decided
    rows: List[Dict[str, Any]] = []
    folded: List[Dict[str, Any]] = []
    closely = m["_closely"]
    for d in m["decisions"]:
        k = sh.key(d["id"])
        meta = _meta(d["who_label"], d["question"])
        if d.get("changed"):
            meta.append(f"{S['fld_you_said']}: {d['changed']['said']} \u00b7 {S['fld_why']}: {d['changed']['why']}")
        row = _row(sh, k, d["id"], d["answer"], meta, state_gap=bool(d.get("changed")))
        (rows if d["who"] != "user" else folded).append(row)
        if d["who"] == "user":
            row["counted"] = False
    for a in m["assumptions"]:
        k = sh.key(a["id"])
        rows.append(_row(sh, k, a["id"], a["text"], _meta(f"{S['risk_word']} {a['risk_label']}"), tag=a["risk"]))
    for q in m["questions"]:
        k = sh.key(q["id"])
        rows.append(_row(sh, k, q["id"], q["text"], _meta(S["proposed_default"], q["question"]), title=q["question"]))
    label = (S["fold_decided"].format(n=len(folded)) + " · " + " · ".join(r["text"] for r in folded)) if folded else ""
    out.append(_section(2, "decided", S["sec_decided"], S["hint_decided"], rows, _fold(label, folded) if folded else None))
    # 3 what counts as done
    req_rows, rest = [], []
    for r in m["requirements"]:
        rid = r["id"]
        k = sh.key(rid)
        tests = [x for x in m["tests"] if rid in x["reqs"]]
        subs = [_test_sub(sh, x) for x in tests]
        gap = S["no_test_line"] if m["gap_no_test"].get(rid) else None
        hot = any(rid in t["reqs"] and t["id"] in closely for t in m["tasks"])
        opened = bool(gap or hot)
        extra = []
        for sb in subs:
            extra += [sb["k"], sb["criterion_k"]] + [s["k"] for s in sb["steps"]]
        row = _row(sh, k, rid, r["text"], subs=subs, gap=gap, state_gap=bool(gap), extra_targets=extra, opened=opened)
        (req_rows if opened else rest).append(row)
    known = {r["id"] for r in m["requirements"]}
    loose = [x for x in m["tests"] if not any(r in known for r in x["reqs"])]
    for x in loose:
        sb = _test_sub(sh, x)
        extra = [sb["criterion_k"]] + [s["k"] for s in sb["steps"]]
        req_rows.append(_row(sh, sb["k"], x["id"], x["title"], subs=[sb], extra_targets=extra, tag="test"))
    label = (S["fold_reqs"].format(n=len(rest)) + " · " + ", ".join(r["id"] for r in rest)) if rest else ""
    out.append(_section(3, "criteria", S["sec_criteria"], S["hint_criteria"], req_rows, _fold(label, rest) if rest else None))
    # 4 where it is risky
    risky, calm = [], []
    for x in m["tasks"]:
        d = m.get("task_details", {}).get(x["id"], {})
        k = sh.key(x["id"])
        meta = _meta(f"{S['risk_word']} {x['risk_label']}", ", ".join(d.get("scope") or []),
                     S["review_required_line"] if d.get("human_review") == "required" else "")
        row = _row(sh, k, x["id"], x["purpose"], meta, counted=x["risk"] == "high")
        (risky if x["risk"] == "high" else calm).append(row)
    for c in m["impact"]:
        k = sh.key(c["id"])
        row = _row(sh, k, c["id"], c["uses"], _meta(c["where"], c["relation_label"], c["covered"]), tag="impact",
                   counted=c["relation"] != "unrelated")
        (calm if c["relation"] == "unrelated" else risky).append(row)
    label = (S["fold_other"].format(n=len(calm)) + " · " + ", ".join(r["id"] for r in calm)) if calm else ""
    out.append(_section(4, "risky", S["sec_risky"], S["hint_risky"], risky, _fold(label, calm) if calm else None))
    # 5 what is new
    new_rows = []
    for i, p in enumerate(m["introduces"], 1):
        k = sh.key(f"NEW-{i}")
        new_rows.append(_row(sh, k, f"NEW-{i}", p["part"], _meta(p["for"], f"{S['new_existing']}: {p['existing']}",
                                                                 f"{S['new_why']}: {p['why']}"), part="", title=p["part"],
                             tag="new"))
    out.append(_section(5, "new", S["sec_new"], S["hint_new"] if new_rows else S["hint_new_none"], new_rows))
    return out


# ---------------------------------------------------------------- the second review

def _before_after(sh: Sheet, c: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    now_text = sh.m["round_texts"].get(c["key"])
    before = c.get("before")
    if before is None or now_text is None or before == now_text:
        return None, None
    return before, now_text


def round_section(sh: Sheet, rnd: Dict[str, Any]) -> Dict[str, Any]:
    S = sh.S
    rows = []
    for c in rnd["comments"]:
        rid, _, part = c["key"].partition(":")
        key = sh.ob.key(sh.scope, rid, part)
        mine = c["wrong"] + ((" → " + c["change"]) if c.get("change") else "")
        resp = c.get("response")
        before, after = _before_after(sh, c)
        row = _row(sh, key, c["id"], mine, [], kind="round", title=c["wrong"], part=part,
                   actions=[("ok", S["act_done"]), ("comment", S["act_again"])])
        row["round"] = {"response": resp["text"] if resp else "", "before": before, "after": after,
                        "wrong": c["wrong"], "change": c.get("change", "")}
        rows.append(row)
    return _section(0, "round", S["sec_round"], S["hint_round"], rows)


def _changed_keys(sh: Sheet, rnd: Dict[str, Any], sections: List[Dict[str, Any]]) -> set:
    """Rows whose record in the real plan files differs from the previous request. A planted row is in no plan file."""
    old = rnd.get("digests") or {}
    now = sh.m["digests"]
    changed_ids = {i for i, d in now.items() if old.get(i) != d}
    out = set()
    for sec in sections:
        for row in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else []):
            ids = {row["id"]} | {s["id"] for s in row["subs"]}
            if ids & changed_ids:
                out.add(row["k"])
    return out


def pick_rechecks(sh: Sheet, rnd: Dict[str, Any], sections: List[Dict[str, Any]]) -> List[str]:
    """The keys of the rows to look at again: the changed ones, then RECHECK others picked by a seeded draw. A drill
    row takes one of the RECHECK places, so the number does not depend on whether a drill is on."""
    changed = _changed_keys(sh, rnd, sections)
    every = [r["k"] for sec in sections for r in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else []) if r["counted"]
             or sec["key"] in ("criteria",)]
    every = [k for k in dict.fromkeys(every) if k not in changed]
    seed = int(hashlib.sha1(f"{sh.m['hash']}:{rnd['n']}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    picks: List[str] = []
    planted = redpill.planted_id(sh.feature)
    if planted:
        for sec in sections:
            for row in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else []):
                ids = {row["id"]} | {s["id"] for s in row["subs"]}
                if planted in ids and row["k"] not in changed:
                    picks.append(row["k"])
                    break
            if picks:
                break
    pool = [k for k in every if k not in picks]
    rng.shuffle(pool)
    picks += pool[:max(0, RECHECK - len(picks))]
    order = [r["k"] for sec in sections for r in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else [])]
    return sorted(changed | set(picks), key=lambda k: order.index(k) if k in order else len(order))


def again_sections(sh: Sheet, rnd: Dict[str, Any]) -> List[Dict[str, Any]]:
    S = sh.S
    base = design_sections(sh)
    keys = pick_rechecks(sh, rnd, base)
    by_key = {r["k"]: r for sec in base for r in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else [])}
    again = [dict(by_key[k], opened=True, counted=True) for k in keys if k in by_key]
    out = [round_section(sh, rnd), _section(6, "again", S["sec_again"], S["hint_again"], again)]
    for sec in base:
        rows = sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else [])
        if not rows:
            continue
        copy = []
        for r in rows:
            c = dict(r)
            c["counted"] = False
            copy.append(c)
        out.append(_section(sec["n"], sec["key"], sec["title"], "", [], {"label": f"{sec['n']} {sec['title']} · "
                                                                              + S["fold_rows"].format(n=len(rows)),
                                                                      "rows": copy, "section": True}))
    return out


# ---------------------------------------------------------------- the final approval

def final_sections(sh: Sheet) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    m, S = sh.m, sh.S
    out: List[Dict[str, Any]] = []
    passed = sum(1 for x in m["tests"] if x["result_class"] == "pass")
    total = len(m["tests"])
    rows, rest = [], []
    for r in m["requirements"]:
        rid = r["id"]
        tests = [x for x in m["tests"] if rid in x["reqs"]]
        subs = [_test_sub(sh, x, True) for x in tests]
        ok = bool(tests) and all(x["result_class"] == "pass" for x in tests)
        gap = S["no_test_line"] if m["gap_no_test"].get(rid) else None
        waiting = any(sb["human"] and sb["result_class"] != "pass" for sb in subs)
        extra = []
        for sb in subs:
            extra += [sb["criterion_k"]] + [s["k"] for s in sb["steps"]]
        acts = [("ok", S["act_ok"]), ("comment", S["act_comment"])]
        if waiting:
            acts = [("enter", S["act_enter_result"]), ("comment", S["act_comment"])]
        row = _row(sh, sh.key(rid), rid, r["text"], subs=subs, gap=gap, state_gap=bool(gap or not ok), actions=acts,
                   decision=bool(waiting), extra_targets=extra, opened=not ok, counted=not ok)
        row["done"] = ok
        (rest if ok else rows).append(row)
    label = (S["fold_reqs_passed"].format(n=len(rest), t=len({s["id"] for r in rest for s in r["subs"]}))) if rest else ""
    for r in rest:
        r["counted"] = False
    out.append(_section(1, "approved", S["sec_approved"], S["hint_approved"].format(sha=m["sha"]), rows,
                        _fold(label, rest) if rest else None, summary=S["passed_of"].format(a=passed, b=total)))
    # 2 what was not confirmed
    unv = []
    for i, text in enumerate(m["not_verified"], 1):
        unv.append(_row(sh, sh.key(f"UNV-{i}"), f"UNV-{i}", text, [], actions=[("ok", S["act_accept"]), ("comment", S["act_comment"])],
                        decision=True, tag="env", title=text))
    for x in m["tests"]:
        if x["result_class"] in ("notrun", "stale") and not _is_human(sh, x):
            unv.append(_row(sh, sh.key(x["id"]), x["id"], x["title"], _meta(_plain(x["result"])),
                            actions=[("ok", S["act_accept"]), ("comment", S["act_comment"])], decision=True,
                            title=x["title"]))
    out.append(_section(2, "unverified", S["sec_unverified"], S["hint_unverified"], unv))
    # 3 hook: tests that changed after they passed
    changed = changed_after_pass(sh.feature)
    if changed:
        rows3 = [_row(sh, sh.key(c["id"]), c["id"], c["title"], _meta(c.get("meta")), decision=True,
                      actions=[("ok", S["act_accept"]), ("revert", S["act_revert"])]) for c in changed]
        out.append(_section(3, "changed", S["sec_changed"], S["hint_changed"], rows3))
    # 4 findings
    frows = []
    findings = (m.get("findings") or {}).get("rows", [])
    for f in findings:
        tester = bool(f.get("test"))
        acts = ([("accept", S["act_risk"]), ("dismiss", S["act_not_defect"]), ("fix", S["act_fix"])] if tester
                else [("keep", S["act_keep"]), ("remove", S["act_remove"])])
        decided = f["decided"] if not f["open"] else ""
        frow = _row(sh, sh.key(f["id"]), f["id"], f["text"] if tester else f["what"],
                    _meta(S["src_tester"] if tester else S["src_review"], f["place"], decided), actions=acts if f["open"] else
                    [("comment", S["act_comment"])], decision=f["open"], title=f["what"])
        frows.append(frow)
    out.append(_section(4 if changed else 3, "findings", S["sec_findings"], S["hint_findings"], frows))
    # behaviour before and after, when a test is set to compare it
    beh = behaviour_table(sh)
    if beh:
        out.append(_section(0, "behaviour", S["sec_behaviour"], S["hint_behaviour"], [], table=beh))
    # 5 size
    out.append(_section(5 if changed else 4, "size", S["sec_size"], "", [], table=size_table(sh)))
    renumber(out)
    return out, {"passed": passed, "total": total}


def renumber(sections: List[Dict[str, Any]]) -> None:
    for i, sec in enumerate([s for s in sections if s["key"] != "round"], 1):
        sec["n"] = i if sec["key"] not in ("again",) else sec["n"]


def changed_after_pass(feature: Any) -> List[Dict[str, Any]]:
    """Hook: tests whose file changed after the test first passed. The data is built on another branch; until it is
    here the section is left out. Return rows of {id, title, meta} to show it."""
    return []


def behaviour_table(sh: Sheet) -> Optional[Dict[str, Any]]:
    from runtime.verification import behaviour

    found = behaviour.rows(sh.feature)
    if not found:
        return None
    S, lang = sh.S, sh.m["lang"]
    body: List[List[str]] = []
    for r in found:
        c = r["compare"]
        state = S["beh_" + r["state"]] if r["state"] in ("changed", "preserved") else S["beh_not_compared"]
        what = behaviour.delta(lang, c) if r["state"] in ("changed", "preserved") else behaviour.why_not(lang, r)
        if not r["expect"]:
            expected = "-"
        else:
            expected = S["beh_unexpected_" + r["expect"]] if r["unexpected"] else S["beh_as_planned"]
        body.append([f"{r['test']['id']} {r['test'].get('title') or ''}", state, what, expected])
    count = lambda s: sum(1 for r in found if r["state"] == s)
    other = len(found) - count("changed") - count("preserved")
    unexpected = sum(1 for r in found if r["unexpected"])
    total = [S["size_total"], S["beh_counts"].format(c=count("changed"), p=count("preserved"), n=other), "",
             S["beh_unexpected_n"].format(n=unexpected) if unexpected else ""]
    return {"head": [S["beh_test"], S["beh_state"], S["beh_what"], S["beh_expected"]], "rows": body, "total": total}


def size_table(sh: Sheet) -> Optional[Dict[str, Any]]:
    from runtime import size

    data = size.measure(sh.feature)
    if data is None:
        return None
    S = sh.S
    head = [S["size_task"], S["size_files"], S["size_code"], S["size_tests"], S["size_deps"]]
    body: List[List[str]] = []

    def files(sz: Dict[str, Any]) -> int:
        return sum(sz[c][k] for c in ("code", "tests", "locks") for k in ("added", "changed", "deleted"))

    for tk in data["tasks"]:
        sz = tk["size"]
        body.append([f"{tk['id']} {tk['purpose']}", str(files(sz)), f"+{sz['code']['plus']} −{sz['code']['minus']}",
                     f"+{sz['tests']['plus']} −{sz['tests']['minus']}", "-"])
    t = data["total"]
    deps = data["dependencies"]
    new = ", ".join(x["name"] for x in deps["added"]) or S["none"]
    total = [S["size_total"], str(files(t)), f"+{t['code']['plus']} −{t['code']['minus']}",
             f"+{t['tests']['plus']} −{t['tests']['minus']}", new]
    return {"head": head, "rows": body, "total": total}


# ---------------------------------------------------------------- groups

def group_sections(sh: Sheet) -> List[Dict[str, Any]]:
    m, S = sh.m, sh.S
    out: List[Dict[str, Any]] = []
    frows = []
    for c in m["features"]:
        meta = _meta(c.get("verify_alone") and f"{S['fld_verify_alone']}: {c['verify_alone']}",
                     c.get("depends_on") and f"{S['fld_built_on']}: {', '.join(c['depends_on'])}",
                     c.get("state_label") or S["not_started"])
        text = f"{c['title']} · {c['outcome']}" if c.get("outcome") else c["title"]
        frows.append(_row(sh, sh.key(c["key"]), c.get("feature_id") or c["key"], text, meta, counted=False,
                          actions=[], kind="static", title=c["title"]))
    out.append(_section(1, "features", S["kind_feature"] + " / " + S["sec_features"], S["hint_features"], frows))
    drows = [_row(sh, sh.key(d["id"]), d["id"], d["answer"], _meta(d["who_label"], d["question"])) for d in m["decisions"]]
    out.append(_section(2, "shared", S["shared_h"], S["hint_shared"], drows))
    trows = []
    for x in m["tests"]:
        sb = _test_sub(sh, x)
        extra = [sb["criterion_k"]] + [s["k"] for s in sb["steps"]]
        trows.append(_row(sh, sb["k"], x["id"], x["title"], subs=[sb], extra_targets=extra))
    out.append(_section(3, "checks", S["group_checks_h"], S["hint_checks"], trows))
    srows = [_row(sh, sh.key(f"EXCL-{i}"), f"EXCL-{i}", e["item"], _meta(e["reason"]), counted=False, actions=[],
                  kind="static") for i, e in enumerate(m["excluded"], 1)]
    srows += [_row(sh, sh.key(f"UNREAD-{i}"), f"UNREAD-{i}", u["part"], _meta(S["unread"], u["reason"]), counted=False,
                   actions=[], kind="static", state_gap=True) for i, u in enumerate(m["unread"], 1)]
    out.append(_section(4, "excluded", S["excluded_h"], "", srows))
    return out


def choose(sh: Sheet) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    m = sh.m
    if m["group"]:
        return "group", group_sections(sh), {}
    if m["final"]:
        sections, info = final_sections(sh)
        return "final", sections, info
    rnd = m.get("round")
    if rnd and m.get("gate") == "design":
        return "again", again_sections(sh, rnd), {}
    return "first", design_sections(sh), {}
