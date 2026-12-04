from __future__ import annotations

import re
from typing import Any, Dict, List

from runtime import drift, redpill
from runtime.common import fingerprint, write_text_atomic
from runtime.i18n import lang_of, mark, state_label, t, value
from runtime.state.store import Feature
from runtime.verification.plan_check import BOUNDS, bound_items, connection_lists, connection_note

BLOCK_RE = r"<!-- hr:{name}:start -->.*?<!-- hr:{name}:end -->"
PLACEHOLDER_RE = re.compile(r"\[FILL(?::[^\]]*)?\]")

GROUP_STRUCTURE = {
    "overview.md": {"blocks": ["status", "features", "shared", "excluded", "results", "steps"], "min_sections": 4},
}
STRUCTURE = {
    "overview.md": {"blocks": ["status", "decisions", "results"], "min_sections": 4},
    "requirements.md": {"blocks": ["scope", "requirements", "open"], "min_sections": 3},
    "design.md": {"blocks": ["tasks", "impact"], "min_sections": 3},
    "verification.md": {"blocks": ["results", "steps", "review"], "min_sections": 2},
}
CELL_SPLIT = re.compile(r"(?<!\\)\|")
ROW_ID = re.compile(r"\[?([A-Za-z]+-\d+)")
FOCUS_MAX = 7
FOCUS_RANK = {"flag": 0, "changed": 1, "task": 2, "assumed_high": 3, "not_user": 4, "assumed_medium": 5}
MERMAID_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
INTRODUCES_RE = re.compile(r"<!-- hr:introduces -->(.*?)(?=^## |\Z)", re.S | re.M)
# Blocks red pill never plants into: the choices block is what the agent says about its own work, for the human to
# learn from, and a drill row in it would teach the reader to distrust an honest account rather than to review.
UNPLANTED = ("choices",)
MERMAID_KINDS = ("flowchart", "graph", "sequenceDiagram", "stateDiagram", "stateDiagram-v2", "classDiagram",
                 "erDiagram", "gantt", "journey", "timeline", "mindmap")


def _replace_block(text: str, name: str, body: str) -> str:
    block = f"<!-- hr:{name}:start -->\n{body.rstrip()}\n<!-- hr:{name}:end -->"
    pat = re.compile(BLOCK_RE.format(name=re.escape(name)), re.S)
    if pat.search(text):
        return pat.sub(lambda _: block, text)
    return text


def status_block(feature: Feature) -> str:
    from runtime import hotfix
    from runtime.approvals.gates import design_parts, design_status, final_status
    from runtime.state.machine import STATE_LABELS, next_human_decision

    st = feature.state()
    ds, fs = design_status(feature, st), final_status(feature, st)
    lang = lang_of(feature.ws)
    if st.get("kind") == "group":
        return _group_status_block(feature, st, lang)

    def gate(required: bool, s: Dict[str, Any], parts: Any = None) -> str:
        if not required:
            return t(lang, "not_required")
        if s["valid"]:
            ap = s["approval"]
            return t(lang, "approved", who=ap["approver"], at=ap["approved_at"]) + (
                f" - {t(lang, 'parts_' + parts)}" if parts else "")
        return t(lang, "pending")

    label = state_label(lang, st["state"], STATE_LABELS.get(st["state"], st["state"]))
    lines = [
        f"| {t(lang, 'item')} | {t(lang, 'value')} |",
        "|---|---|",
        f"| {t(lang, 'state')} | **{label}** (`{st['state']}`) |",
        f"| {t(lang, 'mode')} | {st.get('mode') or t(lang, 'unclassified')} |",
        f"| {t(lang, 'design_approval')} | {gate(st['required_gates']['design'], ds, design_parts(ds))} |",
        f"| {t(lang, 'final_approval')} | {gate(st['required_gates']['final'], fs)} |",
        f"| {t(lang, 'next_decision')} | {next_human_decision(feature, st, lang) or t(lang, 'none')} |",
    ]
    if st.get("parent"):
        lines.insert(3, f"| {t(lang, 'part_of')} | {st['parent']} |")
    if hotfix.is_open(st):
        pending = " + ".join(hotfix.pending_gates(feature, st))
        due = st["hotfix"].get("due_at")
        lines.insert(len(lines) - 1, f"| {t(lang, 'hotfix')} | " + (t(lang, "hotfix_due", gates=pending, due=due) if due
                                                      else t(lang, "hotfix_no_due", gates=pending)) + " |")
    return "\n".join(lines)


def _group_status_block(feature: Feature, st: Dict[str, Any], lang: str) -> str:
    from runtime import groups
    from runtime.state.machine import STATE_LABELS, next_human_decision

    ss = groups.split_status(feature, st)
    if ss["valid"]:
        approval = t(lang, "approved", who=ss["approval"]["approver"], at=ss["approval"]["approved_at"])
    else:
        approval = t(lang, "pending")
    rows = groups.children_of(feature, st)
    total = len(rows) or len(groups.split_of(feature).get("children", []))
    done = sum(1 for r in rows if r["state"] == "completed")
    label = state_label(lang, st["state"], STATE_LABELS.get(st["state"], st["state"]))
    lines = [
        f"| {t(lang, 'item')} | {t(lang, 'value')} |",
        "|---|---|",
        f"| {t(lang, 'state')} | **{label}** (`{st['state']}`) |",
        f"| {t(lang, 'mode')} | {t(lang, 'group')} |",
        f"| {t(lang, 'split_approval')} | {approval} |",
        f"| {t(lang, 'progress')} | {t(lang, 'progress_value', done=done, total=total)} |",
        f"| {t(lang, 'next_decision')} | {next_human_decision(feature, st, lang) or t(lang, 'none')} |",
    ]
    if st.get("parent"):
        lines.insert(3, f"| {t(lang, 'part_of')} | {st['parent']} |")
    source = groups.split_of(feature).get("source") or {}
    if source.get("path"):
        lines.insert(3, f"| {t(lang, 'source_document')} | `{_cell(source['path'])}` |")
    return "\n".join(lines)


