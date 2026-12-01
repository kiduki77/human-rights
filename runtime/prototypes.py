"""Prototype-first intent discovery for UI changes (`hr clarify --ui`).

A request such as "add a clean mission panel on the right" leaves layout, width and density open, and the human
often cannot say what they want until they see it. Inside `clarifying` the agent writes 2 to 3 offline HTML
prototypes, `hr view --prototypes` puts them on one picker page, and the human's choice comes back through
`hr review-submit` like a review does. The choice is part of the intent the human approves: `requirements.json`
holds its hash as `prototype_ref`, and the layout and style bounds taken from it are constraints, invariants and
forbidden items that carry the same `prototype_ref`.

The HTML files live in `.internal/prototypes/` and are git-ignored. The committed record is `prototypes.json`. It
is written only here: the agent never writes it, so the choice in it is always the human's, with the message that
carried it. This module never touches `.human-rights/intent/`: a UI preference reaches repository intent memory only
through `hr intent promote`, which the owner decides in chat.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime import human
from runtime.common import GateError, HRError, canonical, now, sha256_bytes
from runtime.state.store import Feature

DIR = "prototypes"
MIN_OPTIONS = 2
MAX_OPTIONS = 3
MAX_BYTES = 512 * 1024
MAX_SUMMARY = 240
MIN_REF = 8
HASH_LEN = 8
ID_RE = re.compile(r"^PROTO-\d{3,}$")
# a file that must open with no network: no remote stylesheet, script, image, font or import
REMOTE_RE = re.compile(r"""(?:\b(?:src|href|poster|action|srcset)\s*=\s*["']?|url\(\s*["']?|@import\s+["']?)(?:https?:)?//""",
                       re.I)
HEADER_RE = re.compile(r"^[ \t>]*\[hrs prototypes ([A-Za-z]+-\d+(?:-[a-z0-9-]+)?) set:([0-9a-f]{6,64})\][ \t]*$", re.M)
LINE_RE = re.compile(r"^[ \t>]*(.+?)[ \t]*[:：][ \t]*(.+?)[ \t]*$")
NOTE_RE = re.compile(r"^[ \t>]*[-*][ \t]+(PROTO-\d+)[ \t]*:[ \t]*(.*?)[ \t]*$", re.I)
FENCE_RE = re.compile(r"^[ \t>]*(```|~~~)")
MAX_NOTE = 600
BOUNDS_KEYS = ("constraints", "invariants", "forbidden")
OPEN_TEXT = ("the human has not chosen a UI prototype: `hr view --prototypes --open`, then record their choice "
             "with `hr review-submit` (or the human skips the step in chat with `hr clarify --ui skip`)")


# ---------------------------------------------------------------- the record

def directory(feature: Feature) -> Path:
    return feature.internal / DIR


def load(feature: Feature) -> Optional[Dict[str, Any]]:
    rec = feature.load("prototypes")
    return rec if isinstance(rec, dict) else None


def save(feature: Feature, rec: Dict[str, Any]) -> None:
    feature.save("prototypes", rec)


def blank() -> Dict[str, Any]:
    return {"started_at": now(), "options": [], "chosen": None, "rounds": [], "skipped": None}


def phase(rec: Optional[Dict[str, Any]]) -> str:
    """`none` (no prototype step), `open` (started, the human has not chosen), `chosen`, or `skipped`."""
    if not rec:
        return "none"
    if rec.get("chosen"):
        return "chosen"
    if rec.get("skipped"):
        return "skipped"
    return "open"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def short(h: Optional[str]) -> str:
    return (h or "")[:HASH_LEN]


def options_hash(rec: Dict[str, Any]) -> str:
    """Hash of the set of options on the picker page. A choice made on a page for any other set is refused."""
    return sha256_bytes(canonical([[o["id"], o["hash"]] for o in rec.get("options") or []]))[:HASH_LEN]


