import json
import re
import unittest
from unittest import mock

from helpers import EXAMPLE, L3_AXES, ONE, PLUGIN, Repo, install_example_plan
from runtime import i18n, redpill, view
from runtime.state.store import Workspace
from test_focus import FocusBase, add, mutate
from test_groups import GroupBase
from test_tester_findings import HINT, Base as TesterBase

META_RE = re.compile(r'<script type="application/json" id="hrs-meta">(.*?)</script>', re.S)
LI_RE = re.compile(r'<li role="treeitem"([^>]*)>')
HANGUL = re.compile(r"[가-힣]")
REMOVED = {"op": "remove", "block": "results", "target": "TEST-011", "difficulty": "hard",
           "category": "silent_exclusion", "against": ["REQ-004"],
           "why_wrong": "Without this row nothing checks that switching leaves the other vehicle's latency alone."}


EXAMPLE_FILES = [p for p in EXAMPLE.rglob("*") if p.is_file()]


def strip_code(text):
    return re.sub(r"<(style|script)\b.*?</\1>", "", text, flags=re.S)


def visible_text(text):
    """What a reader sees: text nodes and the attributes a screen reader or a tooltip shows."""
    body = strip_code(text)
    attrs = re.findall(r'(?:title|aria-label|placeholder)="([^"]*)"', body)
    import html

    return html.unescape(re.sub(r"<[^>]+>", " ", body) + " " + " ".join(attrs))


def dep_edges(text):
    return [(e["a"], e["b"]) for e in meta_of(text)["graph"]["edges"] if e["t"] == "dep"]


def meta_of(text):
    return json.loads(META_RE.search(text).group(1))


def outline_of(text):
    return text.split('id="outline"')[1].split('<p class="hint">')[0]


def li_tags(text):
    return {re.search(r'data-k="([^"]+)"', a).group(1): a for a in LI_RE.findall(outline_of(text)) if "data-k=" in a}


def attr_names(tag):
    return sorted(set(re.findall(r"([a-z-]+)=", tag)) - {"data-gap", "data-closely", "aria-expanded", "data-kind"})


def table_ids(md, block):
    text = md.split(f"<!-- hr:{block}:start -->")[1].split(f"<!-- hr:{block}:end -->")[0]
    return text


class ViewBase(FocusBase):
    def go(self):
        self.r.hr("render")
        self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
        self.r.hr("render")

    def page(self, *extra):
        code, out = self.r.hr("view", *extra)
        self.assertEqual(code, 0, out)
        return (self.fdir / "review.html").read_text(encoding="utf-8")

    def nodes(self, text=None):
        return meta_of(text or self.page())["nodes"]


