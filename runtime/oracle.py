"""Tests written by someone who has not seen the design (issue 43).

`hr-oracle-author` gets a work order with the requirements and the repository's test conventions, and nothing
else: no design, no task graph, no code of the change. It writes black-box tests from the requirements and their
acceptance criteria, and submits them with `hr oracle-submit`. The runtime then

* adds them to `test-plan.json` as command tests marked `authored_by: oracle`,
* locks their test files at once, under the rules of `fidelity.py`, so a later weakening is listed at final approval
  with a diff, and
* pins the fields of each entry that decide what it proves, so the planner cannot rewrite the plan around them.

Opt-in: `oracle.enabled` in `config.yaml`, off by default. Unit tests that need symbols chosen in the design stay with
the implementer.
"""
from __future__ import annotations

import fnmatch
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import EXCLUDED_DIRS, HRError, canonical, now, read_json, sha256_bytes, write_json_atomic
from runtime.state.store import Feature, Workspace

MODES = ("L2", "L3")
TYPES = ("integration", "e2e", "contract")
AUTHOR = "oracle"
ALLOWED = ("title", "type", "requirement_ids", "command", "test_files", "pass_criteria", "real", "replaced",
           "environment", "fail_first", "fail_first_reason", "estimated_seconds", "check_items")
# What decides what a test proves. The planner may still set task_ids, resources, covers and the like.
PINNED = ("title", "type", "level", "runner", "requirement_ids", "command", "test_files", "pass_criteria", "real",
          "replaced", "environment", "fail_first", "fail_first_reason")
DEFAULT_ENABLED = False
LISTED_MAX = 40
TEST_DIRS = ("tests", "test", "__tests__", "spec", "e2e")
TEST_FILES = ("test_*.py", "*_test.py", "*.test.*", "*.spec.*", "*_test.go", "*Test.java", "*Tests.java",
              "*Test.kt", "*Tests.kt", "*Test.cs", "*Tests.cs", "conftest.py")
TEST_CONFIGS = ("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini", "package.json", "jest.config.*",
                "vitest.config.*", "playwright.config.*", "cypress.config.*", "karma.conf.*", "go.mod", "Cargo.toml",
                "pom.xml", "build.gradle", "build.gradle.kts", "Makefile", "*.csproj")
COMMANDS_MAX = 10


def settings(ws: Workspace) -> Dict[str, Any]:
    raw = ws.config().get("oracle") or {}
    modes = raw.get("modes")
    modes = [modes] if isinstance(modes, str) else modes
    return {"enabled": raw.get("enabled") is True,
            "modes": [m for m in (modes if isinstance(modes, list) else MODES) if m in MODES]}


def applies(feature: Feature) -> bool:
    st = feature.state()
    s = settings(feature.ws)
    return s["enabled"] and st.get("kind") != "group" and st.get("mode") in s["modes"]


def _path(feature: Feature) -> Path:
    return feature.internal / "oracle.json"


def load(feature: Feature) -> Optional[Dict[str, Any]]:
    return read_json(_path(feature), None) or None


def is_oracle(test: Dict[str, Any]) -> bool:
    return test.get("authored_by") == AUTHOR


def pin(test: Dict[str, Any]) -> str:
    return sha256_bytes(canonical({k: test.get(k) for k in PINNED}))


def requirements_view(req: Dict[str, Any]) -> Dict[str, Any]:
    """What the author reads: requirements.json without `impact`, which names where in the code other users of the
    changed thing live and which tasks change them."""
    return {k: v for k, v in req.items() if k != "impact"}


def requirements_digest(req: Dict[str, Any]) -> str:
    return sha256_bytes(canonical(requirements_view(req)))


def repository_invariants(feature: Feature) -> List[str]:
    """Extension point: statements about the repository that every change must keep true, for the brief.
    The store of such invariants is built in issue 50 (`.human-rights/intent/`). Read them here once it exists;
    until then there are none, and the brief omits the section."""
    return []


# ---- the conventions the author may read -----------------------------------------------------------------------

def _walk(root: Path) -> List[Path]:
    out: List[Path] = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and d not in {".git", "node_modules", "__pycache__",
                                                                                 ".venv", "venv", "dist", "build"}
                         and not d.startswith(".tmp"))
        for name in sorted(files):
            out.append(Path(dirpath) / name)
    return out


def _is_test_file(rel: Path) -> bool:
    return any(fnmatch.fnmatch(rel.name, p) for p in TEST_FILES) or any(part in TEST_DIRS for part in rel.parts[:-1])


