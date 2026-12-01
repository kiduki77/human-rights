"""The triage gate for findings: a finding that rests on a guess never reaches `findings.json`, so the human does
not spend review time dismissing it. The checks are deterministic and cheap to explain: a word list for guesses,
and fields the reviewer or tester has to fill from what it saw or searched. Reasons are text for the agent that
wrote the report (`runtime/i18n.py`, en and ko), and the same codes are counted in `hr metrics`."""
from __future__ import annotations

import re
from typing import Any, Callable, Collection, Dict, List, Optional, Tuple

from runtime.i18n import lang_of, t
from runtime.prose import FENCE_RE, INLINE_CODE_RE
from runtime.state.store import Feature

CODE_REVIEW = "code_review"
TESTER = "tester"
REVIEWERS = (CODE_REVIEW, TESTER)

# Wording that says what could happen, not what was seen. Short on purpose: a word that is also plain
# observation ("could not connect", "보입니다") is not here. Checked in both languages whatever `docs.language` is.
GUESSES: Dict[str, List[str]] = {
    "en": [
        r"\b(?:theoretically|hypothetically|conceivably|in theory)\b",
        r"\bmight\b",
        r"\b(?:may|could) (?:possibly|potentially|fail|break|crash|cause|lead to|result in|throw|happen)\b",
        r"\b(?:potentially|possibly|presumably|probably|perhaps)\b",
        r"\bi (?:think|guess|suspect|believe)\b",
        r"\b(?:appears?|seems?|looks?) (?:to be )?(?:unused|dead|redundant|unreachable)\b",
    ],
    "ko": [
        r"이론(?:적으로|상)", r"아마(?:도)?", r"어쩌면", r"수도 있", r"것 같", r"듯(?:하|합|해)",
        r"가능성(?:이|은) (?:있|높|낮)", r"추정(?!치)", r"것으로 보(?:입니다|인다|여집니다)", r"않을까",
    ],
}
QUOTED = [re.compile(p) for p in (r'"[^"\n]*"', r"“[^”\n]*”", r"‘[^’\n]*’", r"「[^」\n]*」")]
_PATTERNS = [re.compile(p, re.I) for lang in GUESSES.values() for p in lang]


def _blank(match: "re.Match[str]") -> str:
    return " " * len(match.group(0))


def unquoted(text: str) -> str:
    """The text without code and quotations: what a reviewer copied from the product or the code is not its own
    wording, so a quoted error message that says "might" is evidence, not a guess."""
    for rx in (FENCE_RE, INLINE_CODE_RE, *QUOTED):
        text = rx.sub(_blank, text)
    return text


def guesses(text: Any) -> List[str]:
    plain = unquoted(str(text or ""))
    found: List[str] = []
    for rx in _PATTERNS:
        for m in rx.finditer(plain):
            word = m.group(0).strip().lower()
            if word not in found:
                found.append(word)
    return found


def _text(raw: Any) -> str:
    return str(raw).strip() if isinstance(raw, str) else ""


def _wording(lang: str, what: Any) -> List[Tuple[str, str]]:
    words = guesses(what)
    if not words:
        return []
    return [("speculative", t(lang, "triage_speculative", words=", ".join(f'"{w}"' for w in words)))]


# The evidence field each of the three extra kinds of the code review must carry, with its keys. `invariant_risk`
# carries `invariant` as a bare id instead (checked against the ids the feature and the intent memory declare).
EVIDENCE = {"silent_fallback": ("fallback", ("catches", "continues_with")),
            "weakened_assertion": ("weakened", ("before", "after"))}
INVARIANT = "invariant_risk"


def pairs(raw: Dict[str, Any], kind: str) -> Dict[str, str]:
    """The evidence object of a `silent_fallback` or `weakened_assertion` finding when every key is filled, else {}."""
    field, keys = EVIDENCE[kind]
    v = raw.get(field)
    if isinstance(v, dict) and all(_text(v.get(k)) for k in keys):
        return {k: _text(v[k]) for k in keys}
    return {}


def invariant(raw: Dict[str, Any]) -> str:
    return _text(raw.get("invariant"))