def _node_label(text: Any) -> str:
    return re.sub(r"[\[\]{}()\"|<>`]", " ", str(text or "")).strip()


def _child_link(feature: Feature, child_id: str) -> str:
    import os

    overview = feature.ws.dir_of(child_id) / "overview.md"
    if not overview.is_file():
        return child_id
    rel = os.path.relpath(str(overview), str(feature.dir)).replace(os.sep, "/")
    return f"[{child_id}]({rel})"


def features_block(feature: Feature) -> str:
    from runtime import groups
    from runtime.state.machine import STATE_LABELS

    lang = lang_of(feature.ws)
    st = feature.state()
    kids = groups.split_of(feature).get("children", [])
    if not kids:
        return t(lang, "no_features")
    linked = {r["key"]: r for r in groups.children_of(feature, st)}
    order = {k: i for i, k in enumerate(groups._order(feature))}
    kids = sorted(kids, key=lambda c: order.get(c.get("key"), len(order)))
    ids = {c.get("key"): f"f{i}" for i, c in enumerate(kids, 1)}
    graph = ["```mermaid", "flowchart LR"]
    for c in kids:
        graph.append(f"  {ids[c.get('key')]}[\"{_node_label(c.get('title'))}\"]")
    for c in kids:
        for d in c.get("depends_on", []) or []:
            if d in ids:
                graph.append(f"  {ids[d]} --> {ids[c.get('key')]}")
    graph.append("```")
    with_sources = any(c.get("sources") for c in kids)
    with_code = any(c.get("code_status") for c in kids)
    head = ["#", t(lang, "feature"), t(lang, "outcome"), t(lang, "verify_alone"), t(lang, "built_on")]
    if with_sources:
        head.append(t(lang, "sources"))
    if with_code:
        head.append(t(lang, "code_now"))
    head += [t(lang, "expected_mode"), t(lang, "state")]
    lines = graph + ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for i, c in enumerate(kids, 1):
        link = linked.get(c.get("key"))
        name = f"**{_cell(c.get('title'))}** (`{c.get('key')}`)"
        if link:
            name += f"<br>{_child_link(feature, link['feature_id'])}"
        cells = [str(i), name, _cell(c.get("outcome")), _cell(c.get("verify_alone")),
                 ", ".join(c.get("depends_on", []) or []) or "-"]
        if with_sources:
            cells.append(_cell(", ".join(str(s) for s in c.get("sources") or []) or "-"))
        if with_code:
            cells.append(value(lang, "code_status", c.get("code_status") or "-"))
        state = "-"
        if link:
            state = state_label(lang, link["state"], STATE_LABELS.get(link["state"], link["state"]))
        cells += [link["mode"] if link and link["mode"] else (c.get("expected_mode") or "-"), state]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def shared_block(feature: Feature) -> str:
    from runtime import groups

    lang = lang_of(feature.ws)
    return _decision_tables(lang, groups.split_of(feature).get("shared_decisions") or [], []) or t(lang, "no_shared")


def excluded_block(feature: Feature) -> str:
    from runtime import groups

    lang = lang_of(feature.ws)
    split = groups.split_of(feature)
    out: List[str] = []
    left = split.get("excluded") or []
    if left:
        out += [f"| {t(lang, 'left_out')} | {t(lang, 'why_not')} | {t(lang, 'sources')} |", "|---|---|---|"]
        out += [f"| {_cell(e.get('item'))} | {_cell(e.get('reason'))} | "
                f"{_cell(', '.join(str(s) for s in e.get('sources') or []) or '-')} |" for e in left]
    unread = (split.get("source") or {}).get("unread") or []
    if unread:
        out += ["", f"**⚠️ {t(lang, 'unread')}**", "", f"| {t(lang, 'part')} | {t(lang, 'reason')} |", "|---|---|"]
        out += [f"| {_cell(u.get('ref'))} | {_cell(u.get('reason'))} |" for u in unread]
    return "\n".join(out).strip() or t(lang, "no_excluded")


def tasks_block(feature: Feature) -> str:
    from runtime.verification.plan_check import topo_order

    graph = feature.task_graph()
    lang = lang_of(feature.ws)
    by_id = {x["id"]: x for x in graph.get("tasks", [])}
    if not by_id:
        return t(lang, "no_tasks")
    head = [t(lang, k) for k in ("task", "purpose", "depends_on", "risk", "status")]
    lines = ["| " + " | ".join(head) + " |", "|---|---|---|---|---|"]
    for tid in topo_order(graph):
        x = by_id[tid]
        lines.append(
            f"| [{tid}](tasks/{tid}.md) | {x.get('title') or x.get('purpose', '')} | "
            f"{', '.join(x.get('depends_on', [])) or '-'} | {value(lang, 'risk', x.get('risk', '-'))} | "
            f"{value(lang, 'task_status', x.get('status', 'planned'))} |"
        )
    return "\n".join(lines)


