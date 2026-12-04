from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime import redact
from runtime.common import GateError, HRError, find_repo_root, fingerprint, git_read_cache, now
from runtime.state.store import Feature, Workspace, new_state

HUMAN_ONLY = ("approve", "record-manual", "unblock")
GATE_STATES = {"design": "awaiting_design_approval", "final": "awaiting_final_approval",
               "split": "awaiting_split_approval"}


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _read_json_arg(raw: str) -> Any:
    if raw == "-":
        return json.loads(sys.stdin.read())
    if raw.startswith("@"):
        return json.loads(Path(raw[1:]).read_text(encoding="utf-8"))
    return json.loads(raw)


def _feature(ws: Workspace, args) -> Feature:
    return ws.resolve(getattr(args, "feature", None))


def _revalidate(feature: Feature) -> List[str]:
    from runtime.approvals.gates import revalidate

    return revalidate(feature, feature.state())


def _count(items) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return out


def _fmt_counts(c: Dict[str, int]) -> str:
    return "(" + ", ".join(f"{k} {v}" for k, v in sorted(c.items())) + ")" if c else ""


def cmd_init(ws: Workspace, args) -> int:
    from runtime.config import preset_values, set_section

    if args.language and args.language not in ("en", "ko"):
        raise HRError("--language takes en or ko")
    try:
        agent_values = preset_values(args.agents) if args.agents else None
    except ValueError as exc:
        raise HRError(str(exc))
    drill = _redpill_values(args.redpill, args.redpill_difficulty, args.redpill_one_in)
    created = ws.init()
    if drill:
        from runtime import redpill

        redpill.set_config(ws, drill, {"by": "hr init", "via": "init"})
    if args.language:
        set_section(ws.config_path, "docs", {"language": args.language})
    if agent_values:
        set_section(ws.config_path, "agents", agent_values)
    print(f"human-rights workspace: {ws.wf}")
    for c in created:
        print(f"  created: {c}")
    print(f"report language: {(ws.config().get('docs') or {}).get('language', 'en')}")
    _print_agents(ws)
    _print_redpill(ws)
    print("Human decisions (approve / flag / record-manual / unblock / redpill / sample answer) are made in chat; the agent records them with `--quote`.")
    return 0


def _redpill_values(switch: Optional[str], difficulty: Optional[str], one_in: Optional[int],
                    author: Optional[str] = None, max_flags: Optional[int] = None) -> Dict[str, Any]:
    from runtime import redpill

    values: Dict[str, Any] = {}
    if switch:
        if switch not in ("on", "off"):
            raise HRError("--redpill takes on or off")
        values["enabled"] = switch == "on"
    if difficulty:
        if difficulty not in redpill.DIFFICULTY_CHOICES:
            raise HRError("difficulty takes " + ", ".join(redpill.DIFFICULTY_CHOICES))
        values["difficulty"] = difficulty
    if one_in is not None:
        if one_in < 1:
            raise HRError("--one-in must be at least 1")
        values["one_in"] = one_in
    if author:
        if author not in redpill.AUTHORS:
            raise HRError("--author takes " + " or ".join(redpill.AUTHORS))
        values["author"] = author
    if max_flags is not None:
        if max_flags < 1:
            raise HRError("--max-flags must be at least 1")
        values["max_flags"] = max_flags
    return values


def _print_redpill(ws: Workspace) -> None:
    from runtime import redpill

    s = redpill.settings(ws)
    shown = s["difficulty"] if s["difficulty"] != "adaptive" else f"adaptive (now {redpill.level(ws)})"
    print(f"Red pill mode: {'on' if s['enabled'] else 'off'}  |  about 1 in {s['one_in']} approval requests  |  "
          f"difficulty: {shown}  |  gates: {', '.join(s['gates'])}  |  drills written by: {s['author']}  |  "
          f"language: {s['language']}  |  a catch naming more than {s['max_flags']} rows is not counted")


def _print_reviews(r: Dict[str, Any], indent: str = "") -> None:
    per = f" ({r['rows_not_plant_per_approval']} per approval)" if r["approvals"] else ""
    print(f"{indent}approvals {r['approvals']} (drills off for {r['approvals_drills_off']}), "
          f"{r['approvals_naming_rows']} named at least one row  |  rows named that were not the plant: "
          f"{r['rows_not_plant']}{per}")


def _print_off(prog: Dict[str, Any], indent: str = "") -> None:
    from runtime.metrics import fmt_duration
    from runtime.redpill import LOG_FILE

    if prog["off_periods"]:
        print(f"{indent}drills were off for {fmt_duration(prog['off_seconds'])} in {len(prog['off_periods'])} "
              f"period{'' if len(prog['off_periods']) == 1 else 's'}:")
    for p in prog["off_periods"]:
        reason = p["reason"] or ("no reason recorded" if p["via"] != "init" else "set through hr init")
        print(f"{indent}  {p['from']} to {p['to'] or 'now'} ({fmt_duration(p['seconds'])}), by {p['by']}: {reason}")
    if prog["setting_changes"]:
        print(f"{indent}settings changed {prog['setting_changes']} time{'' if prog['setting_changes'] == 1 else 's'} "
              f"(.human-rights/{LOG_FILE} has each change)")


def _print_agents(ws: Workspace) -> None:
    from runtime.config import agent_settings

    preset = (ws.config().get("agents") or {}).get("preset") or "custom"
    print(f"sub-agents (preset: {preset}):")
    for role, a in agent_settings(ws.config()).items():
        extra = f"  [!] {'; '.join(a['problems'])}" if a["problems"] else ""
        print(f"  {a['agent']:<17} model {a['model']:<8} effort {a['effort'] or 'default'}{extra}")


def cmd_agents(ws: Workspace, args) -> int:
    from runtime.config import agent_settings

    ws.require_init()
    if args.json:
        _print_json(agent_settings(ws.config()))
        return 0
    _print_agents(ws)
    return 0


def cmd_new(ws: Workspace, args) -> int:
    from runtime import hotfix
    from runtime.state import machine

    ws.require_init()
    hotfix.require_none_overdue(ws)
    fid = ws.next_feature_id(args.slug or args.title)
    f = Feature(ws, fid)
    for sub in ("tasks", "details", ".internal"):
        (f.dir / sub).mkdir(parents=True, exist_ok=True)
    st = new_state(fid, args.title, args.request or args.title)
    fp = fingerprint(ws.root)
    st["git"]["base_sha"] = fp["commit_sha"]
    f.save_state(st)
    f.emit("feature_created", title=args.title, request=st["request"], base_sha=fp["commit_sha"])
    machine.transition(f, "triaging", "request received")
    ws.set_active(fid)
    print(fid)
    print(f"  {f.dir}")
    return 0


def cmd_classify(ws: Workspace, args) -> int:
    from runtime import history, intent, sample
    from runtime.i18n import lang_of
    from runtime.routing import floor, policy
    from runtime.routing.router import apply_route, route

    f = _feature(ws, args)
    st = f.state()
    flags = [x.strip() for x in (args.flags or "").split(",") if x.strip()]
    if args.paths is None:
        declared = list((st.get("routing") or {}).get("declared_paths") or [])
    else:
        declared = [x.strip() for x in args.paths.split(",") if x.strip()]
    if args.probe:
        if args.axes:
            raise HRError("--probe only reports what the runtime finds; it does not classify. Run it first, then "
                          "`hr classify --axes ...`")
        return _probe_scan(ws, f, st, declared)
    if not args.axes:
        raise HRError("--axes is required (or --probe, to see what the runtime finds before you score)")
    tampered = floor.problem(ws, st, history=True) or policy.problem(ws, st, history=True)
    if tampered:
        raise GateError(tampered)
    intent.refuse_if_changed(ws, st)
    touched = floor.touched(ws, st, declared)
    hits = policy.hits(ws, st, declared)
    past = history.evaluate(ws, touched, exclude=f.id)
    cfg = ws.config()
    result = route(_read_json_arg(args.axes), flags, cfg, hits, past, lang_of(ws))
    old_probe = (st.get("routing") or {}).get("probe")
    notes = apply_route(st, result, now())
    st["routing"]["declared_paths"] = declared
    probe = _probe(args, old_probe)
    st["routing"]["probe"] = probe
    st["routing"]["floor_seal"] = (floor.read_seal(ws) or {}).get("rules_sha256")
    st["routing"]["policy_seal"] = (policy.read_seal(ws) or {}).get("rules_sha256")
    st["routing"]["intent_seal"] = intent.seal_sha(ws)
    st["size"] = _size_record(args.size, args.size_reason)
    f.save_state(st)
    sample.on_classified(f)
    f.emit("classified", mode=st["mode"], flags=result["flags"], effective_scores=result["effective_scores"],
           required_gates=st["required_gates"], note=args.note or "", size=st["size"], floor=result["floor"],
           history=result["history"])
    gates = ", ".join(sorted({f"{g['gate']} ({g['reason']})" for g in st["gate_reasons"]})) or "none"
    print(f"mode: {st['mode']}  |  required gates: {gates}")
    for r in result["reasons"] + notes + _autonomy_notes(ws, cfg):
        print(f"  - {r}")
    if probe:
        others = probe["consumers"]
        print(f"  - other places that use {probe['concept'] or 'what this changes'}: "
              + (", ".join(others) if others else "none found") + f" (searched: {', '.join(probe['searched'])})")
    else:
        print("  - no search for other places that use what this changes was recorded (`--concept`, `--searched`, "
              "`--consumers`)")
    _print_size(st)
    _print_intent(ws, declared, [args.concept] if args.concept else [], quiet=True)
    return 0


def _print_scan(found: Dict[str, Any]) -> None:
    from runtime import probe

    h, cfg = found["history"], found["settings"]
    print(f"paths: {', '.join(found['paths']) or 'none (pass --paths)'}")
    print(f"co-changed files (last {cfg['lookback_commits']} commits: {h['commits']} read, {h['bulk']} bulk and "
          f"{h['renames']} rename-only skipped, {h['with_target']} touched these paths; needs {cfg['min_cochanges']}+ "
          f"times and {round(cfg['min_rate'] * 100)}%+):")
    for c in found["cochange"]:
        print(f"  - {probe.describe({'kind': 'cochange', **c})}")
    if not found["cochange"]:
        print("  none")
    print("linked invariant surfaces:")
    for inv in found["invariants"]:
        print(f"  - {inv['id']}: {inv['text']}")
        for s in inv["surfaces"]:
            print(f"      also on `{s}`")
        if not inv["surfaces"]:
            print("      no other surface")
    if not found["invariants"]:
        print("  none")
    for r in found["policy"]:
        print(f"policy: `{r['pattern']}` ({r.get('source') or 'floor'}) -> {r['level']}: {', '.join(r['paths'])}")
    for s in found["sensitive"]:
        print(f"sensitive ({s['kind']}): {s['path']}")
    for e in found["errors"]:
        print(f"could not read: {e}")
    wanted = probe.items(found)
    if wanted:
        print(f"at L2 and L3 each of these {len(wanted)} needs a row in `impact.consumers` "
              "(change, check or unrelated with a reason)")


def _probe_scan(ws: Workspace, f: Feature, st: Dict[str, Any], declared: List[str]) -> int:
    from runtime import probe
    from runtime.routing import floor, policy

    tampered = floor.problem(ws, st) or policy.problem(ws, st)
    if tampered:
        raise GateError(tampered)
    found = probe.scan(ws, st, declared)
    probe.record(f, found)
    _print_scan(found)
    return 0


def _autonomy_notes(ws: Workspace, cfg: Dict[str, Any]) -> List[str]:
    from runtime.i18n import lang_of, t

    lang = lang_of(ws)
    out = []
    for note in (cfg.get("autonomy") or {}).get("notes") or []:
        values = {k: (t(lang, v) if k == "why" else v) for k, v in note.items() if k != "key"}
        out.append(t(lang, note["key"], **values))
    return out


def cmd_autonomy(ws: Workspace, args) -> int:
    from runtime import autonomy, human
    from runtime.i18n import lang_of, t

    ws.require_init()
    lang = lang_of(ws)
    if args.action == "set":
        profile = args.profile
        if profile not in autonomy.PROFILES:
            raise HRError(f"hr autonomy set <profile>: the profile is one of {', '.join(autonomy.PROFILES)}")
        if autonomy.is_loosening(ws, profile):
            autonomy.refuse_without_boundary(ws, lang, profile)
            who = human.resolve(ws, args.by, args.quote)
        elif args.quote is not None:
            who = human.resolve(ws, args.by, args.quote)
        else:
            who = {"by": args.by or "agent", "via": "unquoted"}
        entry = autonomy.set_profile(ws, profile, who)
        fid = ws.active_feature_id()
        if fid:
            actor = "agent" if who["via"] == "unquoted" else f"human:{who['by']}"
            ws.resolve(fid).emit("autonomy_changed", actor=actor, action=entry["action"], before=entry["from"],
                                 after=entry["to"], **human.proof_fields(who))
        print(t(lang, "autonomy_set", action=t(lang, "autonomy_set_" + entry["action"]), before=entry["from"],
                after=entry["to"], by=who["by"], via=who["via"]))
        if fid:
            print(t(lang, "autonomy_apply_later"))
        return 0
    cfg = ws.config()
    a = cfg["autonomy"]
    print(t(lang, "autonomy_line", effective=a["effective"], requested=a["requested"], owner=a["owner"]))
    for line in _autonomy_notes(ws, cfg):
        print(f"  ! {line}")
    for name in autonomy.PROFILES:
        print(f"  {'*' if name == a['effective'] else ' '} {name}: {t(lang, 'autonomy_desc_' + name.replace('-', '_'))}")
    return 0


def _size_record(size: Optional[str], reason: Optional[str]) -> Optional[Dict[str, Any]]:
    if not size:
        return None
    if not (reason or "").strip():
        raise HRError("--size needs --size-reason: what makes this one feature, or which separately verifiable "
                      "results it contains")
    return {"decision": size, "reason": reason.strip(), "at": now()}


def _print_size(st: Dict[str, Any]) -> None:
    from runtime.groups import SIZE_MODES

    size = st.get("size")
    if size:
        print(f"size: {size['decision']} - {size['reason']}")
        if size["decision"] == "compound":
            print("  next: `hr transition splitting`, then write .internal/split.json (see the splitting reference)")
    elif st.get("mode") in SIZE_MODES:
        print(f"size: not decided - {st['mode']} needs `--size single|compound --size-reason ...` before moving on")


def cmd_size(ws: Workspace, args) -> int:
    f = _feature(ws, args)
    st = f.state()
    if st["state"] not in ("triaging", "clarifying", "investigating", "planning"):
        raise GateError(f"the size is decided before the design is approved (current: {st['state']})")
    st["size"] = _size_record(args.size, args.reason)
    f.save_state(st)
    f.emit("sized", size=st["size"])
    _print_size(st)
    return 0


def cmd_split_check(ws: Workspace, args) -> int:
    from runtime import groups

    f = _feature(ws, args)
    res = groups.check_split(f)
    f.emit("split_checked", ok=res["ok"], hard_fail=len(res["hard_fail"]), warnings=len(res["warnings"]))
    if args.json:
        _print_json(res)
    else:
        print("split quality gate: " + ("PASS" if res["ok"] else "HARD FAIL"))
        for h in res["hard_fail"]:
            print(f"  x {h}")
        for w in res["warnings"]:
            print(f"  ! {w}")
    return 0 if res["ok"] else 3


def cmd_start(ws: Workspace, args) -> int:
    from runtime import groups, hotfix
    from runtime.state import machine

    hotfix.require_none_overdue(ws)
    f = _feature(ws, args)
    st = f.state()
    if groups.is_group(st):
        _revalidate(f)
        st = f.state()
        row = groups.next_child(f, st)
        if not row:
            left = groups.unfinished(f, st)
            if not left:
                print(f"{f.id}: every feature is finished. Run the group checks: `hr transition integrating -f {f.id}`")
                return 0
            raise GateError(f"{f.id}: no feature can start now ({', '.join(left)})")
        f = Feature(ws, row["feature_id"])
        st = f.state()
    if st["state"] != "proposed":
        raise GateError(f"{f.id} is not waiting in a group (current: {st['state']})")
    machine.transition(f, "triaging", "started from its group")
    ws.set_active(f.id)
    b = groups.brief(f, f.state())
    if args.json:
        _print_json(b)
        return 0
    print(f"{f.id} started (part of {b['group']})")
    print(f"  result when done: {b['outcome']}")
    print(f"  verified on its own by: {b['verify_alone']}")
    if b["sources"]:
        print(f"  source: {b['source_document'] or '-'} {', '.join(str(s) for s in b['sources'])}")
    if b["code_status"]:
        print(f"  code today: {b['code_status']}")
    if b["built_on"]:
        print("  built on: " + ", ".join(f"{x['key']} ({x['feature_id']})" for x in b["built_on"]))
    for d in b["shared_decisions"]:
        print(f"  group decision {d.get('id', '')}: {d.get('question')} -> {d.get('answer')}")
    print("  Copy the group decisions into requirements.json (decided_by: group) instead of asking again. "
          "Then classify it like any request - including its own size.")
    return 0


