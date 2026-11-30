"""Layered layout of the plan graph for the review page, computed here and drawn as inline SVG.

Columns run feature, requirement, task, test. Decisions and assumptions sit under the feature node. A trace edge
joins a node to the node it belongs to. A `depends_on` edge is drawn on its own, with an arrow.

Everything is read from the same model the outline is built from, which is built from the shown tables, so a
planted row is laid out by the same rules as any other row and a row that was left out is not here.
"""
from __future__ import annotations

import html
from typing import Any, Dict, List, Optional, Tuple

PAD = 36
COL = {"head": (0, 220), "requirement": (290, 280), "task": (640, 240), "test": (930, 260)}
H = {"head": 64, "task": 62, "test": 62, "decision": 58, "req": 58}
AC_H = 22
GAP = 14
LANE_GAP = 60
COLLAPSED_H = H["head"]
ARROW = ' marker-end="url(#arr)"'


def _units(ch: str) -> int:
    return 2 if ord(ch) > 0x2E7F else 1


def clip(text: str, units: int) -> str:
    out, used = "", 0
    for ch in text:
        used += _units(ch)
        if used > units:
            return out.rstrip() + "…"
        out += ch
    return out


def _accent(node: Dict[str, Any]) -> str:
    for _, cls in node["chips"]:
        if cls.startswith("res-") or cls.startswith("risk-"):
            return cls
    return ""


def _line3(S: Dict[str, str], node: Dict[str, Any]) -> str:
    flags = []
    if node["gaps"]:
        flags.append("⚠ " + S["mark_gap"])
    if node["closely"]:
        flags.append("◆ " + S["mark_closely"])
    if flags:
        return "  ".join(flags)
    return " · ".join(c[0] for c in node["chips"] if c[0] and not c[1].startswith("mode"))


def _node(S: Dict[str, str], n: Dict[str, Any], x: int, y: int, w: int, h: int, role: str) -> Dict[str, Any]:
    return {"k": n["k"], "x": x, "y": y, "w": w, "h": h, "role": role, "kind": n["kind"], "id": n["id"],
            "title": clip(n["title"], 34), "line3": clip(_line3(S, n), 36), "accent": _accent(n),
            "gap": bool(n["gaps"]), "closely": bool(n["closely"])}