def _cell(text: Any) -> str:
    return str(text if text is not None else "-").replace("|", "\\|").replace("\n", " ")


def impact_block(feature: Feature) -> str:
    lang = lang_of(feature.ws)
    imp = feature.requirements().get("impact")
    if not isinstance(imp, dict):
        return t(lang, "no_impact")
    terms = ", ".join(f"`{_cell(s)}`" for s in imp.get("searched") or []) or "-"
    lines = [f"**{t(lang, 'impact_concept')}:** {_cell(imp.get('concept'))}  ", f"**{t(lang, 'impact_searched')}:** {terms}", ""]
    rows = [c for c in imp.get("consumers") or [] if isinstance(c, dict)]
    if rows:
        head = [t(lang, k) for k in ("impact_where", "impact_uses", "impact_relation", "impact_covered", "impact_evidence")]
        lines += ["| " + " | ".join(head) + " |", "|---|---|---|---|---|"]
        for c in rows:
            covered = ", ".join(c.get("tasks") or c.get("tests") or []) or c.get("reason") or "-"
            lines.append(f"| {_cell(c.get('where'))} | {_cell(c.get('uses'))} | "
                         f"{value(lang, 'relation', c.get('relation', '-'))} | {_cell(covered)} | {_cell(c.get('evidence'))} |")
    else:
        lines.append(t(lang, "impact_none"))
    from runtime import probe

    found = feature.state().get("impact_scan")
    wanted = probe.items(found) if found else []
    if wanted:
        shown = ", ".join(t(lang, "impact_scan_" + w["kind"], id=w.get("invariant", ""), **{k: w.get(k, "") for k in ("path", "count", "commits")})
                          for w in wanted)
        lines += ["", t(lang, "impact_scan", items=shown)]
    again = feature.state().get("impact_recheck")
    if again:
        current = again.get("code_tree") == fingerprint(feature.ws.root).get("code_tree")
        lines += ["", t(lang, "impact_rechecked" if current else "impact_recheck_stale",
                        sha=str(again.get("commit_sha") or "-")[:10],
                        terms=", ".join(f"`{_cell(s)}`" for s in again.get("searched") or []))]
    return "\n".join(lines)


def bounds_block(feature: Feature) -> str:
    """The constraints, invariants and forbidden changes the human approves, each with the tests that check it.
    A red pill drill may change the text or target of a row, or leave a row out, through `redpill.inject` (a row is
    never added). A test that a removal drill left out of the results table is not named here, as nowhere else that
    is shown."""
    lang = lang_of(feature.ws)
    req = feature.requirements()
    head = [t(lang, k) for k in ("bound_kind", "bound_text", "bound_target", "bound_tests")]
    left_out = redpill.removed_id(feature)
    rows: List[str] = []
    empty: List[str] = []
    for key, _, _ in BOUNDS:
        items = bound_items(req, key)
        if not items:
            reason = str(req.get(key + "_none_reason") or "").strip()
            if reason:
                empty.append("- " + t(lang, "bound_none", kind=value(lang, "bound", key), reason=_cell(reason)))
        for x in items:
            text = _cell(x.get("text"))
            if str(x.get("clarified_from") or "").strip():
                text += " (" + t(lang, "bound_clarified", text=_cell(x["clarified_from"])) + ")"
            rows.append(f"| {_cell(x.get('id'))} | {value(lang, 'bound', key)} | {text} | {_cell(x.get('target'))} | "
                        f"{_cell(', '.join(str(i) for i in x.get('tests') or [] if i != left_out) or '-')} |")
    out: List[str] = []
    if rows:
        out += ["| ID | " + " | ".join(head) + " |", "|---|---|---|---|---|"] + rows
    if empty:
        out += [""] * bool(out) + empty
    return "\n".join(out) or t(lang, "no_bounds")


def prototype_block(feature: Feature) -> str:
    """The UI prototype the human chose, which is part of the intent they approve. Empty without a prototype step.
    Red pill never plants into it, as for the bounds."""
    from runtime import prototypes

    return prototypes.block(feature, lang_of(feature.ws))


def scope_block(feature: Feature) -> str:
    """What the feature builds and leaves out, from requirements.json, so requirements.md does not retype it."""
    lang = lang_of(feature.ws)
    scope = feature.requirements().get("scope")
    scope = scope if isinstance(scope, dict) else {}
    ins = [x for x in scope.get("in") or [] if x is not None]
    outs = [x for x in scope.get("out") or [] if x is not None]
    if not ins and not outs:
        return t(lang, "req_no_scope")
    lines = [f"| {t(lang, 'req_scope_in')} | {t(lang, 'req_scope_out')} |", "|---|---|"]
    for i in range(max(len(ins), len(outs))):
        lines.append(f"| {_cell(ins[i]) if i < len(ins) else ''} | {_cell(outs[i]) if i < len(outs) else ''} |")
    return "\n".join(lines)


def requirements_block(feature: Feature) -> str:
    """The requirements with their acceptance criteria, and the revision they come from."""
    lang = lang_of(feature.ws)
    req = feature.requirements()
    rows = [r for r in req.get("requirements") or [] if isinstance(r, dict)]
    if not rows:
        return t(lang, "req_no_requirements")
    head = [t(lang, k) for k in ("requirement", "req_priority", "req_acceptance")]
    lines = ["| " + " | ".join(head) + " |", "|---|---|---|"]
    for r in rows:
        ac = "; ".join(f"{_cell(a.get('id'))}: {_cell(a.get('text'))}" for a in r.get("acceptance") or [] if isinstance(a, dict))
        lines.append(f"| {_cell(r.get('id'))}: {_cell(r.get('text'))} | {_cell(r.get('priority'))} | {ac or '-'} |")
    lines += ["", t(lang, "req_revision", n=req.get("revision", "-"))]
    return "\n".join(lines)