def code_review(lang: str, raw: Dict[str, Any], known: Optional[Collection[str]] = None) -> List[Tuple[str, str]]:
    """(code, reason) for one finding of the code review. `known` holds the ids of the invariants, constraints and
    forbidden items in force; None skips the check that an `invariant_risk` finding names one of them."""
    out = _wording(lang, raw.get("what"))
    kind = str(raw.get("kind") or "").strip()
    if kind == "unused":
        s = raw.get("searched")
        if not (isinstance(s, dict) and _text(s.get("symbol")) and _text(s.get("scope"))):
            out.append(("searched", t(lang, "triage_searched")))
    elif kind in EVIDENCE and not pairs(raw, kind):
        out.append((EVIDENCE[kind][0], t(lang, "triage_" + EVIDENCE[kind][0])))
    elif kind == INVARIANT:
        found = invariant(raw)
        if not found:
            out.append(("invariant", t(lang, "triage_invariant")))
        elif known is not None and found not in known:
            out.append(("invariant", t(lang, "triage_invariant_unknown", id=found,
                                       known=", ".join(sorted(known)) or "-")))
    return out


def searched(raw: Dict[str, Any]) -> Dict[str, str]:
    s = raw.get("searched")
    if isinstance(s, dict) and _text(s.get("symbol")) and _text(s.get("scope")):
        return {"symbol": _text(s["symbol"]), "scope": _text(s["scope"])}
    return {}


def tester(lang: str, raw: Any, rel_dir: str,
           attach: Callable[[Any], Any]) -> Tuple[List[Tuple[str, str]], Dict[str, Any]]:
    """(reasons, row) for one finding of the tester. `attach` returns (path, sha256) for an evidence file that is
    non-empty and under the test's evidence directory, ("", None) when none is named, and raises HRError
    otherwise."""
    from runtime.common import HRError

    if not isinstance(raw, dict):
        return [("shape", t(lang, "triage_not_object"))], {}
    out: List[Tuple[str, str]] = []
    what, observed = _text(raw.get("what")), _text(raw.get("observed"))
    if not what:
        out.append(("shape", t(lang, "triage_no_what")))
    out += _wording(lang, what)
    if not observed:
        out.append(("observed", t(lang, "triage_observed")))
    path, sha = "", None
    try:
        path, sha = attach(raw.get("evidence"))
    except HRError:
        out.append(("evidence", t(lang, "triage_evidence_bad", dir=rel_dir, path=_text(raw.get("evidence")))))
    else:
        if not path:
            out.append(("evidence", t(lang, "triage_evidence_none", dir=rel_dir)))
    return out, {"what": what, "observed": observed, "evidence": path or None, "evidence_sha256": sha}


def refuse(feature: Feature, reviewer: str, actor: str, lines: List[str], rejected: List[Dict[str, Any]]) -> None:
    """Count what was rejected, then refuse the whole report. Nothing is recorded: the sub-agent drops the weak
    lead or supplies what it lacks, and writes the report again."""
    from runtime.common import GateError

    lang = lang_of(feature.ws)
    for r in rejected:
        feature.emit("finding_rejected", reviewer=reviewer, index=r["index"], codes=r["codes"],
                     what=" ".join(str(r["what"]).split())[:200], actor=actor)
    tail = ("\n" + t(lang, "triage_footer", n=len(rejected))) if rejected else ""
    raise GateError(t(lang, "triage_refused") + "\n  - " + "\n  - ".join(lines) + tail)


def _rate(rows: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    for v in rows.values():
        n = v["recorded"] + v["rejected"]
        v["rate"] = round(v["rejected"] / n, 3) if n else None
    return rows


def counts(events: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Per kind of reviewer: findings recorded, findings rejected, and the share rejected."""
    out: Dict[str, Dict[str, Any]] = {k: {"recorded": 0, "rejected": 0, "rate": None} for k in REVIEWERS}
    for e in events:
        kind = e.get("event")
        if kind == "finding_rejected" and e.get("reviewer") in out:
            out[e["reviewer"]]["rejected"] += 1
        elif kind == "code_reviewed":
            out[CODE_REVIEW]["recorded"] += len(e.get("findings") or [])
        elif kind == "tester_findings_recorded":
            out[TESTER]["recorded"] += len(e.get("findings") or [])
    return _rate(out)


def merge(parts: List[Dict[str, Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
    out = {k: {"recorded": sum(p[k]["recorded"] for p in parts), "rejected": sum(p[k]["rejected"] for p in parts),
               "rate": None} for k in REVIEWERS}
    return _rate(out)


def fmt(rows: Dict[str, Dict[str, Any]]) -> str:
    def one(label: str, v: Dict[str, Any]) -> str:
        share = "-" if v["rate"] is None else f"{v['rate'] * 100:.0f}%"
        return f"{label} {v['rejected']} rejected, {v['recorded']} recorded ({share} rejected)"
    return one("code review", rows[CODE_REVIEW]) + "; " + one("tester", rows[TESTER])
