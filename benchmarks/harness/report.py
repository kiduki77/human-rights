#!/usr/bin/env python3
"""Markdown tables from every grade.json of one version (DESIGN.md section 7).

    python benchmarks/harness/report.py benchmarks/results/<version> [> report.md]

One table per task with every run, then the median and range per arm and profile. Worse results for human-rights
appear in the same tables as the rest.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

COLUMNS: List[Tuple[str, str, Callable[[Dict[str, Any]], Optional[float]]]] = [
    ("stated", "pass rate", lambda g: g.get("stated_pass_rate")),
    ("intent", "match rate", lambda g: g.get("intent_match_rate")),
    ("regress", "fails", lambda g: g.get("regressions")),
    ("silent", "decisions", lambda g: g.get("silent_decisions")),
    ("strength", "kill rate", lambda g: g.get("test_strength_rate")),
    ("false compl.", "0/1", lambda g: None if g.get("false_completion") is None else int(g["false_completion"])),
    ("tokens", "total", lambda g: sum((g.get("tokens") or {}).values()) if g.get("tokens") else None),
    ("cost", "USD", lambda g: g.get("cost_usd")),
    ("wall", "s", lambda g: g.get("wall_seconds")),
    ("human turns", "n", lambda g: (g.get("human_effort") or {}).get("turns")),
    ("words read", "n", lambda g: (g.get("human_effort") or {}).get("words_read")),
    ("words written", "n", lambda g: (g.get("human_effort") or {}).get("words_written")),
]


def load_grades(version_dir: Path) -> List[Dict[str, Any]]:
    out = []
    for p in sorted(version_dir.glob("*/grade.json")):
        out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def fmt(v: Optional[float]) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 100 else f"{v:.0f}"
    return str(v)


def med_range(values: List[Optional[float]]) -> str:
    vs = [v for v in values if v is not None]
    if not vs:
        return "-"
    return f"{fmt(statistics.median(vs))} ({fmt(min(vs))} to {fmt(max(vs))})"


def table(header: List[str], rows: List[List[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def per_task(task: str, grades: List[Dict[str, Any]]) -> str:
    head = ["run", "arm", "profile", "finished"] + [c[0] for c in COLUMNS]
    grades = sorted(grades, key=lambda g: (g["arm"], g["profile"], g.get("index") or 0))
    rows = [[g["run_id"], g["arm"], g["profile"], "yes" if g.get("finished") else f"no ({g.get('stop_reason')})"]
            + [fmt(c[2](g)) for c in COLUMNS] for g in grades]
    out = [f"### {task}", "", "Every run:", "", table(head, rows), "", "Median (min to max) per arm and profile:", ""]
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for g in grades:
        groups.setdefault((g["arm"], g["profile"]), []).append(g)
    srows = []
    for (arm, prof), gs in sorted(groups.items()):
        unfinished = sum(1 for g in gs if not g.get("finished"))
        srows.append([arm, prof, str(len(gs)), str(unfinished)] + [med_range([c[2](g) for g in gs]) for c in COLUMNS])
    out.append(table(["arm", "profile", "runs", "unfinished"] + [f"{c[0]} ({c[1]})" for c in COLUMNS], srows))
    # intent match by label
    labels = sorted({l for g in grades for l in g["intent"]["by_label"]})
    if labels:
        lrows = []
        for (arm, prof), gs in sorted(groups.items()):
            row = [arm, prof]
            for l in labels:
                m = sum(g["intent"]["by_label"].get(l, {}).get("matched", 0) for g in gs)
                n = sum(g["intent"]["by_label"].get(l, {}).get("decisions", 0) for g in gs)
                row.append(f"{m}/{n}" if n else "-")
            lrows.append(row)
        out += ["", "Hidden decisions matched, by label (matched/decisions over all runs):", "",
                table(["arm", "profile"] + labels, lrows)]
    return "\n".join(out)


def build_report(grades: List[Dict[str, Any]], version: str) -> str:
    out = [f"# Benchmark results: {version}", "", f"{len(grades)} graded runs.", ""]
    by_task: Dict[str, List[Dict[str, Any]]] = {}
    for g in grades:
        by_task.setdefault(g["task"], []).append(g)
    for task in sorted(by_task):
        out += [per_task(task, by_task[task]), ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version_dir", type=Path)
    a = ap.parse_args()
    grades = load_grades(a.version_dir)
    if not grades:
        raise SystemExit(f"no grade.json under {a.version_dir}")
    print(build_report(grades, a.version_dir.name))


if __name__ == "__main__":
    main()
