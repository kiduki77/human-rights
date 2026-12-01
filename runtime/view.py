"""The review page: one self-contained HTML file for a feature or a group.

The page is built from the same view the rendered tables come from. Each table block is produced by the
function `hr render` uses and then passed through `redpill.inject`, so a planted row is in the tree exactly as
it is in the table, and a row that was left out is in neither. The tree never reads a row's links from the plan
files, because a planted row has none. Gaps are counted from the plan files, so a plant cannot create or hide
one.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime import docs, redpill
from runtime.common import fingerprint
from runtime.i18n import lang_of, mark, page_strings, state_label, t, value
from runtime.view_assets import CSS, JS

ID_RE = re.compile(r"[A-Za-z]+-\d+")
FINAL_STATES = ("integrating", "awaiting_final_approval", "ready_to_merge", "completed")
BLOCK_FILE = {"tasks": "overview.md", "results": "overview.md", "steps": "verification.md",
              "decisions": "overview.md"}
HASH_LEN = 8


# ---------------------------------------------------------------- the view

def shown(feature: Any, name: str, text: Optional[str] = None) -> str:
    """A table block as `hr render` writes it, plant included."""
    fn = {"tasks": docs.tasks_block, "results": docs.results_block, "steps": docs.steps_block,
          "decisions": docs.decisions_block}[name]
    return redpill.inject(feature, BLOCK_FILE[name], name, fn(feature) if text is None else text)


def short_id(fid: str) -> str:
    from runtime.state.store import id_number, id_prefix

    return f"{id_prefix(fid)}-{id_number(fid):03d}"


def review_hash(feature: Any) -> str:
    """Hash of what the human approves. It reads the plan files only, never the plant."""
    from runtime.approvals.gates import bundle_hash, design_artifacts

    st = feature.state()
    if st.get("kind") == "group":
        from runtime import groups

        arts = groups.artifacts(feature)
    else:
        arts = dict(design_artifacts(feature))
        if st.get("state") in FINAL_STATES:
            arts["code_tree"] = fingerprint(feature.ws.root).get("code_tree")
    return bundle_hash(arts)[:HASH_LEN]


def gate_of(st: Dict[str, Any]) -> Optional[str]:
    from runtime.cli import GATE_STATES

    return next((g for g, s in GATE_STATES.items() if s == st.get("state")), None)


def _cells(line: str) -> List[str]:
    return [c.strip().replace("\\|", "|") for c in docs.CELL_SPLIT.split(line)[1:-1]]


def _tables(text: str) -> List[List[List[str]]]:
    """Body rows of every table in a block (header and separator rows left out)."""
    found: List[List[List[str]]] = []
    cur: Optional[List[List[str]]] = None
    for line in text.split("\n"):
        if line.startswith("|"):
            if cur is None:
                cur = []
                found.append(cur)
            cur.append(_cells(line))
        else:
            cur = None
    return [[r for r in tb[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)] for tb in found]


def _first_id(cell: str) -> Optional[str]:
    m = docs.ROW_ID.match(cell.strip())
    return m.group(1).upper() if m else None


def _ids(cell: str) -> List[str]:
    return [x.upper() for x in ID_RE.findall(cell or "")]


def _task_rows(lang: str, text: str) -> List[Dict[str, Any]]:
    out = []
    for tb in _tables(text):
        for r in tb:
            tid = _first_id(r[0]) if len(r) == 5 else None
            if not tid:
                continue
            out.append({"id": tid, "purpose": _plain(r[1]), "deps": _ids(r[2]),
                        "risk": docs._raw(lang, "risk", r[3], ("low", "medium", "high")), "risk_label": r[3],
                        "status": r[4]})
    return out


def _result_rows(lang: str, text: str) -> List[Dict[str, Any]]:
    steps_note = re.escape(t(lang, "see_steps", n="@@")).replace("@@", r"\d+")
    out = []
    for tb in _tables(text):
        for r in tb:
            tid = _first_id(r[1]) if len(r) in (6, 7) else None
            if not tid:
                continue
            title = re.sub(r"^\[?" + re.escape(tid) + r"\]?\s*", "", r[1].strip(), flags=re.I)
            criteria, _, connects = r[3].partition("<br>")
            criteria = re.sub(r"\s*" + steps_note + r"\s*$", "", criteria)
            out.append({"id": tid, "title": _plain(title), "link": r[0], "reqs": _ids(r[0]), "runner": r[2],
                        "criteria": criteria, "connects": connects.strip(), "result": r[4],
                        "result_class": _result_class(lang, r[4]),
                        "evidence": r[5], "binding": r[6] if len(r) == 7 else ""})
    return out


def _result_class(lang: str, cell: str) -> str:
    for key, cls in (("passed", "pass"), ("failed", "fail"), ("stale", "stale"), ("not_run", "notrun"),
                     ("passed_in_substitute", "stale")):
        if cell.startswith(mark(lang, key).split(" (")[0]):
            return cls
    return ""


def _step_rows(text: str) -> Dict[str, List[Dict[str, str]]]:
    out: Dict[str, List[Dict[str, str]]] = {}
    cur: Optional[str] = None
    for line in text.split("\n"):
        if line.startswith("**"):
            cur = _first_id(line.lstrip("*").strip())
            if cur:
                out.setdefault(cur, [])
        elif line.startswith("|") and cur:
            r = _cells(line)
            if len(r) == 3 and r[0].isdigit():
                out[cur].append({"n": r[0], "do": r[1], "expect": r[2]})
    return out


def _decision_rows(lang: str, text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    said: Dict[str, Dict[str, str]] = {}
    decisions: List[Dict[str, Any]] = []
    assumptions: List[Dict[str, Any]] = []
    for tb in _tables(text):
        for r in tb:
            rid = _first_id(r[0]) if r else None
            if not rid:
                continue
            if len(r) == 5:
                said[rid] = {"said": _plain(r[2]), "now": _plain(r[3]), "why": _plain(r[4])}
            elif len(r) == 4:
                decisions.append({"id": rid, "question": _plain(r[1]), "answer": _plain(r[2]), "who_label": r[3],
                                  "who": docs._raw(lang, "decided_by", r[3], ("user", "default", "code", "group"))})
            elif len(r) == 3:
                assumptions.append({"id": rid, "text": _plain(r[1]), "risk_label": r[2],
                                    "risk": docs._raw(lang, "risk", r[2], ("low", "medium", "high"))})
    for d in decisions:
        d["changed"] = said.get(d["id"])
    return decisions, assumptions


def _plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text or "")
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", text).strip()


def _focus(feature: Any, blocks: Dict[str, str]) -> Dict[str, Any]:
    text = "\n".join(f"<!-- hr:{k}:start -->\n{v}\n<!-- hr:{k}:end -->" for k, v in blocks.items())
    raw = docs.focus_block(feature, text).split("\n")
    items = []
    for line in raw:
        m = re.match(r"^- \*\*([A-Za-z]+-\d+)\*\* (.*)$", line)
        if m:
            items.append({"id": m.group(1).upper(), "text": _plain(m.group(2))})
        elif line.startswith("- "):
            items.append({"id": None, "text": _plain(line[2:].replace("`", ""))})
    if not items:
        return {"intro": None, "items": [], "more": None, "none": raw[0] if raw else None}
    tail = [l for l in raw[1:] if l.strip() and not l.startswith("- ")]
    return {"intro": raw[0], "items": items, "more": tail[0] if tail else None, "none": None}


def _sections(text: str) -> List[Tuple[str, str]]:
    parts = re.split(r"^## (.*)$", text, flags=re.M)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def _authored(body: str) -> str:
    body = re.sub(r"<!-- hr:\w+:start -->.*?<!-- hr:\w+:end -->", "", body, flags=re.S)
    return body.split("\n---")[0].strip()


def _mermaid(feature: Any, task_ids: List[str]) -> List[Dict[str, str]]:
    """Mermaid blocks of the design and of the documents of the tasks that are in the shown table."""
    found = []
    sources = [("design.md", feature.dir / "design.md")]
    sources += [(f"tasks/{tid}.md", feature.dir / "tasks" / f"{tid}.md") for tid in task_ids]
    for name, path in sources:
        if not path.is_file():
            continue
        for m in docs.MERMAID_RE.finditer(path.read_text(encoding="utf-8")):
            found.append({"source": name, "code": m.group(1).strip()})
    return found


def _task_details(real: Optional[Dict[str, Any]], planted: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """What the card of a task shows beyond its table row: from the plan, or for an added row from the plant."""
    if real:
        sc = real.get("scope") or {}
        scope = list(dict.fromkeys([str(x) for x in (sc.get("paths") or [])] + [str(x) for x in (sc.get("modules") or [])]))
        crit = [str(a.get("text") if isinstance(a, dict) else a) for a in real.get("acceptance_criteria") or []]
        return {"scope": scope, "acceptance": crit, "human_review": real.get("human_review")}
    return dict(planted or {})


def _test_details(real: Optional[Dict[str, Any]], planted: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if real:
        return {"type": real.get("type"), "how": real.get("command") or real.get("procedure") or ""}
    return dict(planted or {})


def _plan_details(feature: Any, m: Dict[str, Any]) -> None:
    tasks = {x["id"]: x for x in feature.task_graph().get("tasks", [])}
    tests = {x["id"]: x for x in feature.test_plan().get("tests", [])}
    m["task_details"] = {x["id"]: _task_details(tasks.get(x["id"]), redpill.planted_details(feature, x["id"]))
                         for x in m.get("tasks", [])}
    m["test_details"] = {x["id"]: _test_details(tests.get(x["id"]), redpill.planted_details(feature, x["id"]))
                         for x in m["tests"]}


def _gaps_real(feature: Any, st: Dict[str, Any]) -> Tuple[Dict[str, bool], Dict[str, bool]]:
    """From the plan files: must requirements no test covers, tasks no requirement explains."""
    from runtime.verification.plan_check import check_plan

    req, graph, plan = feature.requirements(), feature.task_graph(), feature.test_plan()
    cov = check_plan(req, graph, plan, st.get("mode") or "L3")["coverage"]
    reqs = {r["id"]: not cov.get(r["id"], {}).get("tests") for r in req.get("requirements", [])
            if r.get("priority", "must") == "must"}
    tasks = {x["id"]: not x.get("requirement_ids") for x in graph.get("tasks", [])}
    return reqs, tasks


def _findings(feature: Any, lang: str, st: Dict[str, Any], test_ids: set) -> Dict[str, Any]:
    """Review findings on the written code, and what the tester reported. The tester's findings of a test that is
    not in the shown table are left out, so a row the table lacks is not named anywhere on the page."""
    from runtime import review

    data = review.load(feature)
    rows: List[Dict[str, Any]] = []
    summary = None
    none = None
    if st.get("mode") in ("L2", "L3") and st.get("state") in FINAL_STATES and data["reviews"]:
        last = data["reviews"][-1]
        current = last.get("code_tree") == fingerprint(feature.ws.root).get("code_tree")
        summary = t(lang, "review_done" if current else "review_stale", id=last["id"], who=str(last.get("by")),
                    sha=str(last.get("commit_sha") or "-")[:10], files=len(last.get("files_read") or []),
                    n=len(last.get("findings") or []))
        code = review._code(data["findings"])
        for x in code:
            what = f"{value(lang, 'finding_kind', x['kind'])}. {x.get('what', '')}"
            if x.get("existing"):
                what += " (" + t(lang, "review_existing", place=x["existing"]) + ")"
            rows.append({"id": x["id"], "file": x["file"], "place": review._place(x), "what": what,
                         "decided": _plain(docs._decided(lang, x)), "test": None, "open": not x.get("disposition")})
        if current and not code:
            none = t(lang, "review_none")
    for x in review._tester(data["findings"]):
        if x["test"] not in test_ids:
            continue
        rows.append({"id": x["id"], "file": None, "place": f"{x['test']} ({x['run']})",
                     "what": f"{t(lang, 'tester_found')}. {x['what']}", "decided": _plain(docs._decided(lang, x)),
                     "test": x["test"], "run": x["run"], "text": x["what"], "open": not x.get("disposition")})
    if not rows and summary is None:
        return {}
    return {"summary": summary, "rows": rows, "none": none}


def _owner_task(file: str, graph: Dict[str, Any], shown_ids: set) -> Optional[str]:
    from runtime import size

    for x in graph.get("tasks", []):
        if x["id"] not in shown_ids:
            continue
        for p in (x.get("scope") or {}).get("paths") or []:
            p = str(p).replace("\\", "/")
            if file == p or file.startswith(p.rstrip("/") + "/") or size.matches(file, [p]):
                return x["id"]
    return None


def build(feature: Any, root: bool = True) -> Dict[str, Any]:
    st = feature.state()
    lang = lang_of(feature.ws)
    group = st.get("kind") == "group"
    gate = gate_of(st)
    m: Dict[str, Any] = {"id": short_id(feature.id), "full_id": feature.id, "title": st.get("title") or feature.id,
                         "lang": lang, "group": group, "state": st["state"], "mode": st.get("mode"),
                         "state_label": state_label(lang, st["state"], st["state"].replace("_", " ")),
                         "gate": gate, "hash": review_hash(feature), "final": st["state"] in FINAL_STATES}
    overview = feature.dir / "overview.md"
    secs = _sections(overview.read_text(encoding="utf-8")) if overview.is_file() else []
    m["conclusion"] = _authored(secs[0][1]) if secs else ""
    m["authored_decision"] = _authored(secs[-1][1]) if len(secs) > 2 else ""
    from runtime.state.machine import next_human_decision

    m["decision"] = next_human_decision(feature, st, lang)
    if group:
        m = _group_part(feature, st, lang, m)
        m["_feature"] = feature
        if root:
            from runtime import view_sheet

            view_sheet.extend_model(feature, m, st, lang)
            m["sha"] = ""
        return m
    tasks_text, results_text = shown(feature, "tasks"), shown(feature, "results")
    steps_text, decisions_text = shown(feature, "steps"), shown(feature, "decisions")
    m["tasks"] = _task_rows(lang, tasks_text)
    m["tests"] = _result_rows(lang, results_text)
    _plan_details(feature, m)
    m["steps"] = _step_rows(steps_text)
    m["decisions"], m["assumptions"] = _decision_rows(lang, decisions_text)
    m["focus"] = _focus(feature, {"tasks": tasks_text, "decisions": decisions_text})
    m["requirements"] = [{"id": r["id"], "text": r.get("text", ""), "priority": r.get("priority", "must"),
                          "acceptance": [{"id": a.get("id"), "text": a.get("text", "")} for a in r.get("acceptance", [])]}
                         for r in feature.requirements().get("requirements", [])]
    m["gap_no_test"], m["gap_no_requirement"] = _gaps_real(feature, st)
    graph = feature.task_graph()
    real_reqs = {x["id"]: x.get("requirement_ids") or [] for x in graph.get("tasks", [])}
    by_id = {x["id"]: x for x in m["tasks"]}
    for task in m["tasks"]:
        if task["id"] in real_reqs:
            task["reqs"] = list(real_reqs[task["id"]])
        else:
            inherited: List[str] = []
            for d in task["deps"]:
                for r in real_reqs.get(d) or (by_id.get(d) or {}).get("reqs", []):
                    if r not in inherited:
                        inherited.append(r)
            task["reqs"] = inherited
    m["diagrams"] = _mermaid(feature, [x["id"] for x in m["tasks"]])
    m["size"] = docs.size_block(feature) if m["final"] else None
    m["findings"] = _findings(feature, lang, st, {x["id"] for x in m["tests"]})
    m["_feature"] = feature
    if root:
        from runtime import view_sheet

        view_sheet.extend_model(feature, m, st, lang)
        m["sha"] = (fingerprint(feature.ws.root).get("commit_sha") or "")[:10]
    if m["findings"]:
        shown_ids = {x["id"] for x in m["tasks"]}
        for row in m["findings"]["rows"]:
            row["task"] = _owner_task(row["file"], graph, shown_ids) if row["file"] else None
    return m


def _group_part(feature: Any, st: Dict[str, Any], lang: str, m: Dict[str, Any]) -> Dict[str, Any]:
    from runtime import groups

    split = groups.split_of(feature)
    shared_text = docs._decision_tables(lang, split.get("shared_decisions") or [], [])
    m["decisions"], m["assumptions"] = _decision_rows(lang, shared_text)
    m["focus"] = _focus(feature, {"decisions": shared_text})
    results_text = shown(feature, "results")
    m["tests"] = _result_rows(lang, results_text)
    _plan_details(feature, m)
    m["steps"] = _step_rows(shown(feature, "steps"))
    m["excluded"] = [{"item": str(e.get("item")), "reason": str(e.get("reason"))} for e in split.get("excluded") or []]
    m["unread"] = [{"part": str(u.get("ref")), "reason": str(u.get("reason"))}
                   for u in (split.get("source") or {}).get("unread") or []]
    kids = []
    rows = {r["key"]: r for r in groups.children_of(feature, st)}
    for spec in sorted(split.get("children", []), key=lambda c: groups._order(feature).index(c["key"])
                       if c.get("key") in groups._order(feature) else 999):
        row = rows.get(spec.get("key"))
        entry: Dict[str, Any] = {"key": spec.get("key"), "title": spec.get("title") or spec.get("key"),
                                 "outcome": spec.get("outcome"), "verify_alone": spec.get("verify_alone"),
                                 "depends_on": spec.get("depends_on") or [], "scope": None, "state_label": None}
        if row:
            child = feature.ws.resolve(row["feature_id"])
            entry["state_label"] = state_label(lang, row["state"], row["state"].replace("_", " "))
            entry["mode"] = row["mode"]
            entry["feature_id"] = short_id(row["feature_id"])
            entry["scope"] = build(child, root=False)
            entry["page"] = _relative_page(feature, child)
        kids.append(entry)
    m["features"] = kids
    return m


def _relative_page(feature: Any, child: Any) -> Optional[str]:
    import os

    page = child.dir / "review.html"
    return os.path.relpath(str(page), str(feature.dir)).replace(os.sep, "/") if page.is_file() else None



# ---------------------------------------------------------------- the outline and the page

def esc(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def inline(text: Any) -> str:
    s = esc(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", "" if text is None else str(text)))
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)


def _risk_cls(risk: str) -> str:
    return "risk-" + risk if risk in ("low", "medium", "high") else ""


def _prepare(m: Dict[str, Any]) -> None:
    m["_closely"] = {x["id"] for x in m["focus"]["items"] if x["id"]}
    by_task: Dict[str, List[Dict[str, Any]]] = {}
    by_test: Dict[str, List[Dict[str, Any]]] = {}
    loose: List[Dict[str, Any]] = []
    for f in (m.get("findings") or {}).get("rows", []):
        if f.get("test"):
            by_test.setdefault(f["test"], []).append(f)
        elif f.get("task"):
            by_task.setdefault(f["task"], []).append(f)
        else:
            loose.append(f)
    m["_findings_by_task"], m["_findings_loose"], m["_tester_by_test"] = by_task, loose, by_test


class Outline:
    """The nodes of the plan and their outline. Every kind of node goes through `node` and `item`."""

    def __init__(self, S: Dict[str, str]):
        self.S = S
        self.nodes: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def key(scope: str, rid: str, part: str = "") -> str:
        return f"{scope}:{rid}" + (f":{part}" if part else "")

    def keys(self, scope: str, ids: List[str]) -> List[str]:
        return [self.key(scope, i) for i in ids]

    def node(self, scope: str, kind: str, rid: str, title: str, part: str = "", editable: bool = True,
             chips: Optional[List[List[str]]] = None, gaps: Optional[List[str]] = None, closely: bool = False,
             fields: Optional[List[List[Any]]] = None, links: Optional[List[List[Any]]] = None,
             subs: Optional[List[str]] = None, trace: Optional[List[List[Any]]] = None) -> str:
        key = self.key(scope, rid, part)
        title = (title or "").strip() or "-"
        if key not in self.nodes:
            node = {"k": key, "id": rid, "kind": kind, "part": part, "title": title, "scope": scope,
                    "ed": editable, "chips": chips or [], "gaps": gaps or [], "closely": closely,
                    "fields": fields or [], "subs": subs or [],
                    "links": [[l[0], list(dict.fromkeys(l[1]))] for l in (links or []) if l[1]]}
            if trace is not None:
                node["trace"] = [[t[0], t[1], list(dict.fromkeys(t[2]))] for t in trace]
            self.nodes[key] = node
        return key

    def item(self, key: Optional[str], kids: str, open_: bool, level: int, label: str = "",
             content: bool = False) -> str:
        """One line of the outline. A section holds items. An item with `content` shows its own content when
        it is opened, and holds no further lines."""
        S = self.S
        n = self.nodes.get(key) if key else None
        aria = f" aria-expanded=\"{'true' if open_ else 'false'}\"" if (kids or content) else ""
        if n is None:
            line = f"<span class=\"ttl section\">{esc(label)}</span>"
            attrs = ""
        else:
            marks = ""
            if n["gaps"]:
                marks += f"<span class=\"mk gap\"><span aria-hidden=\"true\">&#9888;</span> {esc(S['mark_gap'])}</span>"
            if n["closely"]:
                marks += (f"<span class=\"mk closely\"><span aria-hidden=\"true\">&#9670;</span> "
                          f"{esc(S['mark_closely'])}</span>")
            marks += "<span class=\"mk cm\" hidden></span><span class=\"mk seen\" hidden></span>"
            line = (f"<span class=\"rid\">{esc(n['id'])}</span> <span class=\"ttl\" title=\"{esc(n['title'])}\">"
                    f"{esc(n['title'])}</span><span class=\"marks\">{marks}</span>")
            attrs = (f" data-k=\"{esc(key)}\" data-kind=\"{esc(n['kind'])}\""
                     + (" data-gap=\"1\"" if n["gaps"] else "") + (" data-closely=\"1\"" if n["closely"] else ""))
        if kids:
            group = f"<ul role=\"group\"{'' if open_ else ' hidden'}>{kids}</ul>"
        elif content:
            group = f"<div class=\"ocontent\"{'' if open_ else ' hidden'}></div>"
        else:
            group = ""
        return (f"<li role=\"treeitem\" class=\"item\"{aria} aria-level=\"{level}\" aria-selected=\"false\" "
                f"tabindex=\"-1\"{attrs}><div class=\"line\"><span class=\"tw\" aria-hidden=\"true\"></span>"
                f"{line}</div>{group}</li>")


def _chip(text: str, cls: str = "") -> List[str]:
    return [_plain(text), cls]


def _scope_tree(ob: Outline, m: Dict[str, Any], editable: bool, level: int, spec: Optional[Dict[str, Any]] = None,
                root: bool = True) -> str:
    """The outline of one feature: its requirements, then its tasks, tests, decisions and assumptions.

    A requirement item shows, when opened, each acceptance criterion with the tests whose pass criterion names it,
    then the tests for the requirement that name none, then its tasks. Tasks and tests are linked to requirements
    only, from the requirement column of the shown table and from the task links. A row that has no link in the
    plan files (a planted row) is handled like any other.
    """
    S = ob.S
    scope = m["id"]
    _prepare(m)
    closely = m["_closely"]
    reqs = m.get("requirements", [])
    req_ids = [r["id"] for r in reqs]
    known = set(req_ids)
    req_text = {r["id"]: r["text"] for r in reqs}
    ac_text = {a["id"].upper(): a["text"] for r in reqs for a in r["acceptance"]}
    tests_of: Dict[str, List[str]] = {r: [x["id"] for x in m["tests"] if r in x["reqs"]] for r in req_ids}
    tasks_of: Dict[str, List[str]] = {r: [x["id"] for x in m.get("tasks", []) if r in x["reqs"]] for r in req_ids}
    naming = {x["id"]: [a for a in _ids(x["criteria"]) if a in ac_text] for x in m["tests"]}
    by_task = {x["id"]: x for x in m.get("tasks", [])}
    dependents: Dict[str, List[str]] = {}
    for x in m.get("tasks", []):
        for d in x["deps"]:
            dependents.setdefault(d, []).append(x["id"])
    gap_test, gap_req = m.get("gap_no_test", {}), m.get("gap_no_requirement", {})

    for r in reqs:
        rid = r["id"]
        trace: List[List[Any]] = []
        used: set = set()
        for a in r["acceptance"]:
            named = [t for t in tests_of[rid] if a["id"].upper() in naming[t]]
            used |= set(named)
            trace.append(["ac", ob.key(scope, a["id"]), ob.keys(scope, named)])
        trace.append(["tests", None, ob.keys(scope, [t for t in tests_of[rid] if t not in used])])
        trace.append(["tasks", None, ob.keys(scope, tasks_of[rid])])
        ob.node(scope, "requirement", rid, r["text"], editable=editable,
                chips=[_chip(S.get("prio_" + r["priority"], r["priority"]), "prio")],
                gaps=["gap_no_test"] if gap_test.get(rid) else [],
                links=[["rel_criteria", ob.keys(scope, [a["id"] for a in r["acceptance"]])],
                       ["rel_tasks", ob.keys(scope, tasks_of[rid])], ["rel_tests", ob.keys(scope, tests_of[rid])]],
                subs=ob.keys(scope, [a["id"] for a in r["acceptance"]]), trace=trace)
        for a in r["acceptance"]:
            ob.node(scope, "acceptance", a["id"], a["text"], editable=editable,
                    links=[["rel_requirement", [ob.key(scope, rid)]],
                           ["rel_tests", ob.keys(scope, [t for t in tests_of[rid] if a["id"].upper() in naming[t]])]])
    for x in m.get("tasks", []):
        rs = [r for r in x["reqs"] if r in known]
        found = m["_findings_by_task"].get(x["id"], [])
        d = m.get("task_details", {}).get(x["id"], {})
        waits = [f"{dep} {by_task[dep]['purpose']}" for dep in x["deps"] if dep in by_task and dep != x["id"]]
        hr = str(d.get("human_review") or "none")
        fields: List[List[Any]] = [["fld_scope", d.get("scope") or [S["none"]]],
                                   ["fld_acceptance", d.get("acceptance") or [S["none"]]],
                                   ["fld_human_review", S.get("hr_" + hr, hr)],
                                   ["fld_depends_on", waits or [S["none"]]]]
        if found:
            fields.append(["fld_findings", [f"{f['id']} {f['place']}: {f['what']} ({f['decided']})" for f in found]])
        ob.node(scope, "task", x["id"], x["purpose"], editable=editable,
                chips=[_chip(x["risk_label"], _risk_cls(x["risk"])), _chip(x["status"], "status")],
                gaps=["gap_no_requirement"] if gap_req.get(x["id"]) else [], closely=x["id"] in closely,
                fields=fields,
                links=[["rel_depends_on", ob.keys(scope, [d for d in x["deps"] if d in by_task])],
                       ["rel_dependents", ob.keys(scope, dependents.get(x["id"], []))],
                       ["rel_requirements", ob.keys(scope, rs)],
                       ["rel_tests_same", ob.keys(scope, [t for r in rs for t in tests_of[r]])]])
    for x in m["tests"]:
        rs = [r for r in x["reqs"] if r in known]
        steps = m["steps"].get(x["id"], [])
        crit = _plain(x["criteria"])
        d = m.get("test_details", {}).get(x["id"], {})
        covers = [f"{r} {req_text[r]}" for r in rs] + [f"{a} {ac_text[a]}" for a in naming[x["id"]]]
        fields = [["fld_pass_criteria", crit], ["fld_type", str(d.get("type") or S["none"])],
                  ["fld_how", str(d.get("how") or S["none"])], ["fld_covers", covers or [S["none"]]]]
        if x.get("connects"):
            fields.insert(1, ["fld_connects", x["connects"]])
        tester = m["_tester_by_test"].get(x["id"], [])
        ev = _plain(x["evidence"])
        if ev and ev != "-":
            fields.append(["fld_evidence", ev])
        if m["group"] and _plain(x["link"]) not in ("", "-"):
            fields.append(["fld_features", _plain(x["link"])])
        if tester:
            fields.append(["fld_tester_findings", [f"{f['id']} ({f['run']}): {f['text']} - {f['decided']}"
                                                   for f in tester]])
        ob.node(scope, "test", x["id"], x["title"], editable=editable,
                chips=[_chip(x["runner"], "runner"), _chip(x["result"], "res-" + (x["result_class"] or "none"))],
                gaps=["gap_tester_open"] if any(f["open"] for f in tester) else [],
                closely=x["id"] in closely, fields=fields,
                links=[["rel_requirements", ob.keys(scope, rs)],
                       ["rel_tasks_same", ob.keys(scope, [t for r in rs for t in tasks_of[r]])]],
                subs=[ob.key(scope, x["id"], "criteria")] + [ob.key(scope, x["id"], "step:" + s["n"]) for s in steps])
        ob.node(scope, "criterion", x["id"], f"{S['pass_criteria']}: {crit}", part="criteria", editable=editable,
                fields=[["fld_pass_criteria", crit]],
                links=[["rel_test", [ob.key(scope, x["id"])]], ["rel_requirements", ob.keys(scope, rs)]])
        for s in steps:
            ob.node(scope, "step", x["id"], f"{S['step'].format(n=s['n'])}: {s['do']}", part="step:" + s["n"],
                    editable=editable, fields=[["fld_do", s["do"]], ["fld_expect", s["expect"]]],
                    links=[["rel_test", [ob.key(scope, x["id"])]]])
    for d in m["decisions"]:
        gaps = (["gap_changed"] if d.get("changed") else []) + (["gap_not_user"] if d["who"] != "user" else [])
        fields = [["fld_answer", d["answer"]]]
        if d.get("changed"):
            fields += [["fld_you_said", d["changed"]["said"]], ["fld_why", d["changed"]["why"]]]
        ob.node(scope, "decision", d["id"], d["question"], editable=editable, chips=[_chip(d["who_label"], "who")],
                gaps=gaps, closely=d["id"] in closely, fields=fields)
    for a in m["assumptions"]:
        ob.node(scope, "assumption", a["id"], a["text"], editable=editable,
                chips=[_chip(a["risk_label"], _risk_cls(a["risk"]))],
                gaps=["gap_assumed_" + a["risk"]] if a["risk"] in ("medium", "high") else [],
                closely=a["id"] in closely)

    def opened(key: str) -> bool:
        n = ob.nodes[key]
        return bool(n["gaps"] or n["closely"])

    def row(i: str, lvl: int) -> str:
        key = ob.key(scope, i)
        return ob.item(key, "", opened(key), lvl, content=True)

    body = "".join(ob.item(ob.key(scope, r["id"]), "", True, level + 1, content=True) for r in reqs)
    if m.get("tasks"):
        body += ob.item(None, "".join(row(x["id"], level + 2) for x in m["tasks"]), True, level + 1, S["sec_tasks"])
    if m["tests"]:
        body += ob.item(None, "".join(row(x["id"], level + 2) for x in m["tests"]), True, level + 1,
                        S["group_checks_h"] if m["group"] else S["sec_tests"])
    if m["decisions"] or m["assumptions"]:
        kids = "".join(row(d["id"], level + 2) for d in m["decisions"])
        kids += "".join(row(a["id"], level + 2) for a in m["assumptions"])
        body += ob.item(None, kids, True, level + 1, S["shared_h"] if m["group"] else S["decisions_h"])
    if not root:
        return body
    fields = [["fld_state", m["state_label"]]]
    if spec:
        for key, lab in (("outcome", "fld_outcome"), ("verify_alone", "fld_verify_alone")):
            if spec.get(key):
                fields.append([lab, spec[key]])
        if spec.get("depends_on"):
            fields.append(["fld_built_on", ", ".join(spec["depends_on"])])
        fields.append(["fld_page", spec.get("page") or "hr view -f " + m["id"] + " --open"])
    ob.node(scope, "feature", m["id"], m["title"], editable=False,
            chips=[_chip(m["state_label"], "status")] + ([_chip(m["mode"], "mode")] if m["mode"] else []),
            fields=fields, links=[["rel_requirements", ob.keys(scope, req_ids)]])
    return ob.item(ob.key(scope, m["id"]), body, True, level)


def _group_tree(ob: Outline, m: Dict[str, Any]) -> str:
    S = ob.S
    scope = m["id"]
    kids = ""
    feat_keys = []
    for c in m["features"]:
        if c["scope"]:
            kids += _scope_tree(ob, c["scope"], False, 2, c)
            feat_keys.append(ob.key(c["scope"]["id"], c["scope"]["id"]))
        else:
            ob.node(scope, "feature", c["key"], c["title"], editable=False, chips=[_chip(S["not_started"], "status")],
                    fields=[["fld_outcome", c["outcome"] or "-"], ["fld_verify_alone", c["verify_alone"] or "-"]])
            kids += ob.item(ob.key(scope, c["key"]), "", False, 2)
            feat_keys.append(ob.key(scope, c["key"]))
    own = _scope_tree(ob, dict(m, requirements=[], tasks=[]), True, 1, root=False)
    ob.node(scope, "group", m["id"], m["title"], editable=False, chips=[_chip(m["state_label"], "status")],
            fields=[["fld_state", m["state_label"]]], links=[["rel_features", feat_keys]])
    return ob.item(ob.key(scope, m["id"]), kids + own, True, 1)


def _graph_meta(graph: Dict[str, Any]) -> Dict[str, Any]:
    return {"w": graph["w"], "pad": graph["pad"], "gap": graph["lane_gap"],
            "bands": [{k: b[k] for k in ("id", "h", "ch", "open", "toggle")} for b in graph["bands"]],
            "nodes": [{k: n[k] for k in ("k", "x", "y", "w", "h", "band", "role")}
                      for lane in graph["lanes"] for n in lane["nodes"]],
            "edges": [{k: e[k] for k in ("a", "b", "t")} for lane in graph["lanes"] for e in lane["edges"]]}


def _lead(m: Dict[str, Any], S: Dict[str, str], mode: str, info: Dict[str, Any], decisions: int) -> str:
    if mode == "final":
        ap = m.get("design_approval")
        grey = ""
        if ap and ap.get("at"):
            grey = S["design_approved"].format(date=str(ap["at"])[:10], by=ap.get("by") or "-")
            if ap.get("parts"):
                grey += " - " + S["parts_" + ap["parts"]]
        key = "final_lead" if decisions else "final_lead_done"
        big = S[key].format(sha=m.get("sha") or "-", a=info.get("passed", 0), b=info.get("total", 0), n=decisions)
        return (f"<div class=\"lead\"><div class=\"cap\">{esc(S['lead_final'])}</div>"
                f"<blockquote>{esc(grey)}</blockquote><p class=\"big\">{esc(big)}</p></div>")
    quote = f"<blockquote>&ldquo;{esc(m['request'])}&rdquo;</blockquote>" if m.get("request") else ""
    big = f"<p class=\"big\">{esc(m['conclusion'])}</p>" if m.get("conclusion") else ""
    return f"<div class=\"lead\"><div class=\"cap\">{esc(S['lead_request'])}</div>{quote}{big}</div>"


def _rail(S: Dict[str, str], sections: List[Dict[str, Any]]) -> str:
    steps = ""
    for sec in sections:
        fold = sec.get("fold") or {}
        if fold.get("section") or not (sec["rows"] or sec.get("table") or sec["fold"]):
            continue
        steps += (f"<a class=\"step\" href=\"#sec-{esc(sec['n'])}\" data-sec=\"{esc(sec['key'])}\"><span class=\"sn\">{'' if sec['key'] == 'again' else esc(sec['n'])}</span>"
                  f"<span class=\"stt\">{esc(sec['title'])}</span><span class=\"sc\" data-sc=\"{esc(sec['key'])}\"></span></a>")
    for sec in sections:
        if (sec.get("fold") or {}).get("section"):
            steps += (f"<a class=\"step\" href=\"#sec-{esc(sec['n'])}\" data-sec=\"{esc(sec['key'])}\"><span class=\"sn\">{esc(sec['n'])}</span>"
                      f"<span class=\"stt\">{esc(sec['title'])}</span><span class=\"sc\"></span></a>")
    keys = "".join(f"<span><kbd>{k}</kbd>{esc(S[v])}</span>" for k, v in (("j k", "hint_jk"), ("o", "hint_o"), ("c", "hint_c"), ("g", "hint_g")))
    return (f"<nav class=\"rail\" aria-label=\"{esc(S['rail_title'])}\"><p class=\"cap\">{esc(S['rail_title'])}</p>{steps}"
            f"<div class=\"prog\"><div data-prog-text></div><div class=\"pbar\"><i data-prog-bar></i></div></div>"
            f"<div class=\"keys\">{keys}</div></nav>")


def render_html(m: Dict[str, Any]) -> str:
    from runtime import view_graph, view_sheet
    from runtime import view_sheet_html as vh

    S = page_strings(m["lang"])
    ob = Outline(S)
    if m["group"]:
        _group_tree(ob, m)
    else:
        _scope_tree(ob, m, True, 1)
    graph = view_graph.build(S, ob, m)
    sh = view_sheet.Sheet(m, ob, S, m["_feature"])
    mode, sections, info = view_sheet.choose(sh)
    decisions = sum(1 for sec in sections for r in sec["rows"] + (sec["fold"]["rows"] if sec["fold"] else []) if r["decision"])
    body = "".join(vh.section_html(S, sec, mode) for sec in sections)
    lead = _lead(m, S, mode, info, decisions)
    gate_label = {"design": S["gate_design"], "final": S["gate_final"], "split": S["gate_split"]}.get(m["gate"], m["state_label"])
    gate_text = gate_label + (f" · {m['mode']}" if m["mode"] and not m["group"] else "")
    if mode == "again" and m.get("round"):
        gate_text = gate_label + " · " + S["gate_again"].format(n=m["round"]["n"] + 1)
    meta = {"scope": m["id"], "hash": m["hash"], "gate": m["gate"], "mode": mode, "S": S, "nodes": ob.nodes,
            "graph": _graph_meta(graph), "targets": sh.targets}
    meta_json = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(
        ">", "\\u003e").replace("&", "\\u0026")
    kind_id = f"<span class=\"fid\">{esc(m['id'])}</span>"
    copy_approve = S["copy_final"] if mode == "final" else S["copy_approve"]
    notice = (f"<p class=\"hint\" role=\"status\">{esc(S['gate_closed'])}</p>" if not m["gate"] else "")
    return f"""<!doctype html>
