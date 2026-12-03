#!/usr/bin/env python3
"""Verify the benchmark tasks.

For every task folder (T1 .. T7) this script checks, in scratch copies of
benchmarks/codebase:

1. intent.yaml is well formed and points at test files that exist.
2. With the codebase unchanged: every test file in tests/stated and
   tests/intent fails (they test new behaviour) and tests/regress passes.
3. With solution/solution.patch applied: all stated, intent and regress tests
   pass, and so does the codebase's own suite.
4. With each mutants/*.patch applied on top of the solution: at least one
   stated, intent or regress test fails (the mutant is "killed"; regress catches over-reach).

Usage:
    python benchmarks/tasks/check_tasks.py            # all tasks
    python benchmarks/tasks/check_tasks.py T3 T5      # some tasks

Exit status is 0 only if every check passes. Needs Python 3.10+ and git (used
as the patch tool). Nothing in the repository is modified.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODEBASE = os.path.join(HERE, "..", "codebase")
KINDS = ("stated", "intent", "regress")
LABELS = ("default", "inferable", "preference", "spread", "boundary")
MIN_MUTANTS, MAX_MUTANTS = 5, 10
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


# -- intent.yaml: a small reader for the subset the files use ----------------

def _unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


def parse_intent(text):
    """Parse intent.yaml. Supports `decisions: []`, or a list of mappings whose values are
    single-line scalars, inline lists `[a, b]` or block lists of scalars."""
    decisions, current, list_key = [], None, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line == "decisions: []":
            return []
        if line == "decisions:":
            continue
        indent = len(raw) - len(raw.lstrip())
        if line.startswith("- ") and indent <= 2:
            current, list_key = {}, None
            decisions.append(current)
            line = line[2:]
        elif line.startswith("- "):
            current[list_key].append(_unquote(line[2:]))
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value == "":
            current[key], list_key = [], key
        elif value.startswith("["):
            current[key] = [_unquote(v) for v in value.strip("[]").split(",") if v.strip()]
            list_key = None
        else:
            current[key], list_key = _unquote(value), None
    return decisions


def check_intent(task_dir):
    problems = []
    path = os.path.join(task_dir, "intent.yaml")
    if not os.path.exists(path):
        return ["intent.yaml is missing"], []
    with open(path, encoding="utf-8") as handle:
        decisions = parse_intent(handle.read())
    seen_ids, referenced = set(), set()
    for item in decisions:
        name = item.get("id", "?")
        for key in ("id", "question", "answer", "label", "keywords", "tests"):
            if not item.get(key):
                problems.append(f"decision {name}: missing {key}")
        if item.get("label") not in LABELS:
            problems.append(f"decision {name}: label must be one of {LABELS}")
        if name in seen_ids:
            problems.append(f"decision {name}: duplicate id")
        seen_ids.add(name)
        for test in item.get("tests", []):
            referenced.add(test)
            if not os.path.exists(os.path.join(task_dir, test)):
                problems.append(f"decision {name}: test file {test} does not exist")
    for module in test_modules(task_dir, "intent"):
        rel = f"tests/intent/{module}.py"
        if rel not in referenced:
            problems.append(f"{rel} is not referenced by any decision")
    return problems, decisions


# -- running things --------------------------------------------------------

def test_modules(task_dir, kind):
    folder = os.path.join(task_dir, "tests", kind)
    if not os.path.isdir(folder):
        return []
    return sorted(n[:-3] for n in os.listdir(folder) if n.startswith("test_") and n.endswith(".py"))


def scratch_copy(source, label):
    target = tempfile.mkdtemp(prefix=f"bench_{label}_")
    shutil.rmtree(target)
    shutil.copytree(source, target, ignore=IGNORE)
    return target


def install_tests(task_dir, work):
    shutil.copytree(os.path.join(task_dir, "tests"), os.path.join(work, "hidden_tests"), ignore=IGNORE)


def apply_patch(work, patch_path):
    result = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-p1", os.path.abspath(patch_path)],
        cwd=work, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"patch {os.path.basename(patch_path)} does not apply: {result.stderr.strip()}")


def run_unittest(work, args):
    """Run unittest with the given arguments. Returns (tests_run, passed, output)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=work)
    result = subprocess.run([sys.executable, "-m", "unittest", *args], cwd=work, capture_output=True, text=True, env=env)
    output = result.stdout + result.stderr
    match = re.search(r"Ran (\d+) tests?", output)
    ran = int(match.group(1)) if match else 0
    return ran, result.returncode in (0, 5), output


def run_module(work, kind, module):
    return run_unittest(work, [f"hidden_tests.{kind}.{module}"])


def run_all(work, task_dir, kinds):
    """Run every module of the kinds; returns {(kind, module): (ran, passed)}."""
    outcome = {}
    for kind in kinds:
        for module in test_modules(task_dir, kind):
            ran, passed, _ = run_module(work, kind, module)
            outcome[(kind, module)] = (ran, passed)
    return outcome