def open_items_block(feature: Feature) -> str:
    """Questions still open. An answered question lives on as the decision that answers it."""
    lang = lang_of(feature.ws)
    lines = []
    for q in feature.requirements().get("open_questions") or []:
        if not isinstance(q, dict) or q.get("status", "open") != "open":
            continue
        tag = " " + t(lang, "req_safety") if q.get("safety") else (" " + t(lang, "req_blocking") if q.get("blocking") else "")
        line = f"- **{_cell(q.get('id'))}**{tag}: {_cell(q.get('text'))}"
        if str(q.get("proposed_default") or "").strip():
            line += f" ({t(lang, 'proposed_default_is', text=_cell(q['proposed_default']))})"
        lines.append(line)
    return "\n".join(lines) or t(lang, "req_no_open")


def _decided(lang: str, x: Dict[str, Any]) -> str:
    d = x.get("disposition") or {}
    if not d:
        return t(lang, "disposition_none")
    kind = d["kind"]
    if kind == "accepted":
        kind = "risk" if x.get("source") == "tester" else "accepted"
    return t(lang, "disposition_" + kind, who=_cell(d.get("by")), reason=_cell(d.get("reason")),
             review=d.get("review") or "-", sha=str(d.get("commit_sha") or "-")[:10], run=d.get("run") or "-")


def review_block(feature: Feature) -> str:
    from runtime import review

    lang = lang_of(feature.ws)
    data = review.load(feature)
    lines: List[str] = []
    if not data["reviews"]:
        lines.append(t(lang, "no_review"))
    else:
        last = data["reviews"][-1]
        current = last.get("code_tree") == fingerprint(feature.ws.root).get("code_tree")
        lines.append(t(lang, "review_done" if current else "review_stale", id=last["id"], who=_cell(last.get("by")),
                       sha=str(last.get("commit_sha") or "-")[:10], files=len(last.get("files_read") or []),
                       n=len(last.get("findings") or [])))
        if current and not review._code(data["findings"]):
            lines.append(t(lang, "review_none"))
    if not data["findings"]:
        return "\n".join(lines)
    head = [t(lang, k) for k in ("finding", "impact_where", "review_what", "review_disposition")]
    lines += ["", "| " + " | ".join(head) + " |", "|---|---|---|---|"]
    for x in data["findings"]:
        if x.get("source") == review.TESTER:
            what = f"**{t(lang, 'tester_found')}.** {_cell(x.get('what'))}"
            where = f"{x['test']} ({x['run']})"
        else:
            what = f"**{value(lang, 'finding_kind', x['kind'])}.** {_cell(x.get('what'))}"
            if x.get("existing"):
                what += " (" + t(lang, "review_existing", place=_cell(x["existing"])) + ")"
            where = review._place(x)
        lines.append(f"| {x['id']} | `{_cell(where)}` | {what} | {_decided(lang, x)} |")
    return "\n".join(lines)


def _names_line(items: List[Dict[str, str]]) -> str:
    return ", ".join(f"`{_cell(x['name'])}` ({_cell(x['file'])})" for x in items)


def _size_cells(row: Dict[str, int]) -> List[str]:
    return [str(row["added"]), str(row["changed"]), str(row["deleted"]), f"+{row['plus']}", f"-{row['minus']}"]


def size_block(feature: Feature) -> str:
    from runtime import size

    lang = lang_of(feature.ws)
    data = size.measure(feature)
    if data is None:
        return t(lang, "size_unavailable")
    total, deps = data["total"], data["dependencies"]
    if not any(total[c][k] for c in size.KINDS for k in ("added", "changed", "deleted")):
        return t(lang, "size_empty", base=data["base"][:10])
    flat = {k: sum(total[c][k] for c in ("code", "tests", "locks")) for k in ("added", "changed", "deleted")}
    dep_line = t(lang, "size_deps_new", names=_names_line(deps["added"])) if deps["added"] else t(lang, "size_deps_none")
    if deps["removed"]:
        dep_line += " " + t(lang, "size_deps_removed", names=_names_line(deps["removed"]))
    if deps["locked"]:
        dep_line += " " + t(lang, "size_deps_locked", n=deps["locked"])
    if deps["unread"]:
        dep_line += " " + t(lang, "size_deps_unread", files=", ".join(f"`{_cell(x)}`" for x in deps["unread"]))
    if feature.state().get("mode") in ("L0", "L1"):
        files = sum(flat.values())
        line = t(lang, "size_line", files=files, added=flat["added"], changed=flat["changed"], deleted=flat["deleted"],
                 cp=total["code"]["plus"], cm=total["code"]["minus"], tp=total["tests"]["plus"],
                 tm=total["tests"]["minus"])
        return line + " " + dep_line
    key = "size_range_dirty" if data["uncommitted"] else "size_range"
    lines = [t(lang, key, base=data["base"][:10], head=data["head"][:10]), ""]
    head = [t(lang, k) for k in ("size_kind", "size_files_added", "size_files_changed", "size_files_deleted",
                                 "size_lines_added", "size_lines_removed")]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for kind in size.KINDS:
        if kind != "locks" or any(total[kind][k] for k in ("added", "changed", "deleted")):
            lines.append("| " + " | ".join([t(lang, "size_" + kind)] + _size_cells(total[kind])) + " |")
    lines += ["", dep_line]
    if data["tasks"]:
        head = [t(lang, k) for k in ("task", "purpose", "size_task_files", "size_task_code", "size_task_tests", "size_basis")]
        lines += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        rows = [(x["id"], x["purpose"], x["size"], value(lang, "size_basis", x["basis"])) for x in data["tasks"]]
        if data["outside"]:
            rows.append(("-", t(lang, "size_outside"), data["outside"], "-"))
        for tid, purpose, sz, basis in rows:
            fl = " / ".join(str(sum(sz[c][k] for c in ("code", "tests", "locks"))) for k in ("added", "changed", "deleted"))
            lines.append(f"| {tid} | {_cell(purpose)} | {fl} | +{sz['code']['plus']} / -{sz['code']['minus']} | "
                         f"+{sz['tests']['plus']} / -{sz['tests']['minus']} | {basis} |")
        if data["overlap"]:
            lines += ["", t(lang, "size_overlap")]
    return "\n".join(lines)


