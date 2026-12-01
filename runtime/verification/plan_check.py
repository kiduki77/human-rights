from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

TASK_STATUSES = ("planned", "in_progress", "implemented", "verified", "rework_required", "blocked", "cancelled")
TEST_TYPES = ("unit", "component", "contract", "integration", "e2e", "regression", "security", "safety", "performance",
              "manual", "static")
REGRESSION_SCOPES = ("targeted", "full")
RELATIONS = ("change", "check", "unrelated")
# (key in requirements.json, id prefix, name used in messages). The three lists of what must stay true.
BOUNDS = (("constraints", "CON", "constraint"), ("invariants", "INV", "invariant"), ("forbidden", "FOR", "forbidden item"))


def _find_cycle(tasks: Dict[str, Dict[str, Any]]) -> List[str]:
    WHITE, GREY, BLACK = 0, 1, 2
    color = {t: WHITE for t in tasks}
    stack: List[str] = []

    def visit(n: str) -> List[str]:
        color[n] = GREY
        stack.append(n)
        for d in tasks[n].get("depends_on", []):
            if d not in tasks:
                continue
            if color[d] == GREY:
                return stack[stack.index(d):] + [d]
            if color[d] == WHITE:
                cyc = visit(d)
                if cyc:
                    return cyc
        stack.pop()
        color[n] = BLACK
        return []

    for t in tasks:
        if color[t] == WHITE:
            cyc = visit(t)
            if cyc:
                return cyc
    return []


def _ancestors(tasks: Dict[str, Dict[str, Any]], tid: str) -> Set[str]:
    seen: Set[str] = set()
    todo = list(tasks.get(tid, {}).get("depends_on", []))
    while todo:
        d = todo.pop()
        if d in seen or d not in tasks:
            continue
        seen.add(d)
        todo.extend(tasks[d].get("depends_on", []))
    return seen


