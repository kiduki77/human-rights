"""What a command test printed before the change and after it (issue 55).

A command test sets `compare_base: true`. `hr verify` then runs it at the commit the feature started from (the
run `fidelity.ensure_base` already makes for a fail-first test, made once and reused) and again on the current
code, and keeps both outputs under `evidence/<TEST-ID>/`. Before the two are compared, the parts that differ from
one run to the next are replaced with placeholders: timestamps, UUIDs, durations, localhost ports, memory
addresses, and the directory the test ran in. The owner can add regexes under `verification.compare_normalize`.

The comparison covers command tests: standard output and error together (`run_shell` merges them) and the exit
code. Agent steps and screenshots are not compared.

A test may say what it expects (`compare_expect`: `same` or `changed`). A regression test expects `same`. A delta
the plan did not expect is marked in the rendered block.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import HRError, sha256_bytes
from runtime.verification.evidence import runner_of

EXPECTATIONS = ("same", "changed")
STORE_MAX = 512 * 1024
DIFF_LINES = 40
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
CLOCK = r"\d{2}:\d{2}:\d{2}(?:[.,]\d+)?"
Rule = Tuple[str, "re.Pattern[str]", str]

# (name, pattern, replacement). The order matters: a timestamp goes before the durations and the bare clock times.
BUILTIN: List[Tuple[str, str, str]] = [
    ("UUID", r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b", "<UUID>"),
    ("TIME", (r"\d{4}-\d{2}-\d{2}[T ]" + CLOCK + r"(?:Z|[+-]\d{2}:?\d{2})?"
              r"|(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{1,2} (?:" + MONTHS + r") \d{4} " + CLOCK + r"(?: GMT| [+-]\d{4})?"
              r"|\b\d{4}-\d{2}-\d{2}\b"
              r"|(?<![\d:.])" + CLOCK + r"(?![\d:])"), "<TIME>"),
    ("DURATION", r"(?<![\w.])\d+(?:\.\d+)?\s?(?:ns|µs|us|ms|s|secs?|seconds?)\b", "<DURATION>"),
    ("PORT", r"(?<![\w.])(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]):\d{2,5}\b", r"\1:<PORT>"),
    ("ADDR", r"\b0x[0-9a-fA-F]{6,16}\b", "<ADDR>"),
]


def compares(test: Optional[Dict[str, Any]]) -> bool:
    return bool(test) and test.get("compare_base") is True and runner_of(test) == "command"


def expectation(test: Dict[str, Any]) -> Optional[str]:
    """`same`, `changed`, or None when the plan says nothing. A regression test is meant to leave behaviour as it is."""
    if test.get("compare_expect") in EXPECTATIONS:
        return test["compare_expect"]
    return "same" if test.get("type") == "regression" else None


def plan_problems(tid: str, test: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    flag = test.get("compare_base")
    if flag is not None and not isinstance(flag, bool):
        out.append(f"{tid}: `compare_base` must be true or false")
    elif flag and runner_of(test) != "command":
        out.append(f"{tid}: `compare_base` covers command tests only (output and exit code). An agent or human test "
                   "is not compared with the starting commit")
    if test.get("compare_expect") is not None:
        if test["compare_expect"] not in EXPECTATIONS:
            out.append(f"{tid}: `compare_expect` must be one of: {', '.join(EXPECTATIONS)}")
        elif not flag:
            out.append(f"{tid}: `compare_expect` only applies with `compare_base: true`")
    return out


# ---- normalizing -----------------------------------------------------------------------------------------------

def custom_patterns(cfg: Dict[str, Any]) -> List[str]:
    raw = (cfg.get("verification") or {}).get("compare_normalize")
    if isinstance(raw, str):
        raw = [raw]
    return [str(x) for x in raw or [] if str(x).strip()]


def rules(cfg: Dict[str, Any], root: Optional[Path] = None) -> List[Rule]:
    """The normalizers in force, in the order they apply. Raises when an entry of the owner's list is not a regex."""
    out: List[Rule] = []
    if root is not None:
        text = str(root)
        for form in dict.fromkeys([text, text.replace("\\", "/")]):
            out.append(("ROOT", re.compile(re.escape(form), re.I if "\\" in text else 0), "<ROOT>"))
    out.append(("ROOT", re.compile(r"(?:[A-Za-z]:)?[^\s\"'<>|*?]*hr-base-\w+[\\/]tree"), "<ROOT>"))
    for name, pat, repl in BUILTIN:
        out.append((name, re.compile(pat), repl))
    for i, pat in enumerate(custom_patterns(cfg), 1):
        try:
            out.append((f"CUSTOM-{i}", re.compile(pat), f"<CUSTOM-{i}>"))
        except re.error as exc:
            raise HRError(f"verification.compare_normalize entry {i} ({pat!r}) is not a valid regular expression: {exc}")
    return out