def _duration(lang: str, seconds: Any) -> str:
    try:
        s = float(seconds)
    except (TypeError, ValueError):
        return ""
    if s <= 0:
        return ""
    return t(lang, "minutes", n=max(1, round(s / 60))) if s >= 60 else t(lang, "seconds", n=int(s))


def results_block(feature: Feature) -> str:
    from runtime.verification import environments, evidence, fidelity

    fp = fingerprint(feature.ws.root)
    lang = lang_of(feature.ws)
    plan = feature.test_plan()
    summ = evidence.summarize(plan, feature.test_results(), fp, mode=feature.state().get("mode"))
    if not summ["rows"]:
        return t(lang, "no_tests")
    code = (fp.get("commit_sha") or "no-git")[:10] + (t(lang, "uncommitted") if fp.get("dirty") else "")
    lines = [f"{t(lang, 'verified_code')}: `{code}`"]
    reg = plan.get("regression") or {}
    if reg.get("scope"):
        lines.append(f"{t(lang, 'regression_scope')}: **{value(lang, 'regression', reg['scope'])}** - {_cell(reg.get('rationale'))}")
    total = sum(float(r["test"].get("estimated_seconds") or 0) for r in summ["rows"])
    if total:
        lines.append(f"{t(lang, 'estimated_total')}: {_duration(lang, total)}")
    group = feature.state().get("kind") == "group"
    head = [t(lang, k) for k in ("features" if group else "requirement", "test", "run_by", "pass_criteria", "result",
                                 "evidence")]
    bound = fidelity.column_shown(feature)
    if bound:
        head.append(t(lang, "test_binding"))
    lines += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    results = feature.test_results()
    mode = feature.state().get("mode")
    for r in summ["rows"]:
        x = r["test"]
        run = r["run"] or {}
        ev = run.get("log_ref") or run.get("evidence") or "-"
        runner = evidence.runner_of(x)
        who = value(lang, "runner", runner)
        est = _duration(lang, x.get("estimated_seconds"))
        if est:
            who += f" (~{est})"
        criteria = _cell(x.get("pass_criteria"))
        if x.get("steps"):
            criteria += " " + t(lang, "see_steps", n=len(x["steps"]))
        connects = connection_note(lang, connection_lists(x))
        if connects:
            criteria += "<br>" + connects
        result = mark(lang, r["status"])
        if r.get("carried"):
            result += " " + t(lang, "carried", sha=(run.get("commit_sha") or "")[:7])
        elif r["status"] == "passed" and run.get("status") == "agent_passed":
            result += " " + t(lang, "by_agent")
        elif r["status"] == "passed" and run.get("status") == "manual_passed":
            result += " " + t(lang, "by_human", who=str(run.get("recorded_by", "")).replace("human:", ""))
        if r["status"].startswith(environments.SUBSTITUTE):
            result = environments.cell(lang, r, results)
        cells = [', '.join(x.get('children' if group else 'requirement_ids') or []) or '-',
                 f"{x['id']} {_cell(x.get('title', ''))}", who, criteria, result, ev]
        if bound:
            cells.append(fidelity.binding_cell(lang, x, results, feature.ws.root, mode))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def test_changes_block(feature: Feature) -> str:
    from runtime.verification import fidelity

    return fidelity.changes_block(feature)


def substitutes_block(feature: Feature) -> str:
    from runtime.verification import environments

    return environments.block(feature)


def behaviour_block(feature: Feature) -> str:
    from runtime.verification import behaviour

    return behaviour.block(feature)