def ref_matches(ref: Any, full: Optional[str]) -> bool:
    ref = str(ref or "").strip().lower()
    return bool(full) and len(ref) >= MIN_REF and str(full).lower().startswith(ref)


def file_state(feature: Feature, entry: Dict[str, Any]) -> str:
    """`ok`, `missing` (the file is git-ignored, so a fresh checkout has none) or `changed` since its hash was taken."""
    path = feature.dir / str(entry.get("file") or "")
    if not entry.get("file") or not path.is_file():
        return "missing"
    return "ok" if file_hash(path) == entry.get("hash") else "changed"


def _next_id(rec: Dict[str, Any]) -> str:
    seen = [o["id"] for o in rec.get("options") or []]
    for r in rec.get("rounds") or []:
        seen += [o.get("id") for o in r.get("options") or []]
    top = max([int(i.split("-")[1]) for i in seen if i and ID_RE.match(i)] or [0])
    return f"PROTO-{top + 1:03d}"


def _clean_line(text: str, what: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text:
        raise HRError(f"{what} is required")
    if len(text) > limit:
        raise HRError(f"{what} is {len(text)} characters; keep it to one line of at most {limit}")
    return text


def _snapshot(rec: Dict[str, Any]) -> List[Dict[str, str]]:
    return [{"id": o["id"], "title": o.get("title", ""), "hash": o["hash"]} for o in rec.get("options") or []]


def bound_entries(feature: Feature, ref: Optional[str] = None) -> List[Dict[str, Any]]:
    """The constraints, invariants and forbidden items that carry a `prototype_ref` (only those matching `ref`
    when it is given), with the list each came from."""
    from runtime.verification.plan_check import bound_items

    req = feature.requirements()
    out = []
    for key in BOUNDS_KEYS:
        for x in bound_items(req, key):
            if x.get("prototype_ref") and (ref is None or ref_matches(x.get("prototype_ref"), ref)):
                out.append({"kind": key, **x})
    return out


# ---------------------------------------------------------------- commands

def _require_clarifying(f: Feature, st: Dict[str, Any], what: str) -> None:
    if st.get("kind") == "group":
        raise HRError(f"{f.id} is a group. The prototype step belongs to a feature: run it on the feature that "
                      "changes the UI.")
    if st["state"] != "clarifying":
        raise GateError(f"{what} is possible only while clarifying (current: {st['state']}). Go back with "
                        "`hr transition clarifying` if the human wants to see options again.")


def cmd_clarify(ws: Any, args: Any) -> int:
    if not getattr(args, "ui", False):
        raise HRError("hr clarify needs --ui: it starts the prototype-first step for a UI change "
                      "(`hr clarify --ui`, then `add`, `status` or `skip`).")
    f = ws.resolve(getattr(args, "feature", None))
    action = args.action or "start"
    st = f.state()
    if action == "status":
        return _print_status(ws, f)
    if action == "start":
        return _start(ws, f, st)
    if action == "add":
        return _add(ws, f, st, args)
    if action == "skip":
        return _skip(ws, f, st, args)
    raise HRError(f"unknown action {action!r}: use start, add, status or skip")


def _start(ws: Any, f: Feature, st: Dict[str, Any]) -> int:
    _require_clarifying(f, st, "starting the prototype step")
    rec = load(f)
    if rec is None or rec.get("skipped"):
        again = rec is not None
        rec = rec or blank()
        rec["skipped"] = None
        directory(f).mkdir(parents=True, exist_ok=True)
        save(f, rec)
        f.emit("prototype_started", reopened=again)
    print(_brief(ws, f))
    _print_preferences(ws, f, st)
    return _print_status(ws, f)


def _brief(ws: Any, f: Feature) -> str:
    rel = directory(f).relative_to(ws.root).as_posix()
    return (
        f"UI prototype step for {f.id}. Show the human options before asking them to describe a layout.\n"
        f"1. Write {MIN_OPTIONS} to {MAX_OPTIONS} offline HTML files into {rel}/ . Each one shows a distinct "
        "layout, width, density or visual hierarchy for the change, not a colour variation. One self-contained "
        "file each: inline CSS, no remote URL, no external script. Use the repository's own tokens and styles "
        "where they exist.\n"
        f"2. Register each: `hr clarify --ui add {rel}/<file>.html --title \"<name>\" --summary \"<one line: what "
        "this option shows>\"`. The runtime records its hash.\n"
        "3. `hr view --prototypes --open` writes the picker page. Ask the human to choose there and paste the copied "
        "block into the chat. Record it with `hr review-submit --quote \"<its first line>\"`: never retype it.\n"
        "4. From the choice and the human's notes, write into requirements.json: `prototype_ref` (the hash "
        "`hr clarify --ui status` prints) and the bounds the prototype shows as `constraints` (width range, "
        "placement, density), `invariants` and `forbidden` (regions that must be preserved), each with the same "
        "`prototype_ref`, a `target` for a constraint, and the tests that check it.\n"
        "The runtime does not start this step by itself. Run it when the request is about UI, or the human asks.")


def _print_preferences(ws: Any, f: Feature, st: Dict[str, Any]) -> None:
    """Read-only: the owner's earlier UI preferences and decisions, so the options do not repeat a rejected one."""
    from runtime import cli

    declared = list((st.get("routing") or {}).get("declared_paths") or [])
    cli._print_intent(ws, declared, [], ["preferences", "decisions"], quiet=True)


def _add(ws: Any, f: Feature, st: Dict[str, Any], args: Any) -> int:
    _require_clarifying(f, st, "registering a prototype")
    rec = load(f)
    if phase(rec) in ("none", "skipped"):
        raise GateError("the prototype step is not started: run `hr clarify --ui` first")
    if rec.get("chosen"):
        raise GateError(f"the human already chose {rec['chosen']['id']}. Options change only after they ask for "
                        "other options (a change request, or `none` on the picker page).")
    if not getattr(args, "file", None):
        raise HRError("hr clarify --ui add <file> --title \"...\" --summary \"...\"")
    title = _clean_line(args.title, "--title", 80)
    summary = _clean_line(args.summary, "--summary", MAX_SUMMARY)
    path = _resolve_file(ws, f, args.file)
    entry = _validate_file(path)
    rel = path.relative_to(f.dir.resolve()).as_posix()
    found = next((o for o in rec["options"] if o["file"] == rel), None)
    if any(o["hash"] == entry and o is not found for o in rec["options"]):
        raise HRError("another option has the same content. The options must differ.")
    if found is None and len(rec["options"]) >= MAX_OPTIONS:
        raise HRError(f"{MAX_OPTIONS} options are registered already. More than {MAX_OPTIONS} is a menu, not a "
                      "choice: replace one by changing its file and registering it again.")
    if found is None:
        found = {"id": _next_id(rec), "file": rel}
        rec["options"].append(found)
    found.update({"title": title, "summary": summary, "hash": entry, "added_at": now()})
    save(f, rec)
    f.emit("prototype_added", id=found["id"], hash=entry, file=rel)
    print(f"{found['id']} recorded: {title} | hash {short(entry)} | {rel}")
    left = MIN_OPTIONS - len(rec["options"])
    if left > 0:
        print(f"register {left} more option(s) before the human can choose")
    else:
        print("`hr view --prototypes --open` writes the picker page")
    return 0


def _resolve_file(ws: Any, f: Feature, raw: str) -> Path:
    folder = directory(f).resolve()
    for base in (Path.cwd(), ws.root, folder):
        cand = (base / raw).resolve()
        if cand.is_file():
            if cand.parent != folder:
                raise HRError(f"{raw}: a prototype lives directly in {folder.relative_to(ws.root.resolve()).as_posix()}/")
            return cand
    raise HRError(f"{raw}: no such file. Write it into {folder.relative_to(ws.root.resolve()).as_posix()}/ first")


def _validate_file(path: Path) -> str:
    if path.suffix.lower() not in (".html", ".htm"):
        raise HRError(f"{path.name}: a prototype is an .html file")
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise HRError(f"{path.name} is {size // 1024} KB; keep a prototype under {MAX_BYTES // 1024} KB")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise HRError(f"{path.name}: save it as UTF-8")
    if not text.strip():
        raise HRError(f"{path.name} is empty")
    m = REMOTE_RE.search(text)
    if m:
        line = text.count("\n", 0, m.start()) + 1
        raise HRError(f"{path.name}:{line}: a prototype opens offline. Inline this remote reference: "
                      f"{text[m.start():m.start() + 60].splitlines()[0]!r}")
    return file_hash(path)


def _skip(ws: Any, f: Feature, st: Dict[str, Any], args: Any) -> int:
    _require_clarifying(f, st, "skipping the prototype step")
    rec = load(f)
    if phase(rec) == "none":
        raise HRError("the prototype step was never started. There is nothing to skip.")
    who = human.resolve(ws, args.by, args.quote, human.entered_at(f, "clarifying"))
    if rec.get("chosen"):
        _archive_chosen(rec, who)
    rec["skipped"] = {"by": who["by"], "at": now(), **human.proof_fields(who)}
    save(f, rec)
    f.emit("prototype_skipped", actor=f"human:{who['by']}", **human.proof_fields(who))
    print(f"{f.id}: no prototype step for this feature, decided by {who['by']} via {who['via']}. "
          "If requirements.json still has `prototype_ref`, remove it with the bounds that carry it.")
    return 0


def _archive_chosen(rec: Dict[str, Any], who: Dict[str, Any]) -> None:
    c = rec["chosen"]
    rec.setdefault("rounds", []).append({
        "n": len(rec.get("rounds") or []) + 1, "outcome": "chosen", "options": _snapshot(rec), "chosen": c["id"],
        "notes": c.get("notes") or {}, "by": c.get("by"), "at": c.get("at"), "quote": c.get("quote", "")})
    rec["chosen"] = None


# ---------------------------------------------------------------- the human's choice

def _words(key: str, extra: Tuple[str, ...]) -> set:
    from runtime.i18n import VIEW

    return {VIEW[lang][key].casefold() for lang in VIEW} | set(extra)


def parse(text: str) -> Dict[str, Any]:
    """The prototype block in a message: header, choice and notes. A line that does not parse is an error, so no
    note is dropped without the human hearing of it.

        [hrs prototypes FEAT-001 set:3fa9c21b]
        choice: PROTO-002           (in Korean: 선택: PROTO-002; `none` or 없음 when none of them will do)
        - PROTO-002: make the panel narrower
        - PROTO-001: keep the header of this one
    """
    heads = list(HEADER_RE.finditer(text or ""))
    if not heads:
        raise HRError("the human's latest message has no prototype block (a first line like "
                      "`[hrs prototypes FEAT-001 set:3fa9c21b]`). Ask them to paste the copied choice into the chat.")
    if len(heads) > 1:
        raise HRError("the human's latest message holds more than one prototype block. Ask them to send one.")
    head = heads[0]
    choice: Optional[str] = None
    notes: Dict[str, List[str]] = {}
    for raw in text[head.end():].split("\n")[1:]:
        line = raw.rstrip("\r")
        if not line.strip():
            if choice is not None:
                break
            continue
        if FENCE_RE.match(line):
            break
        n = NOTE_RE.match(line)
        if n:
            body = n.group(2).strip()[:MAX_NOTE]
            if not body:
                raise HRError(f"the note on {n.group(1).upper()} has no text")
            notes.setdefault(n.group(1).upper(), []).append(body)
            continue
        c = LINE_RE.match(line)
        if c and c.group(1).casefold() in _words("choice_key", ("choice",)):
            if choice is not None:
                raise HRError("the prototype block has more than one choice line")
            word = c.group(2).strip()
            if word.casefold() in _words("word_none", ("none",)):
                choice = "none"
            elif ID_RE.match(word.upper()):
                choice = word.upper()
            else:
                raise HRError(f"the choice `{word}` is not a prototype id (PROTO-001) or `none`")
            continue
        raise HRError(f"cannot read this line of the prototype block: {line.strip()[:80]!r}")
    if choice is None:
        raise HRError("the prototype block has no choice line (`choice: PROTO-002`, or `choice: none`)")
    return {"feature": head.group(1), "set": head.group(2), "choice": choice, "notes": notes,
            "header": head.group(0).strip()}


def submit(ws: Any, args: Any, f: Feature, st: Dict[str, Any]) -> int:
    """Record the block the human pasted: called by `hr review-submit` while the feature is clarifying and a
    prototype step is open."""
    if args.quote is None:
        raise GateError("review-submit takes the choice from the human's chat message. Pass --quote with the first "
                        "line of the block, as the human pasted it.")
    rec = load(f) or blank()
    who = human.resolve(ws, args.by, args.quote, human.entered_at(f, "clarifying"))
    block = parse((human.latest(ws) or {}).get("text", ""))
    try:
        named = ws.resolve(block["feature"])
    except HRError:
        named = None
    if named is None or named.id != f.id:
        raise GateError(f"the block is for {block['feature']}, not {f.id}.")
    current = options_hash(rec)
    if not (block["set"] == current or (len(block["set"]) >= 6 and current.startswith(block["set"]))):
        raise GateError(f"the choice is for the options {block['set']}, and they are now {current}. Nothing is "
                        "recorded. Ask the human to open a fresh page (`hr view --prototypes --open`).")
    if len(rec["options"]) < MIN_OPTIONS:
        raise GateError(f"fewer than {MIN_OPTIONS} options are registered. Nothing is recorded.")
    known = {o["id"]: o for o in rec["options"]}
    unknown = [i for i in block["notes"] if i not in known]
    if unknown or (block["choice"] != "none" and block["choice"] not in known):
        raise GateError("the block names an option that is not on the page: "
                        + ", ".join(unknown or [block["choice"]]))
    if block["choice"] == "none" and not block["notes"]:
        raise GateError("`choice: none` needs at least one note on an option: what to change, so the next options "
                        "differ in the right way.")
    if rec.get("chosen"):
        _archive_chosen(rec, who)
    rec["skipped"] = None
    proof = human.proof_fields(who)
    if block["choice"] == "none":
        rec.setdefault("rounds", []).append({
            "n": len(rec.get("rounds") or []) + 1, "outcome": "none", "options": _snapshot(rec),
            "notes": block["notes"], "by": who["by"], "at": now(), "quote": proof.get("quote", "")})
        rec["options"] = []
        save(f, rec)
        f.emit("prototype_rejected", actor=f"human:{who['by']}", notes=block["notes"], **proof)
        print(f"none of the options fit | {sum(len(v) for v in block['notes'].values())} note(s) recorded")
        print("write 2 to 3 new options that answer the notes, register them (`hr clarify --ui add`), and ask "
              "the human to choose again")
        return 0
    pick = known[block["choice"]]
    rec["chosen"] = {"id": pick["id"], "hash": pick["hash"], "title": pick.get("title", ""),
                     "summary": pick.get("summary", ""), "file": pick["file"], "by": who["by"], "at": now(),
                     "via": who["via"], **{k: v for k, v in proof.items() if k != "via"}, "notes": block["notes"]}
    save(f, rec)
    f.emit("prototype_chosen", actor=f"human:{who['by']}", id=pick["id"], hash=pick["hash"],
           notes=block["notes"], **proof)
    print(f"{pick['id']} chosen by {who['by']} via {who['via']} | hash {short(pick['hash'])}")
    _print_next(f, rec)
    return 0


def _print_next(f: Feature, rec: Dict[str, Any]) -> None:
    from runtime.intent import short_id

    c = rec["chosen"]
    print(f"next, in requirements.json: \"prototype_ref\": \"{c['hash']}\", and the layout and style bounds of "
          f"{c['id']} as `constraints`, `invariants` and `forbidden` items with the same `prototype_ref`.")
    for pid, lines in (c.get("notes") or {}).items():
        for line in lines:
            print(f"  the human's note on {pid}: {line}")
    rejected = [o["title"] for o in rec["options"] if o["id"] != c["id"] and o.get("title")]
    clean = lambda s: re.sub(r"[,\"\\]", " ", s).strip()
    print("The owner can keep this as a lasting preference. It is not recorded here: the owner decides it in chat, "
          "and you run `hr intent promote preferences --text \"" + clean(f"{c.get('title', '')}: {c.get('summary', '')}")
          + "\" --concept ui --rejected \"" + ", ".join(clean(x) for x in rejected) + f"\" --from {short_id(f.id)} "
          "--quote \"<their words>\"`.")


# ---------------------------------------------------------------- status and checks

def _print_status(ws: Any, f: Feature) -> int:
    rec = load(f)
    ph = phase(rec)
    if ph == "none":
        print(f"{f.id}: no prototype step. `hr clarify --ui` starts one for a UI change.")
        return 0
    print(f"{f.id}: prototype step {ph}")
    for o in rec.get("options") or []:
        mark = " <- chosen" if (rec.get("chosen") or {}).get("id") == o["id"] else ""
        print(f"  {o['id']} {o.get('title', '')} | {short(o['hash'])} | {file_state(f, o)} | {o.get('summary', '')}{mark}")
    if ph == "open":
        n = len(rec.get("options") or [])
        print(f"  {n} option(s) registered; the human needs {MIN_OPTIONS} to {MAX_OPTIONS}."
              + (" `hr view --prototypes --open` writes the picker page." if n >= MIN_OPTIONS else ""))
    if ph == "chosen":
        c = rec["chosen"]
        print(f"  chosen by {c.get('by')} via {c.get('via')}: {c['id']}, prototype_ref {c['hash']}")
        for pid, lines in (c.get("notes") or {}).items():
            for line in lines:
                print(f"  note on {pid}: {line}")
        items = bound_entries(f, c["hash"])
        print("  bounds taken from it: " + (", ".join(x["id"] for x in items) or "none yet (write them into "
                                              "requirements.json with `prototype_ref`)"))
    if ph == "skipped":
        print(f"  skipped by {rec['skipped'].get('by')}")
    for p in plan_problems(f)[0]:
        print(f"  x {p}")
    return 0


def plan_problems(feature: Feature) -> Tuple[List[str], List[str]]:
    """Hard failures and warnings for plan-check. What the human chose must be what requirements.json says they
    chose, and the bounds taken from it must be written down."""
    hard: List[str] = []
    warn: List[str] = []
    rec = load(feature)
    req = feature.requirements()
    ref = str(req.get("prototype_ref") or "").strip()
    items = bound_entries(feature)
    ph = phase(rec)
    if ph == "none":
        if ref or items:
            hard.append("requirements.json names a `prototype_ref`, but no prototype step was run. The human's "
                        "choice is recorded by `hr clarify --ui` and `hr review-submit`; it cannot be written by hand")
        return hard, warn
    if ph == "open":
        hard.append(OPEN_TEXT)
        return hard, warn
    if ph == "skipped":
        if ref or items:
            hard.append("the human skipped the prototype step, but requirements.json still has `prototype_ref` or "
                        "bounds that carry one. Remove them")
        return hard, warn
    c = rec["chosen"]
    if not ref_matches(ref, c["hash"]):
        hard.append(f"requirements.json `prototype_ref` must be the hash of the prototype the human chose "
                    f"({c['id']}, `{c['hash']}`)" + (f", not `{ref}`" if ref else ""))
    stray = [x["id"] for x in items if not ref_matches(x.get("prototype_ref"), c["hash"])]
    if stray:
        hard.append("these items carry a `prototype_ref` that is not the chosen prototype's: " + ", ".join(stray))
    if not any(ref_matches(x.get("prototype_ref"), c["hash"]) for x in items):
        hard.append(f"the human chose {c['id']}, but no constraint, invariant or forbidden item carries its "
                    "`prototype_ref`. Write down what it shows: the width range, the placement, the density, the "
                    "regions that must be preserved")
    state = file_state(feature, c)
    if state == "changed":
        hard.append(f"{c['id']}: the prototype file changed after the human chose it. Restore it, or have the "
                    "human choose again")
    elif state == "missing":
        warn.append(f"{c['id']}: the prototype file is not here (it is git-ignored). The hash is recorded, so the "
                    "choice stands")
    return hard, warn


def transition_problems(feature: Feature, st: Dict[str, Any], target: str) -> List[str]:
    """Moving on from clarifying: a step that was started ends with the human's choice or their skip."""
    if target == "planning":
        return [f"[prototype] {OPEN_TEXT}"] if phase(load(feature)) == "open" else []
    if target == "executing" and st.get("mode") not in ("L2", "L3"):
        # at L2 and L3 the plan check that the transition already runs holds all of this
        return [f"[prototype] {p}" for p in plan_problems(feature)[0]]
    return []


def active(feature: Feature) -> bool:
    """A choice can be pasted: the step is started and has options."""
    rec = load(feature)
    return phase(rec) in ("open", "chosen") and len((rec or {}).get("options") or []) >= MIN_OPTIONS


def status_data(feature: Feature) -> Optional[Dict[str, Any]]:
    rec = load(feature)
    if rec is None:
        return None
    c = rec.get("chosen") or {}
    return {"phase": phase(rec), "options": len(rec.get("options") or []), "chosen": c.get("id"),
            "hash": short(c.get("hash")) or None}


def next_decision(feature: Feature, lang: str) -> Optional[str]:
    from runtime.i18n import t

    rec = load(feature)
    if phase(rec) == "open" and len(rec.get("options") or []) >= MIN_OPTIONS:
        return t(lang, "decide_prototype")
    return None


# ---------------------------------------------------------------- what the human reads

def block(feature: Feature, lang: str) -> str:
    """The `prototype` block of overview.md. Empty when there was no prototype step. Red pill never plants into
    it: nothing here is a row the agent could have got wrong without the human's choice behind it."""
    from runtime.docs import _cell
    from runtime.i18n import t

    rec = load(feature)
    ph = phase(rec)
    if ph == "none":
        return ""
    if ph == "skipped":
        return t(lang, "proto_skipped", by=_cell(rec["skipped"].get("by")))
    c = rec.get("chosen") or {}
    head = [t(lang, k) for k in ("proto_col_id", "proto_col_option", "proto_col_shows", "proto_col_hash", "proto_col_status")]
    rows = []
    for o in rec.get("options") or []:
        status = t(lang, "proto_chosen") if o["id"] == c.get("id") else ""
        if o["id"] == c.get("id") and file_state(feature, o) == "changed":
            status += " - " + t(lang, "proto_changed")
        rows.append(f"| {o['id']} | {_cell(o.get('title'))} | {_cell(o.get('summary'))} | `{short(o['hash'])}` | {status} |")
    out = ["| " + " | ".join(head) + " |", "|---|---|---|---|---|"] + rows if rows else []
    if not c:
        return "\n".join(out + [""] * bool(out) + [t(lang, "proto_open")])
    out.append("")
    out.append(t(lang, "proto_chosen_line", id=c["id"], by=_cell(c.get("by")), via=_cell(c.get("via")),
                 at=str(c.get("at") or "")[:10]))
    for pid, lines in (c.get("notes") or {}).items():
        out.append("- " + t(lang, "proto_note", id=pid, text=_cell(" / ".join(lines))))
    items = bound_entries(feature, c["hash"])
    out.append(t(lang, "proto_bounds", ids=", ".join(x["id"] for x in items)) if items else t(lang, "proto_no_bounds"))
    return "\n".join(out)


def page_model(feature: Feature) -> Optional[Dict[str, Any]]:
    """What the review page shows about the choice, or None when the human chose nothing."""
    rec = load(feature)
    c = (rec or {}).get("chosen")
    if not c:
        return None
    notes = [f"{pid}: {line}" for pid, lines in (c.get("notes") or {}).items() for line in lines]
    others = [o for o in rec.get("options") or [] if o["id"] != c["id"]]
    opt = next((o for o in rec["options"] if o["id"] == c["id"]), {})
    return {"id": c["id"], "title": c.get("title") or "", "summary": c.get("summary") or "", "hash": short(c["hash"]),
            "by": c.get("by"), "notes": notes, "others": [o.get("title") or o["id"] for o in others],
            "changed": file_state(feature, opt) == "changed" if opt else False,
            "bounds": [x["id"] for x in bound_entries(feature, c["hash"])]}


def digest_texts(feature: Feature) -> Dict[str, str]:
    """The chosen prototype as a row of the plan for review rounds: its id and what a comment would be about."""
    rec = load(feature)
    c = (rec or {}).get("chosen")
    return {c["id"]: f"{c.get('title', '')}: {c.get('summary', '')} ({short(c['hash'])})"} if c else {}


# ---------------------------------------------------------------- the tester's reference

def tester_reference(feature: Feature, test_id: str) -> Optional[Dict[str, Any]]:
    """The chosen prototype and the bounds from it that this test checks, for the tester's brief. A test that no
    such bound names gets nothing."""
    rec = load(feature)
    c = (rec or {}).get("chosen")
    if not c:
        return None
    mine = [x for x in bound_entries(feature, c["hash"]) if test_id in (x.get("tests") or [])]
    if not mine:
        return None
    opt = next((o for o in rec["options"] if o["id"] == c["id"]), {})
    state = file_state(feature, opt) if opt else "missing"
    return {"id": c["id"], "title": c.get("title", ""), "summary": c.get("summary", ""), "hash": c["hash"],
            "file": c.get("file") if state == "ok" else None, "file_state": state,
            "notes": [f"{pid}: {line}" for pid, lines in (c.get("notes") or {}).items() for line in lines],
            "bounds": [{"id": x["id"], "kind": x["kind"], "text": x.get("text", ""), "target": x.get("target")}
                       for x in mine]}


def tester_text(ref: Dict[str, Any], root: Any) -> str:
    where = (f"Open {ref['file']} in a browser to see it (relative to {root})." if ref["file"] else
             f"Its file is not on this machine ({ref['file_state']}); work from the summary and the bounds.")
    lines = [
        "",
        f"UI reference. Before the design was approved the human chose a prototype: {ref['id']} \"{ref['title']}\" "
        f"({ref['summary']}), hash {ref['hash'][:HASH_LEN]}. {where}",
    ]
    lines += [f"  the human's note on {n}" for n in ref["notes"]]
    lines.append("Bounds taken from it that this test checks:")
    for b in ref["bounds"]:
        lines.append(f"  {b['id']} ({b['kind']}): {b['text']}" + (f" | target: {b['target']}" if b.get("target") else ""))
    lines.append("The pass criteria above stay the judge of each step: the prototype never softens one. Where the "
                 "running product departs from the prototype or from a bound above in a way no step covers, report "
                 "it as a finding with `observed` and an evidence file. If a step's criterion and the prototype "
                 "disagree, judge by the criterion and say so in `observed`.")
    return "\n".join(lines)