def normalize(data: bytes, norms: List[Rule]) -> Tuple[str, Dict[str, int]]:
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
    counts: Dict[str, int] = {}
    for name, pat, repl in norms:
        text, n = pat.subn(repl, text)
        if n:
            counts[name] = counts.get(name, 0) + n
    return text, counts


def names(cfg: Dict[str, Any]) -> List[str]:
    """What the block lists as the normalizers used: the built-in names, then the owner's regexes."""
    return ["ROOT"] + [n for n, _, _ in BUILTIN] + [f"CUSTOM-{i}: {p}" for i, p in enumerate(custom_patterns(cfg), 1)]


# ---- recording a comparison ------------------------------------------------------------------------------------

def _dir(feature: Any, test_id: str) -> Path:
    return feature.dir / "evidence" / test_id


def _write(feature: Any, test_id: str, name: str, text: str) -> Tuple[str, str]:
    path = _dir(feature, test_id) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")[:STORE_MAX]
    path.write_bytes(data)
    return path.relative_to(feature.ws.root).as_posix(), sha256_bytes(data)


def _lines(text: str) -> List[str]:
    return text.splitlines()


def compare(feature: Any, test: Dict[str, Any], output: bytes, rc: int, src: Path) -> Dict[str, Any]:
    """Compare a run on the current code with the run at the starting commit. Stored on the run as `compare`."""
    from runtime.verification import fidelity

    base = fidelity.base_output(feature, test, src)
    if "run" not in base:
        return {"state": "unavailable", "reason": base["reason"]}
    cfg = feature.ws.config()
    norms = rules(cfg, src)
    before, c_before = normalize(base["output"], norms)
    after, c_after = normalize(output, norms)
    counts = {k: c_before.get(k, 0) + c_after.get(k, 0) for k in sorted({*c_before, *c_after})}
    exit_before, exit_after = base["run"].get("exit_code"), rc
    diff = list(difflib.unified_diff(_lines(before), _lines(after), lineterm="", n=0))
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    bref, bsha = _write(feature, test["id"], "before.txt", before)
    aref, asha = _write(feature, test["id"], "after.txt", after)
    changed = before != after or exit_before != exit_after
    return {"state": "changed" if changed else "preserved", "base_run": base["run"]["run_id"],
            "base_sha": base["run"].get("base_sha"), "exit_before": exit_before, "exit_after": exit_after,
            "output_differs": before != after, "added": added, "removed": removed, "lines": len(_lines(after)),
            "before": bref, "before_sha256": bsha, "after": aref, "after_sha256": asha,
            "normalized": counts, "truncated": max(len(before), len(after)) > STORE_MAX}


# ---- what the human reads --------------------------------------------------------------------------------------