def conventions(feature: Feature) -> Dict[str, Any]:
    """Paths of existing test files and test configuration, and the test commands finished features used. Paths and
    commands only: nothing from the implementation plan, and no source of the code under test."""
    ws = feature.ws
    root = ws.root
    tests: List[str] = []
    configs: List[str] = []
    for p in _walk(root):
        rel = p.relative_to(root)
        if any(fnmatch.fnmatch(rel.name, pat) for pat in TEST_CONFIGS):
            configs.append(rel.as_posix())
        elif _is_test_file(rel):
            tests.append(rel.as_posix())
    scripts: Dict[str, str] = {}
    pkg = read_json(root / "package.json", None)
    if isinstance(pkg, dict) and isinstance((pkg.get("scripts") or {}).get("test"), str):
        scripts["package.json"] = pkg["scripts"]["test"]
    commands: List[str] = []
    for fid in ws.list_features():
        if fid == feature.id:
            continue
        other = Feature(ws, fid)
        st = other.load("state") or {}
        if st.get("state") != "completed" or st.get("kind") == "group":
            continue
        for t in other.test_plan().get("tests", []):
            c = str(t.get("command") or "").strip()
            if c and c not in commands:
                commands.append(c)
    return {"test_files": tests, "configs": configs, "scripts": scripts, "commands": commands[:COMMANDS_MAX]}


def _listed(items: List[str]) -> str:
    shown = items[:LISTED_MAX]
    text = "\n".join(f"  {x}" for x in shown) or "  none found"
    return text + (f"\n  ... and {len(items) - LISTED_MAX} more" if len(items) > LISTED_MAX else "")


# ---- the work order ---------------------------------------------------------------------------------------------

def _guard(feature: Feature) -> None:
    if not applies(feature):
        raise HRError("the oracle author is not on for this feature. Set `oracle.enabled: true` in "
                      ".human-rights/config.yaml (it applies at L2 and L3, not to groups)")
    reqs = (feature.requirements().get("requirements") or [])
    if not reqs:
        raise HRError("there are no requirements yet. The oracle author writes its tests from requirements.json: "
                      "finish `clarifying` first")


def brief(feature: Feature) -> Dict[str, Any]:
    from runtime import check_packs
    from runtime.config import agent_settings
    from runtime.i18n import lang_of
    from runtime.verification import environments

    _guard(feature)
    ws = feature.ws
    req = feature.requirements()
    conv = conventions(feature)
    envs = environments.of(feature)
    invariants = repository_invariants(feature)
    packs = check_packs.oracle_section(feature)
    example = {"tests": [
        {"title": "<what the test shows, in a few words>", "type": "integration", "requirement_ids": ["REQ-002"],
         "command": "<the command that runs this test, written like the repository's own>",
         "test_files": ["<path of the test file you wrote>"],
         "pass_criteria": "<the observable result that counts as a pass, from the acceptance criterion>",
         "real": ["<what the test connects to for real>"], "replaced": ["<what it replaces, or leave the list empty>"],
         "estimated_seconds": 30, **({"check_items": ["<id of a check pack item this test checks>"]} if packs else {})}],
        "skipped": [{"requirement_id": "REQ-005", "reason": "<why no black-box test can be written from the "
                                                           "requirement alone>"}]}
    parts = [
        f"You are hr-oracle-author. Write black-box tests for {feature.id} \"{feature.state().get('title', '')}\" from "
        "its requirements, before the design exists.",
        f"Repository root: {ws.root}",
        f"Write every text in this language: {lang_of(ws)}.",
        "",
        "Requirements and acceptance criteria. This is all you are told about the feature:",
        json.dumps(requirements_view(req), ensure_ascii=False, indent=2),
        "",
    ]
    if invariants:
        parts += ["Repository invariants every change must keep true:"] + [f"  - {x}" for x in invariants] + [""]
    if packs:
        parts += [packs, ""]
    parts += [
        "Test conventions of this repository (paths and commands only):",
        "Existing test files:", _listed(conv["test_files"]),
        "Test configuration:", _listed(conv["configs"] + [f"{k}: scripts.test = {v}"
                                                         for k, v in conv["scripts"].items()]),
        "Test commands that finished features used:", _listed(conv["commands"]),
        *(["Environments the owner allows in `environment`, strongest first: " + ", ".join(envs)] if envs else []),
        "",
        "Rules:",
        f"- Write only tests of type {', '.join(TYPES)}: they call the product from outside, the way a user or a "
        "client does, and state their result in the words of the acceptance criteria. Unit tests that need names the "
        "design will choose are left to the implementer.",
        "- Do not read design.md, task-graph.json, the other files under .human-rights/, or the source of the code "
        "this feature changes. Read the existing tests and the test configuration listed above to learn how tests "
        "are written and run here.",
        "- A requirement that names no interface you can call from outside is not tested by guessing one. Put it in "
        "`skipped` with the reason.",
        "- Each test lists the files that decide its result in `test_files`. Write them into the repository, in the "
        "place the existing tests use. They are locked when you submit, and every later change to them is shown to "
        "the human at final approval with a diff.",
        "- The tests are meant to fail until the feature exists, and to pass when it works. Do not write a test that "
        "passes on the code as it is now, and do not weaken a test to make it easier to pass.",
        "- Integration and e2e tests say what they connect to for real (`real`) and what they replace (`replaced`).",
        "- Run no other `hr` command, and change no file except the test files.",
        "",
        "Submit with:",
        f"  .human-rights/hr oracle-submit -f {feature.id} --from <a JSON file you write outside the repository>",
        "JSON shape:",
        json.dumps(example, ensure_ascii=False, indent=2),
        "Reply with one line: how many tests were accepted and which requirements you skipped.",
    ]
    agent = agent_settings(ws.config())["oracle_author"]
    return {"feature_id": feature.id, "prompt": "\n".join(parts),
            "agent": {"subagent_type": agent["agent"], **agent["agent_call"]}}