def _edge(a: Dict[str, Any], b: Dict[str, Any], kind: str) -> Dict[str, Any]:
    if kind == "dep":
        if a["x"] == b["x"]:
            x1, y1 = a["x"] + a["w"], a["y"] + a["h"] / 2
            x2, y2 = b["x"] + b["w"], b["y"] + b["h"] / 2
            bulge = 46 + 6 * min(8, abs(int((y2 - y1) // 80)))
            d = f"M{x1:.0f} {y1:.0f} C{x1 + bulge:.0f} {y1:.0f} {x2 + bulge:.0f} {y2:.0f} {x2 + 3:.0f} {y2:.0f}"
        else:
            x1, y1 = a["x"] + a["w"], a["y"] + a["h"] / 2
            x2, y2 = b["x"] - 3, b["y"] + b["h"] / 2
            mid = max(40, abs(x2 - x1) / 2)
            d = f"M{x1:.0f} {y1:.0f} C{x1 + mid:.0f} {y1:.0f} {x2 - mid:.0f} {y2:.0f} {x2:.0f} {y2:.0f}"
    elif a["role"] == "head" and b["role"] in ("decision", "assumption"):
        x1, y1 = a["x"], a["y"] + a["h"] / 2
        x2, y2 = b["x"], b["y"] + b["h"] / 2
        d = f"M{x1:.0f} {y1:.0f} H{x1 - 14:.0f} V{y2:.0f} H{x2:.0f}"
    else:
        x1, y1 = a["x"] + a["w"], a["y"] + a["h"] / 2
        x2, y2 = b["x"], b["y"] + b["h"] / 2
        mid = max(40, (x2 - x1) / 2)
        d = f"M{x1:.0f} {y1:.0f} C{x1 + mid:.0f} {y1:.0f} {x2 - mid:.0f} {y2:.0f} {x2:.0f} {y2:.0f}"
    return {"a": a["k"], "b": b["k"], "t": kind, "d": d}


def _place(items: List[Tuple[str, float, int]], gap: int = GAP) -> Dict[str, int]:
    """Top y of each item: as near its wanted centre as the items above it allow. Items with no wanted
    centre go last, in their given order."""
    ranked = sorted(enumerate(items), key=lambda p: (p[1][1] is None, p[1][1] if p[1][1] is not None else 0, p[0]))
    out: Dict[str, int] = {}
    bottom = 0
    for _, (key, want, h) in ranked:
        top = bottom if want is None else max(bottom, int(want - h / 2))
        out[key] = top
        bottom = top + h + gap
    return out


def _barycenter(refs: List[str], centers: Dict[str, float]) -> Optional[float]:
    ys = [centers[r] for r in refs if r in centers]
    return sum(ys) / len(ys) if ys else None


def feature_lane(S: Dict[str, str], ob: Any, m: Dict[str, Any], head_key: str) -> Dict[str, Any]:
    """Nodes and edges of one feature, in lane coordinates (y from 0)."""
    scope = m["id"]
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    by_key: Dict[str, Dict[str, Any]] = {}

    def add(n: Dict[str, Any]) -> Dict[str, Any]:
        nodes.append(n)
        by_key[n["k"]] = n
        return n

    head = add(_node(S, ob.nodes[head_key], 0, 0, COL["head"][1], H["head"], "head"))
    y = H["head"] + 26
    for d in m.get("decisions", []) + m.get("assumptions", []):
        k = ob.key(scope, d["id"])
        node = add(_node(S, ob.nodes[k], 0, y, COL["head"][1], H["decision"], "decision"))
        edges.append(_edge(head, node, "trace"))
        y += H["decision"] + 12
    left_bottom = y
    reqs = m.get("requirements", [])
    req_nodes: Dict[str, Dict[str, Any]] = {}
    ry = 0
    for r in reqs:
        n = ob.nodes[ob.key(scope, r["id"])]
        h = H["req"] + AC_H * len(r["acceptance"])
        node = add(_node(S, n, COL["requirement"][0], ry, COL["requirement"][1], h, "requirement"))
        req_nodes[r["id"]] = node
        for i, a in enumerate(r["acceptance"]):
            ak = ob.key(scope, a["id"])
            child = _node(S, ob.nodes[ak], node["x"] + 8, ry + H["req"] + i * AC_H - 4, node["w"] - 16, AC_H - 3,
                          "criterion")
            child["title"] = clip(ob.nodes[ak]["title"], 30)
            child["line3"] = ""
            child["parent"] = node["k"]
            add(child)
        edges.append(_edge(head, node, "trace"))
        ry += h + GAP + 6
    centers = {rid: node["y"] + node["h"] / 2 for rid, node in req_nodes.items()}
    known = set(req_nodes)
    for rid, node in req_nodes.items():
        pass
    for role, items, col in (("task", m.get("tasks", []), "task"), ("test", m.get("tests", []), "test")):
        want = [(ob.key(scope, x["id"]), _barycenter([r for r in x["reqs"] if r in known], centers), H[role])
                for x in items]
        tops = _place(want)
        for x in items:
            k = ob.key(scope, x["id"])
            node = add(_node(S, ob.nodes[k], COL[col][0], tops[k], COL[col][1], H[role], role))
            for r in x["reqs"]:
                if r in req_nodes:
                    edges.append(_edge(req_nodes[r], node, "trace"))
    for x in m.get("tasks", []):
        k = ob.key(scope, x["id"])
        for dep in x["deps"]:
            dk = ob.key(scope, dep)
            if dk in by_key and dk != k:
                edges.append(_edge(by_key[dk], by_key[k], "dep"))
    height = max([n["y"] + n["h"] for n in nodes] + [left_bottom])
    return {"nodes": nodes, "edges": edges, "h": height}


def group_lane(S: Dict[str, str], ob: Any, m: Dict[str, Any], head_key: str) -> Dict[str, Any]:
    scope = m["id"]
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    head = _node(S, ob.nodes[head_key], 0, 0, COL["head"][1], H["head"], "head")
    nodes.append(head)
    y = H["head"] + 26
    for d in m.get("decisions", []) + m.get("assumptions", []):
        node = _node(S, ob.nodes[ob.key(scope, d["id"])], 0, y, COL["head"][1], H["decision"], "decision")
        nodes.append(node)
        edges.append(_edge(head, node, "trace"))
        y += H["decision"] + 12
    ty = 0
    for x in m.get("tests", []):
        node = _node(S, ob.nodes[ob.key(scope, x["id"])], COL["requirement"][0], ty, COL["requirement"][1], H["test"],
                     "test")
        nodes.append(node)
        edges.append(_edge(head, node, "trace"))
        ty += H["test"] + GAP
    return {"nodes": nodes, "edges": edges, "h": max([n["y"] + n["h"] for n in nodes] + [y])}


def build(S: Dict[str, str], ob: Any, m: Dict[str, Any]) -> Dict[str, Any]:
    """The whole graph: lanes stacked from the top, each with its own coordinates."""
    lanes: List[Dict[str, Any]] = []
    if m["group"]:
        g = group_lane(S, ob, m, ob.key(m["id"], m["id"]))
        g.update(id=m["id"], open=True, toggle=False)
        lanes.append(g)
        for c in m["features"]:
            sc = c.get("scope")
            if sc:
                lane = feature_lane(S, ob, sc, ob.key(sc["id"], sc["id"]))
                lane.update(id=sc["id"], open=bool(sc.get("gate")), toggle=True)
            else:
                k = ob.key(m["id"], c["key"])
                head = _node(S, ob.nodes[k], 0, 0, COL["head"][1], H["head"], "head")
                lane = {"nodes": [head], "edges": [], "h": H["head"], "id": c["key"], "open": False, "toggle": False}
            lanes.append(lane)
    else:
        lane = feature_lane(S, ob, m, ob.key(m["id"], m["id"]))
        lane.update(id=m["id"], open=True, toggle=False)
        lanes.append(lane)
    width = COL["test"][0] + COL["test"][1] + PAD
    bands = []
    y = 0
    for lane in lanes:
        for n in lane["nodes"]:
            n["band"] = lane["id"]
        bands.append({"id": lane["id"], "h": lane["h"], "ch": COLLAPSED_H, "open": lane["open"],
                      "toggle": lane["toggle"], "y": y})
        y += (lane["h"] if lane["open"] else COLLAPSED_H) + LANE_GAP
    return {"w": width, "pad": PAD, "lane_gap": LANE_GAP, "bands": bands, "lanes": lanes}


# ---------------------------------------------------------------- svg

def _t(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _node_svg(n: Dict[str, Any], S: Dict[str, str], full: Dict[str, Dict[str, Any]]) -> str:
    kind = n["kind"]
    cls = f"gnode k-{kind} role-{n['role']}"
    if n["gap"]:
        cls += " gap"
    if n["closely"]:
        cls += " closely"
    if n["accent"]:
        cls += " " + n["accent"]
    label = f"{n['id']} {full[n['k']]['title']}"
    if n["role"] == "criterion":
        return (f"<g class=\"{cls}\" data-k=\"{_t(n['k'])}\" role=\"button\" tabindex=\"-1\" aria-label=\"{_t(label)}\" "
                f"transform=\"translate({n['x']} {n['y']})\"><title>{_t(label)}</title>"
                f"<rect width=\"{n['w']}\" height=\"{n['h']}\" rx=\"5\"/>"
                f"<text x=\"8\" y=\"{n['h'] - 6}\" class=\"g-id\">{_t(n['id'])}</text>"
                f"<text x=\"72\" y=\"{n['h'] - 6}\" class=\"g-sub\">{_t(n['title'])}</text>"
                f"<text x=\"{n['w'] - 8}\" y=\"{n['h'] - 6}\" class=\"g-marks\" text-anchor=\"end\"></text></g>")
    return (f"<g class=\"{cls}\" data-k=\"{_t(n['k'])}\" role=\"button\" tabindex=\"-1\" aria-label=\"{_t(label)}\" "
            f"transform=\"translate({n['x']} {n['y']})\"><title>{_t(label)}</title>"
            f"<rect class=\"box\" width=\"{n['w']}\" height=\"{n['h']}\" rx=\"9\"/>"
            f"<rect class=\"bar\" width=\"5\" height=\"{n['h']}\" rx=\"2\"/>"
            f"<text x=\"14\" y=\"19\" class=\"g-id\">{_t(n['id'])}</text>"
            f"<text x=\"{n['w'] - 8}\" y=\"19\" class=\"g-marks\" text-anchor=\"end\"></text>"
            f"<text x=\"14\" y=\"37\" class=\"g-title\">{_t(n['title'])}</text>"
            f"<text x=\"14\" y=\"{n['h'] - 8}\" class=\"g-sub\">{_t(n['line3'])}</text></g>")


def svg(graph: Dict[str, Any], S: Dict[str, str], full: Dict[str, Dict[str, Any]]) -> str:
    bands = []
    for band, lane in zip(graph["bands"], graph["lanes"]):
        edges = "".join(f"<path class=\"edge {e['t']}\" data-a=\"{_t(e['a'])}\" data-b=\"{_t(e['b'])}\" d=\"{e['d']}\""
                        f"{ARROW if e['t'] == 'dep' else ''}/>" for e in lane["edges"])
        nodes = "".join(_node_svg(n, S, full) for n in lane["nodes"])
        toggle = ""
        if band["toggle"]:
            toggle = (f"<g class=\"lane-toggle\" data-band=\"{_t(band['id'])}\" role=\"button\" tabindex=\"-1\" "
                      f"aria-label=\"{_t(S['lane_toggle'])}\" aria-expanded=\"{'true' if band['open'] else 'false'}\" "
                      f"transform=\"translate(-34 0)\"><rect width=\"26\" height=\"26\" rx=\"6\"/>"
                      f"<text x=\"13\" y=\"18\" text-anchor=\"middle\"></text></g>")
        bands.append(f"<g class=\"band{'' if band['open'] else ' collapsed'}\" data-band=\"{_t(band['id'])}\" "
                     f"transform=\"translate(0 {band['y']})\">{edges}{nodes}{toggle}</g>")
    height = sum((b["h"] if b["open"] else b["ch"]) + graph["lane_gap"] for b in graph["bands"])
    return (f"<svg id=\"graph\" class=\"graph\" role=\"group\" aria-label=\"{_t(S['graph_label'])}\" "
            f"width=\"100%\" height=\"100%\" tabindex=\"-1\">"
            f"<defs><marker id=\"arr\" viewBox=\"0 0 10 10\" refX=\"9\" refY=\"5\" markerWidth=\"8\" markerHeight=\"8\" "
            f"orient=\"auto-start-reverse\"><path d=\"M0 0L10 5L0 10z\" class=\"arrowhead\"/></marker></defs>"
            f"<g id=\"world\" data-w=\"{graph['w']}\" data-h=\"{height}\">{''.join(bands)}</g></svg>")