def _status_data(f: Feature) -> Dict[str, Any]:
    from runtime import groups, hotfix, prototypes, redpill, sample
    from runtime.approvals.gates import design_parts, design_status, final_status
    from runtime.state.machine import STATE_LABELS, next_human_decision
    from runtime.verification import environments, evidence, failures, fidelity

    st = f.state()
    ds = design_status(f, st)
    fp = fingerprint(f.ws.root)
    req = f.requirements()
    tasks = f.task_graph().get("tasks", [])
    summ = evidence.summarize(f.test_plan(), f.test_results(), fp, lenient=st.get("mode") in ("L0", "L1"),
                              mode=st.get("mode"))
    return {
        "feature_id": f.id,
        "title": st["title"],
        "kind": st.get("kind", "feature"),
        "parent": st.get("parent"),
        "size": st.get("size"),
        "split_approval": groups.split_status(f, st),
        "children": [{k: r[k] for k in ("key", "feature_id", "state", "mode", "title")}
                     for r in groups.ordered_children(f, st)],
        "state": st["state"],
        "state_label": STATE_LABELS.get(st["state"], st["state"]),
        "mode": st.get("mode"),
        "required_gates": st["required_gates"],
        "gate_reasons": sorted({g["reason"] for g in st.get("gate_reasons", [])}),
        "design_approval": {**ds, "parts": design_parts(ds)},
        "final_approval": final_status(f, st, fp),
        "open_questions": [q for q in req.get("open_questions", []) if q.get("status", "open") == "open"],
        "tasks": {"total": len(tasks), "by_status": _count(t.get("status", "planned") for t in tasks)},
        "tests": {"required": len(summ["rows"]), "by_status": summ["counts"]},
        "worktrees": {k: v.get("status") for k, v in (st.get("parallel") or {}).get("worktrees", {}).items()},
        "checkpoint": st.get("checkpoint"),
        "rollbacks": [{"task_id": k, **x} for k, v in (st.get("parallel") or {}).get("worktrees", {}).items()
                      for x in v.get("rollbacks", [])],
        "unresolved_failures": [x["id"] for x in failures.unresolved(f)],
        "test_changes": [x["test"]["id"] for x in fidelity.pending(f)] if st.get("kind") != "group" else [],
        "substitutes": [x["test"]["id"] for x in environments.pending(f)],
        "human_flags": [{"item": x["item"], "note": x.get("note", "")} for x in redpill.open_flags(f)],
        "prototype": prototypes.status_data(f) if st.get("kind") != "group" else None,
        "grading_samples": sample.pending(f.ws),
        "block_reason": st.get("block_reason"),
        "hotfix": hotfix.summary(f, st),
        "open_hotfixes": [h for h in hotfix.open_in(f.ws) if h["feature_id"] != f.id],
        "git": fp,
        "next_human_decision": next_human_decision(f, st),
    }


_PARTS = {"both": "intent approved, plan approved", "intent_only": "intent approved (plan not required here)"}


def _format_status(d: Dict[str, Any]) -> str:
    def ap(required: bool, s: Dict[str, Any]) -> str:
        if not required:
            return "not required"
        if s["valid"]:
            parts = s.get("parts")
            return f"approved ({s['approval']['approver']})" + (f", {_PARTS[parts]}" if parts else "")
        return "pending"

    g = d["git"]
    git_line = "no git" if not g["git"] else f"{(g['commit_sha'] or '')[:10]}" + (
        f" ({len(g['dirty_paths'])} uncommitted changes)" if g["dirty"] else " (clean)")
    part = f"  |  part of {d['parent']}" if d.get("parent") else ""
    if d.get("kind") == "group":
        done = sum(1 for c in d["children"] if c["state"] == "completed")
        lines = [
            f"{d['feature_id']} — {d['title']}  [group]",
            f"state: {d['state_label']} ({d['state']}){part}",
            f"split approval: {ap(True, d['split_approval'])}  |  features: {done} of {len(d['children'])} done",
        ]
        lines += [f"  {c['feature_id']}  {c['mode'] or '--'}  {c['state']}  {c['title']}" for c in d["children"]]
        lines += [
            f"group checks {d['tests']['required']} {_fmt_counts(d['tests']['by_status'])}",
            f"unresolved failures: {', '.join(d['unresolved_failures']) or 'none'}  |  code: {git_line}",
        ]
    else:
        size = f"  |  size: {d['size']['decision']}" if d.get("size") else ""
        lines = [
            f"{d['feature_id']} — {d['title']}",
            f"state: {d['state_label']} ({d['state']})  |  mode: {d['mode'] or 'unclassified'}{size}{part}",
            f"approvals: design {ap(d['required_gates']['design'], d['design_approval'])} / "
            f"final {ap(d['required_gates']['final'], d['final_approval'])}"
            + (f"  (why: {', '.join(d['gate_reasons'])})" if d["gate_reasons"] else ""),
            f"open questions {len(d['open_questions'])}  |  tasks {d['tasks']['total']} {_fmt_counts(d['tasks']['by_status'])}  |  "
            f"required tests {d['tests']['required']} {_fmt_counts(d['tests']['by_status'])}",
            f"unresolved failures: {', '.join(d['unresolved_failures']) or 'none'}  |  code: {git_line}",
        ]
    active_wt = [k for k, v in d.get("worktrees", {}).items() if v == "active"]
    if d.get("worktrees"):
        lines.append("worktrees: " + ", ".join(f"{k} {v}" for k, v in sorted(d["worktrees"].items()))
                     + (f"  ({len(active_wt)} active)" if active_wt else ""))
    if d.get("checkpoint"):
        c = d["checkpoint"]
        lines.append(f"last verified checkpoint: {c['sha'][:10]} ({c.get('kind')}" + (f", {c['task_id']}" if c.get("task_id") else "") + ")")
    for x in d.get("rollbacks") or []:
        lines.append(f"rolled back: {x['task_id']} to {x['checkpoint'][:10]} ({x['trigger']}); failed work on {x['failed_ref']}; "
                     f"report {x['report']}")
    if d.get("human_flags"):
        lines.append("human review flags: " + "; ".join(f"{x['item']}" + (f" ({x['note']})" if x["note"] else "") for x in d["human_flags"]))
    if d.get("prototype"):
        p = d["prototype"]
        lines.append(f"UI prototype: {p['phase']}, {p['options']} option(s)"
                     + (f", chosen {p['chosen']} (prototype_ref {p['hash']})" if p["chosen"] else ""))
    if d.get("grading_samples"):
        lines.append("ungated decisions to review: " + ", ".join(d["grading_samples"])
                     + " (`hr sample show <id>`: the scores next to the diff, and one question for the human)")
    if d.get("test_changes"):
        lines.append("tests changed after they were locked: " + ", ".join(d["test_changes"])
                     + " (`hr test-change`; final approval waits for the human's decision on each)")
    if d.get("substitutes"):
        lines.append("passed in another environment than planned: " + ", ".join(d["substitutes"])
                     + " (`hr substitute`; final approval waits for the human's decision on each)")
    if d["block_reason"]:
        lines.append(f"blocked because: {d['block_reason']}")
    lines += _hotfix_lines(d)
    lines.append(f"next human decision: {d['next_human_decision'] or 'none'}")
    return "\n".join(lines)


def _hotfix_lines(d: Dict[str, Any]) -> List[str]:
    from runtime import hotfix

    lines = []
    if d.get("hotfix") and d["hotfix"]["status"] in ("unreviewed", "overdue"):
        lines.append("! " + hotfix.describe(d["hotfix"]))
    for h in d.get("open_hotfixes", []):
        due = f", due {h['due_at']}" if h["due_at"] else ""
        late = ": no new feature starts until it is reviewed" if h["overdue"] else ""
        lines.append(f"! {'OVERDUE' if h['overdue'] else 'unreviewed'} hotfix in {h['feature_id']} "
                     f"({h['title']}){due}{late}")
    return lines


def cmd_status(ws: Workspace, args) -> int:
    from runtime import hotfix

    ws.require_init()
    if not args.feature and not ws.active_feature_id():
        feats = ws.list_features()
        print("No active feature." + (f" Features: {', '.join(feats)}" if feats else ""))
        for line in _hotfix_lines({"open_hotfixes": hotfix.open_in(ws)}):
            print(line)
        return 0
    f = _feature(ws, args)
    notes = _revalidate(f)
    d = _status_data(f)
    d["revalidation"] = notes
    if args.json:
        _print_json(d)
    else:
        for n in notes:
            print(f"! {n}")
        print(_format_status(d))
    return 0


def cmd_resume(ws: Workspace, args) -> int:
    from runtime.common import current_branch
    from runtime.state.machine import touch_git

    f = _feature(ws, args)
    checks: List[str] = []
    checks += [f"event log: {p}" for p in f.verify_chain()]
    checks += _revalidate(f)
    st = f.state()
    fp = fingerprint(ws.root)
    last = st["git"].get("last_seen_head")
    if last and fp["commit_sha"] and last != fp["commit_sha"]:
        checks.append(f"HEAD moved since last recorded: {last[:10]} -> {fp['commit_sha'][:10]} (check for unrecorded commits)")
    if st["git"].get("branch") and fp["git"]:
        br = current_branch(ws.root)
        if br != st["git"]["branch"]:
            checks.append(f"branch changed: recorded {st['git']['branch']} / current {br}")
    if fp.get("dirty"):
        checks.append("uncommitted changes: " + ", ".join(fp["dirty_paths"][:8]))
    for t in f.task_graph().get("tasks", []):
        ev = t.get("verified_evidence") or {}
        if t.get("status") == "verified" and fp["git"] and ev.get("code_tree") != fp["code_tree"]:
            checks.append(f"{t['id']}: code changed after it was verified (re-verify during integration)")
    for tid, wt in (st.get("parallel") or {}).get("worktrees", {}).items():
        if wt.get("status") != "active":
            continue
        wpath = Path(wt["path"])
        if not wpath.exists():
            checks.append(f"{tid}: worktree {wpath} is missing (discard it with `hr worktree remove {tid} --force`)")
            continue
        wfp = fingerprint(wpath)
        if wfp.get("dirty"):
            checks.append(f"{tid}: worktree has uncommitted changes ({', '.join(wfp['dirty_paths'][:5])})")
        ev = next((t.get("verified_evidence") for t in f.task_graph().get("tasks", []) if t["id"] == tid), None) or {}
        if ev and ev.get("code_tree") != wfp.get("code_tree"):
            checks.append(f"{tid}: worktree code changed after verification (re-verify before merging)")
    if st["github"].get("prs") or st["github"].get("feature_issue"):
        from runtime.adapters.github import gh

        av = gh.availability(f)
        if not av["available"]:
            checks.append("GitHub state not checked: " + av["reason"])
        else:
            for key, v in st["github"].get("prs", {}).items():
                d = gh.pr_live(f, v["number"])
                checks.append(f"PR #{v['number']} ({key}): " + (d.get("error") or
                              f"{d.get('state')}{' draft' if d.get('isDraft') else ''}, "
                              f"CI {d['checks']['failing']} failing / {d['checks']['pending']} pending"))
    touch_git(f, st)
    f.save_state(st)
    f.emit("resumed", checks=len(checks))
    ws.set_active(f.id)
    print(_format_status(_status_data(f)))
    print("\nresume checks:" if checks else "\nresume checks: stored state matches the real state")
    for c in checks:
        print(f"  - {c}")
    return 0


def cmd_transition(ws: Workspace, args) -> int:
    from runtime.state import machine

    f = _feature(ws, args)
    _revalidate(f)
    before = f.id
    st = machine.transition(f, args.to, args.reason or "")
    if f.id != before:
        print(f"{before} is now {f.id}  ({f.dir})")
    print(f"{f.id}: -> {st['state']}")
    if st["state"] == "completed":
        _suggest_intent(ws, f)
    _after_child(ws, f, st)
    return 0


def _after_child(ws: Workspace, f: Feature, st: Dict[str, Any]) -> None:
    from runtime import groups

    if not st.get("parent") or st["state"] not in groups.DONE:
        return
    parent = Feature(ws, st["parent"])
    pst = parent.load("state")
    if not pst:
        return
    if ws.active_feature_id() in (f.id, None):
        ws.set_active(parent.id)
    left = groups.unfinished(parent, pst)
    if left:
        print(f"{parent.id}: {len(left)} feature(s) left. Next: `hr start -f {parent.id}`")
    else:
        print(f"{parent.id}: every feature is finished. Run the group checks: `hr transition integrating -f {parent.id}`")


def cmd_plan_check(ws: Workspace, args) -> int:
    from runtime.verification import environments
    from runtime.verification.plan_check import check_plan

    f = _feature(ws, args)
    st = f.state()
    from runtime import probe

    res = check_plan(f.requirements(), f.task_graph(), f.test_plan(), st.get("mode") or "L3", environments.of(f),
                     probe.required(f, st))
    from runtime import oracle, prototypes

    from runtime import check_packs

    o_hard, o_warn = oracle.plan_problems(f)
    from runtime import drift

    d_hard, d_warn = drift.plan_problems(f)
    u_hard, u_warn = prototypes.plan_problems(f)
    p_hard, p_warn = check_packs.plan_problems(f)
    res["hard_fail"] += o_hard + p_hard + d_hard + u_hard
    res["warnings"] += o_warn + p_warn + d_warn + u_warn
    res["ok"] = not res["hard_fail"]
    f.emit("plan_checked", ok=res["ok"], hard_fail=len(res["hard_fail"]), warnings=len(res["warnings"]))
    if args.json:
        _print_json(res)
    else:
        print("plan quality gate: " + ("PASS" if res["ok"] else "HARD FAIL"))
        for h in res["hard_fail"]:
            print(f"  x {h}")
        for w in res["warnings"]:
            print(f"  ! {w}")
    return 0 if res["ok"] else 3


def _boundary_gate(f: Feature, st: Dict[str, Any], status: str, task_id: str) -> None:
    from runtime.routing import policy

    if status != "verified":
        return
    try:
        policy.enforce(f, st)
    except GateError as exc:
        from runtime.scheduler import checkpoints

        note = checkpoints.on_boundary_breach(f, st, task_id, str(exc))
        if note:
            raise GateError(f"{exc}\n{note}")
        raise


def cmd_task(ws: Workspace, args) -> int:
    from runtime import scope
    from runtime.verification import evidence
    from runtime.verification.plan_check import TASK_STATUSES

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    if args.status not in TASK_STATUSES:
        raise HRError(f"status must be one of {', '.join(TASK_STATUSES)}")
    graph = f.task_graph()
    task = next((t for t in graph.get("tasks", []) if t["id"] == args.task_id), None)
    if task is None:
        raise HRError(f"no such task: {args.task_id}")
    _boundary_gate(f, st, args.status, task["id"])
    if args.status in ("in_progress", "implemented", "verified") and st["state"] not in ("executing", "verifying_tasks", "integrating"):
        raise GateError(f"implementation/verification status changes are only allowed in executing, verifying_tasks or integrating (current: {st['state']})")
    if args.status == "verified":
        from runtime.scheduler.worktrees import code_root

        lenient = st.get("mode") in ("L0", "L1")
        fp = fingerprint(code_root(f, st, task["id"]))
        if not lenient and (not fp["git"] or fp["dirty"]):
            raise GateError("verified needs test evidence on committed code (commit, then re-run `hr verify --task`)")
        scope.enforce(f, st, task, code_root(f, st, task["id"]))
        tests = evidence.required_tests(f.test_plan(), task_id=task["id"], graph=graph)
        if not tests:
            raise GateError(f"{task['id']}: no required tests are linked to this task")
        summ = evidence.summarize(f.test_plan(), f.test_results(), fp, lenient=lenient, tests=tests, mode=st.get("mode"))
        bad = [f"{r['test']['id']}={r['status']}" for r in summ["rows"] if not evidence.is_pass(r["status"], lenient)]
        if bad:
            raise GateError(f"{task['id']}: tests not passing on the current code: {', '.join(bad)}")
        task["verified_evidence"] = {
            "run_ids": [r["run"]["run_id"] for r in summ["rows"]],
            "commit_sha": fp["commit_sha"],
            "code_tree": fp["code_tree"],
            "worktree": (st.get("parallel") or {}).get("worktrees", {}).get(task["id"], {}).get("status") == "active",
            "verified_at": now(),
        }
        if fp["git"] and not fp["dirty"]:
            from runtime.scheduler import checkpoints

            checkpoints.record_task(f, task["id"], fp["commit_sha"], task["verified_evidence"]["run_ids"])
    prev = task.get("status", "planned")
    task["status"] = args.status
    if args.note:
        task.setdefault("notes", []).append({"at": now(), "text": args.note})
    f.save("task_graph", graph)
    f.emit("task_status", task_id=task["id"], **{"from": prev, "to": args.status}, note=args.note or "")
    print(f"{task['id']}: {prev} -> {args.status}")
    return 0


