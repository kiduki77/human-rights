from __future__ import annotations

from typing import Any, Dict, List, Optional

from runtime.common import GateError, HRError, fingerprint, now
from runtime.state.store import Feature

STATES = (
    "created", "proposed", "splitting", "awaiting_split_approval", "delivering", "triaging", "clarifying", "investigating", "planning", "awaiting_design_approval",
    "executing", "verifying_tasks", "integrating", "awaiting_final_approval", "ready_to_merge",
    "completed", "blocked", "rework_required", "cancelled", "failed",
)
TERMINAL = ("completed", "cancelled", "failed")
GATE_STATES = ("awaiting_design_approval", "awaiting_final_approval", "awaiting_split_approval")

TRANSITIONS: Dict[str, tuple] = {
    "created": ("triaging", "proposed"),
    "proposed": ("triaging",),
    "triaging": ("clarifying", "investigating", "planning", "executing", "splitting"),
    "clarifying": ("investigating", "planning", "executing", "splitting"),
    "investigating": ("clarifying", "planning", "executing", "splitting"),
    "planning": ("clarifying", "investigating", "awaiting_design_approval", "executing", "splitting"),
    "splitting": ("awaiting_split_approval", "clarifying", "investigating"),
    "awaiting_split_approval": ("delivering", "splitting"),
    "delivering": ("integrating", "splitting"),
    "awaiting_design_approval": ("clarifying", "planning", "executing"),
    "executing": ("verifying_tasks", "rework_required", "clarifying"),
    "verifying_tasks": ("executing", "integrating", "rework_required", "completed"),
    "integrating": ("awaiting_final_approval", "ready_to_merge", "rework_required", "clarifying", "executing",
                    "completed", "delivering", "splitting"),
    "awaiting_final_approval": ("ready_to_merge", "rework_required"),
    "ready_to_merge": ("completed", "rework_required"),
    "rework_required": ("executing", "clarifying", "planning", "investigating"),
    "blocked": (),
}
ALWAYS_ALLOWED = ("blocked", "cancelled", "failed")
LENIENT_MODES = ("L0", "L1")

STATE_LABELS = {
    "created": "created", "proposed": "waiting in its group", "splitting": "splitting into features",
    "awaiting_split_approval": "awaiting split approval", "delivering": "delivering features",
    "triaging": "triaging", "clarifying": "clarifying intent",
    "investigating": "investigating code", "planning": "designing & decomposing",
    "awaiting_design_approval": "awaiting design approval", "executing": "implementing",
    "verifying_tasks": "verifying tasks", "integrating": "integration testing",
    "awaiting_final_approval": "awaiting final approval", "ready_to_merge": "ready to merge",
    "completed": "completed", "blocked": "blocked", "rework_required": "rework required",
    "cancelled": "cancelled", "failed": "failed",
}


def _open_blocking_questions(req: Dict[str, Any]) -> List[str]:
    return [
        f"{q.get('id')}: {q.get('text')}"
        for q in req.get("open_questions", [])
        if q.get("status", "open") == "open" and (q.get("blocking") or q.get("safety"))
    ]


def tests_gate(feature: Feature, st: Dict[str, Any], strict: bool) -> List[str]:
    from runtime.verification import evidence

    fp = fingerprint(feature.ws.root)
    plan = feature.test_plan()
    if not evidence.required_tests(plan):
        return ["no required tests are planned (use `hr verify --adhoc` or test-plan.json)"]
    if strict and not fp["git"]:
        return [f"{st['mode']}: verification evidence must be bound to a git commit (git repository/commit required)"]
    if strict and fp["dirty"]:
        return ["uncommitted code changes - commit, then re-run all required tests: " + ", ".join(fp["dirty_paths"][:5])]
    summ = evidence.summarize(plan, feature.test_results(), fp, lenient=not strict, mode=st.get("mode"))
    return [
        f"{r['test']['id']} = {r['status']}"
        for r in summ["rows"]
        if not evidence.is_pass(r["status"], lenient=not strict)
    ]


APPROVAL_STATES = ("awaiting_design_approval", "awaiting_final_approval", "awaiting_split_approval")