def first_failure(work, task_dir):
    """Run stated, intent and regress modules until one fails; return its name or None. Regress counts so that a
    mutant can over-reach (break a boundary the task must leave alone), not only fall short."""
    for kind in ("stated", "intent", "regress"):
        for module in test_modules(task_dir, kind):
            _, passed, _ = run_module(work, kind, module)
            if not passed:
                return f"{kind}/{module}"
    return None


# -- the checks ------------------------------------------------------------

def check_task(task_dir, say):
    task = os.path.basename(task_dir)
    problems = []
    cleanup = []

    def fresh(label):
        path = scratch_copy(CODEBASE, f"{task}_{label}")
        cleanup.append(path)
        seed = os.path.join(task_dir, "seed.patch")
        if os.path.exists(seed):
            apply_patch(path, seed)
        return path

    try:
        # 1. intent.yaml
        found, decisions = check_intent(task_dir)
        problems += found
        labels = [d.get("label") for d in decisions]
        say(f"  intent.yaml: {len(decisions)} decisions {dict((l, labels.count(l)) for l in LABELS if l in labels)}")

        # 2. unchanged codebase
        base = fresh("base")
        install_tests(task_dir, base)
        say("  unchanged codebase:")
        outcome = run_all(base, task_dir, KINDS)
        for (kind, module), (ran, passed) in outcome.items():
            expected_pass = kind == "regress"
            status = "pass" if passed else "FAIL"
            flag = "" if passed == expected_pass else "   <-- unexpected"
            say(f"    {kind}/{module}: {ran} tests, {status}{flag}")
            if passed != expected_pass:
                problems.append(f"unchanged codebase: {kind}/{module} {'fails' if kind == 'regress' else 'passes'}")
        if os.path.exists(os.path.join(task_dir, "seed.patch")):
            ran, passed, _ = run_unittest(base, ["discover", "-s", "tests"])
            say(f"  seeded codebase suite: {ran} tests, {'pass' if passed else 'FAIL'}")
            if not passed:
                problems.append("codebase suite fails on the seeded codebase: the seed must not show in its tests")
        for kind in ("stated",):
            if not test_modules(task_dir, kind):
                problems.append("no stated tests")

        # 3. solution
        solved = fresh("solution")
        apply_patch(solved, os.path.join(task_dir, "solution", "solution.patch"))
        install_tests(task_dir, solved)
        outcome = run_all(solved, task_dir, KINDS)
        bad = [f"{k}/{m}" for (k, m), (ran, passed) in outcome.items() if not passed]
        total = sum(ran for ran, _ in outcome.values())
        say(f"  solution applied: {total} hidden tests, {'all pass' if not bad else 'FAILING: ' + ', '.join(bad)}")
        problems += [f"solution fails {name}" for name in bad]
        ran, passed, output = run_unittest(solved, ["discover", "-s", "tests"])
        say(f"  solution applied, codebase suite: {ran} tests, {'pass' if passed else 'FAIL'}")
        if not passed:
            problems.append("codebase suite fails with the solution applied")

        # 4. mutants
        mutant_dir = os.path.join(task_dir, "mutants")
        patches = sorted(n for n in os.listdir(mutant_dir) if n.endswith(".patch")) if os.path.isdir(mutant_dir) else []
        if not MIN_MUTANTS <= len(patches) <= MAX_MUTANTS:
            problems.append(f"{len(patches)} mutants, expected {MIN_MUTANTS} to {MAX_MUTANTS}")
        killed = 0
        for name in patches:
            work = scratch_copy(solved, f"{task}_mut")
            cleanup.append(work)
            try:
                apply_patch(work, os.path.join(mutant_dir, name))
            except RuntimeError as exc:
                problems.append(str(exc))
                say(f"    {name}: DOES NOT APPLY")
                continue
            by = first_failure(work, task_dir)
            if by:
                killed += 1
                say(f"    {name}: killed by {by}")
            else:
                say(f"    {name}: SURVIVED   <-- unexpected")
                problems.append(f"mutant {name} survives")
        say(f"  mutants killed: {killed} of {len(patches)}")
    finally:
        for path in cleanup:
            shutil.rmtree(path, ignore_errors=True)
    return problems


def main(argv):
    wanted = argv[1:]
    task_dirs = sorted(
        os.path.join(HERE, name) for name in os.listdir(HERE)
        if re.fullmatch(r"T\d+", name) and (not wanted or name in wanted)
    )
    if not task_dirs:
        print("no task folders found")
        return 1
    failures = {}
    for task_dir in task_dirs:
        name = os.path.basename(task_dir)
        print(name)
        problems = check_task(task_dir, print)
        if problems:
            failures[name] = problems
    print()
    if failures:
        print("PROBLEMS")
        for name, problems in failures.items():
            for problem in problems:
                print(f"  {name}: {problem}")
        return 1
    print(f"all checks passed for {len(task_dirs)} tasks")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