def _choice_lines(feature: Feature, lang: str, x: Dict[str, Any]) -> List[str]:
    from runtime import choices

    task = x.get("task")
    head = f"**{x['id']}" + (f" · {task}" if task else "")
    if "none" in x:
        return [f"{head}**: {t(lang, 'choice_nothing', why=_cell(x['none']))}", ""]
    over = "; ".join(f"{_cell(a['option'])}: {_cell(a['why_not'])}" for a in x.get("over") or [])
    out = [f"{head} · {_cell(x['topic'])}** ({value(lang, 'choice_basis', x['basis'])})"]
    if x.get("priority"):
        out.append(f"- {t(lang, 'choice_priority')}: {_cell(x['priority'])}")
    out += [f"- {t(lang, 'choice_chose')}: {_cell(x['chose'])}",
            f"- {t(lang, 'choice_over')}: {over}",
            f"- {t(lang, 'choice_why')}: {_cell(x['why'])}",
            f"- {t(lang, 'choice_gives_up')}: {_cell(x['gives_up'])}"]
    if x.get("revisit_if"):
        out.append(f"- {t(lang, 'choice_revisit')}: {_cell(x['revisit_if'])}")
    if x.get("where"):
        gone = set(choices.stale_refs(feature, x))
        out.append(f"- {t(lang, 'choice_where')}: " + ", ".join(
            f"`{_cell(r)}`" + (f" ({t(lang, 'choice_ref_gone')})" if r in gone else "") for r in x["where"]))
    return out + [""]


def plan_choices_block(feature: Feature) -> str:
    """The choices the design makes, for design.md. Nothing here may depend on the code: the block is shown at the
    design approval, and what is approved is the entries, bound by their hash."""
    from runtime import choices

    lang = lang_of(feature.ws)
    items = choices.of_stage(feature, "plan")
    out = [t(lang, "plan_choices_intro"), ""]
    if not items:
        out.append(t(lang, "choices_empty"))
    for x in items:
        lines = _choice_lines(feature, lang, dict(x, where=[]) if "none" not in x else x)
        if x.get("where"):
            lines.insert(-1, f"- {t(lang, 'choice_builds_on')}: " + ", ".join(f"`{_cell(r)}`" for r in x["where"]))
        out += lines
    return "\n".join(out).rstrip()


def choices_block(feature: Feature) -> str:
    """The choices made while writing the code, for overview.md, grouped in task order."""
    from runtime import choices

    lang = lang_of(feature.ws)
    items = choices.of_stage(feature, "code")
    order = {tid: i for i, tid in enumerate(choices._tasks(feature))}
    items = sorted(items, key=lambda x: (order.get(x.get("task"), len(order)), x["id"]))
    out = [t(lang, "choices_intro"), ""]
    if not items:
        out.append(t(lang, "choices_empty"))
    for x in items:
        out += _choice_lines(feature, lang, x)
    missing = choices.missing_tasks(feature)
    if missing:
        out.append(t(lang, "choices_missing", tasks=", ".join(missing)))
    planned = len(choices.of_stage(feature, "plan"))
    if planned:
        out += ["", t(lang, "choices_in_design", n=planned)]
    return "\n".join(out).rstrip()


def steps_block(feature: Feature) -> str:
    from runtime import review
    from runtime.verification import evidence

    lang = lang_of(feature.ws)
    out: List[str] = []
    for x in evidence.required_tests(feature.test_plan()):
        steps = x.get("steps") or []
        if not steps:
            continue
        runner = evidence.runner_of(x)
        title = f"**{x['id']} {x.get('title', '')}** - {value(lang, 'runner', runner)}"
        if runner == "human" and x.get("human_reason"):
            title += f" ({t(lang, 'human_reason')}: {x['human_reason']})"
        if x.get("environment"):
            title += f" · {t(lang, 'environment')}: {x['environment']}"
        out += [title, "", f"| # | {t(lang, 'step_do')} | {t(lang, 'step_expect')} |", "|---|---|---|"]
        out += [f"| {i} | {_cell(s.get('do'))} | {_cell(s.get('expect'))} |" for i, s in enumerate(steps, 1)]
        out.append("")
        found = [y for y in review.load(feature)["findings"] if y.get("source") == review.TESTER and y["test"] == x["id"]]
        if found:
            out += [f"**{t(lang, 'test_findings')}**", ""]
            out += [f"- {y['id']} ({y['run']}): {_cell(y['what'])}. {_decided(lang, y)}" for y in found]
            out.append("")
    return "\n".join(out).rstrip() or t(lang, "no_steps")


def decisions_block(feature: Feature) -> str:
    lang = lang_of(feature.ws)
    req = feature.requirements()
    return _decision_tables(lang, req.get("decisions", []), req.get("assumptions", [])) or t(lang, "no_decisions")


def _decision_tables(lang: str, decisions: List[Dict[str, Any]], assumptions: List[Dict[str, Any]]) -> str:
    out: List[str] = []
    changed = [d for d in decisions if str(d.get("overrides_user_answer") or "").strip()]
    if changed:
        head = [t(lang, k) for k in ("question", "you_said", "now", "why")]
        out += [f"**⚠️ {t(lang, 'changed_from_answer')}**", "", "| ID | " + " | ".join(head) + " |", "|---|---|---|---|---|"]
        out += [f"| {d.get('id')} | {_cell(d.get('question'))} | {_cell(d['overrides_user_answer'])} | "
                f"**{_cell(d.get('answer'))}** | {_cell(d.get('reason'))} |" for d in changed]
        out.append("")
    if decisions:
        head = [t(lang, k) for k in ("question", "decision", "decided_by")]
        out += ["| ID | " + " | ".join(head) + " |", "|---|---|---|---|"]
        out += [f"| {d.get('id')} | {_cell(d.get('question'))} | {_cell(d.get('answer'))} | "
                f"{value(lang, 'decided_by', d.get('decided_by'))} |" for d in decisions]
        out.append("")
    if assumptions:
        out += [f"**{t(lang, 'assumed_for_you')}**", "", f"| ID | {t(lang, 'assumption')} | {t(lang, 'risk')} |", "|---|---|---|"]
        out += [f"| {a.get('id')} | {_cell(a.get('text'))} | {value(lang, 'risk', a.get('risk', '-'))} |" for a in assumptions]
    return "\n".join(out).rstrip()