def _wording(feature: Feature, target: str) -> List[str]:
    from runtime import hotfix, prose

    reviewed_later = target in hotfix.DOCUMENT_TARGETS and hotfix.is_open(feature.state())
    if (target not in APPROVAL_STATES and not reviewed_later) or prose.settings(feature.ws)["mode"] != "error":
        return []
    hits = prose.check(feature, prose.doc_names(feature))
    if not hits:
        return []
    return [f"[wording] {len(hits)} filler phrase(s) in what the human is about to read - rewrite them, then ask "
            "again (`hr doc-check` lists them): " + "; ".join(hits[:6])]


def redpill_gates() -> Dict[str, str]:
    from runtime import redpill

    return redpill.GATE_FOR_STATE


def _classified_since_entry(feature: Feature, state: str) -> bool:
    for ev in reversed(feature.events()):
        if ev.get("event") == "classified":
            return True
        if ev.get("event") == "state_changed" and ev.get("to") == state:
            return False
    return False


FLOOR_STATES = ("executing", "verifying_tasks", "integrating", "awaiting_final_approval", "ready_to_merge", "completed")
LATE_STATES = FLOOR_STATES[1:]


def _floor_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime.routing import floor, policy
    from runtime.routing.router import MODES, floor_level

    if target not in FLOOR_STATES:
        return []
    ws = feature.ws
    tampered = floor.problem(ws, st) or policy.problem(ws, st)
    if tampered:
        return [tampered]
    declared = (st.get("routing") or {}).get("declared_paths") or []
    hits = policy.hits(ws, st, declared)
    top = floor_level(hits)
    mode = st.get("mode")
    if not top or (mode in MODES and MODES.index(top) <= MODES.index(mode)):
        return []
    worst = [h for h in hits if h["level"] == top]
    named = "; ".join(f"`{h['pattern']}` ({h['level']}): {', '.join(h['paths'][:5])}" for h in worst)
    paths = ",".join(p for h in worst for p in h["paths"][:10])
    tag = "floor" if all(not h.get("source") for h in worst) else "policy"
    return [f"[{tag}] the owner requires at least {top} for {named}, but this feature is {mode}. Re-run "
            f"`hr classify --axes ... --paths \"{paths}\"` so the floor applies"]


def _boundary_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime.routing import policy

    return policy.boundary_problems(feature, st) if target in LATE_STATES else []


def _history_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime import history

    if target not in FLOOR_STATES or not st.get("routing"):
        return []
    found = history.problem(feature, st)
    return [found] if found else []


def _intent_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime import intent

    if target not in FLOOR_STATES:
        return []
    tampered = intent.problem(feature.ws, st)
    return [tampered] if tampered else []


def _prototype_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime import prototypes

    return prototypes.transition_problems(feature, st, target)


def _drift_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime import drift

    return drift.integration_problems(feature, st, target)


def _recheck_problems(feature: Feature, st: Dict[str, Any]) -> List[str]:
    from runtime.common import fingerprint

    again = st.get("impact_recheck")
    fp = fingerprint(feature.ws.root)
    if again and (not fp.get("git") or again.get("code_tree") == fp.get("code_tree")):
        return []
    why = "the code changed after the last one" if again else "none is recorded"
    return [f"[impact] search again for other places that use what this change touches, in the code as it is now "
            f"({why}). Record it with `hr impact --recheck --searched <names>`. A place that is not in the impact "
            "table goes into requirements.json with a task or a test"]