<html lang="{esc(m['lang'])}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{esc(S['page_title'].format(id=m['id']))}</title>
<style>{CSS}</style>
</head>
<body>
<a class="skip" href="#sheet">{esc(S['skip'])}</a>
<header class="top">{kind_id}<h1>{esc(m['title'])}</h1><span class="gate">{esc(gate_text)}</span><span class="sp"></span>
<button type="button" class="link" data-show-graph>{esc(S['to_graph'])}</button>
<a class="link" href="{esc(m.get('doc_href') or 'overview.md')}">{esc(S['doc_link'])}</a></header>
<div class="body" id="sheet-view">
{_rail(S, sections)}
<main id="sheet" tabindex="-1">
{notice}
{lead}
{body}
</main>
</div>
<section id="graph-view" hidden aria-label="{esc(S['to_graph'])}">
<div class="gtools"><button type="button" class="btn" data-show-sheet>{esc(S['to_sheet'])}</button>
<button type="button" class="btn" id="zoom-in" aria-label="{esc(S['zoom_in'])}">+</button>
<button type="button" class="btn" id="zoom-out" aria-label="{esc(S['zoom_out'])}">&minus;</button>
<button type="button" class="btn" id="zoom-fit">{esc(S['fit'])}</button>
<span class="legend"><span class="lg" aria-hidden="true"></span>{esc(S['legend_trace'])}
<span class="lg dep" aria-hidden="true"></span>{esc(S['legend_dep'])}</span>
<span>{esc(S['graph_hint'])}</span></div>
<div class="stage" id="stage">{view_graph.svg(graph, S, ob.nodes)}
<svg id="mini" class="mini" role="img" aria-label="{esc(S['minimap'])}"></svg></div>
</section>
<pre id="preview" hidden></pre>
<div id="toast" role="status" aria-live="polite"></div>
<footer class="bar"><div class="bin"><span class="bc" data-bar-comments></span><span class="br" data-bar-remaining></span>
<span class="bnote" data-bar-note></span><span class="sp"></span>
<button type="button" class="linkb" id="show-preview">{esc(S['show_preview'])}</button>
<button type="button" class="btn" id="copy-approve">{esc(copy_approve)}</button>
<button type="button" class="btn" id="copy-changes">{esc(S['copy_changes'])}</button></div></footer>
<script type="application/json" id="hrs-meta">{meta_json}</script>
<script>{JS}</script>
</body>
</html>
"""


def write(feature: Any, out: Optional[str] = None) -> Path:
    import os

    m = build(feature)
    path = Path(out) if out else feature.dir / "review.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    m["doc_href"] = os.path.relpath(str(feature.dir / "overview.md"), str(path.resolve().parent)).replace(os.sep, "/")
    with open(str(path), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_html(m))
    return path