# ---- the submission ---------------------------------------------------------------------------------------------

def _entered_executing(feature: Feature) -> bool:
    return any(e.get("event") == "state_changed" and e.get("to") == "executing" for e in feature.events())


def _next_ids(plan: Dict[str, Any], n: int) -> List[str]:
    nums = [int(x["id"][5:]) for x in plan.get("tests", []) if str(x.get("id", "")).startswith("TEST-")
            and str(x["id"])[5:].isdigit()]
    start = max(nums, default=0) + 1
    return [f"TEST-{start + i:03d}" for i in range(n)]


def problems(feature: Feature, payload: Any) -> List[str]:
    from runtime.verification import environments
    from runtime.verification.plan_check import test_problems

    if not isinstance(payload, dict) or not isinstance(payload.get("tests", []), list):
        return ['expected {"tests": [...], "skipped": [...]}']
    tests, skipped = payload.get("tests") or [], payload.get("skipped") or []
    req_ids = {r.get("id") for r in feature.requirements().get("requirements", [])}
    out: List[str] = []
    if not tests and not skipped:
        out.append("submit at least one test, or name each requirement you could not test in `skipped`")
    if not isinstance(skipped, list):
        return out + ["`skipped` must be a list"]
    for i, s in enumerate(skipped, 1):
        if not isinstance(s, dict) or s.get("requirement_id") not in req_ids or not str(s.get("reason") or "").strip():
            out.append(f"skipped {i}: needs a `requirement_id` of requirements.json and a `reason`")
    envs = environments.of(feature)
    root = feature.ws.root
    from runtime import check_packs
    from runtime.verification import fidelity

    try:
        pack_items = check_packs.item_ids(check_packs.active(feature))
    except HRError as exc:
        pack_items = {}
        out.append(f"check packs: {exc}")

    for i, t in enumerate(tests, 1):
        label = f"test {i}"
        if not isinstance(t, dict):
            out.append(f"{label}: must be an object")
            continue
        out += [f"{label}: unknown field `{k}`" for k in t if k not in ALLOWED]
        if t.get("type") not in TYPES:
            out.append(f"{label}: `type` must be one of {', '.join(TYPES)}: the oracle author writes black-box tests")
        ids = t.get("requirement_ids")
        if not isinstance(ids, list) or not ids or any(x not in req_ids for x in ids):
            out.append(f"{label}: `requirement_ids` must list ids that exist in requirements.json")
        if not str(t.get("title") or "").strip():
            out.append(f"{label}: needs a `title`")
        named = t.get("check_items")
        if named is not None and not (isinstance(named, list) and all(x in pack_items for x in named)):
            out.append(f"{label}: `check_items` must list ids of the check pack items in your brief"
                       + (f" ({', '.join(sorted(pack_items))})" if pack_items else ": there are none"))
        entry = {**t, "id": f"TEST-{i:03d}", "level": "integration", "runner": "command"}
        hard, _ = test_problems({entry["id"]: entry}, {}, True, bind=True)
        out += [p.replace(entry["id"], label, 1) for p in hard]
        if envs and entry.get("environment") not in envs:
            out.append(f"{label}: `environment` must be one of {', '.join(envs)}")
        for path, blob in fidelity.read_files(root, fidelity.patterns(entry)).items():
            if blob is None:
                out.append(f"{label}: test file {path} does not exist: write it before you submit")
            elif path.split("/", 1)[0] in EXCLUDED_DIRS:
                out.append(f"{label}: test file {path} is inside the workflow directory")
    return out


