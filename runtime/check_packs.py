"""Domain verification check packs (issue 46).

A routing flag raises the mode and locks the gates, but it does not say what to verify. A check pack is a short
Markdown list of the failure modes of one domain. The packs of a feature are the ones its flags name, plus the ones
whose path globs in `config.yaml` match a declared or changed path (`check_packs.<name>_paths`, as `ui_paths` for the
`ui` pack).

* Shipped packs: `skills/human-rights/check-packs/<name>.md`, one per built-in flag and `ui`.
* The repository adds or replaces a pack with `.human-rights/check-packs/<name>.md`. A file of the same name replaces
  the shipped pack whole. A new name needs a `check_packs.<name>_paths` entry to be triggered.
* Briefs of the oracle author, the tester and the plan reviewer list the active packs at every mode.
* At L3 plan-check refuses an item that has neither a test naming it (`check_items` on the test) nor an N/A reason
  (`check_na` at the top of `test-plan.json`). At L2 and below the packs are guidance only.

Item lines look like `- AUTH-1 Cross-user access: ...`. A continuation line is indented.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import HRError, path_matches
from runtime.state.store import Feature, Workspace

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SHIPPED = PLUGIN_ROOT / "skills" / "human-rights" / "check-packs"
DIRNAME = "check-packs"
STRICT_MODES = ("L3",)
NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
ITEM_RE = re.compile(r"^[-*]\s+([A-Z][A-Z0-9]*-\d+)\s+(\S.*)$")
PATHS_SUFFIX = "_paths"


def repo_dir(ws: Workspace) -> Path:
    return ws.wf / DIRNAME


def parse(text: str, where: str) -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    for line in text.splitlines():
        m = ITEM_RE.match(line)
        if m:
            items.append({"id": m.group(1), "text": m.group(2).strip()})
        elif items and line.startswith((" ", "\t")) and line.strip():
            items[-1]["text"] += " " + line.strip()
    if not items:
        raise HRError(f"{where}: no items. An item line looks like `- AUTH-1 Cross-user access: ...`. An empty pack "
                      "would silently check nothing: delete the file to use the shipped pack")
    seen: set = set()
    for x in items:
        if x["id"] in seen:
            raise HRError(f"{where}: item {x['id']} appears twice")
        seen.add(x["id"])
    return items


def load(ws: Workspace, name: str) -> Optional[Dict[str, Any]]:
    """The pack called `name`: the repository's file if there is one, else the shipped one, else None."""
    if not NAME_RE.match(name):
        raise HRError(f"check pack name {name!r}: lower-case letters, digits and `_`")
    for source, base in (("repo", repo_dir(ws)), ("shipped", SHIPPED)):
        p = base / f"{name}.md"
        if p.is_file():
            shown = p.relative_to(ws.root).as_posix() if source == "repo" else f"check-packs/{name}.md (shipped)"
            return {"name": name, "source": source, "file": shown, "items": parse(p.read_text(encoding="utf-8"), shown)}
    return None


def path_triggers(ws: Workspace) -> Dict[str, List[str]]:
    """pack name -> globs, from `check_packs.<name>_paths` in config.yaml."""
    out: Dict[str, List[str]] = {}
    section = ws.config().get("check_packs") or {}
    if not isinstance(section, dict):
        raise HRError("config.yaml: `check_packs` must be a mapping such as `ui_paths: [\"src/ui/**\"]`")
    for key, globs in section.items():
        if not str(key).endswith(PATHS_SUFFIX):
            continue
        globs = [globs] if isinstance(globs, str) else globs
        if globs is None or globs == []:
            continue
        if not isinstance(globs, list) or not all(isinstance(g, str) and g.strip() for g in globs):
            raise HRError(f"config.yaml: check_packs.{key} must be a list of path globs")
        out[str(key)[:-len(PATHS_SUFFIX)]] = [g.strip() for g in globs]
    return out


def active(feature: Feature) -> List[Dict[str, Any]]:
    """The packs that apply to the feature, each with its items and why it applies. Empty before `hr classify`."""
    from runtime.routing import floor
    from runtime.routing.router import ALL_FLAGS

    st = feature.state()
    routing = st.get("routing") or {}
    if st.get("kind") == "group" or not routing:
        return []
    ws = feature.ws
    flags = [f for f in ALL_FLAGS if f in (routing.get("flags") or [])]
    triggers = path_triggers(ws)
    matched: Dict[str, List[str]] = {}
    if triggers:
        touched = floor.touched(ws, st, list(routing.get("declared_paths") or []))
        for name, globs in triggers.items():
            hit = [p for p in touched if path_matches(p, globs) or path_matches(p.rstrip("/") + "/", globs)]
            if hit:
                matched[name] = hit
    out: List[Dict[str, Any]] = []
    for name in flags + sorted(n for n in matched if n not in flags):
        pack = load(ws, name)
        if pack is None:
            raise HRError(f"check pack `{name}` is triggered but there is no file for it: write "
                          f".human-rights/{DIRNAME}/{name}.md")
        why = []
        if name in flags:
            why.append(f"flag `{name}`")
        if name in matched:
            shown = ", ".join(matched[name][:3]) + (", ..." if len(matched[name]) > 3 else "")
            why.append(f"paths: {shown}")
        out.append({**pack, "why": "; ".join(why)})
    return out