def _next_test_id(plan: Dict[str, Any]) -> str:
    nums = [int(t["id"].split("-")[1]) for t in plan.get("tests", [])
            if t.get("id", "").startswith("TEST-") and t["id"].split("-")[1].isdigit()]
    return f"TEST-{(max(nums) + 1 if nums else 1):03d}"


def _redaction_line(run: Dict[str, Any], what: str) -> str:
    red = run.get("redactions") or {}
    if not red.get("count"):
        return ""
    kinds = ", ".join(f"{k} x{n}" for k, n in red["kinds"].items())
    return f"redacted {red['count']} secret(s) from {what} before saving ({kinds})"


def _print_redactions(run: Dict[str, Any], what: str) -> None:
    line = _redaction_line(run, what)
    if line:
        print("        " + line)


def _print_base(r: Dict[str, Any]) -> int:
    from runtime.verification import fidelity

    if r["status"] == "base_unavailable":
        print(f"[BASE] {r['test_id']}  not run before the change: {r['note']}")
        return 1
    where = f"commit {r['base_sha'][:10]}, test files from the current tree"
    if r.get("before") == "environment":
        cause = {"command_not_found": "command not found", "setup_failed": "the worktree setup failed",
                 "spawn_failed": "the command could not start"}.get(r.get("env_cause"), "environment error")
        print(f"[BASE-ENV] {r['test_id']}  environment error before the change: {cause} (exit={r['exit_code']}, "
              f"{where})  log={r['log_ref']}")
        print("        This says nothing about the test, so it is not accepted as a failing run. Fix the environment: "
              "`worktree.setup_command` and `worktree.shared_paths` in .human-rights/config.yaml say how a fresh "
              "worktree gets its dependencies (.venv, node_modules, build/). Then run `hr verify` again.")
        return 1
    if r["status"] == "passed":
        print(f"[BASE-PASS] {r['test_id']}  passes before the change ({where})  log={r['log_ref']}")
        print("        This test is not accepted as evidence. The human decides in chat: it is a regression test "
              "(re-type it in test-plan.json, a plan change), or it does not test the change (fix the test).")
        print(f"        Record the decision with `hr base-pass {r['test_id']} regression|fix-test --quote "
              "\"<their words>\"`.")
        _print_redactions(r, "the output and log")
        return 1
    print(f"[BASE] {r['test_id']}  failed before the change: {fidelity.how_failed(r)} (exit={r['exit_code']}, "
          f"{where})  log={r['log_ref']}")
    _print_redactions(r, "the output and log")
    return 0


def cmd_verify(ws: Workspace, args) -> int:
    from runtime.verification import behaviour, environments, evidence, runner

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    cfg = ws.config().get("verification", {})
    plan = f.test_plan()
    if args.adhoc:
        if st["approvals"].get("design"):
            raise GateError("an approved test plan cannot be changed with --adhoc - edit test-plan.json and get re-approval")
        tid = args.adhoc_id or _next_test_id(plan)
        if not any(t["id"] == tid for t in plan.get("tests", [])):
            plan.setdefault("tests", []).append({
                "id": tid, "title": args.title or args.adhoc, "type": args.type,
                "level": args.level if args.level != "all" else "task",
                "command": args.adhoc, "pass_criteria": "exit code 0", "required": True,
                "requirement_ids": [], "task_ids": [args.task] if args.task else [],
            })
            f.save("test_plan", plan)
        args.test = [tid]
    tests = []
    if args.tasks:
        pass
    elif args.test:
        wanted = set(args.test)
        tests = [t for t in plan.get("tests", []) if t["id"] in wanted]
        missing = wanted - {t["id"] for t in tests}
        if missing:
            raise HRError("tests not in the test plan: " + ", ".join(sorted(missing)))
    else:
        tests = evidence.required_tests(plan, level=None if args.level == "all" else args.level,
                                        task_id=args.task, graph=f.task_graph())
    from runtime.scheduler.worktrees import code_root

    parallel = args.parallel if args.parallel is not None else int(cfg.get("max_parallel_tests", 4))
    timeout = args.timeout or int(cfg.get("default_timeout_seconds", 900))
    retries = int(cfg.get("max_same_failure_retries", 3))
    if args.tasks:
        jobs = []
        for tid in args.tasks:
            root_t = code_root(f, st, tid)
            wt = tid if root_t != ws.root else None
            for t in evidence.required_tests(plan, task_id=tid, graph=f.task_graph()):
                jobs.append({"test": t, "cwd": root_t, "worktree_task": wt})
        if not jobs:
            raise HRError("no tests to run")
        env = environments.run_environment(ws.config(), [j["test"] for j in jobs], args.env, "local")
        runs = runner.run_jobs(f, jobs, timeout, env, retries, parallel, args.rerun_base)
    else:
        if not tests:
            raise HRError("no tests to run")
        root_t = code_root(f, st, args.task)
        env = environments.run_environment(ws.config(), tests, args.env, "local")
        runs = runner.run_tests(f, tests, timeout, env, retries, cwd=root_t,
                                worktree_task=args.task if root_t != ws.root else None, max_parallel=parallel,
                                rerun_base=args.rerun_base)
    from runtime.scheduler import checkpoints

    checkpoints.after_verify(f)
    failed = 0
    tests_by_id = {t["id"]: t for t in plan.get("tests", [])}
    for r in runs:
        if r.get("phase") == "base":
            failed += _print_base(r)
            continue
        mark = {"passed": "PASS", "failed": "FAIL", "manual_required": "HUMAN",
                "agent_required": "AGENT"}.get(r["status"], r["status"])
        line = f"[{mark}] {r['test_id']}" + (f" (worktree {r['worktree_task']})" if r.get("worktree_task") else "")
        if r.get("concurrency", 1) > 1:
            line += f" [parallel x{r['concurrency']}]"
        if r.get("exit_code") is not None:
            line += f"  exit={r['exit_code']} {r.get('duration_s')}s  log={r.get('log_ref')}"
        if r.get("accepted") is False:
            line = line.replace("[PASS]", "[PASS, NOT ACCEPTED]", 1)
            failed += 1
        elif r.get("substitute"):
            line = line.replace("[PASS]", "[PASS, IN SUBSTITUTE]", 1)
        if r.get("note"):
            line += f"\n        {r['note']}"
        if r.get("compare"):
            line += "\n        " + behaviour.summary(r["compare"], tests_by_id.get(r["test_id"]))
        if _redaction_line(r, "the output and log"):
            line += "\n        " + _redaction_line(r, "the output and log")
        if r.get("failure"):
            fl = r["failure"]
            line += (f"\n        failure record {fl['id']} ({fl['retry_count']} in a row)"
                     + (" - escalated to a human, state is now blocked" if fl["escalated"] else ""))
        print(line)
        if r["status"] == "failed":
            failed += 1
            for tl in (r.get("output_tail") or "").strip().splitlines()[-15:]:
                print(f"        | {tl}")
    return 1 if failed else 0


def cmd_test_change(ws: Workspace, args) -> int:
    from runtime import human
    from runtime.verification import fidelity

    f = _feature(ws, args)
    if args.action == "accept":
        if not args.ids:
            raise HRError("name the tests: `hr test-change accept TEST-001 --quote \"<their words>\"`")
        who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
        for item in fidelity.accept(f, args.ids, who["by"], human.proof_fields(who)):
            files = ", ".join(c["path"] for c in item["changes"])
            print(f"{item['test']['id']}: change to {files} accepted by {who['by']} via {who['via']}; "
                  "the test is locked at the new content")
        return 0
    items = fidelity.pending(f)
    if args.json:
        _print_json([{"test": i["test"]["id"], "changes": i["changes"]} for i in items])
        return 0
    if not items:
        print("no locked test file has changed")
    for i in items:
        print(f"{i['test']['id']}: " + ", ".join(f"{c['path']} ({c['kind']})" for c in i["changes"]))
    if items:
        print("The human accepts each change in chat (`hr test-change accept <id> --quote \"<their words>\"`), "
              "or the file goes back to its locked content. The diff is in verification.md (`hr render`).")
    return 0


def cmd_substitute(ws: Workspace, args) -> int:
    from runtime import human
    from runtime.verification import environments

    f = _feature(ws, args)
    if args.action == "accept":
        if not args.ids:
            raise HRError("name the tests: `hr substitute accept TEST-001 --quote \"<their words>\"`")
        who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
        for item in environments.accept(f, args.ids, who["by"], human.proof_fields(who)):
            print(f"{item['test']['id']}: pass in {item['run'].get('environment')} (planned: "
                  f"{item['test'].get('environment')}) accepted as a disclosed gap by {who['by']} via {who['via']}")
        return 0
    rows = environments.rows(f)
    results = f.test_results()
    if args.json:
        _print_json([{"test": r["test"]["id"], "planned": r["test"].get("environment"),
                      "ran_in": r["run"].get("environment"), "run": r["run"]["run_id"],
                      "accepted": environments.acceptance(results, r["run"])} for r in rows])
        return 0
    if not rows:
        print("no test passed in another environment than the plan names")
    for r in rows:
        acc = environments.acceptance(results, r["run"])
        print(f"{r['test']['id']}: planned {r['test'].get('environment')}, ran in {r['run'].get('environment')}"
              + (f" - accepted by {acc['by']}" if acc else ""))
    if environments.pending(f):
        print("Final approval waits for the human to accept each one in chat (`hr substitute accept <id> --quote "
              "\"<their words>\"`), or for the test to run again in its planned environment "
              "(`hr verify --env <name>`).")
    return 0


def cmd_base_pass(ws: Workspace, args) -> int:
    from runtime import human
    from runtime.verification import fidelity

    f = _feature(ws, args)
    who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
    fidelity.decide_base_pass(f, args.test_id, args.decision, who["by"], human.proof_fields(who))
    print(f"{args.test_id.upper()}: recorded by {who['by']} via {who['via']}")
    if args.decision == "regression":
        print("  Re-type the test as `regression` in test-plan.json. That is a plan change: the design approval is "
              "invalidated and asked for again.")
    else:
        print("  Fix the test so it fails without the change, commit, and run `hr verify` again. It runs before the "
              "change again because its files changed.")
    return 0


def cmd_record_manual(ws: Workspace, args) -> int:
    from runtime.verification import runner

    from runtime import human

    f = _feature(ws, args)
    test = next((t for t in f.test_plan().get("tests", []) if t["id"] == args.test_id), None)
    if test is None:
        raise HRError(f"no such test: {args.test_id}")
    who = human.resolve(ws, args.by, args.quote)
    cfg = ws.config().get("verification", {})
    if args.result == "passed":
        pending = _machine_tests_pending(f)
        if pending:
            raise GateError("machine tests come first: a human result is recorded only after every script and "
                            "agent test passes on the current code. Still open: " + ", ".join(pending))
    from runtime.verification import environments

    env = environments.run_environment(ws.config(), [test], args.env, "manual")
    run = runner.record_manual(f, test, args.result == "passed", who["by"], args.note or "", args.evidence, env,
                               int(cfg.get("max_same_failure_retries", 3)), human.proof_fields(who))
    print(f"{run['run_id']} {test['id']} = {run['status']} (reviewer: {who['by']}, via {who['via']})")
    _print_redactions(run, "the note and evidence")
    return 0


def _machine_tests_pending(f: Feature) -> List[str]:
    from runtime.verification import evidence

    st = f.state()
    lenient = st.get("mode") in ("L0", "L1")
    tests = [t for t in evidence.required_tests(f.test_plan()) if evidence.runner_of(t) != "human"]
    summ = evidence.summarize(f.test_plan(), f.test_results(), fingerprint(f.ws.root), lenient=lenient, tests=tests,
                              mode=st.get("mode"))
    return [f"{r['test']['id']}={r['status']}" for r in summ["rows"] if not evidence.is_pass(r["status"], lenient)]


def _agent_test(f: Feature, test_id: str) -> Dict[str, Any]:
    from runtime.verification import evidence

    test = next((t for t in f.test_plan().get("tests", []) if t["id"] == test_id), None)
    if test is None:
        raise HRError(f"no such test: {test_id}")
    if evidence.runner_of(test) != "agent":
        raise HRError(f"{test_id} is run by {evidence.runner_of(test)}, not by an agent")
    return test


def cmd_test_brief(ws: Workspace, args) -> int:
    from runtime import check_packs, review
    from runtime.config import agent_settings
    from runtime.verification import runner

    f = _feature(ws, args)
    test = _agent_test(f, args.test_id)
    ev_dir = runner.evidence_dir(f, test["id"])
    ev_dir.mkdir(parents=True, exist_ok=True)
    rel = ev_dir.relative_to(ws.root).as_posix()
    steps = "\n".join(f"  {i}. DO: {s.get('do')}\n     PASS ONLY IF: {s.get('expect')}"
                      for i, s in enumerate(test.get("steps") or [], 1))
    waiting = review.recheckable(f, test["id"])
    recheck = ("\n\nEarlier findings of this test have no disposition yet. After the steps, check each one again in "
               "the running product and add to report.json:\n"
               '  "rechecked": [{"finding": "<FND-id>", "present": true|false, "observed": "<what you saw>", '
               '"evidence": "<path of the evidence file, required when present is false>"}]\n'
               "Findings to check:\n" + "\n".join(f"  {x['id']}: {x['what']}" for x in waiting)) if waiting else ""
    from runtime.verification import environments

    envs = environments.of(f)
    where = (f"Say where you ran the steps: add \"environment\": one of {', '.join(envs)} to report.json. If it is not "
             f"{test.get('environment')}, the pass is recorded as a substitute pass.\n") if envs else ""
    prompt = (
        f"You are hr-tester. Run {test['id']} \"{test.get('title', '')}\" for feature {f.id}.\n"
        f"Repository root: {ws.root}\n"
        f"Environment: {test.get('environment') or 'not specified'}\n"
        + where +
        f"Overall pass criteria (approved by the human, do not reinterpret): {test.get('pass_criteria')}\n\n"
        f"Steps, in order. Each step passes only if its stated result is observed exactly:\n{steps}\n\n"
        f"For every step save one evidence file (screenshot, recording, or captured output) under {rel}/ "
        f"named step-<n>.<ext>, taken at the moment the result is visible. Do not capture a secret: text evidence "
        f"is redacted when it is recorded, screenshots and recordings are not inspected.\n"
        f"Then write {rel}/report.json:\n"
        '  {"by": "hr-tester", "steps": [{"status": "passed|failed", "observed": "<what you actually saw>", '
        '"evidence": "<path of the evidence file>"}, ...], "findings": [{"what": "<one sentence: what is wrong, as you saw '
        'it, outside the steps>", "observed": "<the output or text you saw>", "evidence": "<path of an evidence '
        'file under ' + rel + '/>"}]}\n'
        "One entry per step, same order. Report what you saw, not what should have happened. If a step cannot be "
        "performed, mark it failed and say why. Do not edit code, do not fix anything, do not run hr.\n"
        "A finding needs `observed` and a non-empty `evidence` file, like a step. A finding that says what could "
        'happen ("might", "could theoretically") or has no evidence file is refused, and the whole report with it. '
        "Report only what you reproduced, and drop a lead you cannot."
        + recheck
        + check_packs.tester_section(f, test)
    )
    from runtime import prototypes

    ui = prototypes.tester_reference(f, test["id"])
    if ui:
        prompt += prototypes.tester_text(ui, ws.root)
    out = {"test_id": test["id"], "evidence_dir": rel, "report": f"{rel}/report.json", "prompt": prompt,
           "agent": {"subagent_type": "hr-tester", **agent_settings(ws.config())["tester"]["agent_call"]},
           **({"ui_reference": ui} if ui else {})}
    if args.json:
        _print_json(out)
    else:
        print(prompt)
    return 0