def submit(feature: Feature, payload: Any) -> Dict[str, Any]:
    from runtime.verification import fidelity

    _guard(feature)
    if _entered_executing(feature):
        raise HRError("implementation has started: the tests the oracle author wrote are locked and cannot be "
                      "replaced. A change to one is shown to the human at final approval")
    found = problems(feature, payload)
    if found:
        raise HRError("tests rejected:\n  - " + "\n  - ".join(found))
    prior = load(feature) or {}
    old_ids = {x["id"] for x in prior.get("tests", [])}
    plan = feature.test_plan()
    plan["tests"] = [x for x in plan.get("tests", []) if x.get("id") not in old_ids]
    tests = payload.get("tests") or []
    ids = _next_ids(plan, len(tests))
    added = []
    for tid, t in zip(ids, tests):
        added.append({"id": tid, **{k: v for k, v in t.items() if k in ALLOWED}, "level": "integration",
                      "runner": "command", "required": True, "authored_by": AUTHOR})
    plan.setdefault("tests", []).extend(added)
    feature.save("test_plan", plan)
    results = feature.test_results()
    for tid in old_ids:
        (results.get("locks") or {}).pop(tid, None)
    feature.save("test_results", results)
    root = feature.ws.root
    for t in added:
        fidelity.ensure_lock(feature, t, fidelity.read_files(root, fidelity.patterns(t)), "oracle", "oracle")
    record = {"submitted_at": now(), "requirements": requirements_digest(feature.requirements()),
              "tests": [{"id": t["id"], "pin": pin(t)} for t in added], "skipped": payload.get("skipped") or []}
    write_json_atomic(_path(feature), record)
    feature.emit("oracle_submitted", tests=[t["id"] for t in added], skipped=len(record["skipped"]))
    return {"tests": added, "uncovered": uncovered(feature, added), "skipped": record["skipped"]}


def uncovered(feature: Feature, tests: List[Dict[str, Any]]) -> List[str]:
    """Must-requirements none of the oracle's tests names. The implementer's own tests may cover them."""
    named = {x for t in tests for x in t.get("requirement_ids", [])}
    return [r["id"] for r in feature.requirements().get("requirements", [])
            if r.get("priority", "must") == "must" and r.get("id") not in named]


# ---- the plan check ---------------------------------------------------------------------------------------------

def plan_problems(feature: Feature) -> Tuple[List[str], List[str]]:
    """Hard failures and warnings for plan-check. The oracle's entries must be the ones it submitted."""
    hard: List[str] = []
    warn: List[str] = []
    rec = load(feature)
    plan_tests = {t.get("id"): t for t in feature.test_plan().get("tests", [])}
    if rec is None:
        if applies(feature):
            hard.append("oracle: the oracle author has not written tests for this feature. Run `hr oracle-brief --json`, "
                        "spawn `hr-oracle-author` with that prompt, and let it submit with `hr oracle-submit`")
        for tid, t in plan_tests.items():
            if is_oracle(t):
                hard.append(f"{tid}: marked `authored_by: oracle`, but the oracle author submitted no tests")
        return hard, warn
    known = {x["id"]: x for x in rec.get("tests", [])}
    for tid, x in known.items():
        t = plan_tests.get(tid)
        if t is None:
            hard.append(f"{tid}: written by the oracle author, but missing from test-plan.json. "
                        "Do not remove it: it is the human's check on the implementation")
        elif not is_oracle(t) or pin(t) != x["pin"]:
            hard.append(f"{tid}: an entry written by the oracle author was changed. Its fields (title, type, "
                        "requirements, command, test files, pass criteria, real, replaced, environment, fail_first) "
                        "are fixed after it submitted")
    for tid, t in plan_tests.items():
        if is_oracle(t) and tid not in known:
            hard.append(f"{tid}: marked `authored_by: oracle`, but the oracle author did not submit it")
    if rec.get("requirements") != requirements_digest(feature.requirements()):
        warn.append("oracle: requirements.json changed after the oracle author wrote its tests. Run "
                    "`hr oracle-brief` again before implementation starts if the change adds or alters an "
                    "acceptance criterion")
    for s in rec.get("skipped", []):
        warn.append(f"oracle: {s.get('requirement_id')} has no oracle test ({s.get('reason')}). "
                    "Its tests are written by the implementer")
    return hard, warn