def item_ids(packs: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    return {x["id"]: {**x, "pack": p["name"]} for p in packs for x in p["items"]}


# ---- answers in test-plan.json ----------------------------------------------------------------------------------

def _named(t: Dict[str, Any]) -> Optional[List[str]]:
    v = t.get("check_items")
    return v if isinstance(v, list) and all(isinstance(x, str) for x in v) else None


def answers(plan: Dict[str, Any]) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    """item id -> the tests that name it (a static check does not count), and item id -> N/A reason."""
    by_test: Dict[str, List[str]] = {}
    for t in plan.get("tests", []):
        if t.get("type") == "static":
            continue
        for x in _named(t) or []:
            by_test.setdefault(x, []).append(str(t.get("id")))
    na: Dict[str, str] = {}
    for e in plan.get("check_na") if isinstance(plan.get("check_na"), list) else []:
        if isinstance(e, dict) and isinstance(e.get("item"), str) and str(e.get("reason") or "").strip():
            na[e["item"]] = str(e["reason"]).strip()
    return by_test, na


def status(feature: Feature) -> List[Dict[str, Any]]:
    """Every active item with how the plan answers it: `test`, `na` or `open`."""
    packs = active(feature)
    by_test, na = answers(feature.test_plan())
    rows = []
    for p in packs:
        for x in p["items"]:
            how = "test" if x["id"] in by_test else ("na" if x["id"] in na else "open")
            rows.append({"pack": p["name"], "id": x["id"], "text": x["text"], "answer": how,
                         "tests": by_test.get(x["id"], []), "reason": na.get(x["id"])})
    return rows


def plan_problems(feature: Feature) -> Tuple[List[str], List[str]]:
    """Hard failures for plan-check. Only at L3, and only for the items of active packs."""
    st = feature.state()
    if st.get("mode") not in STRICT_MODES or st.get("kind") == "group":
        return [], []
    try:
        packs = active(feature)
    except HRError as exc:
        return [f"check packs: {exc}"], []
    if not packs:
        return [], []
    plan = feature.test_plan()
    ids = item_ids(packs)
    hard: List[str] = []
    seen: Dict[str, str] = {}
    for p in packs:
        for x in p["items"]:
            if x["id"] in seen and seen[x["id"]] != p["name"]:
                hard.append(f"check packs: item {x['id']} is in both `{seen[x['id']]}` and `{p['name']}`: "
                            "an item id must name one item")
            seen[x["id"]] = p["name"]
    for t in plan.get("tests", []):
        v = t.get("check_items")
        if v is None:
            continue
        if _named(t) is None:
            hard.append(f"{t.get('id')}: `check_items` must be a list of check pack item ids")
            continue
        hard += [f"{t.get('id')}: `check_items` names {x}, which is not an item of an active check pack "
                 f"(active: {', '.join(sorted(ids))})" for x in v if x not in ids]
    raw = plan.get("check_na")
    if raw is not None and not isinstance(raw, list):
        hard.append("test-plan.json: `check_na` must be a list of {item, reason}")
        raw = []
    for i, e in enumerate(raw or [], 1):
        if not isinstance(e, dict) or e.get("item") not in ids:
            hard.append(f"check_na {i}: `item` must be an item of an active check pack")
        elif not str(e.get("reason") or "").strip():
            hard.append(f"check_na {e['item']}: say why it does not apply to this feature (`reason`)")
    by_test, na = answers(plan)
    for p in packs:
        for x in p["items"]:
            if x["id"] not in by_test and x["id"] not in na:
                hard.append(f"check pack `{p['name']}` {x['id']} is not answered: {x['text']} Add \"{x['id']}\" to the "
                            f"`check_items` of a test that would fail if it broke (a static check does not count), or "
                            f"add {{\"item\": \"{x['id']}\", \"reason\": \"...\"}} to `check_na` in test-plan.json")
    return hard, []


# ---- the text the briefs carry -----------------------------------------------------------------------------------

def listing(packs: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for p in packs:
        lines.append(f"Pack {p['name']} ({p['why']}):")
        lines += [f"  {x['id']} {x['text']}" for x in p["items"]]
    return "\n".join(lines)


def oracle_section(feature: Feature) -> str:
    packs = active(feature)
    if not packs:
        return ""
    return ("Check packs: failure modes of the domain this feature touches. They are reference, not requirements.\n"
            + listing(packs) + "\n"
            "When a test you write would fail if one of these broke, add its id to that test's `check_items`. Do not "
            "name an item a test does not check. An item that no black-box test can show is left alone: the "
            "implementer answers it.")


def tester_section(feature: Feature, test: Dict[str, Any]) -> str:
    packs = active(feature)
    if not packs:
        return ""
    own = set(_named(test) or [])
    marked = [{**p, "items": [{**x, "text": x["text"] + (" [this test answers it]" if x["id"] in own else "")}
                              for x in p["items"]]} for p in packs]
    return ("\n\nCheck packs of this feature (failure modes of its domain). Do the steps above first, exactly as written. "
            "In your look-around pass after the steps, probe for these. If you reproduce one, report it as a finding "
            "with its evidence file. Do not add steps, and do not mark a step passed or failed because of an item.\n"
            + listing(marked))