def guards(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    from runtime.approvals.gates import design_status, final_status
    from runtime import groups, hotfix
    from runtime.verification import failures
    from runtime.verification import environments
    from runtime.verification.plan_check import check_plan

    cur = st["state"]
    mode = st.get("mode")
    problems: List[str] = []

    if cur in TERMINAL:
        return [f"cannot leave terminal state {cur}"]
    if target in ALWAYS_ALLOWED:
        return []
    if target == "completed" and hotfix.is_open(st):
        problems.append("this hotfix is not reviewed yet: it stays open until the human approves "
                        f"({', '.join(hotfix.pending_gates(feature, st)) or 'nothing is pending'}) with "
                        "`hr hotfix review design|final --quote`")
    if cur == "blocked":
        if target != st.get("state_before_block"):
            return [f"from blocked you can only return to the previous state ({st.get('state_before_block')})"]
        if st.get("block_kind") == "escalation":
            return ["an escalation must be released by a human decision (in chat, recorded with `hr unblock --quote`)"]
        return []
    if target not in TRANSITIONS.get(cur, ()):
        return [f"transition not allowed: {cur} -> {target} (allowed: {', '.join(TRANSITIONS.get(cur, ()) + ALWAYS_ALLOWED)})"]

    deferred = hotfix.is_open(st)
    if deferred and target in hotfix.GATE_TARGETS:
        return [hotfix.refusal(target)]
    problems += _wording(feature, target)
    if target in redpill_gates():
        from runtime import redpill

        missing = redpill.seed_problem(feature, redpill_gates()[target])
        if missing:
            problems.append(missing)
    if groups.is_group(st):
        return problems + _group_guards(feature, st, cur, target)
    if cur == "proposed":
        return groups.start_problems(feature, st)
    if cur == "integrating" and target in ("completed", "delivering", "splitting"):
        return [f"{cur} -> {target} is for groups; a feature goes on to approval and merge"]

    size = (st.get("size") or {}).get("decision")
    if target == "splitting":
        if size != "compound":
            problems.append("record the size decision first: `hr classify --axes ... --size compound "
                            "--size-reason <why this is more than one feature>`")
        if st["approvals"].get("design"):
            problems.append("this feature already has an approved design; split what is left as new work instead")
        return problems
    if cur == "triaging" and not mode:
        problems.append("classify first (`hr classify`)")
    if cur in ("triaging", "clarifying") and mode in groups.SIZE_MODES and not size:
        problems.append("decide the size with the classification: is this one feature, or several results that can "
                        "each be verified and shipped on their own? Re-run `hr classify` with `--size single|compound "
                        "--size-reason <why>`")
    if size == "compound" and target in ("planning", "awaiting_design_approval", "executing"):
        problems.append("this request was judged compound: split it (`hr transition splitting`) instead of planning "
                        "it as one feature, or re-classify with `--size single` and the reason")
    if cur == "clarifying" and not _classified_since_entry(feature, cur):
        problems.append("reclassify after clarifying: re-score the axes with the user's answers (ambiguity at "
                        "least) and run `hr classify` before moving on")

    problems += _floor_problems(feature, st, target)
    problems += _boundary_problems(feature, st, target)
    problems += _history_problems(feature, st, target)
    problems += _intent_problems(feature, st, target)
    problems += _prototype_problems(feature, st, target)
    problems += _drift_problems(feature, st, target)
    if (target in LATE_STATES and st["required_gates"].get("design") and not deferred
            and not design_status(feature, st)["valid"]):
        problems.append("the design gate is required but has no valid approval - it became required after execution "
                        "started. Go back (executing -> clarifying, or rework_required -> planning -> "
                        "awaiting_design_approval) and ask the human to approve the design first")

    req = feature.requirements()
    if target == "awaiting_design_approval" or (target == "executing" and mode in ("L2", "L3")):
        from runtime import check_packs, drift, oracle, probe, prototypes

        pc = check_plan(req, feature.task_graph(), feature.test_plan(), mode or "L3", environments.of(feature),
                        probe.required(feature, st, mode))
        seen = set(problems)
        problems += [f"[plan hard-fail] {p}" for p in pc["hard_fail"] + oracle.plan_problems(feature)[0]
                     + check_packs.plan_problems(feature)[0] + prototypes.plan_problems(feature)[0]]
        problems += [f"[plan hard-fail] {p}" for p in drift.plan_problems(feature)[0] if p not in seen]
        if (target == "awaiting_design_approval" or (target == "executing" and deferred))                 and not (feature.dir / "design.md").exists():
            problems.append("design.md is missing" + (" (a hotfix still writes it: the later review reads it)" if deferred else ""))

    if target == "executing":
        problems += [f"[unresolved requirement] {q}" for q in _open_blocking_questions(req)]
        if mode == "L1" and st.get("plan_gate") and not (st.get("approvals") or {}).get("plan"):
            problems.append("this L1 change is on a risky path: show the plan in chat and wait for the human's "
                            "approval, then record it with `hr approve plan --quote \"<their words>\"`, which starts "
                            "the work")
        if st["required_gates"].get("design") and not deferred and not design_status(feature, st)["valid"]:
            problems.append("no valid design approval (the human approves in chat; recorded with `hr approve design --quote`)")

    if cur == "verifying_tasks" and target == "integrating":
        pending = [t["id"] for t in feature.task_graph().get("tasks", []) if t.get("status") not in ("verified", "cancelled")]
        if pending:
            problems.append("tasks not verified: " + ", ".join(pending))
        unmerged = [k for k, v in (st.get("parallel") or {}).get("worktrees", {}).items() if v.get("status") == "active"]
        if unmerged:
            problems.append("task worktrees not merged into the integration branch: " + ", ".join(sorted(unmerged))
                            + " (`hr worktree merge <task>`)")

    if target == "completed" and cur == "verifying_tasks":
        if mode not in LENIENT_MODES:
            problems.append(f"{mode}: must go through integration testing (integrating)")
        if st["required_gates"].get("final"):
            problems.append("this feature requires final human approval - go to integrating")
        problems += tests_gate(feature, st, strict=False)

    if target in ("awaiting_final_approval", "ready_to_merge") and cur == "integrating":
        if target == "ready_to_merge" and st["required_gates"].get("final") and not deferred:
            problems.append("final approval is required - go to awaiting_final_approval")
        problems += [f"[integration] {p}" for p in tests_gate(feature, st, strict=mode not in LENIENT_MODES)]
        if mode in ("L2", "L3"):
            from runtime import review

            problems += _recheck_problems(feature, st)
            problems += review.problems(feature, st, dispositions=target == "ready_to_merge")
        crit = [f["id"] for f in failures.unresolved(feature)]
        if crit:
            problems.append("unresolved failures: " + ", ".join(crit))

    if target == "ready_to_merge" and cur == "awaiting_final_approval":
        if not final_status(feature, st)["valid"]:
            problems.append("no valid final approval (the human approves in chat; recorded with `hr approve final --quote`)")

    if target == "completed" and cur == "ready_to_merge":
        if st["required_gates"].get("final"):
            fs = final_status(feature, st)
            if not fs["valid"]:
                problems.append(f"current code differs from approved code - re-verify / re-approve ({fs['reason']})")
        problems += tests_gate(feature, st, strict=mode not in LENIENT_MODES)

    return problems


def _group_guards(feature: Feature, st: Dict[str, Any], cur: str, target: str) -> List[str]:
    from runtime import groups
    from runtime.verification import failures

    problems: List[str] = []
    if cur == "splitting" and target in ("clarifying", "investigating"):
        left = groups.unfinished(feature, st)
        if left:
            problems.append("this group already has features - cancel them before turning it back into one "
                            "feature: " + ", ".join(left))
    if cur == "splitting" and target == "awaiting_split_approval":
        problems += [f"[split] {p}" for p in groups.check_split(feature)["hard_fail"]]
        if not (feature.dir / "overview.md").exists():
            problems.append("overview.md is missing (`hr scaffold group`)")
    if cur == "awaiting_split_approval" and target == "delivering":
        if not groups.split_status(feature, st)["valid"]:
            problems.append("no valid split approval (the human approves in chat; recorded with `hr approve split --quote`)")
    if cur == "delivering" and target == "integrating":
        if not groups.split_status(feature, st)["valid"]:
            problems.append("the split changed after approval - go back to splitting and ask again")
        rows = groups.children_of(feature, st)
        left = groups.unfinished(feature, st)
        if left:
            problems.append("features not finished: " + ", ".join(left))
        if not any(r["state"] == "completed" for r in rows):
            problems.append("no feature of this group was completed")
    if cur == "integrating" and target == "completed":
        if not groups.split_status(feature, st)["valid"]:
            problems.append("the split changed after approval - go back to splitting and ask again")
        problems += [f"[group check] {p}" for p in tests_gate(feature, st, strict=True)]
        crit = [f["id"] for f in failures.unresolved(feature)]
        if crit:
            problems.append("unresolved failures: " + ", ".join(crit))
    if cur == "integrating" and target not in ("completed", "delivering", "splitting"):
        problems.append(f"a group leaves integrating to completed, delivering or splitting (not {target})")
    return problems


def transition(feature: Feature, target: str, reason: str = "", actor: str = "agent") -> Dict[str, Any]:
    from runtime import hotfix

    if target not in STATES:
        raise HRError(f"unknown state: {target}")
    st = feature.state()
    problems = guards(feature, st, target)
    if problems:
        raise GateError(f"{st['state']} -> {target} blocked:\n  - " + "\n  - ".join(problems))
    prev = st["state"]
    kind = st.get("kind")
    if target == "blocked":
        st["state_before_block"] = prev
        st["block_reason"] = reason or "no reason given"
        st["block_kind"] = "manual"
    elif prev == "blocked":
        st["state_before_block"] = None
        st["block_reason"] = None
        st["block_kind"] = None
    if target == "splitting":
        st["kind"] = "group"
    elif prev == "splitting" and target in ("clarifying", "investigating"):
        st["kind"] = "feature"
        st["size"] = None
    st["state"] = target
    if target == "ready_to_merge" and hotfix.is_open(st):
        hotfix.start_review(feature, st)
    feature.save_state(st)
    feature.emit("state_changed", **{"from": prev, "to": target, "reason": reason, "actor": actor})
    if st.get("kind") != kind:
        from runtime import groups

        if groups.place(feature, st):
            st = feature.state()
    _redpill_hooks(feature, prev, target)
    if target == "completed":
        from runtime import sample

        from runtime import history

        sample.on_completed(feature)
        history.on_completed(feature)
    if target == "awaiting_split_approval" or (target in hotfix.DOCUMENT_TARGETS and hotfix.is_open(st)):
        from runtime import docs

        docs.render(feature)
    return st


def _redpill_hooks(feature: Feature, prev: str, target: str) -> None:
    from runtime import docs, redpill

    if prev in redpill.GATE_FOR_STATE:
        outcome = "changes_requested" if target in ("clarifying", "planning", "investigating", "rework_required") else "withdrawn"
        redpill.on_leave_state(feature, prev, outcome)
    if target in redpill.GATE_FOR_STATE:
        redpill.on_enter_state(feature, target)
        docs.render(feature)


def force_block(feature: Feature, reason: str) -> None:
    st = feature.state()
    if st["state"] in TERMINAL or st["state"] == "blocked":
        return
    prev = st["state"]
    st.update(state="blocked", state_before_block=prev, block_reason=reason, block_kind="escalation")
    feature.save_state(st)
    feature.emit("state_changed", **{"from": prev, "to": "blocked", "reason": reason, "escalation": True})


def unblock(feature: Feature, by: str, note: str, proof: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not by:
        raise HRError("--by is required")
    st = feature.state()
    if st["state"] != "blocked":
        raise HRError("feature is not blocked")
    prev = st["state_before_block"]
    st.update(state=prev, state_before_block=None, block_reason=None, block_kind=None)
    feature.save_state(st)
    feature.emit("unblocked", to=prev, note=note, actor=f"human:{by}", **(proof or {}))
    return st


def next_human_decision(feature: Feature, st: Dict[str, Any], lang: str = "en") -> Optional[str]:
    from runtime import hotfix
    from runtime.i18n import t

    from runtime import sample

    s = st["state"]
    ask = sample.pending(feature.ws) if s in GATE_STATES else []
    extra = " | " + t(lang, "decide_sample", ids=", ".join(ask)) if ask else ""
    if s == "awaiting_design_approval":
        return t(lang, "decide_design") + extra
    if s == "awaiting_final_approval":
        return t(lang, "decide_final") + extra
    if s == "awaiting_split_approval":
        return t(lang, "decide_split") + extra
    if s == "blocked":
        if st.get("block_kind") == "escalation":
            return t(lang, "decide_escalation", reason=st.get("block_reason"))
        return t(lang, "decide_blocker", reason=st.get("block_reason"))
    if s == "clarifying":
        qs = _open_blocking_questions(feature.requirements())
        if qs:
            return t(lang, "decide_questions", qs="; ".join(qs[:5]))
        from runtime import prototypes

        pick = prototypes.next_decision(feature, lang)
        if pick:
            return pick
    if s == "ready_to_merge":
        if hotfix.is_open(st):
            return t(lang, "decide_hotfix", gates=" + ".join(hotfix.pending_gates(feature, st)))
        return t(lang, "decide_merge")
    return None


def touch_git(feature: Feature, st: Dict[str, Any]) -> None:
    from runtime.common import current_branch, head_sha

    root = feature.ws.root
    st["git"]["last_seen_head"] = head_sha(root)
    st["git"]["branch"] = current_branch(root)
    st["git"]["last_seen_at"] = now()