class ViewFileTest(ViewBase):
    def test_one_self_contained_file_next_to_the_overview(self):
        self.go()
        text = self.page()
        self.assertTrue((self.fdir / "review.html").is_file())
        self.assertNotRegex(text, r"(?i)(src|href)=[\"']https?://")
        self.assertNotIn("<link", text)
        self.assertNotRegex(text, r"<script[^>]+src=")
        self.assertIn("<svg", text)

    def test_out_and_open(self):
        self.go()
        target = self.r.root / "elsewhere" / "plan.html"
        with mock.patch("webbrowser.open", return_value=True) as opened:
            code, out = self.r.hr("view", "--out", str(target), "--open")
        self.assertEqual(code, 0, out)
        self.assertTrue(target.is_file())
        self.assertTrue(opened.call_args[0][0].startswith("file:"))

    def test_the_page_is_git_ignored(self):
        gi = (self.r.root / ".human-rights" / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("**/review.html", gi.splitlines())
        self.go()
        self.page()
        out = self.r.hr("status")[1]
        self.assertNotIn("review.html", out)
        import subprocess

        ignored = subprocess.run(["git", "check-ignore", str(self.fdir / "review.html")], cwd=str(self.r.root),
                                 stdout=subprocess.PIPE).stdout.decode()
        self.assertIn("review.html", ignored)

    def test_an_older_workspace_gets_the_rule_on_the_next_run(self):
        path = self.r.root / ".human-rights" / ".gitignore"
        path.write_text("hr\nhr.cmd\n*.lock\n.local/\n**/.internal/logs/\n**/.internal/cache/\n**/evidence/\n",
                        encoding="utf-8")
        self.r.hr("status")
        self.assertIn("**/review.html", path.read_text(encoding="utf-8"))


class ViewTreeTest(ViewBase):
    def setUp(self):
        super().setUp()
        self.go()
        self.text = self.page()
        self.n = self.nodes(self.text)

    def kinds(self, kind):
        return sorted(k.split(":", 1)[1] for k, n in self.n.items() if n["kind"] == kind)

    def links(self, key, rel):
        node = self.n["FEAT-001:" + key]
        return [k.split(":", 1)[1] for r, ks in node["links"] if r == rel for k in ks]

    def test_every_kind_of_node_is_there(self):
        self.assertEqual(self.kinds("requirement"), [f"REQ-00{i}" for i in range(1, 7)])
        self.assertEqual(self.kinds("acceptance"), [f"AC-00{i}" for i in range(1, 7)])
        self.assertEqual(self.kinds("task"), [f"TASK-00{i}" for i in range(1, 5)])
        self.assertEqual(self.kinds("test"), ["TEST-001", "TEST-002", "TEST-003", "TEST-004", "TEST-010", "TEST-011",
                                              "TEST-012", "TEST-013"])
        self.assertEqual(self.kinds("decision"), ["DEC-001", "DEC-002", "DEC-003", "DEC-004"])
        self.assertEqual(self.kinds("assumption"), ["ASM-001"])
        self.assertEqual(self.kinds("step"), ["TEST-013:step:1", "TEST-013:step:2"])
        self.assertEqual(len(self.kinds("criterion")), 8)
        self.assertEqual(len(self.kinds("feature")), 1)

    def test_a_requirement_links_to_its_criteria_tasks_and_tests(self):
        self.assertEqual(self.links("REQ-002", "rel_criteria"), ["AC-002"])
        self.assertEqual(self.links("REQ-002", "rel_tasks"), ["TASK-002", "TASK-004"])
        self.assertEqual(self.links("REQ-002", "rel_tests"), ["TEST-002", "TEST-004", "TEST-010"])
        self.assertEqual(self.links("AC-002", "rel_requirement"), ["REQ-002"])
        self.assertEqual(self.links("AC-002", "rel_tests"), ["TEST-010"])

    def test_a_test_links_to_requirements_tasks_criterion_and_steps(self):
        self.assertEqual(self.links("TEST-010", "rel_requirements"), ["REQ-001", "REQ-002", "REQ-003"])
        self.assertIn("TASK-002", self.links("TEST-010", "rel_tasks_same"))
        self.assertEqual(self.n["FEAT-001:TEST-010"]["subs"], ["FEAT-001:TEST-010:criteria"])
        self.assertEqual(self.n["FEAT-001:TEST-013"]["subs"], ["FEAT-001:TEST-013:criteria", "FEAT-001:TEST-013:step:1",
                                                               "FEAT-001:TEST-013:step:2"])
        self.assertEqual(self.links("TEST-013:step:2", "rel_test"), ["TEST-013"])
        self.assertEqual(self.links("TEST-010:criteria", "rel_test"), ["TEST-010"])

    def test_a_task_links_to_what_it_waits_for_and_who_waits_for_it(self):
        self.assertEqual(self.links("TASK-002", "rel_depends_on"), ["TASK-001"])
        self.assertEqual(dict(self.n["FEAT-001:TASK-002"]["fields"])["fld_depends_on"],
                         ["TASK-001 Per-vehicle connection sessions"])
        self.assertIn("TASK-002", self.links("TASK-001", "rel_dependents"))
        self.assertIn("TASK-004", self.links("TASK-002", "rel_dependents"))
        self.assertEqual(self.links("TASK-002", "rel_requirements"), ["REQ-002", "REQ-006"])

    def test_every_link_points_at_a_node(self):
        for node in self.n.values():
            for _rel, keys in node["links"]:
                for k in keys:
                    self.assertIn(k, self.n)

    def test_an_id_never_stands_alone(self):
        for k, node in self.n.items():
            self.assertTrue(node["title"].strip() and node["title"] != node["id"], k)
        for m in re.finditer(r'<span class="rid">([^<]+)</span> <span class="ttl[^"]*" title="([^"]*)">([^<]*)</span>',
                             outline_of(self.text)):
            self.assertTrue(m.group(3).strip(), m.group(1))

    def test_default_expansion(self):
        tags = li_tags(self.text)
        for k, node in self.n.items():
            if k not in tags:
                continue
            tag = tags[k]
            if node["kind"] in ("feature", "requirement"):
                self.assertIn('aria-expanded="true"', tag, k)
            if node["kind"] == "test":
                self.assertIn('aria-expanded="false"', tag, k)
        for tag in LI_RE.findall(outline_of(self.text)):
            if 'data-kind="test"' in tag:
                self.assertIn('aria-expanded="false"', tag)
            if 'data-kind="requirement"' in tag:
                self.assertIn('aria-expanded="true"', tag)

    def test_gaps_and_rows_to_read_closely_are_marked_and_countable(self):
        gaps = {k.split(":", 1)[1]: n["gaps"] for k, n in self.n.items() if n["gaps"]}
        self.assertEqual(gaps, {"DEC-004": ["gap_not_user"]})
        closely = sorted(k.split(":", 1)[1] for k, n in self.n.items() if n["closely"])
        self.assertEqual(closely, ["DEC-004", "TASK-002", "TASK-003"])
        tags = li_tags(self.text)
        self.assertEqual(sorted(k.split(":", 1)[1] for k, a in tags.items() if "data-closely" in a), closely)
        self.assertEqual(sorted(k.split(":", 1)[1] for k, a in tags.items() if "data-gap" in a), ["DEC-004"])

    def test_the_top_of_the_page_links_to_nodes(self):
        summary = self.text.split('id="summary"')[1].split("</main>")[0]
        self.assertIn("Replace the GCS", summary)
        for rid in ("TASK-002", "TASK-003", "DEC-004"):
            self.assertIn(f'data-k="FEAT-001:{rid}"', summary)
        self.assertIn("Decision needed", summary)
        self.assertIn("Approve the design, point at anything", summary)

    def test_diagrams_and_the_task_order_list(self):
        self.assertIn("sequenceDiagram", self.text)
        self.assertIn("Task order as a list", self.text)
        self.assertIn("design.md", self.text)
        self.assertIn("tasks/TASK-002.md", self.text)

    def test_the_review_panel_and_its_controls(self):
        for needle in ('id="copy"', 'id="comments"', 'name="verdict"', 'id="node-modal"', 'id="search"', 'id="filter"',
                       'id="review-toggle"', 'id="m-back"', 'role="tablist"', 'id="tab-graph"', 'id="tab-outline"', 'id="mini"'):
            self.assertIn(needle, self.text)
        for v in ("all", "gaps", "closely", "unseen", "mine"):
            self.assertIn(f'<option value="{v}">', self.text)
        self.assertEqual(meta_of(self.text)["gate"], "design")
        self.assertEqual(meta_of(self.text)["hash"], view.review_hash(self.feature()))


class ViewGapsTest(ViewBase):
    def test_gaps_come_from_the_plan_files(self):
        req_path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(req_path.read_text(encoding="utf-8"))
        req["requirements"].append({"id": "REQ-007", "text": "Operators see a warning on link loss", "priority": "must",
                                    "acceptance": [{"id": "AC-007", "text": "A banner shows within 2 s"}]})
        req["assumptions"] += [{"id": "ASM-002", "text": "Links drop at most once a minute", "risk": "medium"},
                               {"id": "ASM-003", "text": "The radio is never shared", "risk": "high"}]
        req_path.write_text(json.dumps(req), encoding="utf-8")
        graph_path = self.fdir / ".internal" / "task-graph.json"
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        graph["tasks"][3]["requirement_ids"] = []
        graph_path.write_text(json.dumps(graph), encoding="utf-8")
        self.r.hr("render")
        n = self.nodes()
        gaps = {k.split(":", 1)[1]: v["gaps"] for k, v in n.items() if v["gaps"]}
        self.assertEqual(gaps["REQ-007"], ["gap_no_test"])
        self.assertEqual(gaps["TASK-004"], ["gap_no_requirement"])
        self.assertEqual(gaps["ASM-002"], ["gap_assumed_medium"])
        self.assertEqual(gaps["ASM-003"], ["gap_assumed_high"])
        self.assertEqual(gaps["DEC-004"], ["gap_not_user"])
        self.assertNotIn("REQ-001", gaps)
        self.assertEqual(len(gaps), 5)
        self.assertTrue(self.nodes()["FEAT-001:TASK-004"]["gaps"])

    def test_a_decision_that_overrides_the_answer_is_marked(self):
        req_path = self.fdir / ".internal" / "requirements.json"
        req = json.loads(req_path.read_text(encoding="utf-8"))
        for d in req["decisions"]:
            if d["id"] == "DEC-004":
                d["overrides_user_answer"] = "Write a new link layer"
                d["reason"] = "The existing library already covers it."
        req_path.write_text(json.dumps(req), encoding="utf-8")
        self.r.hr("render")
        node = self.nodes()["FEAT-001:DEC-004"]
        self.assertEqual(node["gaps"], ["gap_changed", "gap_not_user"])
        self.assertIn(["fld_you_said", "Write a new link layer"], node["fields"])


class ViewGraphTest(ViewBase):
    def setUp(self):
        super().setUp()
        self.go()
        self.text = self.page()
        self.meta = meta_of(self.text)
        self.g = self.meta["graph"]
        self.pos = {n["k"]: n for n in self.g["nodes"]}

    def test_columns_follow_the_plan_levels(self):
        cols = {}
        for n in self.g["nodes"]:
            cols.setdefault(n["role"], set()).add(n["x"])
        self.assertEqual(cols["head"], {0})
        self.assertEqual(cols["decision"], {0})
        self.assertEqual(len(cols["requirement"]), 1)
        self.assertEqual(len(cols["task"]), 1)
        self.assertEqual(len(cols["test"]), 1)
        self.assertTrue(max(cols["head"]) < min(cols["requirement"]) < min(cols["task"]) < min(cols["test"]))

    def test_every_node_of_the_outline_with_a_box_is_in_the_graph(self):
        kinds = {self.meta["nodes"][k]["kind"] for k in self.pos}
        self.assertEqual(kinds, {"feature", "decision", "assumption", "requirement", "acceptance", "task", "test"})
        self.assertEqual(sum(1 for n in self.g["nodes"] if n["role"] == "requirement"), 6)
        self.assertEqual(sum(1 for n in self.g["nodes"] if n["role"] == "criterion"), 6)
        self.assertEqual(sum(1 for n in self.g["nodes"] if n["role"] == "task"), 4)
        self.assertEqual(sum(1 for n in self.g["nodes"] if n["role"] == "test"), 8)

    def test_every_edge_has_both_ends(self):
        for e in self.g["edges"]:
            self.assertIn(e["a"], self.pos)
            self.assertIn(e["b"], self.pos)
            self.assertIn(e["t"], ("trace", "dep"))
        self.assertEqual(len(self.g["edges"]), len(re.findall(r'<path class="edge', self.text)))

    def test_depends_on_edges_are_there_and_drawn_differently(self):
        self.assertEqual(sorted(dep_edges(self.text)), [("FEAT-001:TASK-001", "FEAT-001:TASK-002"),
                                                        ("FEAT-001:TASK-001", "FEAT-001:TASK-003"),
                                                        ("FEAT-001:TASK-002", "FEAT-001:TASK-004")])
        self.assertEqual(self.text.count('class="edge dep"'), 3)
        self.assertIn('marker-end="url(#arr)"', self.text)

    def test_trace_edges_follow_the_links(self):
        trace = {(e["a"], e["b"]) for e in self.g["edges"] if e["t"] == "trace"}
        self.assertIn(("FEAT-001:REQ-002", "FEAT-001:TASK-004"), trace)
        self.assertIn(("FEAT-001:REQ-002", "FEAT-001:TEST-010"), trace)
        self.assertIn(("FEAT-001:FEAT-001", "FEAT-001:REQ-001"), trace)
        self.assertIn(("FEAT-001:FEAT-001", "FEAT-001:DEC-004"), trace)
        self.assertNotIn(("FEAT-001:REQ-001", "FEAT-001:TASK-002"), trace)

    def test_no_node_without_an_id_and_a_title(self):
        for g in re.findall(r'<g class="gnode[^"]*" data-k="([^"]+)"[^>]*aria-label="([^"]*)"', self.text):
            k, label = g
            self.assertTrue(label.startswith(self.meta["nodes"][k]["id"] + " "), label)
            self.assertTrue(label[len(self.meta["nodes"][k]["id"]):].strip(), label)
        self.assertEqual(len(re.findall(r'class="gnode', self.text)), len(self.g["nodes"]))

    def test_nodes_do_not_overlap_in_a_column(self):
        for role in ("requirement", "task", "test", "decision"):
            col = sorted((n for n in self.g["nodes"] if n["role"] == role), key=lambda n: n["y"])
            for a, b in zip(col, col[1:]):
                self.assertLessEqual(a["y"] + a["h"], b["y"], (a["k"], b["k"]))

    def test_gaps_and_rows_to_read_closely_stand_out_with_a_label(self):
        self.assertRegex(self.text, r'class="gnode k-decision role-decision gap closely[^"]*" data-k="FEAT-001:DEC-004"')
        self.assertIn("\u26A0 gap", self.text)
        self.assertIn("\u25C6 read closely", self.text)
        self.assertRegex(self.text, r'class="gnode k-task role-task closely[^"]*" data-k="FEAT-001:TASK-002"')

    def test_one_lane_for_a_feature_and_it_is_open(self):
        self.assertEqual(self.g["bands"], [{"id": "FEAT-001", "h": self.g["bands"][0]["h"], "ch": 64, "open": True,
                                            "toggle": False}])
        self.assertIn('id="world"', self.text)
        self.assertIn("<svg", self.text)
        self.assertNotIn("<script src", self.text)


class ViewGroupTest(GroupBase):
    def lanes(self):
        code, out = self.r.hr("view", "-f", "GRP-001")
        self.assertEqual(code, 0, out)
        text = (self.gdir / "review.html").read_text(encoding="utf-8")
        return text, meta_of(text)

    def test_a_group_before_approval(self):
        self.to_splitting()
        self.assertEqual(self.r.hr("transition", "awaiting_split_approval")[0], 0)
        text, meta = self.lanes()
        self.assertEqual(meta["gate"], "split")
        kinds = [n["kind"] for n in meta["nodes"].values()]
        self.assertEqual(kinds.count("group"), 1)
        self.assertEqual(kinds.count("feature"), 3)
        self.assertIn("FEAT-001:GDEC-001", [k for k in meta["nodes"]] + ["FEAT-001:GDEC-001"])
        self.assertEqual(meta["nodes"]["GRP-001:GDEC-001"]["kind"], "decision")
        self.assertEqual(meta["nodes"]["GRP-001:GTEST-001"]["kind"], "test")
        self.assertTrue(meta["nodes"]["GRP-001:GDEC-001"]["ed"])
        self.assertEqual([b["open"] for b in meta["graph"]["bands"]], [True, False, False, False])
        self.assertIn("Social login", text)
        self.assertNotIn('data-k="GRP-001:GRP-001" data-kind="group" data-gap', text)

    def test_a_group_with_its_features_made(self):
        self.approve()
        text, meta = self.lanes()
        bands = meta["graph"]["bands"]
        self.assertEqual(len(bands), 4)
        self.assertEqual([b["toggle"] for b in bands], [False, True, True, True])
        self.assertTrue(all(not b["open"] for b in bands[1:]))
        heads = [n for n in meta["graph"]["nodes"] if n["role"] == "head"]
        self.assertEqual(len(heads), 4)
        for e in meta["graph"]["edges"]:
            keys = {n["k"] for n in meta["graph"]["nodes"]}
            self.assertIn(e["a"], keys)
            self.assertIn(e["b"], keys)
        for n in meta["nodes"].values():
            self.assertTrue(n["title"].strip())
        child = next(n for n in meta["nodes"].values() if n["kind"] == "feature" and n["scope"] != "GRP-001")
        self.assertFalse(child["ed"])
        self.assertEqual(text.count('class="lane-toggle"'), 3)


class ViewCardTest(ViewBase):
    """The modal shows a node and everything it links to as content. These are the data it is drawn from."""

    NEEDS = {"requirement": ("title", "subs"), "acceptance": ("title",), "task": ("title", "chips"),
             "test": ("title", "chips", "subs", "fields"), "decision": ("title", "fields", "chips"),
             "assumption": ("title", "chips")}

    def setUp(self):
        super().setUp()
        self.go()
        self.text = self.page()
        self.n = self.nodes(self.text)

    def targets(self):
        out = set()
        for node in self.n.values():
            for _rel, keys in node["links"]:
                out |= set(keys)
            out |= set(node["subs"])
            for _kind, key, keys in node.get("trace", []):
                out |= set(keys) | ({key} if key else set())
        return out

    def test_every_linked_node_carries_what_its_card_shows(self):
        targets = self.targets()
        self.assertTrue(targets)
        for k in targets:
            node = self.n[k]
            for field in self.NEEDS.get(node["kind"], ("title",)):
                self.assertTrue(node[field], (k, field))
            self.assertTrue(node["title"].strip(), k)
        for k, node in self.n.items():
            if node["kind"] == "task":
                self.assertTrue(node["chips"], k)
            if node["kind"] == "test":
                self.assertEqual([c[1].split("-")[0] for c in node["chips"]], ["runner", "res"], k)

    def test_pass_criteria_and_acceptance_criteria_are_there_in_full(self):
        plan = json.loads((self.fdir / ".internal" / "test-plan.json").read_text(encoding="utf-8"))
        for t in plan["tests"]:
            node = self.n["FEAT-001:" + t["id"]]
            self.assertIn(["fld_pass_criteria", t["pass_criteria"]], node["fields"], t["id"])
            crit = self.n[node["subs"][0]]
            self.assertEqual(crit["fields"], [["fld_pass_criteria", t["pass_criteria"]]])
        req = json.loads((self.fdir / ".internal" / "requirements.json").read_text(encoding="utf-8"))
        for r in req["requirements"]:
            self.assertEqual(self.n["FEAT-001:" + r["id"]]["title"], r["text"])
            for a in r["acceptance"]:
                self.assertEqual(self.n["FEAT-001:" + a["id"]]["title"], a["text"])
        long = max(plan["tests"], key=lambda t: len(t["pass_criteria"]))
        self.assertGreater(len(long["pass_criteria"]), 30)

    def test_a_test_says_what_it_covers_in_words(self):
        covers = dict(self.n["FEAT-001:TEST-010"]["fields"])["fld_covers"]
        self.assertIn("REQ-002 Commands go only to the currently selected vehicle", covers)
        self.assertTrue(any(c.startswith("AC-002 With vehicle B selected") for c in covers))
        self.assertTrue(all(" " in c and not c.endswith(" ") for c in covers))

    def test_a_task_names_what_it_waits_for_in_words(self):
        waits = dict(self.n["FEAT-001:TASK-002"]["fields"])["fld_depends_on"]
        self.assertEqual(len(waits), 1)
        self.assertEqual(waits, ["TASK-001 Per-vehicle connection sessions"])

    def test_the_trace_of_a_requirement_reads_top_to_bottom(self):
        trace = self.n["FEAT-001:REQ-002"]["trace"]
        self.assertEqual(trace, [["ac", "FEAT-001:AC-002", ["FEAT-001:TEST-010"]],
                                 ["tests", None, ["FEAT-001:TEST-002", "FEAT-001:TEST-004"]],
                                 ["tasks", None, ["FEAT-001:TASK-002", "FEAT-001:TASK-004"]]])

    def test_a_criterion_no_test_names_is_a_gap_at_its_place(self):
        trace = self.n["FEAT-001:REQ-005"]["trace"]
        self.assertEqual(trace[0], ["ac", "FEAT-001:AC-005", []])
        self.assertEqual(trace[1], ["tests", None, ["FEAT-001:TEST-012"]])
        self.assertIn("js_ac_no_test", self.text)

    def test_outline_items_hold_their_content_not_title_only_children(self):
        for m in re.finditer(r'<li role="treeitem"[^>]*data-kind="(requirement|task|test|decision|assumption)"[^>]*>(.*?)</li>',
                             outline_of(self.text), re.S):
            self.assertIn('class="ocontent"', m.group(2), m.group(1))
            self.assertNotIn("<ul", m.group(2), m.group(1))
        sections = re.findall(r'<span class="ttl section">([^<]+)</span>', outline_of(self.text))
        self.assertEqual(sections, ["Tasks", "Tests", "Decisions and assumptions"])

    def test_nothing_in_the_modal_hides_plan_content_behind_a_disclosure(self):
        from runtime import view_assets

        dialog = self.text.split("<dialog")[1].split("</dialog>")[0]
        self.assertNotIn("<details", dialog)
        self.assertNotRegex(view_assets.JS, r"el\('(details|summary)'")
        self.assertIn("var CLAMPED = { fld_why: 1, fld_findings: 1, fld_you_said: 1 }", view_assets.JS)
        for k in ("fld_pass_criteria", "fld_covers", "fld_depends_on", "fld_answer", "fld_do", "fld_expect"):
            self.assertNotIn(k + ": 1", view_assets.JS)

    def test_every_card_can_be_opened_and_commented_in_place(self):
        from runtime import view_assets

        self.assertIn("function strip(k, o)", view_assets.JS)
        self.assertIn("function goNode(k)", view_assets.JS)
        self.assertIn("function backNode()", view_assets.JS)
        self.assertIn("e.altKey && e.key === 'ArrowLeft'", view_assets.JS)
        for k, node in self.n.items():
            if node["kind"] in ("requirement", "acceptance", "task", "test", "criterion", "step", "decision",
                                "assumption"):
                self.assertTrue(node["ed"], k)


def shape(nodes, key):
    """What makes a card look like the card of its kind: the fields in order, their kinds, the chips, the rows."""
    n = nodes[key]
    return {"keys": sorted(n), "kind": n["kind"], "fields": [f[0] for f in n["fields"]],
            "value_types": [type(f[1]).__name__ for f in n["fields"]], "chips": [c[1].split("-")[0] for c in n["chips"]],
            "subs": [nodes[k]["kind"] for k in n["subs"]], "links": [r for r, _ in n["links"]]}


class ViewRichCardTest(ViewBase):
    """A card shows the same fields for every row of its kind, planted rows included."""

    def test_a_task_card_shows_its_boundary_criteria_review_and_order(self):
        self.go()
        n = self.nodes()["FEAT-001:TASK-002"]
        fields = dict(n["fields"])
        self.assertEqual([f[0] for f in n["fields"]], ["fld_scope", "fld_acceptance", "fld_human_review", "fld_depends_on"])
        self.assertEqual(fields["fld_scope"], ["src/command/router.py", "command"])
        self.assertEqual(fields["fld_acceptance"][0], "Commands are refused when no vehicle is selected")
        self.assertEqual(fields["fld_human_review"], "required")
        self.assertEqual([c[0] for c in n["chips"]], ["high", "planned"])

    def test_a_test_card_shows_type_command_criterion_and_coverage(self):
        self.go()
        nodes = self.nodes()
        n = nodes["FEAT-001:TEST-010"]
        self.assertEqual([f[0] for f in n["fields"]], ["fld_pass_criteria", "fld_type", "fld_how", "fld_covers"])
        fields = dict(n["fields"])
        self.assertEqual(fields["fld_type"], "e2e")
        plan = {t["id"]: t for t in json.loads((self.fdir / ".internal" / "test-plan.json").read_text(encoding="utf-8"))["tests"]}
        self.assertEqual(fields["fld_how"], plan["TEST-010"]["command"])
        human = nodes["FEAT-001:TEST-013"]
        self.assertEqual(dict(human["fields"])["fld_how"].split(";")[0], "Two SITL vehicles in AUTO missions")
        self.assertEqual([nodes[k]["kind"] for k in human["subs"]], ["criterion", "step", "step"])

    def test_the_card_of_a_row_with_nothing_to_show_says_so_in_the_same_place(self):
        self.go()
        n = self.nodes()
        fields = n["FEAT-001:TASK-001"]["fields"]
        self.assertEqual(fields[3], ["fld_depends_on", ["none"]])

    def check_same_shape(self, nodes, planted, real):
        self.assertEqual(shape(nodes, planted), shape(nodes, real))

    def test_an_added_task_has_the_card_of_a_real_task(self):
        act = self.plant(add("tasks", "Send commands to every connected vehicle while switching",
                             depends_on="TASK-002", risk="high"))
        text = self.page()
        nodes = meta_of(text)["nodes"]
        self.check_same_shape(nodes, "FEAT-001:" + act["id"], "FEAT-001:TASK-004")
        fields = dict(nodes["FEAT-001:" + act["id"]]["fields"])
        self.assertEqual(fields["fld_scope"], ["src/command/router.py"])
        self.assertEqual(fields["fld_acceptance"], ["Commands reach only the selected vehicle"])
        self.assertEqual(fields["fld_human_review"], "optional")
        self.assertEqual(fields["fld_depends_on"][0][:6], "TASK-0")
        tags = li_tags(text)
        self.assertEqual(attr_names(tags["FEAT-001:" + act["id"]]), attr_names(tags["FEAT-001:TASK-004"]))

    def test_an_added_test_has_the_card_of_a_real_test(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        nodes = meta_of(text)["nodes"]
        self.check_same_shape(nodes, "FEAT-001:" + act["id"], "FEAT-001:TEST-004")
        fields = dict(nodes["FEAT-001:" + act["id"]]["fields"])
        self.assertEqual(fields["fld_type"], "integration")
        self.assertEqual(fields["fld_how"], "pytest tests/e2e -k smoke")
        self.assertEqual(fields["fld_pass_criteria"], "the process starts")
        tags = li_tags(text)
        self.assertEqual(attr_names(tags["FEAT-001:" + act["id"]]), attr_names(tags["FEAT-001:TEST-004"]))

    def test_an_added_assumption_has_the_card_of_a_real_one(self):
        act = self.plant(add("decisions", "Vehicles on the same link may share a system_id", risk="medium"))
        nodes = self.nodes()
        self.check_same_shape(nodes, "FEAT-001:" + act["id"], "FEAT-001:ASM-001")

    def test_a_changed_row_keeps_the_real_rows_fields_and_shows_the_change(self):
        self.go()
        before = self.nodes()
        self.plant(mutate("tasks", "TASK-004", "risk", "high", against=["TASK-002"], difficulty="hard"))
        after = self.nodes()
        a, b = before["FEAT-001:TASK-004"], after["FEAT-001:TASK-004"]
        self.assertEqual(a["fields"], b["fields"])
        self.assertEqual([c[0] for c in b["chips"]][0], "high")
        self.assertNotEqual(a["chips"], b["chips"])
        self.assertEqual(shape(before, "FEAT-001:TASK-004")["fields"], shape(after, "FEAT-001:TASK-004")["fields"])

    def test_a_changed_criterion_shows_in_the_card_and_keeps_type_and_command(self):
        self.go()
        before = self.nodes()["FEAT-001:TEST-010"]
        self.plant(mutate("results", "TEST-010", "pass_criteria", "AC-001 met with 2 vehicles", against=["DEC-001"],
                          difficulty="hard"))
        after = self.nodes()["FEAT-001:TEST-010"]
        fa, fb = dict(before["fields"]), dict(after["fields"])
        self.assertEqual(fb["fld_pass_criteria"], "AC-001 met with 2 vehicles")
        for k in ("fld_type", "fld_how"):
            self.assertEqual(fa[k], fb[k])
        self.assertEqual([f[0] for f in before["fields"]], [f[0] for f in after["fields"]])

    def test_a_changed_order_shows_in_the_card(self):
        self.plant(mutate("tasks", "TASK-004", "depends_on", "-", against=["TASK-002"], difficulty="hard"))
        n = self.nodes()["FEAT-001:TASK-004"]
        self.assertEqual(dict(n["fields"])["fld_depends_on"], ["none"])
        self.assertEqual(dict(n["fields"])["fld_scope"], ["src/ui/vehicle_selector.py", "ui"])

    def test_a_left_out_row_has_no_card(self):
        self.plant(REMOVED)
        nodes = self.nodes()
        self.assertFalse([k for k in nodes if "TEST-011" in k])
        self.assertFalse([k for k, n in nodes.items() for f in n["fields"] if "TEST-011" in str(f[1])])

    def test_the_builtin_lists_carry_the_fields_too(self):
        r = self.r
        r.hr("redpill", "on", "--one-in", "1", "--difficulty", "easy", "--author", "builtin")
        r.hr("render")
        self.assertEqual(r.hr("transition", "awaiting_design_approval")[0], 0)
        f = self.feature()
        act = redpill.load(f)["active"]
        self.assertIsNotNone(act)
        self.assertIsNotNone(act.get("details"), act)
        text = self.page()
        nodes = meta_of(text)["nodes"]
        key = "FEAT-001:" + act["id"]
        real = "FEAT-001:TASK-004" if act["block"] == "tasks" else "FEAT-001:TEST-004"
        self.check_same_shape(nodes, key, real)
        for label, value in nodes[key]["fields"]:
            self.assertTrue(value and value != [""], (label, value))


class CandidateFieldsTest(FocusBase):
    """The runtime refuses an added row that lacks a field a card of its kind shows."""

    def problems(self, cand):
        return redpill.candidate_problems(self.feature(), "design", cand)

    def test_a_task_without_its_boundary_criteria_or_review_is_refused(self):
        good = add("tasks", "Skip the ACK wait during a switch", depends_on="TASK-002", risk="low")
        self.assertEqual(self.problems(good), [])
        for field, needle in (("scope", "`scope`"), ("acceptance", "`acceptance`"), ("human_review", "`human_review`")):
            bad = dict(good)
            del bad[field]
            self.assertTrue(any(needle in p for p in self.problems(bad)), field)
        self.assertTrue(any("`scope`" in p for p in self.problems(dict(good, scope=[" "]))))
        self.assertTrue(any("`human_review`" in p for p in self.problems(dict(good, human_review="maybe"))))

    def test_a_test_without_its_type_or_command_is_refused(self):
        good = add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                   pass_criteria="the process starts")
        self.assertEqual(self.problems(good), [])
        for field, needle in (("type", "`type`"), ("command", "`command`")):
            bad = dict(good)
            del bad[field]
            self.assertTrue(any(needle in p for p in self.problems(bad)), field)
        self.assertTrue(any("`type`" in p for p in self.problems(dict(good, type="static"))))

    def test_an_added_agent_or_human_test_is_refused_because_steps_cannot_be_added(self):
        good = add("results", "Selection smoke check", requirement="REQ-002", pass_criteria="the process starts")
        for runner in ("agent", "human"):
            self.assertTrue(any("steps" in p for p in self.problems(dict(good, runner=runner))), runner)

    def test_a_decision_row_needs_nothing_more(self):
        self.assertEqual(self.problems(add("decisions", "Vehicles may share a system_id", risk="low")), [])

    def test_the_seed_command_says_what_is_missing(self):
        import json as _json

        cands = [add("tasks", "Skip the ACK wait during a switch", depends_on="TASK-002", risk="low") for _ in range(3)]
        for c in cands:
            c.pop("scope")
        path = self.r.root.parent / (self.r.root.name + "-bad.json")
        path.write_text(_json.dumps({"candidates": cands}), encoding="utf-8")
        try:
            self.r.hr("redpill", "on", "--one-in", "1")
            code, out = self.r.hr("redpill", "seed", "--gate", "design", "--from", str(path))
        finally:
            path.unlink()
        self.assertEqual(code, 2, out)
        self.assertIn("an added task needs `scope`", out)

    def test_the_brief_and_the_author_instructions_name_the_fields(self):
        self.r.hr("redpill", "on", "--one-in", "1")
        code, out = self.r.hr("redpill", "brief", "--gate", "design", "--json")
        self.assertEqual(code, 0, out)
        prompt = json.loads(out)["prompt"]
        for word in ("`scope`", "`acceptance`", "`human_review`", "`type`", "`command`"):
            self.assertIn(word, prompt)
        text = (PLUGIN / "agents" / "hr-redpill-author.md").read_text(encoding="utf-8")
        for word in ("`scope`", "`acceptance`", "`human_review`", "`type`", "`command`"):
            self.assertIn(word, text)


class ViewTesterFindingsTest(TesterBase):
    """What the tester reported shows on the test it was found by, with what was decided about it."""

    def page(self):
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        return (self.fdir / "review.html").read_text(encoding="utf-8")

    def test_a_finding_is_on_its_test_and_marks_a_gap_until_it_is_decided(self):
        self.report([HINT])
        self.assertEqual(self.r.hr("record-agent", "TEST-020")[0], 0)
        text = self.page()
        node = meta_of(text)["nodes"]["FEAT-001:TEST-020"]
        self.assertEqual(node["gaps"], ["gap_tester_open"])
        fields = dict(node["fields"])
        self.assertEqual(fields["fld_tester_findings"],
                         [f"FND-001 (RUN-0006): {HINT} - nothing yet: decide before final approval"])
        self.assertIn("reported by the tester", text)
        self.assertIn("TEST-020 (RUN-0006)", text)
        self.assertIn("nothing yet: decide before final approval", text)

    def test_a_decision_shows_and_clears_the_gap(self):
        self.report([HINT])
        self.r.hr("record-agent", "TEST-020")
        self.r.hr("finding", "dismiss", "FND-001", "--by", "alice", "--reason", "the hint wraps by design")
        node = meta_of(self.page())["nodes"]["FEAT-001:TEST-020"]
        self.assertEqual(node["gaps"], [])
        self.assertEqual(dict(node["fields"])["fld_tester_findings"],
                         [f"FND-001 (RUN-0006): {HINT} - not a defect, by alice: the hint wraps by design"])

    def test_a_test_with_no_findings_has_no_such_field(self):
        self.report([])
        self.r.hr("record-agent", "TEST-020")
        node = meta_of(self.page())["nodes"]["FEAT-001:TEST-020"]
        self.assertNotIn("fld_tester_findings", [f[0] for f in node["fields"]])
        self.assertEqual(node["gaps"], [])

    def test_a_finding_of_a_test_that_was_left_out_is_not_named_anywhere(self):
        from runtime import redpill

        self.report([HINT])
        self.r.hr("record-agent", "TEST-020")
        f = Workspace(self.r.root).resolve(None)
        act = redpill._removal("en", "results", {"id": "TEST-020", "title": "agent test"}, difficulty="hard",
                               category="silent_exclusion", why="x", against=["REQ-001"], source="agent")
        act.update(gate="design", planted_at="2026-01-01T00:00:00Z", attempts=0, position=0.5, technique="removed")
        data = redpill.load(f)
        data["active"] = act
        redpill.save(f, data)
        text = self.page()
        self.assertNotIn("TEST-020", text)
        self.assertNotIn("FND-001", text)
        self.assertNotIn(HINT, text)


class ViewFinalTest(unittest.TestCase):
    def setUp(self):
        r = self.r = Repo()
        r.hr("init")
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r)
        path = fdir / ".internal" / "task-graph.json"
        graph = json.loads(path.read_text(encoding="utf-8"))
        graph["tasks"][3]["scope"]["paths"] = ["src/task-004.py"]
        path.write_text(json.dumps(graph), encoding="utf-8")
        r.hr("transition", "planning")
        r.hr("transition", "awaiting_design_approval")
        r.hr("approve", "design", "--by", "alice")
        for tid in ("TASK-001", "TASK-002", "TASK-003", "TASK-004"):
            r.hr("task", tid, "in_progress")
            r.write(f"src/{tid.lower()}.py", f"# {tid}\n")
            r.commit(f"FEAT-001 {tid}")
            r.hr("task", tid, "implemented")
            r.hr("verify", "--task", tid)
            r.hr("task", tid, "verified")
        r.hr("transition", "verifying_tasks")
        r.hr("transition", "integrating")
        r.hr("verify", "--level", "all")
        r.hr("record-manual", "TEST-013", "passed", "--by", "bob")
        r.hr("impact", "--recheck", "--searched", "target_system")
        from helpers import code_review

        finding = {"kind": "unused", "file": "src/task-004.py", "lines": "1", "what": "nothing imports this module"}
        self.assertEqual(code_review(r, [finding])[0], 0)
        self.assertEqual(r.hr("transition", "awaiting_final_approval")[0], 0)
        r.hr("render")
        self.fdir = r.feature_dir()

    def tearDown(self):
        self.r.cleanup()

    def test_results_size_and_findings_are_on_the_page(self):
        code, out = self.r.hr("view")
        self.assertEqual(code, 0, out)
        text = (self.fdir / "review.html").read_text(encoding="utf-8")
        meta = meta_of(text)
        self.assertEqual(meta["gate"], "final")
        t1 = meta["nodes"]["FEAT-001:TEST-001"]
        self.assertIn("res-pass", [c[1] for c in t1["chips"]])
        self.assertIn("Size of the change", text)
        self.assertIn("Lines added", text)
        task = meta["nodes"]["FEAT-001:TASK-004"]
        found = next(f for f in task["fields"] if f[0] == "fld_findings")
        self.assertIn("FND-001 src/task-004.py:1: ", found[1][0])
        self.assertIn("nothing imports this module", found[1][0])
        self.assertIn("Review findings on the written code", text)
        self.assertIn("nothing yet: decide before final approval", text)


