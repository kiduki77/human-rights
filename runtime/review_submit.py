"""Receive a review the human pasted into chat (`hr review-submit`).

The block comes only from the human's latest captured message, sent after the approval gate opened. Each comment
is recorded through `redpill.flag`, which `hr flag` and `hr approve --flag` also use, and the verdict goes
through `cmd_approve` or `cmd_reject`. So a comment that names the planted row is a catch, `redpill.max_flags`
applies to the comments of one review, and every other comment is a review concern, as in chat.

The block, in either language (the markers on the first line, the IDs and the hash do not change):

    [hrs review FEAT-001 plan:3fa9c21b]
    - TEST-010 (pass criteria): what is wrong => the change asked for
    - REQ-002: what is wrong
    verdict: changes          (in Korean: 판정: 변경 요청)
"""
from __future__ import annotations

import argparse
import re
from typing import Any, Dict, List, Optional, Tuple

from runtime import human
from runtime.common import GateError, HRError
from runtime.i18n import VIEW

HEADER_RE = re.compile(r"^[ \t>]*\[hrs review ([A-Za-z]+-\d+(?:-[a-z0-9-]+)?) plan:([0-9a-f]{6,64})\][ \t]*$", re.M)
ITEM_RE = re.compile(r"^[ \t>]*[-*][ \t]+([A-Za-z][A-Za-z0-9]*-[A-Za-z0-9]+)(?:[ \t]*\(([^)]*)\))?[ \t]*:[ \t]*(.*?)[ \t]*$")
VERDICT_RE = re.compile(r"^[ \t>]*(.+?)[ \t]*[:：][ \t]*(.+?)[ \t]*$")
FENCE_RE = re.compile(r"^[ \t>]*(```|~~~)")
ARROW_RE = re.compile(r"(?:^|\s)=>(?:\s|$)")
APPROVE_ALIASES = ("approve", "approved")
CHANGES_ALIASES = ("changes", "changes requested", "request changes")
MAX_REASON = 600


def _words(key: str, aliases: Tuple[str, ...]) -> set:
    return {VIEW[lang][key].casefold() for lang in VIEW} | set(aliases)


def verdict_of(word: str) -> Optional[str]:
    w = re.sub(r"\s+", " ", word).strip().casefold()
    if w in _words("word_approve", APPROVE_ALIASES):
        return "approve"
    if w in _words("word_changes", CHANGES_ALIASES):
        return "changes"
    return None


def _verdict_keys() -> set:
    return {VIEW[lang]["verdict_key"].casefold() for lang in VIEW} | {"verdict"}


def parse(text: str) -> Dict[str, Any]:
    """The review block in a message: header, comments and verdict. Anything that does not parse is an error,
    so no comment is dropped without the human hearing of it."""
    heads = list(HEADER_RE.finditer(text or ""))
    if not heads:
        raise HRError("the human's latest message has no review block (a first line like "
                      "`[hrs review FEAT-001 plan:3fa9c21b]`). Ask them to paste the copied review into the chat.")
    if len(heads) > 1:
        raise HRError("the human's latest message holds more than one review block. Ask them to send one.")
    head = heads[0]
    comments: List[Dict[str, str]] = []
    verdict: Optional[str] = None
    for raw in text[head.end():].split("\n")[1:]:
        line = raw.rstrip("\r")
        if not line.strip():
            if verdict is None and comments:
                continue
            break
        if FENCE_RE.match(line):
            break
        m = ITEM_RE.match(line)
        if m:
            halves = ARROW_RE.split(m.group(3).strip(), 1)
            wrong, change = halves[0].strip(), (halves[1].strip() if len(halves) > 1 else "")
            if not wrong and not change:
                raise HRError(f"the comment on {m.group(1)} has no text")
            comments.append({"id": m.group(1).upper(), "part": (m.group(2) or "").strip(), "wrong": wrong,
                             "change": change})
            continue
        v = VERDICT_RE.match(line)
        if v and v.group(1).casefold() in _verdict_keys():
            verdict = verdict_of(v.group(2))
            if verdict is None:
                raise HRError(f"the verdict `{v.group(2)}` is not one of: approve, changes (or the words of the "
                              "page's language)")
            break
        raise HRError(f"cannot read this line of the review block: {line.strip()[:80]!r}")
    if verdict is None:
        raise HRError("the review block has no verdict line (`verdict: approve` or `verdict: changes`)")
    return {"feature": head.group(1), "plan": head.group(2), "comments": comments, "verdict": verdict,
            "header": head.group(0).strip()}


