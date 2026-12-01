"""The HTML of the review sheet. The script (view_assets.JS) only reads the data attributes written here."""
from __future__ import annotations

import html
import re
from typing import Any, Dict

EMOJI = re.compile(r"^[^\w가-힣(]+")

GLYPH = ('<span class="glyph" aria-hidden="true">'
         '<svg class="g-empty" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.5"/></svg>'
         '<svg class="g-ok" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.5"/><path d="M5 8.2l2.1 2.1L11 6.2"/></svg>'
         '<svg class="g-cm" viewBox="0 0 16 16"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z"/></svg>'
         '<svg class="g-gap" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.5"/><path d="M8 4.5v4.2M8 11v.6"/></svg>'
         '</span>')


def e(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _inline(text: Any) -> str:
    return e(text)


def _result_word(S: Dict[str, str], sub: Dict[str, Any]) -> str:
    return S["res_" + (sub["result_class"] or "none")]


def _result_note(sub: Dict[str, Any]) -> str:
    text = EMOJI.sub("", sub["result"]).strip()
    # drop the base word the result column starts with, keep what follows it
    parts = text.split(" ", 1)
    return parts[1].strip() if len(parts) > 1 else ""


def sub_html(S: Dict[str, str], sub: Dict[str, Any], mode: str) -> str:
    steps = ""
    if sub["steps"]:
        steps = "<ol class=\"steps\">" + "".join(
            f"<li data-sub=\"{e(s['k'])}\"><span class=\"sn\">{e(s['n'])}</span> {e(s['do'])} "
            f"<span class=\"ar\" aria-hidden=\"true\">&rarr;</span> {e(s['expect'])}"
            f"<button type=\"button\" class=\"subact\" data-act=\"comment-at\" data-target=\"{e(s['k'])}\" "
            f"aria-label=\"{e(S['js_comment_step'].format(n=s['n'], id=sub['id']))}\">{e(S['act_comment'])}</button></li>"
            for s in sub["steps"]) + "</ol>"
    crit = (f"<span class=\"crit\" data-sub=\"{e(sub['criterion_k'])}\">{e(sub['criteria'])}</span>"
            f"<button type=\"button\" class=\"subact\" data-act=\"comment-at\" data-target=\"{e(sub['criterion_k'])}\" "
            f"aria-label=\"{e(S['js_comment_criterion'].format(id=sub['id']))}\">{e(S['act_comment'])}</button>")
    if sub.get("connects"):
        crit += f" <span class=\"muted conn\">{e(sub['connects'])}</span>"
    if mode == "final":
        word = f"<strong class=\"res res-{e(sub['result_class'] or 'none')}\">{e(_result_word(S, sub))}</strong>"
        note = _result_note(sub)
        ev = sub["evidence"] if sub["evidence"] not in ("", "-") else ""
        tail = " · ".join(x for x in (note, ev) if x)
        if sub["human"] and sub["result_class"] != "pass":
            tail = (S["human_wait"] + (" " + tail if tail else ""))
        return (f"<div class=\"sub final\" data-sub=\"{e(sub['k'])}\"><div class=\"subl\"><code>{e(sub['id'])}</code>{word}</div>"
                f"<div class=\"subr\"><span class=\"muted\">{e(tail or sub['runner'])}</span>{crit if sub['criteria'] else ''}{steps}"
                f"</div></div>")
    return (f"<div class=\"sub\" data-sub=\"{e(sub['k'])}\"><div class=\"subl\"><code>{e(sub['id'])}</code>"
            f"<span class=\"sm\">{e(sub['runner'])}</span></div><div class=\"subr\">{crit}{steps}</div></div>")


def row_html(S: Dict[str, str], row: Dict[str, Any], sec: str, mode: str, folded: bool = False) -> str:
    kind = row["kind"]
    flags = ""
    for on, name in ((row["counted"], "data-count"), (row["decision"], "data-decision"),
                     (row["state_gap"] or row["gap"], "data-gap"), (folded, "data-folded")):
        if on:
            flags += " " + name + '="1"'
    attrs = ('data-k="' + e(row["k"]) + '" data-sec="' + e(sec) + '" data-targets="' + e(" ".join(row["targets"])) + '"'
             + flags)
    tag = f"<span class=\"tag\">{e(S['tag_' + row['tag']])}</span> " if row["tag"] in ("impact", "env", "finding", "new", "constraints", "invariants", "forbidden", "prototype", "owner") and ("tag_" + row["tag"]) in S else ""
    idc = f"<code class=\"id\">{e(row['id'])}</code>"
    if kind == "scope":
        body = (f"<div class=\"two\"><div><div class=\"cap\">{e(S['scope_in'])}</div>"
                + "".join(f"<p>{e(x)}</p>" for x in row["in"]) + f"</div><div><div class=\"cap\">{e(S['scope_out'])}</div>"
                + "".join(f"<p>{e(x)}</p>" for x in row["out"]) + "</div></div>")
    elif kind == "round":
        r = row["round"]
        mine = f"<div class=\"line\"><span class=\"cap\">{e(S['my_comment'])}</span> {e(r['wrong'])}" + (
            f" <span class=\"muted\">&rarr; {e(r['change'])}</span>" if r["change"] else "") + "</div>"
        if r["response"]:
            diff = ""
            if r["before"] is not None:
                diff = (f"<div class=\"before\">{e(r['before'])}</div><div class=\"after\">{e(r['after'])}</div>")
            resp = f"<div class=\"resp\"><div class=\"changed\">{e(r['response'])}</div>{diff}</div>"
        else:
            resp = f"<div class=\"resp none\">{e(S['no_response'])}</div>"
        body = idc + mine + resp
    else:
        line = f"<div class=\"line\">{idc}{tag}<span class=\"stmt\">{e(row['text'])}</span></div>"
        meta = f"<div class=\"meta\">{e(' · '.join(row['meta']))}</div>" if row["meta"] else ""
        gap = f"<div class=\"gapmsg\">{e(row['gap'])}</div>" if row["gap"] else ""
        subs = "".join(sub_html(S, s, mode) for s in row["subs"])
        body = line + meta + gap + subs
    acts = "".join(f"<button type=\"button\" class=\"act\" data-act=\"{e(a)}\">{e(lab)}</button>" for a, lab in row["actions"])
    return (f"<article class=\"row {kind}\" {attrs} tabindex=\"-1\" data-state=\"{'gap' if (row['state_gap'] or row['gap']) else 'empty'}\""
            f">{GLYPH}<div class=\"rb\">{body}</div><div class=\"acts\">{acts}</div></article>")


def section_html(S: Dict[str, str], sec: Dict[str, Any], mode: str, folded_view: bool = False) -> str:
    key = sec["key"]
    fold = sec["fold"]
    if fold and fold.get("section"):
        rows = "".join(row_html(S, r, key, mode, True) for r in fold["rows"])
        return (f"<section class=\"sec foldsec\" id=\"sec-{e(sec['n'])}\" data-sec=\"{e(key)}\">"
                f"<button type=\"button\" class=\"fold\" aria-expanded=\"false\" data-fold><span class=\"chev\" aria-hidden=\"true\"></span>"
                f"{e(fold['label'])}</button><div class=\"foldbody\" hidden>{rows}</div></section>")
    number = "" if key == "again" else e(sec["n"])
    keep = ' data-keep="1"' if sec["summary"] else ""
    head = (f'<header class="sh"><span class="sn">{number}</span><h2>{e(sec["title"])}</h2>'
            f'<span class="cnt" data-cnt="{e(key)}"{keep}>{e(sec["summary"])}</span></header>')
    hint = f"<p class=\"hint\">{e(sec['hint'])}</p>" if sec["hint"] else ""
    rows = "".join(row_html(S, r, key, mode) for r in sec["rows"])
    table = ""
    if sec.get("table"):
        t = sec["table"]
        table = ("<div class=\"tbl\"><table><thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in t["head"]) + "</tr></thead><tbody>"
                 + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in t["rows"])
                 + "<tr class=\"total\">" + "".join(f"<td>{e(c)}</td>" for c in t["total"]) + "</tr></tbody></table></div>")
    fold_html = ""
    if fold:
        frows = "".join(row_html(S, r, key, mode, True) for r in fold["rows"])
        fold_html = (f"<button type=\"button\" class=\"fold\" aria-expanded=\"false\" data-fold><span class=\"chev\" aria-hidden=\"true\"></span>"
                     f"{e(fold['label'])}</button><div class=\"foldbody\" hidden>{frows}</div>")
    return (f"<section class=\"sec\" id=\"sec-{e(sec['n'])}\" data-sec=\"{e(key)}\">{head}{hint}"
            f"<div class=\"rows\">{rows}{fold_html}</div>{table}</section>")
