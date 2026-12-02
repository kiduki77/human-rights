"""Pick the test modules a change can affect, so a change does not have to run the whole suite.

    python tests/affected.py --build      record what each test module uses (runs every module once)
    python tests/affected.py              list the modules affected by the change since the map was built
    python tests/affected.py --run        ... and run them
    python tests/affected.py --all        run every module, several at a time (what CI runs)

A module uses a function when one of its tests calls it, and a file when a test opens it (templates, schemas,
documents, fixtures) or starts it as a process (the hooks). A changed line inside a function picks the modules
that called that function. A changed line outside every function (a constant, an import, a table of strings)
picks every module that called anything in that file. Code run by a process the tests start is seen only as
the script it starts.

The change is the diff from the commit the map was built at to the working tree, plus untracked files. A changed
file that no module uses is listed as unmapped: new code, or code no test reaches. The map is a local cache
(`tests/.affected-map.json`, ignored by git). Build it again when the list grows long.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
MAP = TESTS / ".affected-map.json"
TMP = TESTS / ".affected-tmp"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? ")
PY_ARG = re.compile(r'"([^"]+\.py)"|(?<!\S)([^\s"]+\.py)(?!\S)')


def _rel(path: str) -> str:
    try:
        p = Path(path).resolve()
        rel = p.relative_to(ROOT)
    except (OSError, ValueError):
        return ""
    if not rel.parts or rel.parts[0] == ".git" or "__pycache__" in rel.parts or not p.is_file():
        return ""
    return rel.as_posix()


def record(module: str, out: Path) -> int:
    """Run one test module and write the functions and files it used to `out`."""
    import unittest

    code_seen: Set[object] = set()
    opened: Set[str] = set()

    def on_call(frame, event, arg):
        if event == "call":
            code_seen.add(frame.f_code)
        return None

    def on_audit(event, args):
        if event == "open" and args and isinstance(args[0], (str, os.PathLike)):
            path = os.fspath(args[0])
            if not path.endswith((".py", ".pyc")):
                opened.add(path)
        elif event == "subprocess.Popen" and len(args) > 1:
            # On Windows the arguments arrive as one command line.
            argv = map(str, args[1]) if isinstance(args[1], (list, tuple)) else (
                m.group(1) or m.group(2) for m in PY_ARG.finditer(str(args[1])))
            opened.update(a for a in argv if a.endswith(".py"))

    sys.path.insert(0, str(TESTS))
    sys.addaudithook(on_audit)
    threading.settrace(on_call)
    sys.settrace(on_call)
    try:
        result = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w")).run(
            unittest.defaultTestLoader.loadTestsFromName(module))
    finally:
        sys.settrace(None)
        threading.settrace(None)

    funcs: Dict[str, Set[int]] = {}
    rel_of: Dict[str, str] = {}
    for code in code_seen:
        if code.co_name == "<module>":
            continue
        fn = code.co_filename
        if fn not in rel_of:
            rel_of[fn] = _rel(fn)
        if rel_of[fn]:
            funcs.setdefault(rel_of[fn], set()).add(code.co_firstlineno)
    files = sorted({r for r in map(_rel, opened) if r} | set(funcs))
    out.write_text(json.dumps({"ok": result.wasSuccessful(), "files": files,
                               "funcs": {f: sorted(v) for f, v in sorted(funcs.items())}}), encoding="utf-8")
    return 0


def modules() -> List[str]:
    return sorted(p.stem for p in TESTS.glob("test_*.py"))


def _run_all(names: List[str], argv_for, jobs: int) -> Dict[str, subprocess.CompletedProcess]:
    def one(name: str) -> subprocess.CompletedProcess:
        start = time.monotonic()
        proc = subprocess.run([sys.executable, *argv_for(name)], cwd=str(TESTS), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        proc.elapsed = time.monotonic() - start  # type: ignore[attr-defined]
        return proc

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(zip(names, pool.map(one, names)))


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def build(jobs: int) -> int:
    TMP.mkdir(exist_ok=True)
    names = modules()
    print(f"recording {len(names)} modules, {jobs} at a time ...", flush=True)
    _run_all(names, lambda n: [str(Path(__file__)), "--record", n, str(TMP / f"{n}.json")], jobs)
    data, failed = {}, []
    for n in names:
        f = TMP / f"{n}.json"
        if not f.exists():
            failed.append(n)
            continue
        rec = json.loads(f.read_text(encoding="utf-8"))
        data[n] = {"files": rec["files"], "funcs": rec["funcs"]}
        if not rec["ok"]:
            failed.append(n)
        f.unlink()
    TMP.rmdir()
    head = _git("rev-parse", "HEAD").strip()
    dirty = bool(_git("status", "--porcelain", "--untracked-files=no").strip())
    MAP.write_text(json.dumps({"head": head, "modules": data}), encoding="utf-8")
    print(f"wrote {MAP.name} for {len(data)} modules at {head[:7]}")
    if dirty:
        print("note: the working tree had uncommitted changes; they count as changed until the next build")
    if failed:
        print("modules that failed (their record may be incomplete): " + ", ".join(failed))
    return 0


def changed_lines(head: str) -> Dict[str, Optional[Set[int]]]:
    """Changed files since `head`, with the changed lines in `head`'s version (None: new or binary file)."""
    out: Dict[str, Optional[Set[int]]] = {}
    cur: Optional[str] = None
    for line in _git("diff", "-U0", "--no-color", "--no-renames", head).splitlines():
        if line.startswith("--- "):
            cur = None if line == "--- /dev/null" else line[6:]
        elif line.startswith("+++ "):
            if cur is None:
                out[line[6:]] = None
        elif line.startswith("Binary files ") and cur is None:
            m = re.search(r" b/(.*) differ$", line)
            if m:
                out[m.group(1)] = None
        elif cur is not None:
            m = HUNK.match(line)
            if m:
                start, count = int(m.group(1)), int(m.group(2) or 1)
                lines = out.setdefault(cur, set())
                if lines is not None:
                    lines.update(range(start, start + count) if count else (start, start + 1))
    for f in _git("ls-files", "--others", "--exclude-standard").splitlines():
        if not f.startswith("."):  # local tool folders such as .claude/
            out.setdefault(f, None)
    return out