def check_plan(req: Dict[str, Any], graph: Dict[str, Any], plan: Dict[str, Any], mode: str,
               environments: Optional[List[str]] = None, probed: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    hard: List[str] = []
    warn: List[str] = []

    reqs = req.get("requirements", [])
    tasks_list = graph.get("tasks", [])
    tests_list = plan.get("tests", [])
    tasks = {t.get("id"): t for t in tasks_list}
    tests = {t.get("id"): t for t in tests_list}

    if not reqs:
        hard.append("no requirements (requirements.json)")
    if not tasks_list:
        hard.append("no tasks (task-graph.json)")
    if not tests_list:
        hard.append("no test plan (test-plan.json)")
    if len(tasks) != len(tasks_list):
        hard.append("duplicate task ids")
    if len(tests) != len(tests_list):
        hard.append("duplicate test ids")

    for q in req.get("open_questions", []):
        if q.get("status", "open") == "open" and (q.get("blocking") or q.get("safety")):
            kind = "safety-related " if q.get("safety") else ""
            hard.append(f"unresolved {kind}blocking question {q.get('id')}: {q.get('text')}")
    for d in req.get("decisions", []):
        if d.get("safety") and d.get("decided_by") != "user":
            hard.append(f"risky policy {d.get('id')} decided without the user (decided_by={d.get('decided_by')})")

    strict = mode in ("L2", "L3")
    t_hard, t_warn = test_problems(tests, tasks, strict, bind=strict)
    hard += t_hard
    warn += t_warn
    if environments:
        from runtime.verification import environments as envs

        hard += envs.plan_problems(tests, environments)
    if strict:
        hard += impact_problems(req, tasks, tests, probed)
        hard += bound_item_problems(req, tests, mode)

    req_ids = {r.get("id") for r in reqs}
    for tid, t in tasks.items():
        if not t.get("purpose"):
            hard.append(f"{tid}: missing purpose")
        if not t.get("acceptance_criteria"):
            hard.append(f"{tid}: missing acceptance criteria")
        ver = t.get("verification", [])
        if not ver:
            hard.append(f"{tid}: no verification method")
        for v in ver:
            if v not in tests:
                hard.append(f"{tid}: references unknown test {v}")
        for d in t.get("depends_on", []):
            if d not in tasks:
                hard.append(f"{tid}: unknown dependency {d}")
        for r in t.get("requirement_ids", []):
            if r not in req_ids:
                hard.append(f"{tid}: references unknown requirement {r}")
        if not t.get("requirement_ids"):
            if strict:
                hard.append(f"{tid}: not linked to any requirement - at {mode} a task nothing asks for is refused; "
                            "link it to the requirement it serves, or remove it")
            else:
                warn.append(f"{tid}: not linked to any requirement (check its user value / system responsibility)")
        if t.get("status", "planned") not in TASK_STATUSES:
            hard.append(f"{tid}: unknown status {t.get('status')!r}")
        if strict and not isinstance(t.get("changes_flow"), bool):
            hard.append(f"{tid}: set `changes_flow` to true or false (true: the task changes an interface or how "
                        "components interact, and its document needs a diagram)")
        if t.get("risk") == "high" and t.get("human_review") != "required":
            warn.append(f"{tid}: high-risk task but human_review is not required")

    cycle = _find_cycle(tasks)
    if cycle:
        hard.append("dependency cycle: " + " -> ".join(cycle))

    coverage = {}
    for r in reqs:
        rid = r.get("id")
        r_tasks = [tid for tid, t in tasks.items() if rid in t.get("requirement_ids", [])]
        r_tests = sorted(
            tid for tid in ({tid for tid, t in tests.items() if rid in t.get("requirement_ids", [])}
                            | {v for x in r_tasks for v in tasks[x].get("verification", [])})
            if tests.get(tid, {}).get("type") != "static"
        )
        coverage[rid] = {"tasks": r_tasks, "tests": r_tests}
        if r.get("priority", "must") == "must":
            if not r_tasks:
                hard.append(f"must-requirement {rid} is not covered by any task")
            if not r_tests:
                hard.append(f"must-requirement {rid} has no verification")
            if not r.get("acceptance"):
                hard.append(f"must-requirement {rid} has no acceptance criteria")

    if mode in ("L2", "L3"):
        integ = [t for t in tests_list if t.get("level") == "integration" and t.get("required", True)]
        if not integ:
            hard.append(f"{mode}: no required feature-level integration test is planned")
        if mode == "L3" and not any(t.get("type") == "regression" for t in tests_list):
            warn.append("L3: no regression test is planned")
        reg = plan.get("regression") or {}
        if reg.get("scope") not in REGRESSION_SCOPES or not str(reg.get("rationale") or "").strip():
            hard.append("test-plan.json needs `regression: {scope: targeted|full, rationale}` - which existing tests "
                        "re-run, and why that is enough for what this change can break")
        elif reg["scope"] == "targeted":
            for t in tests_list:
                if t.get("type") == "regression" and not t.get("covers"):
                    warn.append(f"{t.get('id')}: regression scope is targeted but this test has no `covers` paths, "
                                "so it re-runs after every code change")

    providers: Dict[str, List[str]] = {}
    for tid, t in tasks.items():
        for c in (t.get("contracts") or {}).get("provides", []):
            providers.setdefault(c, []).append(tid)
    for c, ps in providers.items():
        if len(ps) > 1:
            hard.append(f"unresolved interface conflict: contract {c!r} provided by several tasks ({', '.join(ps)})")
    for tid, t in tasks.items():
        anc = _ancestors(tasks, tid)
        for c in (t.get("contracts") or {}).get("consumes", []):
            for p in providers.get(c, []):
                if p != tid and p not in anc:
                    hard.append(f"{tid}: consumes contract {c!r} but does not depend on its provider {p}")
    ids = sorted(tasks)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if a in _ancestors(tasks, b) or b in _ancestors(tasks, a):
                continue
            pa = set((tasks[a].get("scope") or {}).get("paths", []))
            pb = set((tasks[b].get("scope") or {}).get("paths", []))
            shared = pa & pb
            if shared:
                warn.append(f"{a}/{b}: change the same paths without a dependency ({', '.join(sorted(shared))}) - do not run in parallel")

    return {"ok": not hard, "hard_fail": hard, "warnings": warn, "coverage": coverage}


def impact_problems(req: Dict[str, Any], tasks: Dict[str, Dict[str, Any]], tests: Dict[str, Dict[str, Any]],
                    probed: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """`probed`: what the runtime found without a model (`runtime/probe.py`). Each item needs a row in `consumers`."""
    imp = req.get("impact")
    if not isinstance(imp, dict):
        return ["requirements.json needs `impact`: the thing this change touches (`concept`), what you searched for "
                "(`searched`), and every other place that shows, computes, stores or sends it (`consumers`)"]
    hard: List[str] = []
    if not str(imp.get("concept") or "").strip():
        hard.append("impact: name the `concept` this change touches (what changes for the user, not the file)")
    if not [s for s in imp.get("searched") or [] if str(s).strip()]:
        hard.append("impact: list what you `searched` for, including the other names the same thing goes by")
    for i, c in enumerate(imp.get("consumers") or [], 1):
        if not isinstance(c, dict):
            hard.append(f"impact: consumer {i} must be an object")
            continue
        cid = c.get("id") or f"consumer {i}"
        relation = c.get("relation")
        if not str(c.get("where") or "").strip():
            hard.append(f"impact {cid}: say `where` it is (a path or a component)")
        if not str(c.get("evidence") or "").strip():
            hard.append(f"impact {cid}: no `evidence` (path:lines, a symbol, or command output)")
        if relation not in RELATIONS:
            hard.append(f"impact {cid}: `relation` must be one of {', '.join(RELATIONS)}")
        elif relation == "change":
            ids = c.get("tasks") or []
            if not ids:
                hard.append(f"impact {cid}: it changes, so name the task that changes it (`tasks`)")
            hard += [f"impact {cid}: references unknown task {x}" for x in ids if x not in tasks]
        elif relation == "check":
            ids = c.get("tests") or []
            real = [x for x in ids if x in tests and tests[x].get("type") != "static"]
            hard += [f"impact {cid}: references unknown test {x}" for x in ids if x not in tests]
            if not real:
                hard.append(f"impact {cid}: it is not changed but must still work, so name a test that would show "
                            "it broke (`tests`; a static check does not count)")
        elif not str(c.get("reason") or "").strip():
            hard.append(f"impact {cid}: say why it is not affected (`reason`)")
    if probed:
        from runtime import probe

        hard += probe.problems(probed, imp.get("consumers"))
    return hard


def bound_items(req: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    """The objects in one of the lists of constraints, invariants or forbidden items. Anything else is left out."""
    v = req.get(key)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def bound_item_problems(req: Dict[str, Any], tests: Dict[str, Dict[str, Any]], mode: str) -> List[str]:
    """At L2 and L3 each constraint, invariant and forbidden item that is written names a test that would fail if
    it broke. At L3 each of the three lists is also present, or says why it is empty."""
    hard: List[str] = []
    seen: Set[str] = set()
    for key, prefix, noun in BOUNDS:
        v = req.get(key)
        if v is not None and not isinstance(v, list):
            hard.append(f"requirements.json: `{key}` must be a list")
            continue
        items = v or []
        if mode == "L3" and not items and not str(req.get(key + "_none_reason") or "").strip():
            hard.append(f"L3: requirements.json needs `{key}`: the {noun}s of this change, or `{key}_none_reason` "
                        f"saying why it has none. The human approves the list, so an empty one needs a reason")
        for i, x in enumerate(items, 1):
            if not isinstance(x, dict):
                hard.append(f"{noun} {i} must be an object")
                continue
            xid = str(x.get("id") or "").strip()
            name = xid or f"{noun} {i}"
            if not xid:
                hard.append(f"{name}: needs an `id`")
            elif xid in seen:
                hard.append(f"{name}: duplicate id")
            elif not re.match(rf"^{prefix}-\d+", xid):
                hard.append(f"{name}: a {noun} id looks like {prefix}-001")
            seen.add(xid)
            if not str(x.get("text") or "").strip():
                hard.append(f"{name}: needs `text`: what must hold, or what must not happen")
            if key == "constraints" and not str(x.get("target") or "").strip():
                hard.append(f"{name}: a constraint needs a `target`: the value or range it must stay within")
            if x.get("clarified_from") is not None and not isinstance(x.get("clarified_from"), str):
                hard.append(f"{name}: `clarified_from` must be text: the request it was clarified from")
            ids = x.get("tests") if x.get("tests") is not None else []
            if not isinstance(ids, list) or not all(isinstance(t, str) for t in ids):
                hard.append(f"{name}: `tests` must be a list of test ids")
                continue
            hard += [f"{name}: references unknown test {t}" for t in ids if t not in tests]
            if not [t for t in ids if t in tests and tests[t].get("type") != "static"]:
                hard.append(f"{name}: name a test that would fail if this broke (`tests`; a static check does not count)")
    return hard


def id_list(v: Any) -> Optional[List[str]]:
    """An id or a list of ids, as a list. None when it is neither."""
    if isinstance(v, str):
        v = [v]
    if isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v):
        return [x.strip() for x in v]
    return None


def feature_items(req: Dict[str, Any]) -> List[Dict[str, Any]]:
    """What the feature itself decides or must keep: each decision, constraint, invariant and forbidden item, with the
    prose a global entry is looked for in. `name` is the id, or the kind and position when the id is missing."""
    out: List[Dict[str, Any]] = []
    for key, noun, fields in (("decisions", "decision", ("question", "answer", "reason")),
                              *((k, n, ("text", "target")) for k, _, n in BOUNDS)):
        for i, x in enumerate(bound_items(req, key), 1):
            out.append({"name": str(x.get("id") or "").strip() or f"{noun} {i}", "noun": noun, "item": x,
                        "text": " ".join(str(x.get(f) or "") for f in fields)})
    return out


def intent_conflict_problems(req: Dict[str, Any], intent: Dict[str, Any]) -> List[str]:
    """A feature item that is about what a global decision or invariant covers says which it is: it replaces the entry
    (`supersedes`, and a human decided it) or it keeps to it (`consistent_with`). Nothing here decides which one is
    true: the runtime finds the overlap by words and paths, the reader judges. The store is never changed by it."""
    hard: List[str] = []
    active = intent.get("active") or {}
    for x in feature_items(req):
        name, item = x["name"], x["item"]
        said: Dict[str, List[str]] = {}
        for key in ("supersedes", "consistent_with"):
            raw = item.get(key)
            ids = id_list(raw) if raw is not None else []
            if ids is None:
                hard.append(f"{name}: `{key}` must be an id like CD-001 or a list of ids")
                ids = []
            said[key] = ids
            hard += [f"{name}: `{key}` names {i}, which is not an active entry of .human-rights/intent/ "
                     f"(`hr intent list` lists them)" for i in ids if i not in active]
        for i in said["supersedes"]:
            if i in said["consistent_with"]:
                hard.append(f"{name}: {i} is in both `supersedes` and `consistent_with`")
        if said["supersedes"] and item.get("decided_by") not in ("user", "group"):
            hard.append(f"{name}: supersedes {', '.join(said['supersedes'])}, which the owner decided before. Only the "
                        f"human can change that: set `decided_by` to user once they said so in chat, or drop "
                        f"`supersedes` and keep to the entry. The store itself is changed only by the owner")
        for o in (intent.get("overlaps") or {}).get(name, []):
            if o["id"] not in said["supersedes"] + said["consistent_with"]:
                entry = active.get(o["id"]) or {}
                hard.append(f"{name} may conflict with {entry.get('kind', 'entry')} {o['id']} ({o['why']}): "
                            f"\"{entry.get('text', '')}\". Open it and decide: `supersedes: \"{o['id']}\"` when this "
                            f"{x['noun']} replaces it (the human decides, and approves it with the design), or "
                            f"`consistent_with: [\"{o['id']}\"]` when they agree. Do not resolve it by leaving it out")
    return hard


def intent_coverage_problems(req: Dict[str, Any], tests: Dict[str, Dict[str, Any]], intent: Dict[str, Any],
                             late: bool = False):
    """Each global invariant that matches this change has a test behind it, or a waiver the human approves with the
    design, or is replaced by an item of this feature that a human decided. `late` is the check at integration, with
    the paths the code really changed."""
    hard: List[str] = []
    warn: List[str] = []
    active = intent.get("active") or {}
    covered: Dict[str, List[str]] = {}
    for tid, t in tests.items():
        raw = t.get("covers_intent")
        ids = id_list(raw) if raw is not None else []
        if ids is None:
            hard.append(f"{tid}: `covers_intent` must be a list of ids of global invariants, like [\"INV-001\"]")
            continue
        hard += [f"{tid}: `covers_intent` names {i}, which is not an active entry of .human-rights/intent/"
                 for i in ids if i not in active]
        if t.get("type") == "static" or t.get("required", True) is False:
            continue
        for i in ids:
            covered.setdefault(i, []).append(tid)
        for row in intent.get("matched") or []:
            if any(ref and ref in str(t.get("command") or "") for ref in row.get("checks") or []):
                covered.setdefault(row["id"], []).append(tid)
    waivers: Dict[str, str] = {}
    raw = req.get("intent_waivers")
    if raw is not None and not isinstance(raw, list):
        hard.append("requirements.json: `intent_waivers` must be a list of {id, reason}")
    for i, w in enumerate(raw if isinstance(raw, list) else [], 1):
        wid = str(w.get("id") or "").strip() if isinstance(w, dict) else ""
        if not wid or not str((w or {}).get("reason") or "").strip():
            hard.append(f"intent waiver {i}: needs the `id` of the invariant and a `reason` the human reads")
        elif wid not in active:
            hard.append(f"intent waiver {wid}: not an active entry of .human-rights/intent/")
        else:
            waivers[wid] = str(w["reason"]).strip()
    replaced = {i for x in feature_items(req) if x["item"].get("decided_by") in ("user", "group")
                for i in (id_list(x["item"].get("supersedes")) or [])}
    matched = {row["id"] for row in intent.get("matched") or []}
    for row in intent.get("matched") or []:
        if row["id"] in covered or row["id"] in waivers or row["id"] in replaced:
            continue
        tail = (" The plan did not name this path: the change reaches it only now. Tell the human, who decides "
                "whether it needs a test or a waiver." if late else "")
        hard.append(f"global invariant {row['id']} ({row['why']}): \"{row['text']}\" and no test covers it. Add its id "
                    f"to `covers_intent` of a test that would fail if it broke (not a static check), or write "
                    f"`intent_waivers: [{{\"id\": \"{row['id']}\", \"reason\": \"...\"}}]` and tell the human why: they "
                    f"approve a waiver with the design.{tail}")
    warn += [f"intent waiver {i}: {i} does not match this change, so nothing needs waiving" for i in waivers if i not in matched]
    warn += [f"intent waiver {i}: a test covers it, so nothing needs waiving" for i in waivers if i in covered]
    return hard, warn


def bound_problems(tid: str, t: Dict[str, Any]) -> List[str]:
    """A command test names the files that decide its result, and says why when it need not fail first."""
    out: List[str] = []
    files = t.get("test_files")
    if isinstance(files, str):
        files = [files]
    named = [f for f in files if isinstance(f, str) and f.strip()] if isinstance(files, list) else []
    if not named or len(named) != len(files):
        out.append(f"{tid}: a command test needs `test_files`: the files whose content decides its result, as paths "
                   "or globs. The runtime keeps their content from the first run and lists any later change at "
                   "final approval")
    for f in named:
        text = f.strip().replace("\\", "/")
        if text.startswith("/") or re.match(r"^[A-Za-z]:", text) or ".." in text.split("/"):
            out.append(f"{tid}: test_files entry {f!r} must be a path or glob inside the repository")
    ff = t.get("fail_first")
    if ff is not None and not isinstance(ff, bool):
        out.append(f"{tid}: `fail_first` must be true or false")
    if ff is False and not str(t.get("fail_first_reason") or "").strip():
        out.append(f"{tid}: `fail_first: false` needs `fail_first_reason`: why this test cannot fail before the change. "
                   "The human reads it next to the test")
    return out


CONNECTED_TYPES = ("integration", "e2e")


def connection_lists(t: Dict[str, Any]) -> Dict[str, Optional[List[str]]]:
    """What an integration or e2e test says it connects to for real (`real`) and what it replaces (`replaced`).
    None is a list the test does not state. A claim by the plan's author: the runtime shows it, it does not check it."""
    out: Dict[str, Optional[List[str]]] = {}
    for key in ("real", "replaced"):
        v = t.get(key)
        v = [v] if isinstance(v, str) else v
        out[key] = [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else None
    return out


def connection_note(lang: str, lists: Dict[str, Optional[List[str]]]) -> str:
    """The line the results table shows under the pass criteria, or empty when the test states neither list."""
    from runtime.i18n import t

    if lists.get("real") is None and lists.get("replaced") is None:
        return ""

    def part(key: str) -> str:
        names = lists.get(key)
        text = ", ".join(names) if names else t(lang, "conn_nothing" if names is not None else "conn_not_stated")
        return t(lang, "conn_" + key, list=text.replace("|", "\\|").replace("\n", " "))

    return f"{part('real')} · {part('replaced')}"


def connection_problems(tid: str, t: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for key in ("real", "replaced"):
        v = t.get(key)
        if v is not None and not (isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)):
            out.append(f"{tid}: `{key}` must be a list of names")
    lists = connection_lists(t)
    if not out and lists["real"] is None and lists["replaced"] is None:
        out.append(f"{tid}: an {t.get('type')} test must say what it connects to for real (`real`, for example "
                   "[\"postgres\", \"http\"]) and what it replaces (`replaced`, for example [\"payment provider\"]). "
                   "The human approves both lists with the plan. An empty list says there is nothing")
    return out


def test_problems(tests: Dict[str, Dict[str, Any]], tasks: Dict[str, Dict[str, Any]], strict: bool,
                  bind: bool = False):
    from runtime.verification import behaviour
    from runtime.verification.evidence import runner_of

    hard: List[str] = []
    warn: List[str] = []
    for tid, t in tests.items():
        runner = runner_of(t)
        steps = t.get("steps") or []
        if runner == "command" and not t.get("command"):
            hard.append(f"{tid}: runner is command but there is no command")
        hard += behaviour.plan_problems(tid, t)
        if bind and runner == "command":
            hard += bound_problems(tid, t)
        if runner != "command":
            if not steps:
                hard.append(f"{tid}: a test run by {'an agent' if runner == 'agent' else 'a human'} needs `steps`, "
                            "each with what to do and the observable result that counts as a pass")
            for i, s in enumerate(steps, 1):
                if not isinstance(s, dict) or not str(s.get("do") or "").strip() or not str(s.get("expect") or "").strip():
                    hard.append(f"{tid}: step {i} needs both `do` and `expect` (the pass criterion for that step)")
        if runner == "human" and not str(t.get("human_reason") or "").strip():
            hard.append(f"{tid}: run by a human without `human_reason` - say why a script or an agent cannot do it, "
                        "or make it an agent test")
        if not t.get("pass_criteria"):
            hard.append(f"{tid}: missing pass_criteria")
        if strict and t.get("type") in CONNECTED_TYPES:
            hard += connection_problems(tid, t)
        if strict and t.get("level") == "integration" and t.get("required", True) and not t.get("estimated_seconds"):
            warn.append(f"{tid}: no estimated_seconds - the reviewer cannot see what this plan costs to run")
        if t.get("type") not in TEST_TYPES:
            warn.append(f"{tid}: unknown type {t.get('type')!r}")
        if t.get("level") not in ("task", "integration"):
            hard.append(f"{tid}: level must be task|integration")
        for x in t.get("task_ids", []):
            if x not in tasks:
                hard.append(f"{tid}: references unknown task {x}")
    return hard, warn


def topo_order(graph: Dict[str, Any]) -> List[str]:
    tasks = {t["id"]: t for t in graph.get("tasks", [])}
    order: List[str] = []
    done: Set[str] = set()

    def visit(n: str) -> None:
        if n in done or n not in tasks:
            return
        done.add(n)
        for d in tasks[n].get("depends_on", []):
            visit(d)
        order.append(n)

    for t in sorted(tasks):
        visit(t)
    return order
