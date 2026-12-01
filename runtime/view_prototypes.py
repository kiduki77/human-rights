"""The picker page (`hr view --prototypes`): the prototypes side by side, a choice, and adjustment notes.

One self-contained HTML file, like the review page. Each prototype is shown in a sandboxed frame (no script runs
in it, no network is reachable). The page records nothing: it builds a block the human copies into the chat, and
`hr review-submit --quote` reads that block from the message the prompt hook captured.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, Optional

from runtime import prototypes
from runtime.common import HRError
from runtime.i18n import lang_of, page_strings

PAGE_KEYS = ("choice_key", "word_none", "pp_need_choice", "pp_need_note", "pp_copied", "pp_copy_failed")

CSS = """
:root{color-scheme:light dark;--bg:#fafaf8;--fg:#1d1d1b;--mut:#6b6b66;--line:#d9d9d2;--card:#fff;--acc:#1f5fbf;--accbg:#e8f0fc}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#ececE6;--mut:#a3a39b;--line:#38382f;--card:#1f1f1c;--acc:#7aa9f0;--accbg:#1c2a40}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI","Malgun Gothic",sans-serif}
header.top{display:flex;gap:12px;align-items:baseline;padding:14px 16px;border-bottom:1px solid var(--line)}
header.top h1{font-size:1.15rem;margin:0}
.fid{font:600 .85rem ui-monospace,Consolas,monospace;color:var(--mut)}
main{max-width:1100px;margin:0 auto;padding:16px 16px 120px}
blockquote{margin:8px 0 16px;padding:8px 12px;border-left:3px solid var(--line);color:var(--mut)}
.opt{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:0 0 16px}
.opt.sel{border-color:var(--acc);box-shadow:0 0 0 2px var(--accbg)}
.opt label.pick{display:flex;gap:10px;align-items:baseline;font-weight:600;cursor:pointer}
.opt .id{font:600 .85rem ui-monospace,Consolas,monospace;color:var(--mut)}
.opt .sum{margin:4px 0 8px}
.opt .meta{color:var(--mut);font-size:.85rem;margin:0 0 8px}
iframe{width:100%;height:380px;border:1px solid var(--line);border-radius:6px;background:#fff;resize:vertical}
textarea{width:100%;min-height:64px;margin-top:8px;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);font:inherit}
.none{padding:8px 14px}
.none .hint{margin:4px 0 0 28px;color:var(--mut);font-size:.9rem}
footer.bar{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-top:1px solid var(--line);padding:10px 16px}
.bin{max-width:1100px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.bin .sp{flex:1}
button.btn{font:inherit;padding:8px 16px;border-radius:8px;border:1px solid var(--acc);background:var(--acc);color:#fff;cursor:pointer}
button.btn:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
#msg{color:var(--mut)}
#preview{margin:0;padding:8px 12px;max-width:1100px;margin:8px auto 0;background:var(--bg);border:1px solid var(--line);border-radius:6px;white-space:pre-wrap;font:.85rem ui-monospace,Consolas,monospace}
.foot{color:var(--mut);font-size:.9rem}
"""

JS = """
(function () {
  var meta = JSON.parse(document.getElementById('hrs-meta').textContent), S = meta.S;
  var form = document.getElementById('picker'), msg = document.getElementById('msg'), pre = document.getElementById('preview');
  function one(t) { return t.replace(/\\[hrs/gi, '(hrs').replace(/\\s+/g, ' ').trim(); }
  function build() {
    var pick = form.querySelector('input[name=choice]:checked');
    if (!pick) { return {error: S.pp_need_choice}; }
    var lines = ['[hrs prototypes ' + meta.scope + ' set:' + meta.set + ']',
                 S.choice_key + ': ' + (pick.value === 'none' ? S.word_none : pick.value)], notes = 0;
    form.querySelectorAll('textarea[data-for]').forEach(function (a) {
      var t = one(a.value);
      if (t) { notes += 1; lines.push('- ' + a.getAttribute('data-for') + ': ' + t); }
    });
    if (pick.value === 'none' && !notes) { return {error: S.pp_need_note}; }
    return {text: lines.join('\\n')};
  }
  function mark() {
    form.querySelectorAll('.opt').forEach(function (o) {
      var r = o.querySelector('input[name=choice]');
      o.classList.toggle('sel', !!(r && r.checked));
    });
  }
  function show() { var b = build(); pre.hidden = !b.text; pre.textContent = b.text || ''; mark(); msg.textContent = ''; }
  form.addEventListener('input', show);
  form.addEventListener('change', show);
  document.getElementById('copy').addEventListener('click', function () {
    var b = build();
    if (b.error) { msg.textContent = b.error; return; }
    pre.hidden = false; pre.textContent = b.text;
    function fallback() {
      msg.textContent = S.pp_copy_failed;
      var r = document.createRange(); r.selectNodeContents(pre);
      var s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
    }
    try {
      navigator.clipboard.writeText(b.text).then(function () { msg.textContent = S.pp_copied; }, fallback);
    } catch (e) { fallback(); }
  });
  show();
}());
"""


def e(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def render(feature: Any, rec: Dict[str, Any], lang: str) -> str:
    from runtime import view

    S = page_strings(lang)
    st = feature.state()
    chosen = (rec.get("chosen") or {}).get("id")
    notes = (rec.get("chosen") or {}).get("notes") or {}
    cards = ""
    for o in rec["options"]:
        path = feature.dir / o["file"]
        if prototypes.file_state(feature, o) == "missing":
            raise HRError(f"{o['id']}: the file {o['file']} is missing. Write it again and register it with "
                          "`hr clarify --ui add`.")
        text = path.read_text(encoding="utf-8")
        old = "\n".join(notes.get(o["id"], []))
        sel = " checked" if chosen == o["id"] else ""
        earlier = f" <span class=\"meta\">({e(S['pp_chosen_before'])})</span>" if sel else ""
        cards += (
            f"<section class=\"opt{' sel' if sel else ''}\" data-id=\"{e(o['id'])}\">"
            f"<label class=\"pick\"><input type=\"radio\" name=\"choice\" value=\"{e(o['id'])}\"{sel}>"
            f"<span class=\"id\">{e(o['id'])}</span><span>{e(o['title'])}</span>{earlier}</label>"
            f"<p class=\"sum\">{e(o['summary'])}</p>"
            f"<p class=\"meta\">{e(S['pp_hash'])} {e(prototypes.short(o['hash']))}</p>"
            f"<iframe sandbox=\"\" referrerpolicy=\"no-referrer\" title=\"{e(S['pp_frame'].format(id=o['id'], title=o['title']))}\" "
            f"srcdoc=\"{e(text)}\"></iframe>"
            f"<textarea data-for=\"{e(o['id'])}\" aria-label=\"{e(S['pp_notes'])} {e(o['id'])}\" "
            f"placeholder=\"{e(S['pp_notes_ph'])}\">{e(old)}</textarea></section>")
    cards += (f"<section class=\"opt none\"><label class=\"pick\"><input type=\"radio\" name=\"choice\" value=\"none\">"
              f"<span>{e(S['pp_none'])}</span></label><p class=\"hint\">{e(S['pp_notes_none'])}</p></section>")
    request = str(st.get("request") or "").strip()
    quote = f"<blockquote>&ldquo;{e(request)}&rdquo;</blockquote>" if request else ""
    meta = {"scope": view.short_id(feature.id), "set": prototypes.options_hash(rec), "S": {k: S[k] for k in PAGE_KEYS}}
    meta_json = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(
        ">", "\\u003e").replace("&", "\\u0026")
    title = st.get("title") or feature.id
    return f"""<!doctype html>
<html lang="{e(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{e(S['pp_page_title'].format(id=view.short_id(feature.id)))}</title>
<style>{CSS}</style>
</head>
<body>
<header class="top"><span class="fid">{e(view.short_id(feature.id))}</span><h1>{e(S['pp_h1'])}: {e(title)}</h1></header>
<main>
<p>{e(S['pp_lead'])}</p>
{quote}
<form id="picker" onsubmit="return false">
{cards}
</form>
<p class="foot">{e(S['pp_foot'])}</p>
</main>
<pre id="preview" hidden aria-label="{e(S['pp_preview'])}"></pre>
<footer class="bar"><div class="bin"><span id="msg" role="status" aria-live="polite"></span><span class="sp"></span>
<button type="button" class="btn" id="copy">{e(S['pp_copy'])}</button></div></footer>
<script type="application/json" id="hrs-meta">{meta_json}</script>
<script>{JS}</script>
</body>
</html>
"""


def write(feature: Any, out: Optional[str] = None) -> Path:
    rec = prototypes.load(feature)
    if prototypes.phase(rec) in ("none", "skipped"):
        raise HRError("no prototype step is open. `hr clarify --ui` starts one.")
    n = len(rec["options"])
    if n < prototypes.MIN_OPTIONS:
        raise HRError(f"{n} option(s) are registered, and the picker needs {prototypes.MIN_OPTIONS} to "
                      f"{prototypes.MAX_OPTIONS}. Register them with `hr clarify --ui add`.")
    path = Path(out) if out else feature.dir / "prototypes.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render(feature, rec, lang_of(feature.ws)))
    return path
