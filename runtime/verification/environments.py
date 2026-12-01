"""Where a test ran, against where the plan said it should run (issue 10).

The owner lists the environments in `verification.environments` of the config, strongest first. A test names the
one it is meant for in `environment`. A recorded run states the one it ran in. When the two differ, the pass is
`passed_in_substitute`, not `passed`:

* at L0 and L1 it counts as verified, and the results table says where it ran;
* at L2 and L3 final approval is refused until the human accepts each one in chat as a disclosed gap, or the test
  runs again in the target environment.

With no list in the config nothing here applies, and `environment` stays a free-text note.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from runtime.common import HRError, now

SUBSTITUTE = "passed_in_substitute"
BLOCKING_MODES = ("L2", "L3")


def listed(cfg: Dict[str, Any]) -> List[str]:
    raw = (cfg.get("verification") or {}).get("environments")
    if isinstance(raw, str):
        raw = [raw]
    return [str(x).strip() for x in raw or [] if str(x).strip()]


def of(feature: Any) -> List[str]:
    return listed(feature.ws.config())


def stamp(feature: Any, test: Dict[str, Any]) -> Dict[str, Any]:
    """What a run records so that a later reader can tell the plan was checked: the list in force, and the target."""
    envs = of(feature)
    return {"environments": envs, "target_environment": test.get("environment")} if envs else {}


def is_substitute(test: Optional[Dict[str, Any]], run: Optional[Dict[str, Any]]) -> bool:
    """A run recorded while the owner's list was in force, of a test that names a target, ran somewhere else."""
    if not test or not run or not run.get("environments"):
        return False
    target = str(test.get("environment") or "").strip()
    return bool(target) and str(run.get("environment") or "").strip() != target


def run_environment(cfg: Dict[str, Any], tests: List[Dict[str, Any]], given: Optional[str], default: str) -> str:
    """The environment a run is recorded in. With a list in the config the run must name one of its entries."""
    envs = listed(cfg)
    if not envs:
        return given or default
    if given is None:
        if any(t.get("environment") for t in tests):
            raise HRError("say where the tests ran: --env <" + "|".join(envs) + ">. The plan names the environment each "
                          "test is meant for, and a run in another one is shown as a substitute pass")
        return default
    if given not in envs:
        raise HRError(f"--env {given!r} is not one of the owner's environments: {', '.join(envs)}")
    return given


def report_environment(feature: Any, test: Dict[str, Any], given: Any) -> str:
    envs = of(feature)
    named = str(given or "").strip()
    if not envs:
        return named or test.get("environment") or "agent"
    if not named:
        if test.get("environment"):
            raise HRError(f"{test['id']}: the report must say where the steps ran: \"environment\": one of "
                          f"{', '.join(envs)}")
        return "agent"
    if named not in envs:
        raise HRError(f"{test['id']}: environment {named!r} is not one of the owner's environments: {', '.join(envs)}")
    return named


def plan_problems(tests: Dict[str, Dict[str, Any]], envs: List[str]) -> List[str]:
    if not envs:
        return []
    out = []
    for tid, t in tests.items():
        env = str(t.get("environment") or "").strip()
        if not env:
            out.append(f"{tid}: name the `environment` this test is meant for, one of: {', '.join(envs)}")
        elif env not in envs:
            out.append(f"{tid}: environment {env!r} is not one of the owner's environments ({', '.join(envs)}). "
                       "The owner sets the list in config.yaml under verification.environments")
    return out


# ---- the human's decision --------------------------------------------------------------------------------------

def rows(feature: Any) -> List[Dict[str, Any]]:
    """Every required test whose current result is a substitute pass."""
    from runtime.common import fingerprint
    from runtime.verification import evidence

    summ = evidence.summarize(feature.test_plan(), feature.test_results(), fingerprint(feature.ws.root),
                              mode=feature.state().get("mode"))
    return [r for r in summ["rows"] if r["status"].startswith(SUBSTITUTE)]