def _rows(text: str) -> List[List[str]]:
    return [[c.strip() for c in CELL_SPLIT.split(l)[1:-1]] for l in text.split("\n") if l.startswith("|")]


def _shown_block(text: str, name: str) -> str:
    m = re.search(BLOCK_RE.format(name=re.escape(name)), text, re.S)
    return m.group(0) if m else ""


def _raw(lang: str, kind: str, label: str, options: Any) -> str:
    return next((k for k in options if value(lang, kind, k) == label), label)


def _clip(text: str, n: int = 60) -> str:
    return text if len(text) <= n else text[: n - 3].rstrip() + "..."


def focus_block(feature: Feature, text: str) -> str:
    from runtime.routing.router import ALL_FLAGS

    lang = lang_of(feature.ws)
    cap = int(feature.ws.config().get("docs", {}).get("focus_max", FOCUS_MAX))
    found: Dict[str, Dict[str, Any]] = {}

    def add(kind: str, cell: str, title: str, reason: str) -> None:
        m = ROW_ID.match(cell)
        if not m:
            return
        item = found.setdefault(m.group(1), {"rank": FOCUS_RANK[kind], "title": title, "why": []})
        item["rank"] = min(item["rank"], FOCUS_RANK[kind])
        item["why"].append(reason)

    for row in _rows(_shown_block(text, "tasks")):
        if len(row) == 5 and _raw(lang, "risk", row[3], ("high",)) == "high":
            add("task", row[0], row[1], t(lang, "focus_task", risk=value(lang, "risk", "high")))
    for row in _rows(_shown_block(text, "decisions")):
        if len(row) == 5:
            add("changed", row[0], row[1], t(lang, "focus_changed"))
        elif len(row) == 4:
            who = _raw(lang, "decided_by", row[3], ("user", "default", "code", "group"))
            if who != "user":
                add("not_user", row[0], row[1], t(lang, "focus_not_user", who=row[3]))
        elif len(row) == 3:
            risk = _raw(lang, "risk", row[2], ("medium", "high"))
            if risk in ("medium", "high"):
                add("assumed_" + risk, row[0], row[1], t(lang, "focus_assumed", risk=row[2]))
    flags = (feature.state().get("routing") or {}).get("flags") or []
    lines = [f"- `{f}` ({value(lang, 'flag', f)}): {t(lang, 'focus_flag')}" for f in ALL_FLAGS if f in flags]
    lines += ["- " + x for x in drift.focus_lines(feature, lang)]
    ranked = sorted(found.items(), key=lambda kv: kv[1]["rank"])
    total = len(lines) + len(ranked)
    if not total:
        return t(lang, "focus_none")
    for rid, item in ranked:
        lines.append(f"- **{rid}** {_clip(item['title'])}: {'; '.join(item['why'])}")
    out = [t(lang, "focus_intro"), ""] + lines[:cap]
    if total > cap:
        out += ["", t(lang, "focus_more", n=total - cap)]
    return "\n".join(out)


def render(feature: Feature) -> List[str]:
    updated = []
    blocks = {
        "overview.md": {"status": status_block, "tasks": tasks_block, "impact": impact_block, "results": results_block,
                        "decisions": decisions_block, "bounds": bounds_block, "prototype": prototype_block,
                        "features": features_block, "shared": shared_block,
                        "excluded": excluded_block, "steps": steps_block, "review": review_block,
                        "size": size_block, "test-changes": test_changes_block,
                        "substitutes": substitutes_block, "behaviour": behaviour_block,
                        "choices": choices_block},
        "verification.md": {"results": results_block, "status": status_block, "steps": steps_block,
                            "review": review_block, "size": size_block, "test-changes": test_changes_block,
                            "substitutes": substitutes_block, "behaviour": behaviour_block},
        "design.md": {"tasks": tasks_block, "impact": impact_block, "choices": plan_choices_block},
        "requirements.md": {"scope": scope_block, "requirements": requirements_block, "open": open_items_block},
    }
    for fname, mapping in blocks.items():
        path = feature.dir / fname
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new = text
        for name, fn in mapping.items():
            if f"<!-- hr:{name}:start -->" in new:
                body = fn(feature)
                new = _replace_block(new, name, body if name in UNPLANTED else redpill.inject(feature, fname, name, body))
        if fname == "overview.md" and "<!-- hr:focus:start -->" in new:
            new = _replace_block(new, "focus", focus_block(feature, new))
        if new != text:
            write_text_atomic(path, new)
            updated.append(fname)
    return updated