def _functions(head: str, path: str) -> List[Tuple[int, int, int]]:
    """(first line with decorators, def line, last line) of every function in `head`'s version of `path`."""
    try:
        tree = ast.parse(_git("show", f"{head}:{path}"))
    except (subprocess.CalledProcessError, SyntaxError, ValueError):
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            out.append((first, node.lineno, node.end_lineno or node.lineno))
    return out


def select() -> Dict[str, object]:
    if not MAP.exists():
        raise SystemExit(f"no {MAP.name}: run `python tests/affected.py --build` first")
    data = json.loads(MAP.read_text(encoding="utf-8"))
    head, uses = data["head"], data["modules"]
    picked: Dict[str, Set[str]] = {}
    unmapped: List[str] = []
    changes = changed_lines(head)
    for f, lines in sorted(changes.items()):
        users = [m for m, u in uses.items() if f in u["files"]]
        hits: Set[str] = set()
        if f.endswith(".py") and lines is not None and users:
            defs = _functions(head, f)
            # A line belongs to the innermost function around it; a line in no function is module level.
            touched: Set[int] = set()
            module_level = False
            for ln in lines:
                around = [d for d in defs if d[0] <= ln <= d[2]]
                if around:
                    inner = max(around, key=lambda d: d[0])
                    touched.update(inner[:2])  # co_firstlineno is the decorator line or the def line
                else:
                    module_level = True
            for m in users:
                called = set(uses[m]["funcs"].get(f, []))
                if module_level or touched & called:
                    hits.add(m)
        else:
            hits.update(users)
        stem = Path(f).stem
        if f.startswith("tests/") and stem.startswith("test_") and f.endswith(".py"):
            hits.add(stem)
        for m in hits:
            picked.setdefault(m, set()).add(f)
        if not users and not hits and f.endswith((".py", ".json", ".md", ".yaml", ".yml")):
            unmapped.append(f)
    return {"head": head, "changed": len(changes),
            "modules": {m: sorted(v) for m, v in sorted(picked.items()) if (TESTS / f"{m}.py").exists()},
            "unmapped": unmapped}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # test output can hold characters a legacy console code page lacks
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", action="store_true", help="record what each test module uses")
    ap.add_argument("--run", action="store_true", help="run the affected modules")
    ap.add_argument("--all", action="store_true", help="run every module")
    ap.add_argument("--jobs", type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)))
    ap.add_argument("--record", nargs=2, metavar=("MODULE", "OUT"), help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.record:
        return record(args.record[0], Path(args.record[1]))
    if args.build:
        return build(args.jobs)
    if args.all:
        return run(modules(), args.jobs, tail=None)
    sel = select()
    print(f"{sel['changed']} changed files since {sel['head'][:7]}, "
          f"{len(sel['modules'])} of {len(modules())} test modules affected")
    for m, why in sel["modules"].items():
        print(f"  {m:28} {', '.join(why[:3])}{' ...' if len(why) > 3 else ''}")
    if sel["unmapped"]:
        print("unmapped (no test module uses them): " + ", ".join(sel["unmapped"]))
    if args.run and sel["modules"]:
        return run(list(sel["modules"]), args.jobs, tail=30)
    return 0


def run(names: List[str], jobs: int, tail: Optional[int]) -> int:
    """Run the modules, print each result and the output of a failed one (its last `tail` lines, or all)."""
    print(f"running {len(names)} modules, {jobs} at a time ...", flush=True)
    start = time.monotonic()
    results = _run_all(names, lambda n: ["-m", "unittest", n], jobs)
    failed = False
    for n, proc in results.items():
        print(f"  {n:28} {'ok' if proc.returncode == 0 else 'FAILED'}  {proc.elapsed:.0f}s")
        if proc.returncode:
            failed = True
            for line in proc.stderr.splitlines()[-tail if tail else 0:]:
                print("    " + line)
    print(f"{'FAILED' if failed else 'all passed'} in {time.monotonic() - start:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