class ViewLanguageTest(unittest.TestCase):
    def build(self, language):
        r = Repo()
        self.addCleanup(r.cleanup)
        r.hr("init", "--language", language)
        r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        r.hr("classify", "--axes", L3_AXES, *ONE, "--flags", "vehicle_command")
        fdir = install_example_plan(r)
        r.hr("transition", "planning")
        r.hr("render")
        r.hr("transition", "awaiting_design_approval")
        r.hr("render")
        self.assertEqual(r.hr("view")[0], 0)
        return (fdir / "review.html").read_text(encoding="utf-8")

    def strings(self, lang):
        import html

        return [v for v in i18n.VIEW[lang].values() if len(v) > 5 and "{" not in v]

    def test_an_english_page_has_no_korean(self):
        text = self.build("en")
        self.assertIn('<html lang="en">', text)
        self.assertIsNone(HANGUL.search(text))
        body = visible_text(text)
        for s in self.strings("ko"):
            self.assertFalse(s in body, s)
        self.assertIn("Your review", text)
        self.assertIn("Copy review", text)
        self.assertEqual(meta_of(text)["S"]["verdict_key"], "verdict")

    def test_a_korean_page_has_no_english_interface_strings(self):
        text = self.build("ko")
        self.assertIn('<html lang="ko">', text)
        self.assertIn("내 검토", text)
        self.assertIn("검토 복사", text)
        body = visible_text(text)
        plan = "".join(p.read_text(encoding="utf-8") for p in EXAMPLE_FILES)
        for s in self.strings("en"):
            if s not in plan:  # the plan's own text is shown as written, in whatever language it was written
                self.assertFalse(s in body, s)
        S = meta_of(text)["S"]
        self.assertEqual(S, i18n.VIEW["ko"])
        self.assertEqual(S["verdict_key"], "판정")

    def test_each_language_gets_one_table(self):
        en, ko = i18n.VIEW["en"], i18n.VIEW["ko"]
        self.assertEqual(set(en), set(ko))
        self.assertEqual(meta_of(self.build("en"))["S"], en)

    def test_the_script_holds_no_text_a_human_reads(self):
        from runtime import view_assets

        literals = re.findall(r"'((?:[^'\\\n]|\\.)*)'", view_assets.JS)
        words = [x for x in literals if re.search(r"[A-Za-z]{3,}\s+[A-Za-z]{3,}", x) and "hrs review" not in x and x != "use strict"
                 and x != x.lower()]
        self.assertEqual(words, [])