def check_docs(feature: Feature) -> Dict[str, List[str]]:
    planted = redpill.planted_id(feature)
    st = feature.state()
    cfg = feature.ws.config().get("docs", {})
    errors: List[str] = []
    warnings: List[str] = []
    mode = st.get("mode")
    group = st.get("kind") == "group"
    structure = GROUP_STRUCTURE if group else STRUCTURE
    lenient = mode in ("L0", "L1") and not group
    expected = ["overview.md"] if lenient else list(structure)
    for fname in expected:
        path = feature.dir / fname
        if not path.exists():
            errors.append(f"{fname} is missing")
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if lenient:
            limit = int(cfg.get("l0_summary_max_lines", 15)) if mode == "L0" else 40
            if len([l for l in lines if l.strip()]) > limit:
                warnings.append(f"{fname}: {mode} summary exceeds {limit} lines - move detail to details/")
        else:
            spec = structure[fname]
            for b in spec["blocks"]:
                if f"<!-- hr:{b}:start -->" not in text:
                    errors.append(f"{fname}: missing generated block <!-- hr:{b}:start/end --> (keep it from the template)")
            if (fname == "overview.md" and "<!-- hr:prototype:start -->" not in text and not group
                    and prototype_block(feature)):
                errors.append("overview.md: the human took part in a UI prototype step, so the generated block "
                              "<!-- hr:prototype:start/end --> must be here (templates/overview.md has it, under "
                              "'What must stay true')")
            sections = sum(1 for l in lines if l.startswith("## "))
            if sections < spec["min_sections"]:
                errors.append(f"{fname}: only {sections} '## ' sections (template has at least {spec['min_sections']})")
            if fname == "overview.md" and len(lines) > int(cfg.get("overview_max_lines", 120)):
                warnings.append(f"overview.md: {len(lines)} lines - aim for 1-2 screens, move detail to details/")
        if PLACEHOLDER_RE.search(text):
            errors.append(f"{fname}: unfilled template placeholders ([FILL: ...]) remain")
        for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            target = m.group(1)
            if re.match(r"^[a-z]+://", target) or target.startswith("mailto:"):
                continue
            if planted and planted in target:
                continue
            if not (path.parent / target).exists() and not (feature.ws.root / target).exists():
                errors.append(f"{fname}: broken link {target}")
        for m in re.finditer(r"```mermaid\s*\n(.*?)```", text, re.S):
            body = m.group(1).strip()
            first = body.splitlines()[0].strip() if body else ""
            if not first.startswith(MERMAID_KINDS):
                errors.append(f"{fname}: Mermaid block does not start with a diagram type: {first[:40]!r}")
            if body.count("[") != body.count("]") or body.count("{") != body.count("}") or body.count("(") != body.count(")"):
                errors.append(f"{fname}: unbalanced brackets in Mermaid block")
        if fname == "design.md" and not lenient and not group and _needs_design_diagram(feature, st) and not MERMAID_RE.search(text):
            errors.append("design.md: this change crosses module or process boundaries (or a task changes a flow) but "
                          "there is no Mermaid diagram - add a sequence, state, or component diagram of what changes")
        if fname == "design.md" and not lenient and not group:
            errors += _introduces_problems(text)
            if "<!-- hr:choices:start -->" in text:
                from runtime import choices

                if not choices.of_stage(feature, "plan"):
                    errors.append("design.md: no design choice is recorded. Record each choice the design makes with "
                                  "`hr choice add --stage plan`: what it puts first, the options weighed, what it "
                                  "takes and what that costs. With one real option, `hr choice add --stage plan "
                                  "--none \"<why no other fits>\"`")
        raw_log_lines = sum(1 for l in lines if re.match(r"^\s*(\[?\d{4}-\d{2}-\d{2}[T ][\d:]+|Traceback|\s+at .+\(.+:\d+\))", l))
        if raw_log_lines > 10:
            warnings.append(f"{fname}: {raw_log_lines} lines look like raw logs - move them to details/ and link")
    if not lenient and not group:
        for task in feature.task_graph().get("tasks", []):
            if task.get("changes_flow") is not True:
                continue
            rel = f"tasks/{task['id']}.md"
            path = feature.dir / rel
            if not path.exists():
                errors.append(f"{rel} is missing ({task['id']} changes a flow and needs a document with a diagram)")
            elif not MERMAID_RE.search(path.read_text(encoding="utf-8")):
                errors.append(f"{rel}: {task['id']} is marked changes_flow but its document has no Mermaid diagram "
                              "of the interaction it changes")
    if mode in ("L2", "L3") and not group:
        from runtime import choices

        missing = choices.missing_tasks(feature)
        if missing:
            warnings.append("no choice recorded for " + ", ".join(missing) + ": record the choices made while writing "
                            "the code with `hr choice add`, or `hr choice add --task <id> --none \"<why>\"` when there was "
                            "nothing to choose")
    from runtime import prose

    hits = prose.check(feature, prose.doc_names(feature))
    if hits:
        target = errors if prose.settings(feature.ws)["mode"] == "error" else warnings
        target += [f"{h} - {prose.ADVICE}" for h in hits[:1]] + hits[1:]
    return {"errors": errors, "warnings": warnings}


def _introduces_problems(text: str) -> List[str]:
    m = INTRODUCES_RE.search(text)
    if not m:
        return ["design.md: it does not list what the design introduces. Add a section with the line "
                "`<!-- hr:introduces -->` under its heading, as in templates/design.md: each new module, layer or "
                "dependency, the existing thing considered, and why it was not used. Write 'Nothing new' if there is none"]
    if not m.group(1).strip():
        return ["design.md: the section marked `<!-- hr:introduces -->` is empty - list what the design introduces, "
                "or write 'Nothing new' and why"]
    return []


def _needs_design_diagram(feature: Feature, st: Dict[str, Any]) -> bool:
    if any(t.get("changes_flow") is True for t in feature.task_graph().get("tasks", [])):
        return True
    scores = (st.get("routing") or {}).get("effective_scores") or {}
    return int(scores.get("scope", 0)) >= 2