def acceptance(results: Dict[str, Any], run: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not run:
        return None
    mine = [a for a in results.get("substitute_acceptances", []) if a.get("run_id") == run.get("run_id")]
    return mine[-1] if mine else None


def blocks(feature: Any) -> bool:
    return feature.state().get("mode") in BLOCKING_MODES and feature.state().get("kind") != "group"


def pending(feature: Any) -> List[Dict[str, Any]]:
    """Substitute passes the human has not accepted. Only L2 and L3 wait for them."""
    if not blocks(feature):
        return []
    results = feature.test_results()
    return [r for r in rows(feature) if not acceptance(results, r["run"])]


def accept(feature: Any, test_ids: List[str], by: str, proof: Dict[str, Any]) -> List[Dict[str, Any]]:
    waiting = {r["test"]["id"]: r for r in pending(feature)}
    wanted = [t.strip().upper() for t in test_ids]
    for tid in wanted:
        if tid not in waiting:
            raise HRError(f"{tid}: no substitute pass is waiting for a decision. Nothing to accept")
    done = []
    for tid in wanted:
        item = waiting[tid]
        results = feature.test_results()
        record = {"test_id": tid, "run_id": item["run"]["run_id"], "environment": item["run"].get("environment"),
                  "target": item["test"].get("environment"), "at": now(), "by": by, **proof}
        results.setdefault("substitute_acceptances", []).append(record)
        feature.save("test_results", results)
        feature.emit("substitute_accepted", test_id=tid, run_id=record["run_id"], environment=record["environment"],
                     target=record["target"], actor=f"human:{by}", **proof)
        done.append(item)
    return done


# ---- what the human reads --------------------------------------------------------------------------------------

def _esc(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def cell(lang: str, row: Dict[str, Any], results: Dict[str, Any]) -> str:
    """The result cell of a substitute pass: the mark, both environments, and the human's decision if there is one."""
    from runtime.i18n import mark, t

    run = row["run"] or {}
    out = (mark(lang, row["status"]) + " "
           + t(lang, "substitute_note", target=_esc(row["test"].get("environment")), ran=_esc(run.get("environment"))))
    acc = acceptance(results, run)
    if acc:
        out += " " + t(lang, "substitute_accepted", who=_esc(acc.get("by") or "-"))
    return out


def plant_cell(feature: Any, lang: str, rng: Any) -> Optional[str]:
    """The result a planted passing row gets when real rows are substitute passes: copied from one of them, in
    about the share they have, so the planted row is not the one plain pass in a table of flagged ones."""
    from runtime.common import fingerprint
    from runtime.verification import evidence

    results = feature.test_results()
    summ = evidence.summarize(feature.test_plan(), results, fingerprint(feature.ws.root),
                              mode=feature.state().get("mode"))["rows"]
    subs = [cell(lang, r, results) for r in summ if r["status"].startswith(SUBSTITUTE)]
    if not subs or rng.random() >= len(subs) / len(summ):
        return None
    return rng.choice(subs)


def block(feature: Any) -> str:
    from runtime.i18n import lang_of, t

    lang = lang_of(feature.ws)
    found = rows(feature)
    if not found:
        return t(lang, "no_substitutes")
    results = feature.test_results()
    waits = blocks(feature)
    out = [t(lang, "substitutes_intro" if waits else "substitutes_intro_counts"), "",
           "| " + " | ".join(t(lang, k) for k in ("test", "planned_in", "ran_in", "decision")) + " |", "|---|---|---|---|"]
    for r in found:
        acc = acceptance(results, r["run"])
        if not waits:
            decision = t(lang, "substitute_counts")
        elif acc:
            decision = t(lang, "substitute_accepted", who=_esc(acc.get("by") or "-")) + f" ({_esc(acc.get('at') or '-')})"
        else:
            decision = t(lang, "substitute_waiting")
        out.append(f"| {r['test']['id']} {_esc(r['test'].get('title') or '')} | {_esc(r['test'].get('environment'))} | "
                   f"{_esc((r['run'] or {}).get('environment'))} | {decision} |")
    return "\n".join(out)