class ViewRedPillTest(ViewBase):
    """The page is built from the rendered view, plant included, and shows nothing else about the plant."""

    def md(self):
        return self.overview()

    def real_page_ids(self):
        return {k.split(":", 1)[1] for k in self.nodes()}

    def check_no_marker(self, text, act):
        for word in ("redpill", "red pill", "drill", "planted", "candidate", "scattershot"):
            self.assertFalse(word in text.lower(), word)
        for key in ("category", "technique", "why_wrong", "lesson", "against"):
            value = act.get(key)
            if isinstance(value, str) and len(value) > 8:
                self.assertFalse(value in text, key)

    def parity(self, text):
        md = self.md()
        md_tasks = set(re.findall(r"^\| \[(TASK-\d+)\]\(", table_ids(md, "tasks"), re.M))
        md_tests = set(re.findall(r"^\| [^|]* \| (TEST-\d+) ", table_ids(md, "results"), re.M))
        n = meta_of(text)["nodes"]
        self.assertEqual({v["id"] for v in n.values() if v["kind"] == "task"}, md_tasks)
        self.assertEqual({v["id"] for v in n.values() if v["kind"] == "test"}, md_tests)
        ver = (self.fdir / "verification.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^\| [^|]* \| (TEST-\d+) ", table_ids(ver, "results"), re.M)), md_tests)

    def test_without_a_drill_the_page_is_the_real_plan(self):
        self.go()
        text = self.page()
        self.parity(text)
        plan = json.loads((self.fdir / ".internal" / "test-plan.json").read_text(encoding="utf-8"))
        graph = json.loads((self.fdir / ".internal" / "task-graph.json").read_text(encoding="utf-8"))
        n = meta_of(text)["nodes"]
        self.assertEqual({v["id"] for v in n.values() if v["kind"] == "test"}, {t["id"] for t in plan["tests"]})
        self.assertEqual({v["id"] for v in n.values() if v["kind"] == "task"}, {t["id"] for t in graph["tasks"]})
        self.assertIsNone(redpill.load(self.feature()).get("active"))

    def test_an_added_test_row_is_in_the_tree_as_it_is_in_the_table(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        self.parity(text)
        n = meta_of(text)["nodes"]
        planted = n["FEAT-001:" + act["id"]]
        self.assertEqual(planted["kind"], "test")
        self.assertEqual(planted["title"], "Selection smoke check")
        self.assertIn(["fld_pass_criteria", "the process starts"], planted["fields"])
        self.assertIn("| the process starts |", self.md())
        self.assertIn("FEAT-001:" + act["id"], n["FEAT-001:REQ-002"]["links"][2][1])
        self.check_no_marker(text, act)

    def test_a_planted_row_has_the_shape_of_a_real_one(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        n = meta_of(text)["nodes"]
        real, fake = n["FEAT-001:TEST-004"], n["FEAT-001:" + act["id"]]
        self.assertEqual(sorted(real), sorted(fake))
        self.assertEqual([r for r, _ in real["links"]], [r for r, _ in fake["links"]])
        self.assertEqual([c[1].split("-")[0] for c in real["chips"]], [c[1].split("-")[0] for c in fake["chips"]])
        tags = li_tags(text)
        self.assertEqual(attr_names(tags["FEAT-001:TEST-004"]), attr_names(tags["FEAT-001:" + act["id"]]))
        self.assertEqual(real["gaps"], fake["gaps"])
        self.assertEqual(real["closely"], fake["closely"])
        self.assertIn(f"FEAT-001:{act['id']}:criteria", n)

    def test_a_mutated_criterion_shows_what_the_table_shows(self):
        act = self.plant(mutate("results", "TEST-010", "pass_criteria", "AC-001 met with 2 vehicles",
                                against=["DEC-001"], difficulty="hard"))
        text = self.page()
        self.parity(text)
        n = meta_of(text)["nodes"]
        self.assertIn(["fld_pass_criteria", "AC-001 met with 2 vehicles"], n["FEAT-001:TEST-010"]["fields"])
        self.assertIn("AC-001 met with 2 vehicles", n["FEAT-001:TEST-010:criteria"]["title"])
        self.assertNotIn("AC-001, AC-002 and AC-003 met", text)
        self.check_no_marker(text, act)

    def test_a_left_out_row_is_in_neither(self):
        self.plant(REMOVED)
        text = self.page()
        self.parity(text)
        n = meta_of(text)["nodes"]
        self.assertNotIn("FEAT-001:TEST-011", n)
        self.assertNotIn("link failure isolation", text)
        self.assertNotIn("TEST-011", self.md())
        self.assertNotIn("TEST-011", text)
        # a plant never creates or hides a gap
        self.assertEqual({k for k, v in n.items() if v["gaps"]}, {"FEAT-001:DEC-004"})
        self.assertEqual(n["FEAT-001:REQ-004"]["gaps"], [])

    def test_an_added_task_joins_the_graph_and_the_tree(self):
        act = self.plant(add("tasks", "Send commands to every connected vehicle while switching",
                             depends_on="TASK-002", risk="high"))
        text = self.page()
        self.parity(text)
        n = meta_of(text)["nodes"]
        node = n["FEAT-001:" + act["id"]]
        self.assertEqual(node["kind"], "task")
        self.assertTrue(node["closely"])
        self.assertEqual(node["gaps"], [])
        self.assertEqual([k.split(":")[1] for r, ks in node["links"] if r == "rel_depends_on" for k in ks], ["TASK-002"])
        self.assertIn(act["id"], [k.split(":")[1] for r, ks in n["FEAT-001:TASK-002"]["links"] if r == "rel_dependents"
                                  for k in ks])
        self.assertEqual(len(dep_edges(text)), 4)
        self.assertIn(("FEAT-001:TASK-002", "FEAT-001:" + act["id"]), dep_edges(text))
        self.assertTrue(node["links"])
        self.check_no_marker(text, act)

    def test_a_changed_dependency_redraws_the_graph(self):
        self.plant(mutate("tasks", "TASK-004", "depends_on", "-", against=["TASK-002"], difficulty="hard"))
        text = self.page()
        self.assertEqual(len(dep_edges(text)), 2)
        self.assertNotIn(("FEAT-001:TASK-002", "FEAT-001:TASK-004"), dep_edges(text))

    def test_added_assumption_and_credited_decision(self):
        act = self.plant(add("decisions", "Vehicles on the same link may share a system_id", risk="medium"))
        n = self.nodes()
        self.assertEqual(n["FEAT-001:" + act["id"]]["gaps"], ["gap_assumed_medium"])
        self.assertTrue(n["FEAT-001:" + act["id"]]["closely"])

    def graph(self, text):
        g = meta_of(text)["graph"]
        return {n["k"]: n for n in g["nodes"]}, g["edges"]

    def test_the_graph_draws_a_planted_test_like_any_other(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        nodes, edges = self.graph(text)
        key = "FEAT-001:" + act["id"]
        real = nodes["FEAT-001:TEST-004"]
        fake = nodes[key]
        self.assertEqual(sorted(real), sorted(fake))
        for field in ("x", "w", "h", "role", "band"):
            self.assertEqual(real[field], fake[field], field)
        self.assertEqual([e for e in edges if e["b"] == key], [{"a": "FEAT-001:REQ-002", "b": key, "t": "trace"}])
        self.assertEqual([e for e in edges if e["b"] == "FEAT-001:TEST-004"],
                         [{"a": "FEAT-001:REQ-002", "b": "FEAT-001:TEST-004", "t": "trace"}])
        self.assertEqual(len(re.findall(r'data-k="' + key + '"', text.split('id="outline"')[0])), 1)
        self.assertEqual(text.count('class="gnode'), len(nodes))
        self.check_no_marker(text, act)

    def test_the_graph_draws_a_planted_task_with_ordinary_edges(self):
        act = self.plant(add("tasks", "Send commands to every connected vehicle while switching",
                             depends_on="TASK-002", risk="high"))
        text = self.page()
        nodes, edges = self.graph(text)
        key = "FEAT-001:" + act["id"]
        real = nodes["FEAT-001:TASK-004"]
        for field in ("x", "w", "h", "role", "band"):
            self.assertEqual(real[field], nodes[key][field], field)
        into = sorted((e["a"], e["t"]) for e in edges if e["b"] == key)
        self.assertEqual(into, [("FEAT-001:REQ-002", "trace"), ("FEAT-001:REQ-006", "trace"),
                                ("FEAT-001:TASK-002", "dep")])
        self.assertRegex(text, r'class="gnode k-task role-task[^"]*closely[^"]*" data-k="' + key + '"')
        self.check_no_marker(text, act)

    def test_the_graph_leaves_a_removed_row_out(self):
        self.plant(REMOVED)
        text = self.page()
        nodes, edges = self.graph(text)
        self.assertNotIn("FEAT-001:TEST-011", nodes)
        self.assertFalse([e for e in edges if "TEST-011" in e["a"] + e["b"]])
        self.assertNotIn("TEST-011", text)
        plain = self.drill_free_nodes()
        self.assertEqual(set(plain) - set(nodes), {"FEAT-001:TEST-011"})

    def drill_free_nodes(self):
        redpill.save(self.feature(), dict(redpill.load(self.feature()), active=None))
        self.r.hr("render")
        return self.graph(self.page())[0]

    def test_the_graph_is_the_same_before_and_after_a_plant_apart_from_its_row(self):
        self.go()
        before_nodes, before_edges = self.graph(self.page())
        data = redpill.load(self.feature())
        self.assertIsNone(data.get("active"))
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        nodes, edges = self.graph(self.page())
        added = {k for k in nodes if k not in before_nodes}
        self.assertEqual(added, {"FEAT-001:" + act["id"]})
        self.assertEqual([e for e in edges if e not in before_edges],
                         [{"a": "FEAT-001:REQ-002", "b": "FEAT-001:" + act["id"], "t": "trace"}])

    def test_a_planted_row_gets_the_same_card_data(self):
        act = self.plant(add("results", "Selection smoke check", requirement="REQ-002", runner="command",
                             pass_criteria="the process starts", difficulty="easy"))
        text = self.page()
        n = meta_of(text)["nodes"]
        real, fake = n["FEAT-001:TEST-004"], n["FEAT-001:" + act["id"]]
        self.assertEqual(sorted(real), sorted(fake))
        self.assertEqual([f[0] for f in real["fields"]], [f[0] for f in fake["fields"]])
        self.assertEqual(len(real["subs"]), len(fake["subs"]))
        self.assertIn(["fld_pass_criteria", "the process starts"], fake["fields"])
        covers = dict(fake["fields"])["fld_covers"]
        self.assertTrue(covers[0].startswith("REQ-002 Commands go only"))
        trace = n["FEAT-001:REQ-002"]["trace"]
        self.assertIn("FEAT-001:" + act["id"], trace[1][2])
        self.assertEqual(n[fake["subs"][0]]["fields"], [["fld_pass_criteria", "the process starts"]])

    def test_a_changed_criterion_moves_the_test_under_the_criterion_it_names(self):
        self.plant(mutate("results", "TEST-010", "pass_criteria", "AC-001 met with 2 vehicles", against=["DEC-001"],
                          difficulty="hard"))
        n = self.nodes()
        named = {t[1]: t[2] for t in n["FEAT-001:REQ-001"]["trace"] if t[0] == "ac"}
        self.assertEqual(named["FEAT-001:AC-001"], ["FEAT-001:TEST-010"])
        trace2 = {t[1]: t[2] for t in n["FEAT-001:REQ-002"]["trace"] if t[0] == "ac"}
        self.assertEqual(trace2["FEAT-001:AC-002"], [])
        self.assertIn("FEAT-001:TEST-010", [k for t in n["FEAT-001:REQ-002"]["trace"] if t[0] == "tests" for k in t[2]])

    def test_a_page_without_a_drill_does_not_change_between_runs(self):
        self.go()
        self.assertEqual(self.page(), self.page())


if __name__ == "__main__":
    unittest.main()
