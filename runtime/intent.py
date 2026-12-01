"""Repository-wide intent memory: what the owner decided that outlives a feature.

`.human-rights/intent/` holds four YAML files and a seal. Each file is a mapping of entry id to entry, with an
`archived:` section at the end for entries that no longer apply. The files are the owner's: the agent reads them
(`hr intent relevant`) and never writes them. Every change is a human decision (`hr intent promote|remove|accept`)
that records a hash of the parsed files in `intent.seal`, the same pattern as `floor.seal`.

Entry fields (a list is written inline, `["a", "b"]`; the file is read by the same small parser as `floor.yaml`):

    text        required. What holds, was decided, was preferred, or may be decided without asking.
    paths       globs the entry applies to (`src/auth/**`). With `concepts`, what `hr intent relevant` matches.
    concepts    tags (`session`, `error handling`) matched as whole words against what a change is about.
    provenance  where it came from: `FEAT-003 / DEC-002`, `FEAT-003`, or `owner`.
    quote       the human's words when it was recorded in chat.
    by, at      who recorded it and when.
    checks      invariants only: the tests that guard it (`tests/test_auth.py::test_expiry`).
    rejected    preferences only: the alternatives the human turned down.

An entry with neither `paths` nor `concepts` applies everywhere. An archived entry also holds `archived_at`,
`archived_by`, `archived_quote`, and either `superseded_by` (the id that replaced it) or `removed: true`.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import (GateError, HRError, canonical, git, now, path_matches, sha256_bytes, write_text_atomic)
from runtime.state.store import Workspace

DIRNAME = "intent"
SEAL = "intent.seal"
ACCEPT = ("The owner checks the files and runs `hr intent accept` (a human decision: `--quote` in chat, or `--by` at "
          "a terminal)")

# kind -> (id prefix, fields only this kind has, what the file holds)
KINDS: Dict[str, Tuple[str, Tuple[str, ...], str]] = {
    "invariants": ("INV", ("checks",), "System invariants that persist across features."),
    "decisions": ("CD", (), "Architectural and policy decisions that apply across features."),
    "preferences": ("PREF", ("rejected",), "Choices the owner made, and the alternatives they turned down."),
    "delegation": ("DLG", (), "Areas where the owner lets the agent decide without asking."),
}
LIST_FIELDS = ("paths", "concepts", "checks", "rejected")
COMMON_FIELDS = ("text", "paths", "concepts", "provenance", "quote", "by", "at")
ORDER = ("text", "paths", "concepts", "checks", "rejected", "provenance", "quote", "by", "at")
ARCHIVE_FIELDS = ("superseded_by", "removed", "archived_at", "archived_by", "archived_quote")
PROVENANCE = re.compile(r"^(?:(?:FEAT|GRP)-\d+(?:\s*/\s*DEC-\d+)?|owner)$")

Entry = Dict[str, Any]
Store = Dict[str, Dict[str, Dict[str, Entry]]]


def directory(ws: Workspace):
    return ws.wf / DIRNAME


def file_path(ws: Workspace, kind: str):
    return directory(ws) / f"{kind}.yaml"


def seal_path(ws: Workspace):
    return directory(ws) / SEAL


def check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise HRError(f"{kind!r} is not a kind of intent: use one of {', '.join(KINDS)}")
    return kind


def clean(text: str) -> str:
    """One line, with the characters the small YAML reader does not unescape replaced."""
    return re.sub(r"\s+", " ", (text or "").replace('"', "'").replace("\\", "/")).strip()


def clean_item(text: str, what: str) -> str:
    item = clean(text)
    if not item or "," in item:
        raise HRError(f"{what} {text!r}: give a plain value (no commas; separate several values with commas)")
    return item


def split_list(raw: Optional[str], what: str) -> List[str]:
    return [clean_item(x, what) for x in (raw or "").split(",") if x.strip()]


def short_id(feature_id: Optional[str]) -> str:
    """`FEAT-001-login` -> `FEAT-001`."""
    m = re.match(r"(?:FEAT|GRP)-\d+", feature_id or "")
    return m.group(0) if m else (feature_id or "")


def check_provenance(raw: str) -> str:
    raw = (raw or "").strip()
    if not PROVENANCE.match(raw):
        raise HRError(f"--from {raw!r}: use FEAT-NNN, FEAT-NNN/DEC-NNN, or owner")
    return re.sub(r"\s*/\s*", " / ", raw)


def _parse(p, text: str) -> Dict[str, Any]:
    try:
        import yaml

        data = yaml.safe_load(text) or {}
    except ImportError:
        from runtime.config import parse_simple_yaml

        data = parse_simple_yaml(text)
    except Exception as exc:
        raise HRError(f"{p}: not valid YAML ({exc})")
    if not isinstance(data, dict):
        raise HRError(f"{p}: expected a mapping of entry id to entry")
    return data


def _entry(p, kind: str, eid: str, raw: Any, archived: bool) -> Entry:
    allowed = set(COMMON_FIELDS) | set(KINDS[kind][1]) | (set(ARCHIVE_FIELDS) if archived else set())
    if raw in (None, {}):
        raw = {}
    if not isinstance(raw, dict):
        raise HRError(f"{p}: {eid}: expected fields (text, paths, ...)")
    out: Entry = {}
    for key, value in raw.items():
        if key not in allowed:
            raise HRError(f"{p}: {eid}: unknown field {key!r} (allowed: {', '.join(sorted(allowed))})")
        if key in LIST_FIELDS:
            if value in (None, {}):
                value = []
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                raise HRError(f"{p}: {eid}: {key} must be a list of strings")
        elif key == "removed":
            if not isinstance(value, bool):
                raise HRError(f"{p}: {eid}: removed must be true or false")
        elif not isinstance(value, str):
            raise HRError(f"{p}: {eid}: {key} must be text")
        out[key] = value
    if not str(out.get("text") or "").strip():
        raise HRError(f"{p}: {eid}: text is required")
    return out


def load_kind(ws: Workspace, kind: str) -> Dict[str, Dict[str, Entry]]:
    check_kind(kind)
    p = file_path(ws, kind)
    result: Dict[str, Dict[str, Entry]] = {"active": {}, "archived": {}}
    if not p.exists():
        return result
    data = _parse(p, p.read_text(encoding="utf-8"))
    idre = re.compile(rf"^{KINDS[kind][0]}-\d+$")
    for key, raw in data.items():
        if key == "archived":
            if raw in (None, {}):
                continue
            if not isinstance(raw, dict):
                raise HRError(f"{p}: archived: expected a mapping of entry id to entry")
            for eid, body in raw.items():
                if not isinstance(eid, str) or not idre.match(eid):
                    raise HRError(f"{p}: archived: {eid!r} is not an id like {KINDS[kind][0]}-001")
                result["archived"][eid] = _entry(p, kind, eid, body, True)
        elif isinstance(key, str) and idre.match(key):
            result["active"][key] = _entry(p, kind, key, raw, False)
        else:
            raise HRError(f"{p}: {key!r} is not an id like {KINDS[kind][0]}-001 (superseded entries go under `archived:`)")
    dup = set(result["active"]) & set(result["archived"])
    if dup:
        raise HRError(f"{p}: {', '.join(sorted(dup))} is both active and archived")
    return result


def load(ws: Workspace) -> Store:
    return {kind: load_kind(ws, kind) for kind in KINDS}


def _order(eid: str) -> Tuple[str, int]:
    prefix, _, num = eid.rpartition("-")
    return prefix, int(num) if num.isdigit() else 0


def _lines(eid: str, entry: Entry, indent: str, kind: str) -> List[str]:
    keys = [k for k in (*ORDER, *ARCHIVE_FIELDS) if k in entry]
    out = [f"{indent}{eid}:"]
    for key in keys:
        value = entry[key]
        if key in LIST_FIELDS:
            rendered = "[" + ", ".join(f'"{clean(x)}"' for x in value) + "]"
        elif key == "removed":
            rendered = "true" if value else "false"
        else:
            rendered = f'"{clean(value)}"'
        out.append(f"{indent}  {key}: {rendered}")
    return out


def render(kind: str, data: Dict[str, Dict[str, Entry]]) -> str:
    head = (f"# {KINDS[kind][2]}\n"
            "# Changed only by the owner (by hand, then `hr intent accept`, or `hr intent promote|remove --quote`).\n"
            "# Superseded and removed entries are kept in the archived section at the end.\n")
    lines: List[str] = []
    for eid in sorted(data["active"], key=_order):
        lines += _lines(eid, data["active"][eid], "", kind)
    if data["archived"]:
        lines.append("archived:")
        for eid in sorted(data["archived"], key=_order):
            lines += _lines(eid, data["archived"][eid], "  ", kind)
    return head + "\n".join(lines) + ("\n" if lines else "")


def save_kind(ws: Workspace, kind: str, data: Dict[str, Dict[str, Entry]]) -> None:
    write_text_atomic(file_path(ws, kind), render(kind, data))


def kind_hash(data: Dict[str, Dict[str, Entry]]) -> str:
    return sha256_bytes(canonical(data))


def hashes(store: Store) -> Dict[str, str]:
    return {kind: kind_hash(store[kind]) for kind in KINDS}


def has_entries(store: Store) -> bool:
    return any(store[k]["active"] or store[k]["archived"] for k in KINDS)


def read_seal(ws: Workspace) -> Optional[Dict[str, Any]]:
    p = seal_path(ws)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def seal_sha(ws: Workspace) -> Optional[str]:
    return (read_seal(ws) or {}).get("intent_sha256")


def seal(ws: Workspace, store: Store, who: Dict[str, Any]) -> Dict[str, Any]:
    files = hashes(store)
    record = {"intent_sha256": sha256_bytes(canonical(files)), "files": files, "at": now(),
              **{k: who[k] for k in ("by", "via", "quote", "prompt_sha256") if k in who}}
    write_text_atomic(seal_path(ws), json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    return record


def _in_history(ws: Workspace) -> bool:
    rel = seal_path(ws).relative_to(ws.root).as_posix()
    return bool(git(ws.root, "log", "-1", "--format=%H", "--", rel))


def problem(ws: Workspace, st: Optional[Dict[str, Any]] = None, history: bool = False) -> Optional[str]:
    store = load(ws)
    sealed = read_seal(ws)
    if sealed is None:
        if has_entries(store):
            return f"[intent] {DIRNAME}/ holds entries that no owner decision recorded. {ACCEPT}"
        known = bool(((st or {}).get("routing") or {}).get("intent_seal")) or (history and _in_history(ws))
        if known:
            return (f"[intent] the intent files and their record ({SEAL}) are gone, and there was an intent store "
                    f"before. {ACCEPT}, or restores the files")
        return None
    now_hashes = hashes(store)
    if sealed.get("intent_sha256") != sha256_bytes(canonical(now_hashes)):
        was = sealed.get("files") if isinstance(sealed.get("files"), dict) else {}
        changed = [f"{k}.yaml" for k in KINDS if was.get(k) != now_hashes[k]] or [f"{k}.yaml" for k in KINDS]
        since = f" by {sealed['by']} at {sealed['at']}" if sealed.get("by") and sealed.get("at") else ""
        return (f"[intent] {', '.join(changed)} is not what the owner last decided{since}. Nothing recorded this "
                f"change. {ACCEPT}")
    return None


def next_id(store: Store, kind: str) -> str:
    used = [_order(e)[1] for e in (*store[kind]["active"], *store[kind]["archived"])]
    return f"{KINDS[kind][0]}-{max(used, default=0) + 1:03d}"


def _stamp(who: Dict[str, Any]) -> Entry:
    out: Entry = {"by": clean(who["by"]), "at": now()}
    if who.get("quote"):
        out["quote"] = clean(who["quote"])
    return out


def _archive(store: Store, kind: str, eid: str, who: Dict[str, Any], **how: Any) -> None:
    entry = store[kind]["active"].pop(eid)
    entry.update(how)
    entry["archived_at"] = now()
    entry["archived_by"] = clean(who["by"])
    if who.get("quote"):
        entry["archived_quote"] = clean(who["quote"])
    store[kind]["archived"][eid] = entry


def promote(ws: Workspace, store: Store, kind: str, fields: Entry, who: Dict[str, Any],
            supersedes: Optional[str] = None) -> str:
    """Add an entry and write the file. The caller seals. A superseded entry moves to `archived:`."""
    check_kind(kind)
    if supersedes and supersedes not in store[kind]["active"]:
        raise HRError(f"{supersedes!r} is not an active {kind} entry (`hr intent list {kind}` lists them)")
    eid = next_id(store, kind)
    entry = {k: v for k, v in fields.items() if v not in (None, "", [])}
    entry.update(_stamp(who))
    for key in LIST_FIELDS:
        if key in KINDS[kind][1] or key in ("paths", "concepts"):
            entry.setdefault(key, [])
    store[kind]["active"][eid] = entry
    if supersedes:
        _archive(store, kind, supersedes, who, superseded_by=eid)
    save_kind(ws, kind, store[kind])
    return eid


def remove(ws: Workspace, store: Store, eid: str, who: Dict[str, Any]) -> str:
    """Move an entry to `archived:` (nothing is deleted). Returns its kind. The caller seals."""
    for kind in KINDS:
        if eid in store[kind]["active"]:
            _archive(store, kind, eid, who, removed=True)
            save_kind(ws, kind, store[kind])
            return kind
    raise HRError(f"{eid!r} is not an active entry (`hr intent list` lists them)")


def _words(phrase: str, tag: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(tag.casefold())}(?!\w)", phrase.casefold()))


def matches(entry: Entry, paths: List[str], concepts: List[str]) -> Optional[str]:
    """Why an entry applies to this work, or None."""
    if not entry.get("paths") and not entry.get("concepts"):
        return "applies everywhere"
    for pattern in entry.get("paths") or []:
        hit = next((p for p in paths if path_matches(p, [pattern]) or path_matches(p.rstrip("/") + "/", [pattern])), None)
        if hit:
            return f"path {hit}"
    for tag in entry.get("concepts") or []:
        hit = next((c for c in concepts if c.casefold() == tag.casefold() or _words(c, tag)), None)
        if hit:
            return f"concept {tag}"
    return None


def mentions(entry: Entry, text: str) -> Optional[str]:
    """Why a piece of prose is about what an entry covers, or None: it holds one of the entry's concept tags as a whole
    word, or a word that looks like a path (it has a `/` or a `.`) that one of the entry's globs covers. An entry
    with neither `paths` nor `concepts` is about nothing in particular, so it is not found this way."""
    for tag in entry.get("concepts") or []:
        if _words(text, tag):
            return f"concept {tag}"
    tokens = [x.strip(".,;:()[]'\"`") for x in re.findall(r"[\w./*\-]+", text or "")]
    for pattern in entry.get("paths") or []:
        for token in tokens:
            if ("/" in token or "." in token.strip(".")) and (path_matches(token, [pattern])
                                                              or path_matches(token.rstrip("/") + "/", [pattern])):
                return f"path {token}"
    return None


def relevant(store: Store, paths: List[str], concepts: List[str], kinds: Optional[List[str]] = None,
             everything: bool = False) -> List[Dict[str, Any]]:
    """Active entries that apply to the paths or concepts, in kind and id order."""
    out = []
    for kind in kinds or list(KINDS):
        for eid in sorted(store[kind]["active"], key=_order):
            entry = store[kind]["active"][eid]
            why = "listed" if everything else matches(entry, paths, concepts)
            if why:
                out.append({"kind": kind, "id": eid, "why": why, **entry})
    return out


def promotable(store: Store, requirements: Dict[str, Any], feature_id: str) -> List[Dict[str, Any]]:
    """Decisions a human made in this feature that no entry cites yet."""
    cited = {e.get("provenance") for k in KINDS for part in store[k].values() for e in part.values()}
    out = []
    for d in requirements.get("decisions") or []:
        if d.get("decided_by") not in ("user", "group") or not d.get("id"):
            continue
        ref = f"{short_id(feature_id)} / {d['id']}"
        if ref not in cited:
            out.append({"ref": ref, "id": d["id"], "question": d.get("question") or "", "answer": d.get("answer") or "",
                        "decided_by": d.get("decided_by")})
    return out


def refuse_if_changed(ws: Workspace, st: Optional[Dict[str, Any]] = None) -> None:
    tampered = problem(ws, st, history=True)
    if tampered:
        raise GateError(tampered)