def _note(c: Dict[str, str]) -> str:
    part = f" ({c['part']})" if c["part"] else ""
    return f"{c['id']}{part}: {c['wrong']}" + (f" => {c['change']}" if c["change"] else "")


def cmd_review_submit(ws: Any, args: Any) -> int:
    from runtime import cli, redpill, review_rounds, view
    from runtime.cli import GATE_STATES

    f = ws.resolve(getattr(args, "feature", None))
    cli._revalidate(f)
    st = f.state()
    if st["state"] == "clarifying":
        from runtime import prototypes

        if prototypes.active(f):
            # no gate is open while clarifying; the one block recorded here is the human's pick of a UI prototype
            return prototypes.submit(ws, args, f, st)
    gate = next((g for g, s in GATE_STATES.items() if s == st["state"]), None)
    if gate is None:
        raise GateError(f"{f.id} is in {st['state']}, and no approval is waiting. A pasted review is recorded only "
                        "while a gate is open.")
    if args.quote is None:
        raise GateError("review-submit takes the review from the human's chat message. Pass --quote with the first "
                        "line of the block, as the human pasted it.")
    who = human.resolve(ws, args.by, args.quote, human.entered_at(f, st["state"]))
    entry = human.latest(ws) or {}
    review = parse(entry.get("text", ""))
    try:
        named_feature = ws.resolve(review["feature"])
    except HRError:
        named_feature = None
    if named_feature is None or named_feature.id != f.id:
        raise GateError(f"the review block is for {review['feature']}, not {f.id}.")
    current = view.review_hash(f)
    if not (review["plan"] == current or (len(review["plan"]) >= 6 and current.startswith(review["plan"]))):
        raise GateError(f"the review is for plan {review['plan']}, and the plan is now {current}. Nothing is "
                        "recorded. Ask the human to open a fresh page (`hr view --open`) and review again.")
    by, proof = who["by"], human.proof_fields(who)
    ids = list(dict.fromkeys(c["id"] for c in review["comments"]))
    notes = {i: " | ".join(_note(c) for c in review["comments"] if c["id"] == i) for i in ids}
    summary = "; ".join(f"{c['id']}: {c['wrong'] or c['change']}" for c in review["comments"])[:MAX_REASON]
    print(f"review block read: {len(review['comments'])} comment(s) on {len(ids)} item(s), verdict {review['verdict']}")
    if review["verdict"] == "approve":
        ns = argparse.Namespace(feature=f.id, gate=gate, by=args.by, quote=args.quote, flag=ids or None,
                                note=args.note, scope=None, risks=args.risks, flag_notes=notes)
        return cli.cmd_approve(ws, ns)
    concerns, named = cli._apply_flags(f, ids, by, args.note or "", proof, notes)
    kept = [c for c in review["comments"] if c["id"] in concerns]
    if kept:
        review_rounds.record_round(f, gate, kept, current)
    if named and gate in ("design", "final"):
        redpill.record_decision(f, gate, by, named, False)
    reason = "changes requested in the browser review" + (": " + summary if summary else "")
    ns = argparse.Namespace(feature=f.id, gate=gate, reason=reason, to=args.to, by=args.by, quote=args.quote)
    return cli.cmd_reject(ws, ns)
