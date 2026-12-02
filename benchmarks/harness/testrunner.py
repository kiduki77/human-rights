#!/usr/bin/env python3
"""Run unittest tests in a subprocess and write per-test outcomes as JSON.

    python testrunner.py --out out.json --start DIR          # discover test*.py under DIR (DIR is the top level)
    python testrunner.py --out out.json --files a/test_x.py  # specific files, paths relative to the cwd

The cwd is the repository under test and goes on sys.path first (and `src/` when it exists).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import unittest
from pathlib import Path


class Collector(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.outcomes = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes[test.id()] = "pass"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = "fail"

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes[test.id()] = "error"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes[test.id()] = "skip"

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.outcomes[test.id()] = "pass"

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.outcomes[test.id()] = "fail"


def module_name(path: str, cwd: Path) -> str:
    p = Path(path)
    p = p if p.is_absolute() else cwd / p
    return ".".join(p.resolve().relative_to(cwd.resolve()).with_suffix("").parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--start")
    ap.add_argument("--top", help="top-level dir for discovery (default: --start)")
    ap.add_argument("--files", nargs="*")
    a = ap.parse_args()
    cwd = Path.cwd()
    for extra in (cwd / "src", cwd):
        if extra.is_dir():
            sys.path.insert(0, str(extra))
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    sys.dont_write_bytecode = True
    loader = unittest.TestLoader()
    if a.start:
        suite = loader.discover(a.start, top_level_dir=a.top or a.start)
    else:
        suite = unittest.TestSuite()
        for f in a.files or []:
            suite.addTests(loader.loadTestsFromName(module_name(f, cwd)))
    runner = unittest.TextTestRunner(stream=sys.stderr, verbosity=0, resultclass=Collector)
    result = runner.run(suite)
    Path(a.out).write_text(json.dumps({"tests": result.outcomes}), encoding="utf-8")


if __name__ == "__main__":
    main()