def _esc(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def rows(feature: Any) -> List[Dict[str, Any]]:
    """Every required test that compares its behaviour, with the state of its latest comparison: changed,
    preserved, unavailable, or not_run, stale, not_compared (the run is older than the setting)."""
    from runtime.common import fingerprint
    from runtime.verification import evidence

    results, mode = feature.test_results(), feature.state().get("mode")
    fp = fingerprint(feature.ws.root)
    out = []
    for test in evidence.required_tests(feature.test_plan()):
        if not compares(test):
            continue
        st = evidence.status_at(results, test["id"], fp, test, mode)
        run = st.get("run")
        found = (run or {}).get("compare") if st["status"] != "stale" else None
        if st["status"] in ("not_run", "stale"):
            state = st["status"]
        else:
            state = found["state"] if found else "not_compared"
        exp = expectation(test)
        unexpected = (exp == "same" and state == "changed") or (exp == "changed" and state == "preserved")
        out.append({"test": test, "run": run, "compare": found, "state": state, "expect": exp,
                    "unexpected": unexpected})
    return out


def delta(lang: str, c: Dict[str, Any]) -> str:
    from runtime.i18n import t

    parts = []
    if c.get("exit_before") != c.get("exit_after"):
        parts.append(t(lang, "behaviour_exit", a=c.get("exit_before"), b=c.get("exit_after")))
    if c.get("output_differs"):
        parts.append(t(lang, "behaviour_lines", plus=c.get("added"), minus=c.get("removed")))
    elif parts:
        parts.append(t(lang, "behaviour_same_output"))
    return "; ".join(parts) if parts else t(lang, "behaviour_identical", exit=c.get("exit_after"), n=c.get("lines"))


def replaced(c: Dict[str, Any]) -> str:
    return ", ".join(f"{k} x{v}" for k, v in (c.get("normalized") or {}).items()) or "-"


def expected_cell(lang: str, row: Dict[str, Any]) -> str:
    from runtime.i18n import t

    if not row["expect"]:
        return "-"
    if row["unexpected"]:
        return t(lang, "behaviour_unexpected_" + row["expect"])
    return t(lang, "behaviour_as_planned")


def why_not(lang: str, row: Dict[str, Any]) -> str:
    from runtime.i18n import t

    if row["state"] == "unavailable":
        return row["compare"].get("reason") or "-"
    return t(lang, "behaviour_not_" + row["state"])


def _stored(feature: Any, c: Dict[str, Any], key: str) -> Optional[str]:
    path = feature.ws.root / str(c.get(key) or "")
    if not c.get(key) or not path.is_file():
        return None
    data = path.read_bytes()
    return data.decode("utf-8", errors="replace") if sha256_bytes(data) == c.get(key + "_sha256") else None


def _fence(text: str) -> str:
    return "`" * (max([len(m) for m in re.findall(r"`+", text)] + [2]) + 1)


def diff_lines(feature: Any, lang: str, c: Dict[str, Any]) -> List[str]:
    from runtime.i18n import t

    before, after = _stored(feature, c, "before"), _stored(feature, c, "after")
    if before is None or after is None:
        return [t(lang, "behaviour_diff_unavailable")]
    body = list(difflib.unified_diff(_lines(before), _lines(after), t(lang, "behaviour_before"),
                                     t(lang, "behaviour_after"), lineterm="", n=2))
    if not body:
        return []
    more = len(body) - DIFF_LINES
    fence = _fence("\n".join(body[:DIFF_LINES]))
    out = [fence + "diff", *body[:DIFF_LINES], fence]
    if more > 0:
        out.append(t(lang, "diff_more", n=more))
    return out


def block(feature: Any) -> str:
    from runtime.i18n import lang_of, t

    lang = lang_of(feature.ws)
    found = rows(feature)
    if not found:
        return t(lang, "no_behaviour")
    compared = [r for r in found if r["state"] in ("changed", "preserved")]
    shas = sorted({str(r["compare"].get("base_sha") or "")[:10] for r in compared} - {""})
    norms = ", ".join(f"`{_esc(n)}`" for n in names(feature.ws.config()))
    out = [t(lang, "behaviour_intro", sha=", ".join(shas) or "-", norms=norms)]
    head = "| " + " | ".join(t(lang, k) for k in ("test", "behaviour_what", "behaviour_replaced",
                                                    "behaviour_expected")) + " |"
    for state, title in (("changed", "behaviour_changed_head"), ("preserved", "behaviour_preserved_head")):
        mine = [r for r in found if r["state"] == state]
        if not mine:
            continue
        out += ["", f"**{t(lang, title)}**", "", head, "|---|---|---|---|"]
        for r in mine:
            c = r["compare"]
            out.append(f"| {r['test']['id']} {_esc(r['test'].get('title') or '')} | {_esc(delta(lang, c))} | "
                       f"{_esc(replaced(c))} | {expected_cell(lang, r)} |")
    for r in found:
        if r["state"] == "changed":
            body = diff_lines(feature, lang, r["compare"])
            if body:
                out += ["", f"**{r['test']['id']} {str(r['test'].get('title') or '').replace(chr(10), ' ')}**", ""] + body
    rest = [r for r in found if r["state"] not in ("changed", "preserved")]
    if rest:
        out += ["", f"**{t(lang, 'behaviour_not_compared_head')}**", ""]
        out += [f"- {r['test']['id']} {_esc(r['test'].get('title') or '')}: {why_not(lang, r)}" for r in rest]
    return "\n".join(out)


def summary(c: Dict[str, Any], test: Optional[Dict[str, Any]]) -> str:
    """One line for `hr verify`."""
    if c.get("state") == "unavailable":
        return f"not compared with the starting commit: {c.get('reason')}"
    out = f"behaviour {c['state']} since the starting commit {str(c.get('base_sha') or '')[:10]}: {delta('en', c)}"
    exp = expectation(test) if test else None
    if (exp == "same" and c["state"] == "changed") or (exp == "changed" and c["state"] == "preserved"):
        out += f" (UNEXPECTED: the plan expects it {'unchanged' if exp == 'same' else 'to change'})"
    return out