def cmd_check_packs(ws: Workspace, args) -> int:
    from runtime import check_packs

    f = _feature(ws, args)
    st = f.state()
    rows = check_packs.status(f)
    if args.json:
        _print_json({"feature_id": f.id, "mode": st.get("mode"), "items": rows,
                     "packs": [{k: p[k] for k in ("name", "source", "file", "why")} for p in check_packs.active(f)]})
        return 0
    if not rows:
        print("no check pack applies: no flag names one and no changed or declared path matches `check_packs.*_paths`")
        return 0
    strict = st.get("mode") in check_packs.STRICT_MODES
    print("L3: every item needs a test that names it (`check_items`) or an N/A reason (`check_na`); plan-check refuses "
          "an open one" if strict else f"{st.get('mode')}: the packs are guidance; plan-check does not require answers")
    for p in check_packs.active(f):
        print(f"pack {p['name']} ({p['why']}; {p['file']})")
        for r in (x for x in rows if x["pack"] == p["name"]):
            mark = {"test": ", ".join(r["tests"]), "na": "N/A: " + str(r["reason"]), "open": "open"}[r["answer"]]
            print(f"  {r['id']} [{mark}] {r['text']}")
    return 0


def cmd_oracle_brief(ws: Workspace, args) -> int:
    from runtime import oracle

    b = oracle.brief(_feature(ws, args))
    if args.json:
        _print_json(b)
    else:
        print(b["prompt"])
    return 0


def cmd_oracle_submit(ws: Workspace, args) -> int:
    from runtime import oracle

    f = _feature(ws, args)
    res = oracle.submit(f, _read_json_arg(args.source if args.source == "-" else "@" + args.source))
    for t in res["tests"]:
        print(f"{t['id']} {t['title']} ({t['type']}; {', '.join(t['requirement_ids'])}): added to the test plan, "
              f"test files locked")
    for s in res["skipped"]:
        print(f"{s['requirement_id']}: skipped by the author: {s['reason']}")
    if res["uncovered"]:
        print("must-requirements with no oracle test (the implementer's own tests cover them): "
              + ", ".join(res["uncovered"]))
    print(f"{len(res['tests'])} tests accepted")
    return 0


def cmd_record_agent(ws: Workspace, args) -> int:
    from runtime.verification import runner

    f = _feature(ws, args)
    test = _agent_test(f, args.test_id)
    report_path = Path(args.report) if args.report else runner.evidence_dir(f, test["id"]) / "report.json"
    if not report_path.is_absolute():
        report_path = ws.root / report_path
    if not report_path.is_file():
        raise HRError(f"no report at {report_path}")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HRError(f"report is not valid JSON: {exc}")
    retries = int(ws.config().get("verification", {}).get("max_same_failure_retries", 3))
    run = runner.record_agent(f, test, report, retries, report_path)
    for s in run["steps"]:
        print(f"  step {s['n']}: {s['status']}  expect: {s['expect']}  observed: {s['observed']}")
    for fid, x in zip(run["finding_ids"], run["findings"]):
        print(f"  finding: {x} ({fid})")
    for c in run["rechecked"]:
        print(f"  {c['finding']} re-checked: " + ("still there" if c["present"] else "gone") + f" ({c['observed']})")
    print(f"{run['run_id']} {test['id']} = {run['status']} (evidence: {run['evidence']})")
    _print_redactions(run, "the report and the text evidence")
    if run.get("unscanned_evidence"):
        print("        " + redact.binary_reminder(run["unscanned_evidence"]))
    if run["finding_ids"]:
        print("  each finding needs a disposition before final approval: fixed (`hr finding fix`), or the human "
              "accepts the risk or says it is not a defect (`hr finding accept|dismiss`)")
    if run.get("dirty"):
        print("  ran on uncommitted changes: counts for L0/L1 completion only")
    if run.get("failure"):
        fl = run["failure"]
        print(f"  failure record {fl['id']} ({fl['retry_count']} in a row)"
              + (" - escalated to a human, state is now blocked" if fl["escalated"] else ""))
    return 0 if run["status"] == "agent_passed" else 1


def cmd_failures(ws: Workspace, args) -> int:
    from runtime.verification import failures

    f = _feature(ws, args)
    if args.classify:
        res = failures.classify(f, args.classify, args.cause_type, args.cause, args.suspect, args.fix_task, args.retest)
        print(f"{args.classify}: {res['guidance']}")
        if res["next_state"]:
            print(f"  suggested next state: hr transition {res['next_state']}")
        return 0
    rows = f.failures().get("failures", [])
    if args.json:
        _print_json(rows)
        return 0
    if not rows:
        print("no failure records")
    for x in rows:
        print(f"{x['id']} [{x['status']}] {x['test_id']} x{x['retry_count']} | cause {x['cause_type']}"
              f" | suspect {', '.join(x.get('suspect_tasks', [])) or '-'} | fix {x.get('fix_task') or '-'}")
    return 0


def _gate_since(f: Feature, args) -> Optional[str]:
    from runtime import human

    if args.quote is None:
        return None
    st = f.state()["state"]
    return human.entered_at(f, st) if st in GATE_STATES.values() or st == "blocked" else None


def _apply_flags(f: Feature, items: List[str], by: str, note: str, proof: Dict[str, Any],
                 notes: Optional[Dict[str, str]] = None) -> Tuple[List[str], int]:
    from runtime import redpill

    results = redpill.flag_all(f, items, by, note, proof, notes)
    for res in results:
        print(res["message"])
    return [r["item"] for r in results if not r["caught"]], len(results)


def cmd_approve(ws: Workspace, args) -> int:
    from runtime import human, redpill
    from runtime.approvals import gates
    from runtime.state import machine

    f = _feature(ws, args)
    _revalidate(f)
    if args.gate == "plan":
        return _approve_plan(ws, f, args)
    expected = GATE_STATES[args.gate]
    current = f.state()["state"]
    if current != expected:
        raise GateError(f"{args.gate} approval is only possible in {expected} (current: {current})")
    who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
    by, proof = who["by"], human.proof_fields(who)
    concerns, named = _apply_flags(f, args.flag or [], by, args.note or "", proof, getattr(args, "flag_notes", None))
    if concerns:
        if args.gate in ("design", "final"):
            redpill.record_decision(f, args.gate, by, named, False)
        raise GateError("not approved: the human pointed out " + ", ".join(concerns) + ". Address each point "
                        "(change the plan and resubmit, or explain why it is fine) and ask for approval again.")
    st = f.state()
    if args.gate == "split":
        from runtime import groups

        rec = groups.approve_split(f, st, by, args.note or "", proof)
        made = groups.sync_children(f, st)
        f.save_state(st)
        print(f"split approval recorded: {by} via {who['via']} | bundle {rec['bundle_hash'][:12]}")
        for fid in made["created"]:
            print(f"  created: {fid} (waiting)")
        for fid in made["cancelled"]:
            print(f"  cancelled: {fid} (removed from the split)")
        machine.transition(f, "delivering", "split approved", actor=f"human:{by}")
        print(f"state -> delivering. Start the first feature: `hr start -f {f.id}`")
        return 0
    if args.gate == "design":
        rec = gates.approve_design(f, st, by, args.scope or "", args.note or "", proof)
        redpill.record_decision(f, "design", by, named, True)
        f.save_state(st)
        print(f"design approval recorded: {by} via {who['via']} | bundle {rec['bundle_hash'][:12]} | "
              f"intent {rec['intent_hash'][:12]}" + (f" plan {rec['plan_hash'][:12]}" if "plan" in rec["parts"]
                                                      else " (plan not required here)"))
        machine.transition(f, "executing", "design approved", actor=f"human:{by}")
        print("state -> executing")
    else:
        rec = gates.approve_final(f, st, by, args.risks or "", args.note or "", proof)
        redpill.record_decision(f, "final", by, named, True)
        f.save_state(st)
        print(f"final approval recorded: {by} via {who['via']} | commit {rec['commit_sha'][:10]}")
        machine.transition(f, "ready_to_merge", "final approval", actor=f"human:{by}")
        print("state -> ready_to_merge (merging follows repository rules and `hr merge-check`)")
    return 0


PLAN_GATE_STATES = ("triaging", "clarifying", "investigating", "planning")


def _approve_plan(ws: Workspace, f: Feature, args) -> int:
    """L1 with a plan gate: the human approved the plan shown in chat. Recorded, then the feature starts."""
    from runtime import human
    from runtime.state import machine

    st = f.state()
    if not st.get("plan_gate"):
        raise GateError("no plan approval is required here: `hr classify` sets it only for an L1 change on a risky "
                        "path. Use `hr approve design` or `hr approve final` at their states")
    if st["state"] not in PLAN_GATE_STATES:
        raise GateError(f"plan approval comes before any edit (current state: {st['state']})")
    # The plan is shown after the classification, so only a message after it can approve it.
    who = human.resolve(ws, args.by, args.quote, (st.get("routing") or {}).get("classified_at"))
    proof = human.proof_fields(who)
    rec = {"approver": who["by"], "approved_at": now(), "note": args.note or "", **proof}
    ev = f.emit("approval_granted", gate="plan", approver=who["by"], actor=f"human:{who['by']}", **proof)
    rec["event_hash"] = ev["hash"]
    st["approvals"]["plan"] = rec
    f.save_state(st)
    print(f"plan approval recorded: {who['by']} via {who['via']}")
    machine.transition(f, "executing", "plan approved", actor=f"human:{who['by']}")
    print("state -> executing")
    return 0


def cmd_hotfix(ws: Workspace, args) -> int:
    from runtime import hotfix, human

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    if args.h_cmd == "start":
        if args.quote is not None and args.reason:
            raise HRError("the reason is the human's quoted words: pass --quote alone (--reason is for a human "
                          "at a terminal, without --quote)")
        if args.quote is None and not args.reason:
            raise HRError("a hotfix needs the human's reason, in their own words: --quote \"<their words>\"")
        who = human.resolve(ws, args.by, args.quote)
        hotfix.declare(f, st, who.get("quote") or args.reason, who)
        f.save_state(st)
        h = st["hotfix"]
        gates = " and ".join(h["deferred_gates"])
        print(f"hotfix recorded: {who['by']} via {who['via']} | reason: {h['reason']}")
        print(f"  deferred: the {gates} approval. The design and final documents are still written, tests and the "
              "floor check still run, and red pill drills do not run on the review.")
        print(f"  review within {h['review_hours']:g}h of the change being ready to merge. Until then the feature "
              "stays open as an unreviewed hotfix, and no new feature starts once the deadline passes.")
        print("  Next: `hr transition executing` (no design approval is needed).")
        return 0
    pending = hotfix.pending_gates(f, st) if hotfix.is_open(st) else []
    gate = args.gate
    if gate is None and pending:
        raise HRError(f"name the gate the human is reviewing: design or final (pending: {', '.join(pending)})")
    h = st.get("hotfix") or {}
    since = (h.get("review_started_at") if gate == "final" else h.get("declared_at")) if args.quote is not None else None
    who = human.resolve(ws, args.by, args.quote, since)
    proof = human.proof_fields(who)
    if gate is None:
        if not hotfix.is_open(st):
            raise GateError(f"{f.id} has no hotfix waiting for review")
        hotfix.close(f, st, who["by"], proof)
        f.save_state(st)
        print(f"{f.id}: no gate is left to review, hotfix closed")
        return 0
    rec = hotfix.review(f, st, gate, who["by"], args.note or "", args.risks or "", proof)
    f.save_state(st)
    print(f"deferred {gate} approval recorded: {who['by']} via {who['via']} | "
          + (f"bundle {rec['bundle_hash'][:12]}" if gate == "design" else f"commit {rec['commit_sha'][:10]}"))
    left = hotfix.pending_gates(f, st) if hotfix.is_open(st) else []
    if left:
        print(f"still to review: {', '.join(left)}")
    else:
        print(f"{f.id}: hotfix reviewed. The feature can be completed once it is merged: `hr transition completed`")
    return 0


def cmd_view(ws: Workspace, args) -> int:
    from runtime import view

    f = _feature(ws, args)
    _revalidate(f)
    if args.prototypes:
        from runtime import view_prototypes

        path = view_prototypes.write(f, args.out)
        print(f"prototype picker page: {path}")
        print("Ask the human to choose there and paste the copied block into the chat, then record it with "
              "`hr review-submit --quote \"<its first line>\"`.")
    else:
        path = view.write(f, args.out)
        print(f"review page: {path}")
    if args.open:
        import webbrowser

        if not webbrowser.open(path.resolve().as_uri()):
            print("could not open a browser; open the file yourself")
    return 0


def cmd_clarify(ws: Workspace, args) -> int:
    from runtime import prototypes

    return prototypes.cmd_clarify(ws, args)


def cmd_review_respond(ws: Workspace, args) -> int:
    from runtime import review_rounds

    f = _feature(ws, args)
    rnd = review_rounds.respond(f, args.item, args.changed, args.part or "")
    print(f"recorded for round {rnd['n']}: {args.item.upper()}")
    return 0


def cmd_review_submit(ws: Workspace, args) -> int:
    from runtime import review_submit

    return review_submit.cmd_review_submit(ws, args)


def cmd_reject(ws: Workspace, args) -> int:
    from runtime.state import machine

    f = _feature(ws, args)
    st = f.state()
    expected = GATE_STATES[args.gate]
    if st["state"] != expected:
        raise GateError(f"a {args.gate} change request is recorded only in {expected} (current: {st['state']})")
    from runtime import human

    target = args.to or {"design": "clarifying", "split": "splitting"}.get(args.gate, "rework_required")
    who = human.resolve(ws, args.by or "user (chat)", args.quote, _gate_since(f, args), terminal=False)
    proof = human.proof_fields(who)
    f.emit("approval_rejected", gate=args.gate, reason=args.reason, by=args.by or "user (chat)", **proof)
    machine.transition(f, target, f"{args.gate} change requested: {args.reason}")
    print(f"change request recorded | state -> {target}")
    return 0


def cmd_unblock(ws: Workspace, args) -> int:
    from runtime.state import machine

    from runtime import human

    f = _feature(ws, args)
    who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
    st = machine.unblock(f, who["by"], args.note or "", human.proof_fields(who))
    print(f"unblocked -> {st['state']}")
    return 0


