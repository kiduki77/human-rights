from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from runtime import redact
from runtime.common import HRError, fingerprint, now, run_shell, sha256_bytes
from runtime.state.store import Feature
from runtime.verification import environments


def _next_id(prefix: str, existing: List[Dict[str, Any]]) -> str:
    return f"{prefix}-{len(existing) + 1:04d}"


def _record(feature: Feature, run: Dict[str, Any]) -> None:
    results = feature.test_results()
    results.setdefault("runs", []).append(run)
    feature.save("test_results", results)
    feature.emit(
        "test_finished",
        test_id=run["test_id"],
        status=run["status"],
        commit_sha=run.get("commit_sha"),
        code_tree=run.get("code_tree"),
        dirty=run.get("dirty"),
        environment=run.get("environment"),
        artifact_ref=run.get("log_ref") or run.get("evidence"),
        **redact.event_fields(run),
        run_id=run["run_id"],
        worktree_task=run.get("worktree_task"),
        duration_s=run.get("duration_s"),
        actor=run.get("recorded_by", "runner"),
    )


def _execute(job: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    test, cwd = job["test"], job["cwd"]
    before = fingerprint(cwd)
    started = now()
    rc, output, dur = run_shell(test["command"], cwd, timeout)
    after = fingerprint(cwd)
    return {"job": job, "before": before, "after": after, "rc": rc, "output": output, "dur": dur,
            "started": started, "finished": now()}


def run_jobs(feature: Feature, jobs: List[Dict[str, Any]], timeout: int, environment: str,
             max_retries: int, max_parallel: int = 1, rerun_base: bool = False) -> List[Dict[str, Any]]:
    from runtime.scheduler.dag import test_batches
    from runtime.verification import behaviour, failures as fail_mod, fidelity

    root = feature.ws.root
    redact.for_feature(feature)
    out: List[Dict[str, Any]] = []
    runnable = []
    for job in jobs:
        if job["test"].get("command"):
            runnable.append(job)
        else:
            from runtime.verification.evidence import runner_of

            if runner_of(job["test"]) == "agent":
                out.append({"test_id": job["test"]["id"], "status": "agent_required",
                            "note": "run by an agent: get the brief with `hr test-brief`, have hr-tester perform "
                                    "it, then `hr record-agent`"})
            else:
                out.append({"test_id": job["test"]["id"], "status": "manual_required",
                            "note": "run by a human, after every script and agent test passes: ask them to "
                                    "report the result in chat, then record it with record-manual --quote"})
    mode = feature.state().get("mode")
    if any(behaviour.compares(j["test"]) for j in runnable):
        behaviour.rules(feature.ws.config())
    for job in runnable:
        first = fidelity.requires_fail_first(job["test"], mode)
        if first or behaviour.compares(job["test"]):
            base = fidelity.ensure_base(feature, job, timeout, environment, rerun_base)
            if base and first:
                out.append(dict(base, phase="base"))
    proxies = [dict(j["test"], _job=j) for j in runnable]
    for rnd in test_batches(proxies, max_parallel):
        round_jobs = [p["_job"] for p in rnd]
        if len(round_jobs) == 1:
            results = [_execute(round_jobs[0], timeout)]
        else:
            with ThreadPoolExecutor(max_workers=len(round_jobs)) as pool:
                results = list(pool.map(lambda j: _execute(j, timeout), round_jobs))
        for res in results:
            out.append(_record_result(feature, res, environment, max_retries, len(round_jobs), fail_mod))
    return out


def _record_result(feature: Feature, res: Dict[str, Any], environment: str, max_retries: int,
                   concurrency: int, fail_mod) -> Dict[str, Any]:
    from runtime.verification import behaviour

    root = feature.ws.root
    test = res["job"]["test"]
    fp, after = res["before"], res["after"]
    run_id = _next_id("RUN", feature.test_results().get("runs", []))
    feature.logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = feature.logs_dir / f"{run_id}-{test['id']}.log"
    where = res["job"].get("worktree_task")
    header = (f"# {test['id']} {test['command']}\n# exit={res['rc']} started={res['started']} cwd={res['job']['cwd']}"
              f" concurrency={concurrency}\n").encode()
    log, tail, counts = redact.for_feature(feature).log(header, res["output"])
    log_path.write_bytes(log)
    changed = (fp.get("code_tree"), fp.get("worktree_hash")) != (after.get("code_tree"), after.get("worktree_hash"))
    status = "error" if changed else ("passed" if res["rc"] == 0 else "failed")
    run = {
        "run_id": run_id,
        "test_id": test["id"],
        "status": status,
        "commit_sha": fp["commit_sha"],
        "code_tree": fp["code_tree"],
        "dirty": fp["dirty"],
        "worktree_hash": fp["worktree_hash"],
        "worktree_task": where,
        "environment": environment,
        **environments.stamp(feature, test),
        "recorded_by": "runner",
        "command": test["command"],
        "exit_code": res["rc"],
        "duration_s": round(res["dur"], 2),
        "concurrency": concurrency,
        "log_ref": log_path.relative_to(root).as_posix(),
        "log_sha256": sha256_bytes(log),
        "output_tail": tail,
        "started_at": res["started"],
        "finished_at": res["finished"],
    }
    redact.stamp_counts(run, counts)
    if not changed and behaviour.compares(test):
        run["compare"] = behaviour.compare(feature, test, redact.for_feature(feature).data(res["output"])[0], res["rc"],
                                          Path(res["job"]["cwd"]))
    _record(feature, run)
    if changed:
        run["note"] = "the code under test changed while this ran; result discarded as error - re-run on a stable tree"
    elif run["dirty"]:
        run["note"] = "ran on uncommitted changes: counts for L0/L1 completion only; commit and re-run for task verification / final approval"
    elif run["status"] == "failed":
        run["failure"] = fail_mod.on_failed(feature, test, run, max_retries)
    else:
        fail_mod.on_passed(feature, test, run)
        _check_fidelity(feature, test, run, res["job"]["cwd"])
        if environments.is_substitute(test, run):
            run["substitute"] = True
            run["note"] = ((run["note"] + ". ") if run.get("note") else "") + (
                f"ran in {run['environment']}, the plan says {test.get('environment')}: shown as a substitute pass. "
                "At L2 and L3 final approval waits for the human to accept it, or for a run in "
                f"{test.get('environment')}")
    return run


def _check_fidelity(feature: Feature, test: Dict[str, Any], run: Dict[str, Any], cwd: Path) -> None:
    from runtime.verification import fidelity

    mode = feature.state().get("mode")
    if fidelity.requires_fail_first(test, mode):
        state = fidelity.proof_state(feature.test_results(), test, Path(cwd), run)
        if state != "ok":
            run["accepted"] = False
            run["note"] = {
                "none": "no failing run before the change is recorded, so this pass is not accepted as evidence",
                "stale": "the test files changed since their run before the change, so this pass is not accepted. "
                         "Run `hr verify` again",
                "passed": "the test also passes before the change, so this pass is not accepted as evidence. "
                          "The human decides: it is a regression test (re-type it in the plan), or it does not test "
                          "the change (fix the test). Record it with `hr base-pass`",
                "environment": "the run before the change hit an environment error, not a failing test, so this pass "
                               "is not accepted. Fix the environment (`worktree.setup_command` and "
                               "`worktree.shared_paths` in .human-rights/config.yaml) and run `hr verify` "
                               "again",
                "same_code": "the run before the change and this run are the same code, so the pass is not accepted",
            }[state]
    else:
        fidelity.lock_on_pass(feature, test, run, Path(cwd))


def evidence_dir(feature: Feature, test_id: str) -> Path:
    return feature.dir / "evidence" / test_id


def _attach(feature: Feature, base: Path, label: str, raw: Any, audit: redact.Audit) -> Any:
    ev = str(raw or "").strip()
    if not ev:
        return "", None
    p = (feature.ws.root / ev).resolve() if not Path(ev).is_absolute() else Path(ev).resolve()
    if base not in p.parents or not p.is_file() or p.stat().st_size == 0:
        raise HRError(f"{label}: evidence must be a non-empty file under "
                      f"{base.relative_to(feature.ws.root).as_posix()}/ (got {ev})")
    rel = p.relative_to(feature.ws.root).as_posix()
    return rel, sha256_bytes(audit.file(p, rel))


def _findings(feature: Feature, test: Dict[str, Any], base: Path, report: Dict[str, Any],
              audit: redact.Audit) -> Dict[str, Dict[str, Any]]:
    """The tester's findings that pass the triage gate, by text. A finding is an object with `what`, `observed`
    and an `evidence` file under the test's evidence directory, like a step. If any is rejected, nothing of the
    report is recorded: the tester drops the weak lead or supplies the evidence and writes the report again.
    The gate reads the text as written; what is stored has secrets redacted."""
    from runtime import triage
    from runtime.i18n import lang_of

    raw = report.get("findings") or []
    if not isinstance(raw, list):
        raise HRError(f"{test['id']}: `findings` must be a list")
    lang = lang_of(feature.ws)
    rel = base.relative_to(feature.ws.root).as_posix()
    out: Dict[str, Dict[str, Any]] = {}
    lines: List[str] = []
    rejected: List[Dict[str, Any]] = []
    for i, item in enumerate(raw, 1):
        if item is None or (isinstance(item, str) and not item.strip()) or item == {}:
            continue
        why, row = triage.tester(lang, item, rel,
                                lambda ev: _attach(feature, base, f"{test['id']} finding {i}", ev, audit))
        if why:
            lines += [f"{test['id']} finding {i} {text}" for _, text in why]
            rejected.append({"index": i, "what": row.get("what") or (item if isinstance(item, str) else ""),
                             "codes": [c for c, _ in why]})
        else:
            row = {**row, **{k: audit.text(row[k]) for k in ("what", "observed") if isinstance(row.get(k), str)}}
            out.setdefault(row["what"], row)
    if rejected:
        triage.refuse(feature, triage.TESTER, f"agent:{report.get('by') or 'hr-tester'}", lines, rejected)
    return out


def _rechecks(feature: Feature, test: Dict[str, Any], base: Path, raw: Any,
              audit: redact.Audit) -> List[Dict[str, Any]]:
    from runtime import review

    if raw is None:
        return []
    if not isinstance(raw, list):
        raise HRError(f"{test['id']}: `rechecked` must be a list")
    waiting = {x["id"] for x in review.recheckable(feature, test["id"])}
    out = []
    for i, c in enumerate(raw, 1):
        label = f"{test['id']} rechecked {i}"
        fid = str(c.get("finding") or "").strip().upper() if isinstance(c, dict) else ""
        if fid not in waiting:
            raise HRError(f"{label}: `finding` must be a finding of {test['id']} with no disposition "
                          f"({', '.join(sorted(waiting)) or 'none'})")
        if not isinstance(c.get("present"), bool):
            raise HRError(f"{label}: `present` must be true or false")
        observed = str(c.get("observed") or "").strip()
        if not observed:
            raise HRError(f"{label}: `observed` is required (what was actually seen)")
        ev, sha = _attach(feature, base, label, c.get("evidence"), audit)
        if not ev and not c["present"]:
            raise HRError(f"{label}: a finding reported gone needs an evidence file")
        out.append({"finding": fid, "present": c["present"], "observed": audit.text(observed), "evidence": ev or None,
                    "evidence_sha256": sha})
    return out


def record_agent(feature: Feature, test: Dict[str, Any], report: Dict[str, Any], max_retries: int,
                 report_path: Optional[Path] = None) -> Dict[str, Any]:
    from runtime import review
    from runtime.verification import failures as fail_mod

    audit = redact.Audit(redact.for_feature(feature))
    if report_path is not None and report_path.is_file():
        audit.file(report_path, report_path.name, count=False)
    steps = test.get("steps") or []
    got = report.get("steps")
    if not isinstance(got, list) or len(got) != len(steps):
        raise HRError(f"{test['id']}: the report must have one result per planned step ({len(steps)} steps)")
    base = evidence_dir(feature, test["id"]).resolve()
    results = []
    for i, (plan_step, res) in enumerate(zip(steps, got), 1):
        status = res.get("status")
        if status not in ("passed", "failed"):
            raise HRError(f"{test['id']} step {i}: status must be passed or failed")
        observed = str(res.get("observed") or "").strip()
        if not observed:
            raise HRError(f"{test['id']} step {i}: `observed` is required (what was actually seen)")
        ev, sha = _attach(feature, base, f"{test['id']} step {i}", res.get("evidence"), audit)
        if not ev and status == "passed":
            raise HRError(f"{test['id']} step {i}: a passed step needs an evidence file (screenshot, recording, log)")
        results.append({"n": i, "do": plan_step.get("do"), "expect": plan_step.get("expect"), "status": status,
                        "observed": audit.text(observed), "evidence": ev or None, "evidence_sha256": sha})
    passed = all(r["status"] == "passed" for r in results)
    rechecked = _rechecks(feature, test, base, report.get("rechecked"), audit)
    found = _findings(feature, test, base, report, audit)
    fp = fingerprint(feature.ws.root)
    run = {
        "run_id": _next_id("RUN", feature.test_results().get("runs", [])),
        "test_id": test["id"],
        "status": "agent_passed" if passed else "agent_failed",
        "commit_sha": fp["commit_sha"],
        "code_tree": fp["code_tree"],
        "dirty": fp["dirty"],
        "worktree_hash": fp["worktree_hash"],
        "environment": environments.report_environment(feature, test, report.get("environment")),
        **environments.stamp(feature, test),
        "recorded_by": f"agent:{report.get('by') or 'hr-tester'}",
        "steps": results,
        "findings": list(found),
        "rechecked": rechecked,
        "evidence": base.relative_to(feature.ws.root).as_posix(),
        "started_at": report.get("started_at") or now(),
        "finished_at": now(),
    }
    audit.stamp(run)
    run["finding_ids"] = review.record_tester(feature, test, run, found)
    _record(feature, run)
    if run["dirty"]:
        return run
    if passed:
        fail_mod.on_passed(feature, test, run)
    else:
        run["failure"] = fail_mod.on_failed(feature, test, run, max_retries)
    return run


def run_tests(feature: Feature, tests: List[Dict[str, Any]], timeout: int, environment: str,
              max_retries: int, cwd: Optional[Path] = None, worktree_task: Optional[str] = None,
              max_parallel: int = 1, rerun_base: bool = False) -> List[Dict[str, Any]]:
    jobs = [{"test": t, "cwd": cwd or feature.ws.root, "worktree_task": worktree_task} for t in tests]
    return run_jobs(feature, jobs, timeout, environment, max_retries, max_parallel, rerun_base)


def record_manual(feature: Feature, test: Dict[str, Any], passed: bool, by: str, note: str,
                  evidence: Optional[str], environment: str, max_retries: int,
                  proof: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from runtime.verification import failures as fail_mod

    if not by:
        raise HRError("--by (reviewer) is required")
    audit = redact.Audit(redact.for_feature(feature))
    fp = fingerprint(feature.ws.root)
    run = {
        "run_id": _next_id("RUN", feature.test_results().get("runs", [])),
        "test_id": test["id"],
        "status": "manual_passed" if passed else "manual_failed",
        "commit_sha": fp["commit_sha"],
        "code_tree": fp["code_tree"],
        "dirty": fp["dirty"],
        "worktree_hash": fp["worktree_hash"],
        "environment": environment,
        **environments.stamp(feature, test),
        "recorded_by": f"human:{by}",
        "note": audit.text(note),
        "evidence": audit.text(evidence) if evidence else evidence,
        "started_at": now(),
        "finished_at": now(),
        **(proof or {}),
    }
    audit.stamp(run)
    _record(feature, run)
    if run["dirty"]:
        return run
    if passed:
        fail_mod.on_passed(feature, test, run)
    else:
        run["failure"] = fail_mod.on_failed(feature, test, run, max_retries)
    return run