def _csv(text: Optional[str]) -> List[str]:
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def _probe(args, old: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if args.concept is None and args.searched is None and args.consumers is None:
        return old
    searched = _csv(args.searched)
    if not searched:
        raise HRError("--searched is required with --concept or --consumers: the names you looked for")
    return {"concept": (args.concept or "").strip(), "searched": searched, "consumers": _csv(args.consumers)}


def cmd_impact(ws: Workspace, args) -> int:
    from runtime import docs, probe

    f = _feature(ws, args)
    st = f.state()
    declared = list((st.get("routing") or {}).get("declared_paths") or [])
    if args.scan and args.recheck:
        raise HRError("--scan and --recheck are two commands: scan first, then record the second search")
    if args.scan:
        found = probe.scan(ws, st, declared)
        probe.record(f, found)
        _print_scan(found)
        return 0
    if not args.recheck:
        print(docs.impact_block(f))
        return 0
    terms = _csv(args.searched)
    if not terms:
        raise HRError("--recheck needs --searched: the names you looked for in the code as it is now")
    fp = fingerprint(ws.root)
    if fp.get("dirty") and st.get("mode") in ("L2", "L3"):
        raise GateError("commit first: the second search is recorded for one version of the code")
    found = probe.scan(ws, st, declared)
    probe.record(f, found)
    st = f.state()
    left = probe.problems(probe.required(f, st), (f.requirements().get("impact") or {}).get("consumers"))
    if left:
        raise GateError("the second search is not recorded: the runtime found places the impact table does not "
                        "answer, in the code as it is now:" + "".join(f"\n  - {x}" for x in left)
                        + "\nAdd each to requirements.json (a plan change), then run this again")
    st["impact_recheck"] = {"at": now(), "commit_sha": fp.get("commit_sha"), "code_tree": fp.get("code_tree"),
                            "searched": terms, "note": args.note or ""}
    f.save_state(st)
    f.emit("impact_rechecked", commit_sha=fp.get("commit_sha"), searched=terms, note=args.note or "")
    print(f"second search recorded at {str(fp.get('commit_sha') or 'no commit')[:10]}: {', '.join(terms)}")
    print("  a place that is not in the impact table goes into requirements.json with a task or a test (a plan change)")
    return 0


def cmd_review_brief(ws: Workspace, args) -> int:
    from runtime import review
    from runtime.config import agent_settings

    f = _feature(ws, args)
    out = review.brief(f)
    out["agent"] = {"subagent_type": review.REVIEWER, **agent_settings(ws.config())["code_reviewer"]["agent_call"]}
    if args.json:
        _print_json(out)
    else:
        print(out["prompt"])
    return 0


def cmd_record_review(ws: Workspace, args) -> int:
    from runtime import review

    f = _feature(ws, args)
    path = Path(args.report) if args.report else review.report_path(f)
    if not path.is_absolute():
        path = ws.root / path
    if not path.is_file():
        raise HRError(f"no report at {path}")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HRError(f"report is not valid JSON: {exc}")
    res = review.record(f, report, path)
    rev = res["review"]
    print(f"{rev['id']} recorded at {rev['commit_sha'][:10]}: {len(rev['files_read'])} changed file(s) read, "
          f"{len(res['new'])} finding(s)")
    _print_redactions(rev, "the report")
    for x in res["new"]:
        print(f"  {x['id']} [{x['kind']}] {review._place(x)}: {x['what']}")
    if res["closed"]:
        print("  closed, because their code changed and was reviewed again: " + ", ".join(res["closed"]))
    waiting = res["open"] + [x["id"] for x in res["new"]]
    if waiting:
        print("  no disposition yet: " + ", ".join(waiting) + ". Remove the code and run the review again, or the "
              "human accepts it with a reason (`hr finding accept <id> --reason ... --quote`)")
    return 0


def cmd_finding(ws: Workspace, args) -> int:
    from runtime import human, review

    f = _feature(ws, args)
    if args.action in ("accept", "dismiss"):
        if not args.ids:
            raise HRError(f"name the findings: `hr finding {args.action} FND-001 --reason ...`")
        who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
        for fid in args.ids:
            x = getattr(review, args.action)(f, fid, args.reason or "", who["by"], human.proof_fields(who))
            print(f"{x['id']} {x['disposition']['kind']} by {who['by']} via {who['via']}: {x['disposition']['reason']}")
        return 0
    if args.action == "fix":
        if not args.ids:
            raise HRError("name the findings: `hr finding fix FND-001 --commit <sha>`")
        for fid in args.ids:
            x = review.fix(f, fid, args.commit)
            d = x["disposition"]
            print(f"{x['id']} fixed in {d['commit_sha'][:10]}: {d['run']} checked it again and did not see it")
        return 0
    data = review.load(f)
    if args.json:
        _print_json(data)
        return 0
    if not data["findings"]:
        print("no findings recorded" if data["reviews"] else "no findings and no review of the written code is recorded")
    for x in data["findings"]:
        d = x.get("disposition") or {}
        tail = d.get("reason") or d.get("review") or d.get("run") or ""
        label = x["source"] if x["source"] == review.TESTER else x["kind"]
        print(f"{x['id']} [{d.get('kind') or 'open'}{': ' + tail if tail else ''}] {label} "
              f"{review._place(x)} | {x['what']}")
    return 0


def cmd_choice(ws: Workspace, args) -> int:
    from runtime import choices

    f = _feature(ws, args)
    if args.action == "add":
        if args.source:
            entries = choices.read_entries(args.source)
            for e in entries:
                if isinstance(e, dict):
                    e.setdefault("task", args.task)
                    if args.stage:
                        e.setdefault("stage", args.stage)
        else:
            entry = {"task": args.task, "stage": args.stage}
            if args.none is not None:
                entry["none"] = args.none
            else:
                entry.update(topic=args.topic, priority=args.priority, chose=args.chose, over=args.over or [],
                             why=args.why, basis=args.basis, gives_up=args.gives_up, revisit_if=args.revisit_if,
                             where=args.where or [])
            entries = [entry]
        for x in choices.add(f, entries):
            what = f"nothing to choose: {x['none']}" if "none" in x else f"{x['topic']} -> {x['chose']}"
            print(f"{x['id']} [{x['stage']}{' ' + x['task'] if x.get('task') else ''}] {what}")
        for note in _revalidate(f):
            print(note)
        return 0
    if args.action == "drop":
        if not args.ids:
            raise HRError("name the choices: `hr choice drop CH-002`")
        for cid in choices.drop(f, args.ids):
            print(f"{cid} dropped")
        for note in _revalidate(f):
            print(note)
        return 0
    items = choices.load(f)["choices"]
    if args.stage:
        items = [x for x in items if x.get("stage") == args.stage]
    if args.task:
        items = [x for x in items if x.get("task") == args.task]
    if args.json:
        _print_json({"choices": items})
        return 0
    if not items:
        print("no choice recorded")
    for x in items:
        where = f" @ {', '.join(x['where'])}" if x.get("where") else ""
        what = f"nothing to choose: {x['none']}" if "none" in x else f"{x['topic']} -> {x['chose']} ({x['basis']}){where}"
        print(f"{x['id']} [{x['stage']}{' ' + x['task'] if x.get('task') else ''}] {what}")
    return 0


def cmd_scope_change(ws: Workspace, args) -> int:
    from runtime.state import machine

    f = _feature(ws, args)
    f.emit("scope_change_requested", task_id=args.task, reason=args.reason)
    st = machine.transition(f, "clarifying", f"scope change requested ({args.task or '-'}): {args.reason}")
    print(f"scope change recorded | state -> {st['state']} (reclassify with hr classify)")
    return 0


def cmd_render(ws: Workspace, args) -> int:
    from runtime import docs

    f = _feature(ws, args)
    _revalidate(f)
    updated = docs.render(f)
    print("updated: " + (", ".join(updated) if updated else "nothing (no hr:* blocks found)"))
    return 0


def cmd_change_size(ws: Workspace, args) -> int:
    from runtime import docs, size

    f = _feature(ws, args)
    if args.json:
        _print_json(size.measure(f))
    else:
        print(docs.size_block(f))
    return 0


def cmd_doc_check(ws: Workspace, args) -> int:
    from runtime import docs

    f = _feature(ws, args)
    res = docs.check_docs(f)
    print("document quality gate: " + ("PASS" if not res["errors"] else "FAIL"))
    for e in res["errors"]:
        print(f"  x {e}")
    for w in res["warnings"]:
        print(f"  ! {w}")
    return 0 if not res["errors"] else 3


def cmd_check(ws: Workspace, args) -> int:
    from runtime import docs, schema_check
    from runtime.verification import environments
    from runtime.verification.plan_check import check_plan

    f = _feature(ws, args)
    problems: List[str] = []
    problems += [f"[events] {p}" for p in f.verify_chain()]
    sch = schema_check.validate(f)
    if sch is None:
        print("schema validation: skipped (pip install jsonschema to enable)")
    else:
        problems += [f"[schema] {p}" for p in sch]
    problems += [f"[approval] {n}" for n in _revalidate(f)]
    st = f.state()
    if st.get("mode") in ("L2", "L3") and f.path("task_graph").exists():
        from runtime import check_packs, drift, oracle, probe, prototypes

        problems += [f"[plan] {p}" for p in check_plan(f.requirements(), f.task_graph(), f.test_plan(), st["mode"],
                                                       environments.of(f), probe.required(f, st))["hard_fail"]
                     + oracle.plan_problems(f)[0] + check_packs.plan_problems(f)[0]
                     + drift.plan_problems(f)[0] + prototypes.plan_problems(f)[0]]
    problems += [f"[docs] {p}" for p in docs.check_docs(f)["errors"]]
    print("integrity check: " + ("OK" if not problems else f"{len(problems)} problem(s)"))
    for p in problems:
        print(f"  - {p}")
    return 0 if not problems else 3


def cmd_log(ws: Workspace, args) -> int:
    f = _feature(ws, args)
    skip = ("seq", "event", "feature_id", "timestamp", "hash", "prev_hash", "actor")
    for ev in f.events()[-args.n:]:
        extra = {k: v for k, v in ev.items() if k not in skip}
        print(f"#{ev.get('seq')} {ev.get('timestamp')} {ev.get('event')} [{ev.get('actor')}] {json.dumps(extra, ensure_ascii=False)}")
    return 0


def cmd_gh(ws: Workspace, args) -> int:
    from runtime.adapters.github import gh

    f = _feature(ws, args)
    st = f.state()
    if args.gh_cmd == "status":
        _print_json(gh.availability(f))
        return 0
    if args.gh_cmd == "create-issues":
        items = gh.create_issues(f, st, args.dry_run)
        f.save_state(st)
        for i in items:
            print(f"{'(dry-run) ' if args.dry_run else ''}{i['kind']}: {i['title']}")
        return 0
    if args.gh_cmd == "link":
        gh.link(f, st, args.task, args.issue, args.pr, args.commit)
        f.save_state(st)
        print("link recorded")
        return 0
    if args.gh_cmd == "sync":
        live = gh.sync(f, st)
        f.save_state(st)
        _print_json(live)
        return 0
    raise HRError("unknown gh command")


def cmd_merge_check(ws: Workspace, args) -> int:
    from runtime.adapters.github import gh

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    problems = gh.merge_check(f, st)
    auto = ws.config().get("github", {}).get("auto_merge", False)
    if problems:
        print("merge not allowed:")
        for p in problems:
            print(f"  - {p}")
        return 3
    print("no merge blockers. " + ("auto_merge=true: merge is allowed" if auto
                                  else "auto_merge=false: a human merges, or explicitly tells the agent to"))
    return 0


def cmd_abort(ws: Workspace, args) -> int:
    from runtime.state import machine

    f = _feature(ws, args)
    from runtime import groups

    waiting = [Feature(ws, r["feature_id"]) for r in groups.children_of(f) if r["state"] == "proposed"]
    st = machine.transition(f, "cancelled", args.reason or "aborted by user")
    for child in waiting:
        machine.transition(child, "cancelled", f"group {f.id} was cancelled")
        print(f"{child.id}: cancelled (was waiting in {f.id})")
    if ws.active_feature_id() == f.id:
        ws.set_active(None)
    print(f"{f.id}: cancelled. Records ({f.dir}) and the work branch ({st['git'].get('branch') or '-'}) are kept.")
    _after_child(ws, f, st)
    return 0


def cmd_schedule(ws: Workspace, args) -> int:
    from runtime.scheduler import dag, worktrees

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    cfg = ws.config().get("scheduler", {})
    max_par = args.max or int(cfg.get("max_parallel_tasks", 3))
    plan = dag.plan_batch(f.task_graph(), (st.get("parallel") or {}).get("worktrees", {}), max_par)
    briefs = []
    if args.start:
        if st["state"] != "executing":
            raise GateError(f"tasks are started only in executing (current: {st['state']})")
        if not plan["batch"]:
            raise GateError("nothing can start now: "
                            + json.dumps({"deferred": plan["deferred"], "waiting": plan["waiting"]}, ensure_ascii=False))
        started = []
        try:
            for tid in plan["batch"]:
                worktrees.create(f, st, tid)
                started.append(tid)
        finally:
            if started:
                st.setdefault("parallel", {}).setdefault("batches", []).append({"tasks": started, "at": now()})
                f.save_state(st)
                f.emit("batch_scheduled", tasks=started, deferred=sorted(plan["deferred"]))
        from runtime.config import agent_settings

        call = agent_settings(ws.config())["task_worker"]["agent_call"]
        briefs = [{**worktrees.brief(f, st, tid), "agent": {"subagent_type": "hr-task-worker", **call}}
                  for tid in started]
    if args.json:
        _print_json({**plan, "briefs": briefs})
        return 0
    print(f"running: {', '.join(plan['running']) or 'none'}")
    print(f"{'started' if args.start else 'next batch'}: {', '.join(plan['batch']) or 'none'}")
    for tid, why in plan["deferred"].items():
        print(f"  deferred {tid}: {'; '.join(why)}")
    for tid, deps in plan["waiting"].items():
        print(f"  waiting {tid}: needs {', '.join(deps)} verified and merged")
    for b in briefs:
        print(f"\n----- brief for {b['task_id']} -----\n{b['prompt']}")
    return 0


def _print_env(rec: Dict[str, Any]) -> None:
    from runtime.verification import worktree_env

    line = worktree_env.describe(rec.get("env"))
    if line:
        print(f"  environment: {line}")
    setup = (rec.get("env") or {}).get("setup") or {}
    if setup and setup.get("exit_code") != 0:
        print("  [SETUP FAILED] the worktree has no working environment: fix `worktree.setup_command` in "
              ".human-rights/config.yaml")


def cmd_worktree(ws: Workspace, args) -> int:
    from runtime.scheduler import worktrees

    f = _feature(ws, args)
    _revalidate(f)
    st = f.state()
    if args.wt_cmd == "list":
        rows = (st.get("parallel") or {}).get("worktrees", {})
        if args.json:
            _print_json(rows)
            return 0
        if not rows:
            print("no worktrees")
        for tid, w in sorted(rows.items()):
            cp = f"  checkpoint {w['checkpoint']['sha'][:10]}" if w.get("checkpoint") else ""
            print(f"{tid} [{w['status']}] {w['branch']}  {w['path']}{cp}"
                  + (f"  ({w['status_note']})" if w.get("status_note") else ""))
        return 0
    if not args.task_id:
        raise HRError("task id required")
    if args.wt_cmd == "brief":
        b = worktrees.brief(f, st, args.task_id)
        if args.json:
            _print_json(b)
        else:
            print(b["prompt"])
        return 0
    if args.wt_cmd == "create":
        rec = worktrees.create(f, st, args.task_id)
        f.save_state(st)
        print(f"{args.task_id}: worktree {rec['path']} on {rec['branch']}")
        _print_env(rec)
        return 0
    if args.wt_cmd == "merge":
        rec = worktrees.merge(f, st, args.task_id)
        f.save_state(st)
        print(f"{args.task_id}: merged {rec['branch']} into {rec['integration_branch']} @ {rec['merged_into'][:10]}")
        if args.remove:
            worktrees.remove(f, st, args.task_id, force=False)
            f.save_state(st)
            print(f"{args.task_id}: worktree removed")
        return 0
    if args.wt_cmd == "rollback":
        from runtime.scheduler import checkpoints

        res = checkpoints.roll_back(f, args.task_id, "manual")
        if not res["done"]:
            raise GateError(f"{args.task_id}: not rolled back: {res['why']}")
        print(f"{args.task_id}: rolled back to {res['checkpoint'][:10]} ({res['checkpoint_kind']}); "
              f"failed work kept on {res['failed_ref']}")
        print(f"  diff: {res['diff']}\n  report: {res['report']}")
        return 0
    if args.wt_cmd == "remove":
        rec = worktrees.remove(f, st, args.task_id, args.force)
        f.save_state(st)
        print(f"{args.task_id}: worktree {rec['status']}")
        return 0
    raise HRError("unknown worktree command")


def _print_by_path(ws: Workspace, args) -> int:
    from runtime import history
    from runtime.i18n import lang_of, t

    ws.require_init()
    data = history.by_path(ws)
    if args.json:
        _print_json(data)
        return 0
    lang, cfg = lang_of(ws), data["settings"]
    print(t(lang, "by_path_header", days=cfg["window_days"], min=cfg["min_features"], t_inc=cfg["incidents"],
            t_rw=cfg["rework_rounds"]))
    for m in data["modules"]:
        flag = t(lang, "by_path_raises") if m["raises_risk"] else (t(lang, "by_path_small") if m["triggers"] else "")
        print("  " + t(lang, "by_path_row", module=m["module"], features=m["features"], done=m["completed"],
                       rate=m["rework_rate"], rw=m["rework_rounds"], rw_recent=m["rework_rounds_recent"],
                       fl=m["failures"], ed=m["escaped_defects"], ed_recent=m["escaped_defects_recent"],
                       im=m["intent_mismatches"], im_recent=m["intent_mismatches_recent"]) + flag)
    if not data["modules"]:
        print("  " + t(lang, "by_path_none"))
    if data["suggestions"]:
        print(t(lang, "by_path_suggest_header"))
        for x in data["suggestions"]:
            print("  " + t(lang, "by_path_suggest", module=x["module"], n=x["streak"], cov=x["mean_coverage"]))
    return 0


def cmd_metrics(ws: Workspace, args) -> int:
    from runtime import metrics, redpill, sample, triage

    if args.m_cmd == "record":
        f = _feature(ws, args)
        if args.kind not in metrics.MANUAL_KINDS:
            raise HRError(f"--kind must be one of {', '.join(metrics.MANUAL_KINDS)}")
        extra = {}
        if args.category and args.category not in redpill.CATEGORIES:
            raise HRError(f"--category must be one of {', '.join(redpill.CATEGORIES)}")
        if args.kind in metrics.VISIBILITY_KINDS:
            if args.visible_at_approval is None:
                raise HRError(f"{args.kind} needs --visible-at-approval yes|no: ask the human whether the problem was "
                              "visible in what they were shown when they approved. Never guess the answer")
            extra["visible_at_approval"] = args.visible_at_approval
            if args.visible_at_approval == "yes" and not args.category:
                raise HRError(f"a {args.kind} visible at approval needs --category: the kind of flaw it was, one of "
                              f"{', '.join(redpill.CATEGORIES)}. It decides which kinds the red pill drills plant more "
                              "often. Pick the nearest one from what the human described, and ask them if unsure")
            if args.category:
                extra["category"] = args.category
        elif args.visible_at_approval is not None or args.category:
            raise HRError(f"--visible-at-approval and --category apply only to {' and '.join(metrics.VISIBILITY_KINDS)}")
        f.emit("metric_recorded", kind=args.kind, value=args.value, note=args.note or "", actor=args.by or "agent", **extra)
        print(f"recorded {args.kind}={args.value:g}")
        return 0
    fd = metrics.fmt_duration
    if args.by_path:
        return _print_by_path(ws, args)
    if args.all:
        ws.require_init()
        data = metrics.aggregate(ws)
        if args.json:
            _print_json(data)
            return 0
        print(f"features {data['features']} (completed {data['completed']})  |  mean verification coverage "
              f"{data['mean_verification_coverage']}  |  tokens {data['total_tokens']:.0f}  |  test time {fd(data['total_test_seconds'])}")
        for m, v in data["by_mode"].items():
            print(f"  {m}: {v['features']} done, lead {fd(v['mean_lead_time_s'])}, approval wait "
                  f"{fd(v['mean_approval_wait_s'])}, rework {v['mean_rework_rate']}, escaped defects {v['escaped_defects']:.0f}, review misses {v['review_misses']:.0f}")
        print(f"  escaped defects: {metrics.fmt_visibility(data['escaped_defects_by_visibility'])}")
        print(f"  intent mismatch: {metrics.fmt_visibility(data['intent_mismatch_by_visibility'])}")
        print(f"  review misses (visible at approval only): {data['review_misses']:.0f}")
        hf = data["hotfix"]
        print(f"  hotfixes (review deferred): {hf['hotfixes']}, reviewed {hf['reviewed']} (mean wait "
              f"{fd(hf['mean_review_wait_s'])}), unreviewed {hf['unreviewed']}, overdue {hf['overdue']}, "
              f"dropped {hf['dropped']}, reviews without a drill {hf['reviews_without_drills']}")
        print(f"  ungated decisions checked by the human: {sample.fmt(data['grading_sample'])}")
        print(f"  findings rejected before the human saw them (noise): {triage.fmt(data['findings_triage'])}")
        print(f"  drift from the owner's intent: {metrics.fmt_drift(data['intent_drift'])}")
        rp = data["redpill"]
        print(f"  red pill: drills {rp['drills']}, caught {rp['caught']}, after a refusal {rp['caught_after_refusal']}, "
              f"scattershot (not counted) {rp['scattershot']}, missed {rp['missed']}, catch rate {rp['catch_rate']}")
        _print_reviews(rp, "    ")
        _print_off(rp, "    ")
        return 0
    f = _feature(ws, args)
    d = metrics.feature_metrics(f)
    if args.json:
        _print_json(d)
        return 0
    print(f"{d['feature_id']} ({d.get('mode')}, {d.get('state')})")
    print(f"  lead time {fd(d['lead_time_s'])}  |  approval wait {fd(d['approval_wait_s'])}  |  "
          f"escalation wait {fd(d['escalation_wait_s'])}  |  human review {d['human_review_minutes']:.0f} min (recorded)")
    print(f"  rework rate {d['rework_rate']}  |  failures {d['failures']}  |  invalidations {d['invalidations']}  |  "
          f"rejections {d['rejections']}  |  scope changes {d['scope_changes']}  |  reclassifications {d['reclassifications']}")
    print(f"  test runs {d['test_runs']} ({d['failed_runs']} failed, {fd(d['test_seconds'])})  |  "
          f"verification coverage {d['verification_coverage']}")
    print(f"  escaped defects {d['escaped_defects']:.0f} ({metrics.fmt_visibility(d['escaped_defects_by_visibility'])})  |  "
          f"intent mismatch {d['intent_mismatch']:.0f} ({metrics.fmt_visibility(d['intent_mismatch_by_visibility'])})  |  "
          f"review misses {d['review_misses']:.0f}")
    if d.get("hotfix"):
        hf = d["hotfix"]
        print(f"  hotfix: {hf['status']}, review due {hf['due_at'] or 'not started'}, review wait "
              f"{fd(hf['review_wait_s'])}, drills skipped on {hf['drills_skipped']} gate(s)")
    print(f"  unnecessary question rate {d['unnecessary_question_rate']}  |  tokens {d['tokens']:.0f}  |  agent time {fd(d['agent_seconds'])}")
    print(f"  ungated decisions checked by the human: {sample.fmt(d['grading_sample'])}")
    print(f"  findings rejected before the human saw them (noise): {triage.fmt(d['findings_triage'])}")
    print(f"  global invariants: {metrics.fmt_feature_drift(d['intent_drift'])}")
    rp = d["redpill"]
    print(f"  red pill: drills {rp['drills']}, caught {rp['caught']}, after a refusal {rp['caught_after_refusal']}, "
          f"scattershot (not counted) {rp['scattershot']}, missed {rp['missed']}, catch rate {rp['catch_rate']}")
    _print_reviews(rp, "    ")
    for b in d["parallel_batches"]:
        print(f"  parallel batch {', '.join(b['tasks'])}: serial {fd(b['serial_s'])} vs wall {fd(b['wall_s'])} (x{b['speedup']})")
    return 0


def cmd_templates(ws: Workspace, args) -> int:
    from runtime import templates_dist as td

    ws.require_init()
    if args.t_cmd == "status":
        for r in td.status(ws, args.source):
            flags = [k for k in ("installed", "customized", "outdated") if r[k]]
            print(f"{r['name']:24} {', '.join(flags) or 'not installed (plugin default in use)'}")
        return 0
    res = td.install(ws, args.source, args.force)
    for k, v in res.items():
        if v:
            print(f"{k}: {', '.join(v)}")
    if res["kept_customized"]:
        print("(customized templates were kept; --force overwrites them)")
    return 0


def cmd_scaffold(ws: Workspace, args) -> int:
    from runtime import templates_dist as td

    f = _feature(ws, args)
    res = td.scaffold(f, args.docs, args.overwrite)
    print("created: " + (", ".join(res["created"]) or "nothing"))
    if res["skipped_existing"]:
        print("kept existing: " + ", ".join(res["skipped_existing"]))
    return 0


def cmd_flag(ws: Workspace, args) -> int:
    from runtime import redpill

    from runtime import human

    f = _feature(ws, args)
    who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
    for res in redpill.flag_all(f, args.items, who["by"], args.note or "", human.proof_fields(who)):
        print(res["message"])
    return 0


def cmd_redpill(ws: Workspace, args) -> int:
    from runtime import redpill

    from runtime import human

    ws.require_init()
    who = None
    reason = (args.reason or "").strip()
    if args.redpill_cmd in ("on", "off"):
        who = human.resolve(ws, args.by or human.default_name(ws), args.quote)
    if args.redpill_cmd == "off" and not reason:
        raise HRError('hr redpill off needs --reason "<why drills are off>": the reason is recorded and shown in '
                      "`hr redpill status` and `hr metrics`")
    if args.redpill_cmd in ("brief", "seed"):
        f = _feature(ws, args)
        if not args.gate:
            raise HRError("--gate design|final is required")
        if args.redpill_cmd == "brief":
            b = redpill.brief(f, args.gate)
            if args.json:
                _print_json(b)
            else:
                print(b["prompt"])
            return 0
        if not args.source:
            raise HRError("--from <file|-> is required")
        res = redpill.seed(f, args.gate, _read_json_arg(args.source if args.source == "-" else "@" + args.source))
        print(f"{res['count']} candidates accepted for the {res['gate']} gate")
        return 0
    if args.redpill_cmd == "on":
        values = {"enabled": True, **_redpill_values(None, args.difficulty, args.one_in, args.author, args.max_flags)}
        if args.gates:
            gates = [g.strip() for g in args.gates.split(",") if g.strip()]
            if not gates or any(g not in ("design", "final") for g in gates):
                raise HRError("--gates takes design, final, or design,final")
            values["gates"] = gates
        if args.language:
            values["language"] = args.language
        redpill.set_config(ws, values, who, reason)
    elif args.redpill_cmd == "off":
        redpill.set_config(ws, {"enabled": False}, who, reason)
    elif args.redpill_cmd == "reveal":
        f = _feature(ws, args)
        who = human.resolve(ws, args.by, args.quote, _gate_since(f, args))
        print(redpill.reveal(f, who["by"], human.proof_fields(who)))
        return 0
    _print_redpill(ws)
    prog = redpill.progress(ws)
    print(f"all features: drills {prog['drills']}, caught {prog['caught']}, caught after a refusal "
          f"{prog['caught_after_refusal']}, missed {prog['missed']}, rubber stamps {prog['rubber_stamps']}, "
          f"caught by naming more than {prog['max_flags']} rows {prog['scattershot']} (not counted), "
          f"catch rate {prog['catch_rate']}")
    _print_reviews(prog, "  ")
    _print_off(prog, "  ")
    for d, row in prog["by_difficulty"].items():
        if row["drills"]:
            print(f"  {d}: caught {row['caught']}, after a refusal {row['caught_after_refusal']}, "
                  f"missed {row['missed']}, catch rate {row['catch_rate']}")
    if prog["missed_categories"]:
        print("  missed most: " + ", ".join(f"{k} x{v}" for k, v in list(prog["missed_categories"].items())[:3]))
    fid = getattr(args, "feature", None) or ws.active_feature_id()
    if fid:
        st = redpill.stats(ws.resolve(fid))
        print(f"{fid}: drills {st['drills']}, caught {st['caught']}, missed {st['missed']}, "
              f"rubber stamps {st['rubber_stamps']}, catch rate {st['catch_rate']}")
        _print_reviews(st, "  ")
    return 0


def cmd_floor(ws: Workspace, args) -> int:
    from runtime import human
    from runtime.routing import floor
    from runtime.routing.router import MODES

    ws.require_init()
    rules = floor.load(ws)
    tampered = floor.problem(ws, history=True)
    if args.action == "accept":
        who = human.resolve(ws, args.by, args.quote)
        floor.seal(ws, rules, who)
        fid = ws.active_feature_id()
        if fid:
            ws.resolve(fid).emit("floor_changed", actor=f"human:{who['by']}", action="accept", rules=rules,
                                 **human.proof_fields(who))
        for pattern in sorted(rules):
            print(f"{rules[pattern]}  {pattern}")
        print(f"floor: accepted as it is now ({len(rules)} rule{'' if len(rules) == 1 else 's'}) "
              f"| decided by {who['by']} via {who['via']}")
        return 0
    if args.action == "list":
        if tampered:
            print(tampered)
        if not rules:
            print("no floor: no path is always gated. The owner adds one with `hr floor add <glob> <level>`.")
            return 0
        fid = ws.active_feature_id()
        by_pattern = {}
        if fid:
            f = ws.resolve(fid)
            st = f.state()
            declared = (st.get("routing") or {}).get("declared_paths") or []
            by_pattern = {h["pattern"]: h["paths"] for h in floor.hits(rules, floor.touched(ws, st, declared))}
        for pattern in sorted(rules):
            print(f"{rules[pattern]}  {pattern}")
            for p in by_pattern.get(pattern, []):
                print(f"    touched by {fid}: {p}")
        return 0
    if not args.pattern:
        raise HRError(f"hr floor {args.action} needs a glob")
    if tampered:
        raise GateError(tampered)
    pattern = floor.check_pattern(args.pattern)
    if args.action == "add":
        if args.level not in MODES:
            raise HRError(f"hr floor add <glob> <level>: the level is one of {', '.join(MODES)}")
        change = {"action": "add", "pattern": pattern, "level": args.level, "previous": rules.get(pattern)}
        rules[pattern] = args.level
    else:
        if pattern not in rules:
            raise HRError(f"{pattern!r} is not in the floor (`hr floor` lists the rules)")
        change = {"action": "remove", "pattern": pattern, "level": None, "previous": rules.pop(pattern)}
    who = human.resolve(ws, args.by, args.quote)
    floor.save(ws, rules)
    floor.seal(ws, rules, who)
    fid = ws.active_feature_id()
    if fid:
        ws.resolve(fid).emit("floor_changed", actor=f"human:{who['by']}", **change, **human.proof_fields(who))
    was = f" (was {change['previous']})" if change["previous"] else ""
    print(f"floor: {change['action']} {pattern}" + (f" {args.level}" if args.action == "add" else "") + was
          + f" | decided by {who['by']} via {who['via']}")
    return 0


def _policy_rows(pol: Dict[str, Any]) -> None:
    for name in ("paths", "triggers"):
        for glob, level in sorted((pol.get(name) or {}).items()):
            print(f"{name}  {level}  {glob}")
    for glob in pol.get("deny_paths") or []:
        print(f"deny_paths  {glob}")
    for key, value in (pol.get("limits") or {}).items():
        print(f"limits  {key} = {str(value).lower() if isinstance(value, bool) else value}")


def _policy_limit(pol: Dict[str, Any], action: str, rest: List[str]) -> Tuple[Dict[str, Any], str]:
    from runtime.routing import policy

    if len(rest) != (2 if action == "set" else 1):
        raise HRError(f"hr policy set <key> <value> / hr policy unset <key> (keys: {', '.join(policy.LIMIT_KEYS)})")
    key = rest[0]
    if key not in policy.LIMIT_KEYS:
        raise HRError(f"{key!r} is not a limit (limits: {', '.join(policy.LIMIT_KEYS)})")
    limits = pol.setdefault("limits", {})
    change: Dict[str, Any] = {"action": action, "section": "limits", "key": key, "previous": limits.get(key)}
    if action == "unset":
        if key not in limits:
            raise HRError(f"{key} is not set (`hr policy` lists the policy)")
        limits.pop(key)
        return change, f"unset {key}"
    raw = rest[1].strip().lower()
    if key == "allow_new_dependencies":
        if raw not in ("true", "false"):
            raise HRError(f"{key} is true or false")
        limits[key] = raw == "true"
    elif raw.isdigit():
        limits[key] = int(raw)
    else:
        raise HRError(f"{key} is a whole number of 0 or more")
    change["value"] = limits[key]
    return change, f"set {key} {raw}"


def _policy_rule(pol: Dict[str, Any], action: str, rest: List[str]) -> Tuple[Dict[str, Any], str]:
    from runtime.routing import policy
    from runtime.routing.router import MODES

    if action not in ("add", "remove") or len(rest) < 2:
        raise HRError("hr policy add <paths|triggers|deny_paths> <glob> [level] / hr policy remove <section> <glob>")
    section, pattern = rest[0], policy.check_pattern(rest[1])
    if section not in ("paths", "triggers", "deny_paths"):
        raise HRError(f"{section!r}: the section is paths, triggers or deny_paths")
    change: Dict[str, Any] = {"action": action, "section": section, "pattern": pattern}
    if section == "deny_paths":
        globs = set(pol.get("deny_paths") or [])
        if action == "remove" and pattern not in globs:
            raise HRError(f"{pattern!r} is not in deny_paths (`hr policy` lists the policy)")
        globs.add(pattern) if action == "add" else globs.discard(pattern)
        pol["deny_paths"] = sorted(globs)
        return change, f"{action} deny_paths {pattern}"
    rules = pol.setdefault(section, {})
    change["previous"] = rules.get(pattern)
    if action == "remove":
        if pattern not in rules:
            raise HRError(f"{pattern!r} is not in {section} (`hr policy` lists the policy)")
        rules.pop(pattern)
        return change, f"remove {section} {pattern}"
    level = rest[2] if len(rest) > 2 else None
    if level not in MODES:
        raise HRError(f"hr policy add {section} <glob> <level>: the level is one of {', '.join(MODES)}")
    rules[pattern] = change["level"] = level
    return change, f"add {section} {pattern} {level}"


def _policy_override(ws: Workspace, args, rest: List[str]) -> int:
    from runtime import human
    from runtime.routing import policy

    if len(rest) != 1:
        raise HRError("hr policy override <glob>: the paths this feature may edit although deny_paths forbids them")
    pattern = policy.check_pattern(rest[0])
    fid = args.feature or ws.active_feature_id()
    if not fid:
        raise HRError("no active feature: an override is for one feature (`-f FEAT-NNN`)")
    f = ws.resolve(fid)
    who = human.resolve(ws, args.by, args.quote)
    st = f.state()
    st.setdefault("policy_overrides", []).append({"pattern": pattern, "at": now(), "by": who["by"],
                                                  **human.proof_fields(who)})
    f.save_state(st)
    f.emit("policy_override", actor=f"human:{who['by']}", pattern=pattern, **human.proof_fields(who))
    print(f"policy: {fid} may edit `{pattern}` although deny_paths forbids it (this feature only) "
          f"| decided by {who['by']} via {who['via']}")
    return 0


def cmd_policy(ws: Workspace, args) -> int:
    from runtime import human
    from runtime.routing import policy

    ws.require_init()
    pol = policy.load(ws)
    tampered = policy.problem(ws, history=True)
    action, rest = args.action, list(args.rest or [])
    if action == "accept":
        who = human.resolve(ws, args.by, args.quote)
        policy.seal(ws, pol, who)
        fid = ws.active_feature_id()
        if fid:
            ws.resolve(fid).emit("policy_changed", actor=f"human:{who['by']}", action="accept", policy=pol,
                                 **human.proof_fields(who))
        _policy_rows(pol)
        print(f"policy: accepted as it is now | decided by {who['by']} via {who['via']}")
        return 0
    if action == "list":
        if tampered:
            print(tampered)
        if not pol:
            print("no policy: no limits, forbidden paths or boundary triggers. The owner adds them with "
                  "`hr policy set|add`.")
            return 0
        _policy_rows(pol)
        fid = args.feature or ws.active_feature_id()
        if fid and not tampered:
            found = policy.boundary_problems(ws.resolve(fid), ws.resolve(fid).state())
            print(f"{fid}: " + ("over the boundary" if found else "inside the boundary"))
            for line in found:
                print(f"  {line}")
        return 0
    if tampered:
        raise GateError(tampered)
    if action == "override":
        return _policy_override(ws, args, rest)
    change, label = (_policy_limit if action in ("set", "unset") else _policy_rule)(pol, action, rest)
    for name in [k for k in ("paths", "triggers", "deny_paths", "limits") if k in pol and not pol[k]]:
        pol.pop(name)
    who = human.resolve(ws, args.by, args.quote)
    policy.save(ws, pol)
    policy.seal(ws, pol, who)
    fid = ws.active_feature_id()
    if fid:
        ws.resolve(fid).emit("policy_changed", actor=f"human:{who['by']}", **change, **human.proof_fields(who))
    was = f" (was {change['previous']})" if change.get("previous") is not None else ""
    print(f"policy: {label}{was} | decided by {who['by']} via {who['via']}")
    return 0


def _print_intent(ws: Workspace, paths: List[str], concepts: List[str], kinds: Optional[List[str]] = None,
                  quiet: bool = False) -> None:
    from runtime import intent
    from runtime.i18n import lang_of, t

    lang = lang_of(ws)
    rows = intent.relevant(intent.load(ws), paths, concepts, kinds)
    if not rows:
        if not quiet:
            print(t(lang, "intent_none"))
        return
    print(t(lang, "intent_relevant"))
    for e in rows:
        print(f"  [{t(lang, 'intent_kind_' + e['kind'])}] {e['id']}: {e['text']}")
        extra = [f"{t(lang, 'intent_why')} {e['why']}"]
        for key, label in (("checks", "intent_checks"), ("rejected", "intent_rejected")):
            if e.get(key):
                extra.append(f"{t(lang, label)}: {', '.join(e[key])}")
        if e.get("provenance"):
            extra.append(f"{t(lang, 'intent_from')} {e['provenance']}")
        print("      " + " | ".join(extra))


def _suggest_intent(ws: Workspace, f: Feature) -> None:
    """Name the human's decisions in a finished feature that could outlive it. Writes nothing."""
    from runtime import intent
    from runtime.i18n import lang_of, t

    try:
        rows = intent.promotable(intent.load(ws), f.requirements(), f.id)
    except HRError:
        return
    if not rows:
        return
    lang = lang_of(ws)
    print(t(lang, "intent_suggest", id=f.id))
    for r in rows:
        print("  " + t(lang, "intent_suggest_row", ref=r["ref"], question=r["question"], answer=r["answer"]))


def _show_intent_entry(e: Dict[str, Any]) -> None:
    print(f"{e['id']}  {e['text']}" + ("  (archived)" if e.get("archived") else ""))
    for key in ("paths", "concepts", "checks", "rejected", "provenance", "superseded_by"):
        if e.get(key):
            print(f"    {key}: {', '.join(e[key]) if isinstance(e[key], list) else e[key]}")


def cmd_intent(ws: Workspace, args) -> int:
    from runtime import human, intent

    ws.require_init()
    store = intent.load(ws)
    action = args.action
    split = intent.split_list
    fid = ws.active_feature_id()
    if action in ("list", "relevant"):
        tampered = intent.problem(ws, history=True)
        kinds = [intent.check_kind(args.target)] if args.target else None
        if tampered and not args.json:
            print(tampered)
        if action == "relevant":
            paths, concepts = split(args.paths, "path"), split(args.concept, "concept")
            if args.json:
                rows = intent.relevant(store, paths, concepts, kinds, everything=args.paths is None and args.concept is None)
                _print_json({"problem": tampered, "entries": rows})
            else:
                _print_intent(ws, paths, concepts, kinds)
            return 0
        shown = kinds or list(intent.KINDS)
        if args.json:
            _print_json({"problem": tampered, **{k: store[k] for k in shown}})
            return 0
        if not intent.has_entries(store):
            print("no intent recorded yet. The owner adds an entry with `hr intent promote <kind> --text \"...\"`.")
        for kind in shown:
            for eid, e in store[kind]["active"].items():
                _show_intent_entry({"id": eid, **e})
            if args.archived:
                for eid, e in store[kind]["archived"].items():
                    _show_intent_entry({"id": eid, "archived": True, **e})
        return 0
    if action == "accept":
        who = human.resolve(ws, args.by, args.quote)
        intent.seal(ws, store, who)
        if fid:
            ws.resolve(fid).emit("intent_changed", actor=f"human:{who['by']}", action="accept",
                                 **human.proof_fields(who))
        counts = ", ".join(f"{len(store[k]['active'])} {k}" for k in intent.KINDS)
        print(f"intent: accepted as it is now ({counts}) | decided by {who['by']} via {who['via']}")
        return 0
    intent.refuse_if_changed(ws, ws.resolve(fid).state() if fid else None)
    if action == "remove":
        if not args.target:
            raise HRError("hr intent remove <ID> --quote \"<words>\"")
        who = human.resolve(ws, args.by, args.quote)
        kind = intent.remove(ws, store, args.target, who)
        change = {"action": "remove", "kind": kind, "id": args.target}
        verb = f"{args.target} moved to archived in {kind}.yaml (nothing is deleted)"
    else:
        if not args.target or not args.text:
            raise HRError("hr intent promote <invariants|decisions|preferences|delegation> --text \"...\" "
                          "[--paths a,b] [--concept x,y] [--checks t1,t2] [--rejected a,b] [--from FEAT-NNN/DEC-NNN] "
                          "[--supersedes ID]")
        kind = intent.check_kind(args.target)
        for flag, owner in (("checks", "invariants"), ("rejected", "preferences")):
            if getattr(args, flag) and kind != owner:
                raise HRError(f"--{flag} belongs to {owner} entries")
        fields = {"text": intent.clean(args.text), "paths": split(args.paths, "path"),
                  "concepts": split(args.concept, "concept"), "checks": split(args.checks, "check"),
                  "rejected": split(args.rejected, "alternative"),
                  "provenance": intent.check_provenance(args.source or intent.short_id(fid) or "owner")}
        who = human.resolve(ws, args.by, args.quote)
        eid = intent.promote(ws, store, kind, fields, who, args.supersedes)
        change = {"action": "promote", "kind": kind, "id": eid, "supersedes": args.supersedes}
        verb = f"{eid} added to {kind}.yaml" + (f"; {args.supersedes} archived (superseded)" if args.supersedes else "")
        if kind == "invariants" and not fields["checks"]:
            verb += ". No check is named: add `--checks <test>` when a test guards it"
    intent.seal(ws, intent.load(ws), who)
    if fid:
        ws.resolve(fid).emit("intent_changed", actor=f"human:{who['by']}", **change, **human.proof_fields(who))
    print(f"intent: {verb} | decided by {who['by']} via {who['via']}")
    return 0


def _print_sample(ws: Workspace, item: Dict[str, Any]) -> None:
    from runtime.i18n import lang_of, t
    from runtime.routing.router import AXES, AXIS_LABELS

    print(f"{item['feature_id']} - {item['title']}  [graded {item['mode']}, finished without a gate]")
    for k in AXES:
        a = (item.get("axes") or {}).get(k) or {}
        eff = (item.get("effective_scores") or {}).get(k, a.get("score"))
        print(f"  {AXIS_LABELS[k]}: {a.get('score')}" + (f" (counted as {eff})" if eff != a.get("score") else "")
              + f" | {a.get('confidence')}, {'confirmed' if a.get('confirmed') else 'not confirmed'} | {a.get('basis')}")
    where = "the working tree, not committed" if item.get("uncommitted") else "commits"
    print(f"diff of the change (from {(item.get('base') or '-')[:10]}, {where}):")
    print(item.get("diff") or "(no diff was kept: not a git repository, or no base commit)")
    print(t(lang_of(ws), "sample_question"))


def cmd_sample(ws: Workspace, args) -> int:
    from runtime import human, sample

    ws.require_init()
    if args.action == "list":
        s = sample.workspace_stats(ws)
        waiting = sample.pending(ws)
        if args.json:
            _print_json({"pending": waiting, **s})
            return 0
        for fid in waiting:
            print(f"{fid}  waiting for the human's answer (`hr sample show {fid}`)")
        print(f"one in {s['one_in']} ungated decisions is sampled" if s["one_in"] else "sampling is off")
        print(sample.fmt(s))
        return 0
    if not args.target:
        raise HRError(f"hr sample {args.action} needs a feature ID")
    f = ws.resolve(args.target)
    if args.action == "show":
        item = sample.get(f)
        if args.json:
            _print_json(item)
        else:
            _print_sample(ws, item)
        return 0
    if args.verdict not in ("yes", "no"):
        raise HRError("hr sample answer <FEAT-ID> yes|no --quote \"<their words>\": would the human have wanted a gate here?")
    item = sample.get(f)
    who = human.resolve(ws, args.by, args.quote, item["at"])
    ev = sample.answer(f, args.verdict == "yes", who["by"], human.proof_fields(who))
    print(f"{f.id}: {'a gate was wanted: counted as a measured under-grade' if ev['under_graded'] else 'no gate wanted'}"
          f" | answered by {who['by']} via {who['via']}")
    return 0


def cmd_migrate(ws: Workspace, args) -> int:
    ws.require_init()
    from runtime import groups

    moves = groups.migrate(ws, dry_run=args.dry_run)
    if not moves:
        print("layout is current: groups are under groups/GRP-*, each with its features inside")
        return 0
    print("would move:" if args.dry_run else "moved:")
    for m in moves:
        print(f"  {m}")
    return 0


def _layout_hint(ws: Workspace) -> None:
    from runtime import groups

    if groups.migration_plan(ws):
        print("! this workspace uses the old layout (groups stored as FEAT-* next to their features). "
              "`hr migrate --dry-run` shows the moves, `hr migrate` applies them.")


def cmd_list(ws: Workspace, args) -> int:
    ws.require_init()
    from runtime import groups

    _layout_hint(ws)
    active = ws.active_feature_id()
    for row in groups.tree(ws):
        fid, st = row["feature_id"], row["state"]
        grade = "group" if groups.is_group(st) else (st.get("mode") or "--")
        print(f"{'*' if fid == active else ' '} {'  ' * row['depth']}{fid}  {grade}  {st['state']}  {st['title']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hr", description="human-rights workflow executor")
    p.add_argument("--root", help="repository root (default: git root of the current directory)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name: str, fn, help_: str, feature: bool = True) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        if feature:
            sp.add_argument("-f", "--feature", help="FEAT-NNN or GRP-NNN (default: active feature)")
        sp.set_defaults(fn=fn)
        return sp

    sp = add("init", cmd_init, "initialize .human-rights/", feature=False)
    sp.add_argument("--language", help="report language for human-facing documents: en or ko")
    sp.add_argument("--agents", help="sub-agent model preset: balanced, quality, economy, inherit")
    sp.add_argument("--redpill", help="red pill review drills: on or off")
    sp.add_argument("--redpill-difficulty", help="easy, normal, hard, or adaptive")
    sp.add_argument("--redpill-one-in", type=int, help="plant a drill in about 1 of N approval requests")
    sp = add("agents", cmd_agents, "model and effort each sub-agent runs with (from config.yaml agents:)", feature=False)
    sp.add_argument("--json", action="store_true")
    sp = add("new", cmd_new, "create a feature (-> triaging)", feature=False)
    sp.add_argument("title")
    sp.add_argument("--slug")
    sp.add_argument("--request")
    sp = add("classify", cmd_classify, "Adaptive Router (re)classification; --probe first lists what the runtime finds without a model")
    sp.add_argument("--axes", help="JSON, @file, or - (stdin)")
    sp.add_argument("--probe", action="store_true", help="no classification: list co-changed files, floor and policy hits, "
                                                       "linked invariant surfaces and sensitive paths for --paths")
    sp.add_argument("--flags", help="physical_safety,vehicle_command,auth,secrets,destructive_migration,irreversible_external")
    sp.add_argument("--paths", help="comma-separated files or globs this change is expected to touch (checked against "
                                    "the owner's floor; omitted keeps the paths from the last classification)")
    sp.add_argument("--note")
    sp.add_argument("--concept", help="the thing this change touches, as the user sees it")
    sp.add_argument("--searched", help="comma-separated names you searched for to find other places that use it")
    sp.add_argument("--consumers", help="comma-separated other places that show, compute, store or send it")
    sp.add_argument("--size", choices=("single", "compound"), help="one feature, or several separately verifiable results")
    sp.add_argument("--size-reason")
    sp = add("size", cmd_size, "record the size decision on its own (single feature, or compound -> split)")
    sp.add_argument("size", choices=("single", "compound"))
    sp.add_argument("--reason", required=True)
    sp = add("split-check", cmd_split_check, "split quality hard gate for a group (split.json + group checks)")
    sp.add_argument("--json", action="store_true")
    sp = add("start", cmd_start, "start the next waiting feature of a group (or -f a waiting feature)")
    sp.add_argument("--json", action="store_true")
    sp = add("status", cmd_status, "current status")
    sp.add_argument("--json", action="store_true")
    add("list", cmd_list, "list groups and features", feature=False)
    sp = add("migrate", cmd_migrate, "move an older workspace to the current layout (groups/GRP-*/features/FEAT-*)",
             feature=False)
    sp.add_argument("--dry-run", action="store_true")
    add("resume", cmd_resume, "reconcile stored state with real git/GitHub state, then resume")
    sp = add("transition", cmd_transition, "state transition (guarded)")
    sp.add_argument("to")
    sp.add_argument("--reason")
    sp = add("plan-check", cmd_plan_check, "plan quality hard gate")
    sp.add_argument("--json", action="store_true")
    sp = add("task", cmd_task, "set task status (verified requires evidence)")
    sp.add_argument("task_id")
    sp.add_argument("status")
    sp.add_argument("--note")
    sp = add("verify", cmd_verify, "run tests and record bound evidence")
    sp.add_argument("--test", nargs="*")
    sp.add_argument("--task", help="one task's tests (in its worktree if it has one)")
    sp.add_argument("--tasks", nargs="+", help="several tasks at once, each in its own worktree")
    sp.add_argument("--parallel", type=int, help="max concurrent tests (default: verification.max_parallel_tests)")
    sp.add_argument("--level", choices=("task", "integration", "all"), default="all")
    sp.add_argument("--adhoc", help="L0/L1: add a command to the test plan and run it")
    sp.add_argument("--adhoc-id")
    sp.add_argument("--title")
    sp.add_argument("--type", default="regression")
    sp.add_argument("--env", help="where the tests ran. With verification.environments in the config: one of "
                    "its entries (required when a test names its environment). Default: local")
    sp.add_argument("--timeout", type=int)
    sp.add_argument("--rerun-base", action="store_true", help="run fail-first tests before the change again, "
                    "even when a run with the same test files is recorded")
    sp = add("test-change", cmd_test_change, "[accept is a human decision: --by, or --quote from chat] test files that changed after their test was locked")
    sp.add_argument("action", nargs="?", choices=("list", "accept"), default="list")
    sp.add_argument("ids", nargs="*", metavar="TEST-ID")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--json", action="store_true")
    sp = add("substitute", cmd_substitute, "[accept is a human decision: --by, or --quote from chat] tests that passed in another environment than the plan names")
    sp.add_argument("action", nargs="?", choices=("list", "accept"), default="list")
    sp.add_argument("ids", nargs="*", metavar="TEST-ID")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--json", action="store_true")
    sp = add("base-pass", cmd_base_pass, "[human decision: --by, or --quote from chat] a fail-first test passed before the change: it is a regression test, or the test must be fixed")
    sp.add_argument("test_id")
    sp.add_argument("decision", choices=("regression", "fix-test"))
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("record-manual", cmd_record_manual, "[human decision: --by, or --quote from chat] record a manual test result")
    sp.add_argument("test_id")
    sp.add_argument("result", choices=("passed", "failed"))
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--note")
    sp.add_argument("--evidence")
    sp.add_argument("--env", help="where the test was done. With verification.environments in the config: one of "
                    "its entries (required when the test names its environment). Default: manual")
    sp = add("test-brief", cmd_test_brief, "work order for hr-tester to run an agent test (steps, pass criteria, evidence)")
    sp.add_argument("test_id")
    sp.add_argument("--json", action="store_true")
    sp = add("check-packs", cmd_check_packs, "the domain check packs that apply to the feature (flags, `check_packs.*_paths`) and how test-plan.json answers each item")
    sp.add_argument("--json", action="store_true")
    sp = add("oracle-brief", cmd_oracle_brief, "work order for hr-oracle-author: the requirements and the test conventions, nothing of the design (L2, L3; needs oracle.enabled)")
    sp.add_argument("--json", action="store_true")
    sp = add("oracle-submit", cmd_oracle_submit, "[hr-oracle-author only] submit black-box tests: they join the test plan and their files are locked")
    sp.add_argument("--from", dest="source", required=True, metavar="FILE", help="JSON file, or - for stdin")
    sp = add("record-agent", cmd_record_agent, "record an agent-run test from the tester's report (per-step evidence required)")
    sp.add_argument("test_id")
    sp.add_argument("--report", help="report.json path (default: the test's evidence directory)")
    sp = add("failures", cmd_failures, "list / classify failure records")
    sp.add_argument("--classify", metavar="FAIL-ID")
    sp.add_argument("--cause-type", default="unclassified")
    sp.add_argument("--cause")
    sp.add_argument("--suspect")
    sp.add_argument("--fix-task")
    sp.add_argument("--retest")
    sp.add_argument("--json", action="store_true")
    sp = add("approve", cmd_approve, "[human decision: --by, or --quote from chat] plan / design / final / split approval")
    sp.add_argument("gate", choices=("plan", "design", "final", "split"))
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--flag", nargs="+", metavar="ID", help="items the human pointed out in that message")
    sp.add_argument("--scope")
    sp.add_argument("--note")
    sp.add_argument("--risks", help="residual risks accepted with the final approval")
    sp = add("hotfix", cmd_hotfix, "[human decision: --quote from chat] start a hotfix that defers the design and final approval, or record the deferred review")
    sp.add_argument("h_cmd", choices=("start", "review"))
    sp.add_argument("gate", nargs="?", choices=("design", "final"), help="review: the gate the human is approving")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message (start: this is the reason)")
    sp.add_argument("--reason", help="start, at a terminal without --quote: the human's reason")
    sp.add_argument("--note")
    sp.add_argument("--risks", help="residual risks accepted with the final review")
    sp = add("view", cmd_view, "write the plan as one HTML review page (tree, task graph, gaps, comments) and optionally open it")
    sp.add_argument("--open", action="store_true", help="open the page in the default browser")
    sp.add_argument("--out", help="where to write it (default: review.html next to overview.md)")
    sp.add_argument("--prototypes", action="store_true",
                    help="write the prototype picker page instead (the human chooses a UI direction; default file: prototypes.html)")
    sp = add("clarify", cmd_clarify, "[skip is a human decision: --quote from chat] prototype-first step of clarifying for a UI change: start it, register prototypes, see where it stands")
    sp.add_argument("--ui", action="store_true", help="the prototype-first step for UI changes (the only kind there is so far)")
    sp.add_argument("action", nargs="?", choices=("start", "add", "status", "skip"), default="start",
                    help="start (default): begin the step and print what to do; add: register a prototype; "
                         "status; skip: the human decides this feature needs no prototype")
    sp.add_argument("file", nargs="?", help="add: the HTML file, directly under .internal/prototypes/ of the feature")
    sp.add_argument("--title", help="add: a short name for the option")
    sp.add_argument("--summary", help="add: one line on the layout, width and density it shows")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="skip: the human's exact words from their latest chat message")
    sp = add("review-submit", cmd_review_submit, "[human decision: --quote from chat] record the review block the human pasted into chat")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the first line of the pasted review block, as the human sent it")
    sp.add_argument("--note")
    sp.add_argument("--risks", help="residual risks accepted with a final approval")
    sp.add_argument("--to", choices=("clarifying", "planning", "investigating", "rework_required", "splitting"),
                    help="where a change request sends the feature (default as for `hr reject`)")
    sp = add("review-respond", cmd_review_respond, "record what you changed in the plan because of one comment of the human's last review")
    sp.add_argument("item", metavar="ID", help="the ID the comment was about")
    sp.add_argument("--changed", required=True, help="what you changed, in a sentence the human can check")
    sp.add_argument("--part", help="criteria, or step N, when the comment was on a pass criterion or a step")
    sp = add("reject", cmd_reject, "record a human change request on an approval item")
    sp.add_argument("gate", choices=("design", "final", "split"))
    sp.add_argument("--reason", required=True)
    sp.add_argument("--to", choices=("clarifying", "planning", "investigating", "rework_required", "splitting"))
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("unblock", cmd_unblock, "[human decision: --by, or --quote from chat] release an escalation")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--note")
    sp = add("impact", cmd_impact, "other places that use what this change touches; --recheck records the search after the code is written")
    sp.add_argument("--recheck", action="store_true")
    sp.add_argument("--scan", action="store_true", help="record the deterministic candidates (co-changed files, linked "
                                                      "invariant surfaces) for the paths this change touches")
    sp.add_argument("--searched", help="comma-separated names searched for")
    sp.add_argument("--note")
    sp = add("review-brief", cmd_review_brief, "work order for hr-code-reviewer: review the written code before final approval (L2, L3)")
    sp.add_argument("--json", action="store_true")
    sp = add("record-review", cmd_record_review, "record the code reviewer's report (every finding needs a changed file and lines)")
    sp.add_argument("--report", help="report.json path (default: evidence/code-review/report.json of the feature)")
    sp = add("finding", cmd_finding, "[accept and dismiss are human decisions: --by, or --quote from chat] findings of the code review and the tester, and what was decided")
    sp.add_argument("action", nargs="?", choices=("list", "accept", "dismiss", "fix"), default="list")
    sp.add_argument("ids", nargs="*", metavar="FND-ID")
    sp.add_argument("--reason", help="accept: why the human keeps this code or accepts this risk. dismiss: why it is not a defect")
    sp.add_argument("--commit", help="fix: the commit that fixed it (default: HEAD)")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--json", action="store_true")
    sp = add("choice", cmd_choice, "the technical choices behind the feature: in the plan (bound by design approval) and in the code (a record to learn from)")
    sp.add_argument("action", nargs="?", choices=("list", "add", "drop"), default="list")
    sp.add_argument("ids", nargs="*", metavar="CH-ID")
    sp.add_argument("--stage", choices=("plan", "code"), help="default: plan before the work starts, code after")
    sp.add_argument("--task", help="the task the choice belongs to (required for a code choice when the plan has tasks)")
    sp.add_argument("--topic", help="what had to be decided")
    sp.add_argument("--priority", help="what the choice puts first and why (required at the plan stage)")
    sp.add_argument("--chose", help="what was chosen")
    sp.add_argument("--over", action="append", metavar="OPTION :: WHY NOT", help="an alternative weighed and why it lost (repeat)")
    sp.add_argument("--why", help="why the chosen option wins")
    sp.add_argument("--basis", choices=("requirement", "existing_pattern", "measured", "reasoned", "default"),
                    help="how firm the reason is; `default` = the usual way, not weighed")
    sp.add_argument("--gives-up", dest="gives_up", help="what the choice costs or rules out")
    sp.add_argument("--revisit-if", dest="revisit_if", help="when it should be chosen again")
    sp.add_argument("--where", action="append", metavar="PATH[:LINES]", help="code that carries the choice (repeat; required for a code choice)")
    sp.add_argument("--none", metavar="WHY", help="record that there was nothing to choose, and why")
    sp.add_argument("--from", dest="source", metavar="FILE|-", help="read one entry or a list of entries as JSON")
    sp.add_argument("--json", action="store_true")
    sp = add("scope-change", cmd_scope_change, "change outside the task boundary found -> scope change request")
    sp.add_argument("--task")
    sp.add_argument("--reason", required=True)
    add("render", cmd_render, "refresh hr:* blocks in human docs from evidence")
    sp = add("change-size", cmd_change_size, "size of the change from git diff: files, lines, tests, new dependencies, per task")
    sp.add_argument("--json", action="store_true")
    add("doc-check", cmd_doc_check, "document quality gate (structural checks)")
    add("check", cmd_check, "integrity check (event chain, schema, approvals, plan, docs)")
    sp = add("log", cmd_log, "recent events")
    sp.add_argument("-n", type=int, default=20)
    sp = add("gh", cmd_gh, "GitHub integration")
    sp.add_argument("gh_cmd", choices=("status", "create-issues", "link", "sync"))
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--task")
    sp.add_argument("--issue", type=int)
    sp.add_argument("--pr", type=int)
    sp.add_argument("--commit")
    sp = add("schedule", cmd_schedule, "next conflict-free batch of tasks from the DAG (--start creates worktrees)")
    sp.add_argument("--start", action="store_true")
    sp.add_argument("--max", type=int)
    sp.add_argument("--json", action="store_true")
    sp = add("worktree", cmd_worktree, "task worktrees: create / merge / remove / list / brief / rollback")
    sp.add_argument("wt_cmd", choices=("create", "merge", "remove", "list", "brief", "rollback"))
    sp.add_argument("task_id", nargs="?")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--remove", action="store_true", help="with merge: remove the worktree afterwards")
    sp.add_argument("--json", action="store_true")
    sp = add("metrics", cmd_metrics, "time, rework, coverage and cost metrics (record: host-reported values)")
    sp.add_argument("m_cmd", nargs="?", choices=("show", "record"), default="show")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--by-path", action="store_true", help="rework, failures, escaped defects and intent mismatches per module")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--kind")
    sp.add_argument("--value", type=float, default=1)
    sp.add_argument("--note")
    sp.add_argument("--by")
    sp.add_argument("--visible-at-approval", choices=("yes", "no"), help="escaped_defect and intent_mismatch: was the problem visible in what the human was shown at approval")
    sp.add_argument("--category", help="escaped_defect and intent_mismatch: the kind of flaw, one of the red pill drill categories (required when visible at approval)")
    sp = add("templates", cmd_templates, "install / update / status of the repo's shared templates", feature=False)
    sp.add_argument("t_cmd", choices=("install", "update", "status"))
    sp.add_argument("--from", dest="source", help="template pack directory (default: the plugin's)")
    sp.add_argument("--force", action="store_true")
    sp = add("scaffold", cmd_scaffold, "create feature docs from templates (repo templates first)")
    sp.add_argument("docs", nargs="*", help="overview requirements design verification codebase research tasks l0-summary review-report group")
    sp.add_argument("--overwrite", action="store_true")
    sp = add("flag", cmd_flag, "[human decision: --by, or --quote from chat] point at an item in the approval material you would not approve")
    sp.add_argument("items", nargs="+", metavar="ID")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--note")
    sp = add("redpill", cmd_redpill, "red pill mode: random review-vigilance drills (on/off/reveal are human decisions)")
    sp.add_argument("redpill_cmd", choices=("on", "off", "status", "reveal", "brief", "seed"))
    sp.add_argument("--one-in", type=int, help="plant a drill in about 1 of N approval requests")
    sp.add_argument("--difficulty", help="easy, normal, hard, or adaptive")
    sp.add_argument("--author", help="who writes the drills: agent (tailored to each plan) or builtin")
    sp.add_argument("--max-flags", type=int, help="a catch that names more rows than this is not counted (default 3)")
    sp.add_argument("--reason", help="off: why drills are turned off (required); on: why settings change")
    sp.add_argument("--gate", choices=("design", "final"), help="brief / seed: which approval gate")
    sp.add_argument("--from", dest="source", help="seed: candidates JSON file, or - for stdin")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--gates", help="design, final, or design,final")
    sp.add_argument("--language", help="en or ko (default: docs.language)")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("sample", cmd_sample, "[answer is a human decision: --by, or --quote from chat] ungated decisions picked at random for the human to check: would a gate have been wanted?",
             feature=False)
    sp.add_argument("action", nargs="?", choices=("list", "show", "answer"), default="list")
    sp.add_argument("target", nargs="?", metavar="FEAT-ID")
    sp.add_argument("verdict", nargs="?", metavar="yes|no", help="answer: yes, a gate was wanted; no, it was fine")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp.add_argument("--json", action="store_true")
    sp = add("intent", cmd_intent, "[promote/remove/accept are human decisions: --by, or --quote from chat] what the owner decided that outlives a feature: invariants, decisions, preferences, delegation",
             feature=False)
    sp.add_argument("action", nargs="?", choices=("list", "relevant", "promote", "remove", "accept"), default="list")
    sp.add_argument("target", nargs="?", metavar="KIND|ID", help="list/relevant/promote: invariants, decisions, preferences or delegation; remove: an entry id")
    sp.add_argument("--paths", help="relevant: comma-separated files you will touch; promote: globs the entry applies to")
    sp.add_argument("--concept", "--concepts", dest="concept", help="relevant: what the change is about; promote: tags (comma-separated)")
    sp.add_argument("--text", help="promote: what holds, was decided, was preferred, or may be decided without asking")
    sp.add_argument("--checks", help="promote invariants: tests that guard it (comma-separated)")
    sp.add_argument("--rejected", help="promote preferences: the alternatives turned down (comma-separated)")
    sp.add_argument("--from", dest="source", help="promote: FEAT-NNN or FEAT-NNN/DEC-NNN (default: the active feature, or owner)")
    sp.add_argument("--supersedes", metavar="ID", help="promote: archive this active entry as superseded by the new one")
    sp.add_argument("--archived", action="store_true", help="list: also show archived entries")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("floor", cmd_floor, "[add/remove/accept are human decisions: --by, or --quote from chat] paths that always need at least a level",
             feature=False)
    sp.add_argument("action", nargs="?", choices=("list", "add", "remove", "accept"), default="list")
    sp.add_argument("pattern", nargs="?", help="glob such as src/auth/**")
    sp.add_argument("level", nargs="?", help="L0, L1, L2 or L3 (add only)")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("policy", cmd_policy, "[everything but list is a human decision: --by, or --quote from chat] the change boundary: limits, forbidden paths, boundary triggers",
             feature=False)
    sp.add_argument("action", nargs="?", choices=("list", "set", "unset", "add", "remove", "override", "accept"),
                    default="list")
    sp.add_argument("rest", nargs="*", help="set <key> <value> | unset <key> | add <section> <glob> [level] | "
                                            "remove <section> <glob> | override <glob>")
    sp.add_argument("-f", "--feature", help="override and list: FEAT-NNN (default: active feature)")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    sp = add("autonomy", cmd_autonomy, "[set to a more permissive profile is a human decision: --by, or --quote from chat] "
             "how much the human reviews: plan-reviewed, risk-autonomous, intent-driven", feature=False)
    sp.add_argument("action", nargs="?", choices=("show", "set"), default="show")
    sp.add_argument("profile", nargs="?", help="set: plan-reviewed, risk-autonomous or intent-driven")
    sp.add_argument("--by")
    sp.add_argument("--quote", help="the human's exact words from their latest chat message")
    add("merge-check", cmd_merge_check, "can this be merged? (approved code, live GitHub state)")
    sp = add("abort", cmd_abort, "cancel (records and branch are kept)")
    sp.add_argument("--reason")
    return p


READ_ONLY = {"init", "list", "doc-check", "log", "agents", "view"}


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_repo_root(Path.cwd())
    ws = Workspace(root)
    try:
        if ws.initialized:
            ws.ensure_wrappers()
        with git_read_cache():
            if args.cmd not in READ_ONLY and ws.initialized:
                with ws.lock():
                    return args.fn(ws, args)
            return args.fn(ws, args)
    except GateError as exc:
        print(f"[blocked] {exc}", file=sys.stderr)
        return 3
    except HRError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
