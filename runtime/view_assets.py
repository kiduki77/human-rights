"""CSS and script of the review page. No string a human reads is written here: the script reads them from the
table of the page's language (`hrs-meta`, key `S`)."""

CSS = r"""
:root{--bg:#fbfaf7;--panel:#fff;--ink:#1c1a16;--muted:#57534a;--line:#d9d5ca;--accent:#a3340d;--accent-ink:#fff;
--gap-bg:#fff0d2;--gap-ink:#6b3600;--read-bg:#e6efff;--read-ink:#17356b;--ok:#14602d;--ok-bg:#e2f4e8;--bad:#a11d1d;
--bad-bg:#fde8e8;--sel:#f1e9dc;--code-bg:#f1eee6;
--sans:Pretendard,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;
--mono:ui-monospace,"SF Mono",Consolas,"D2Coding","Noto Sans Mono CJK KR",monospace}
@media (prefers-color-scheme:dark){:root{--bg:#14161a;--panel:#1b1e23;--ink:#ecebe6;--muted:#aaa79d;--line:#3a3d45;
--accent:#ff9a5c;--accent-ink:#1a0d03;--gap-bg:#3d2c0c;--gap-ink:#ffd9a0;--read-bg:#1c2c4d;--read-ink:#cfe0ff;
--ok:#7ee0a0;--ok-bg:#143222;--bad:#ffb3b3;--bad-bg:#3d1a1a;--sel:#2a2d34;--code-bg:#262a31}}
*{box-sizing:border-box}
html{color-scheme:light dark}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 var(--sans);font-variant-numeric:tabular-nums}
code,kbd,.rid,pre,textarea#preview{font-family:var(--mono);font-size:.92em}
[hidden]{display:none!important}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.skip{position:absolute;left:8px;top:-60px;background:var(--accent);color:var(--accent-ink);padding:8px 12px;border-radius:6px;z-index:40}
.skip:focus{top:8px}
a{color:var(--accent)}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,[tabindex]:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.bar{background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:12}
.bar-in{max-width:1560px;margin:0 auto;padding:8px 20px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.bar-title{min-width:0;flex:1 1 320px}
.bar h1{margin:0;font-size:1.15rem;line-height:1.3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kind{font-size:.8rem;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.chip{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--line);border-radius:999px;padding:1px 9px;font-size:.8rem;line-height:1.5;background:var(--panel);color:var(--ink);white-space:nowrap}
.chip.gap{background:var(--gap-bg);color:var(--gap-ink);border-color:transparent}
.chip.closely{background:var(--read-bg);color:var(--read-ink);border-color:transparent}
.chip.risk-high,.chip.res-fail{background:var(--bad-bg);color:var(--bad);border-color:transparent}
.chip.risk-medium{background:var(--gap-bg);color:var(--gap-ink);border-color:transparent}
.chip.res-pass,.chip.risk-low{background:var(--ok-bg);color:var(--ok);border-color:transparent}
.badge{display:inline-block;min-width:1.5em;text-align:center;border-radius:999px;background:var(--accent-ink);color:var(--accent);font-size:.8rem;padding:0 6px;margin-left:4px}
#main{max-width:1560px;margin:0 auto;padding:16px 20px 60px}
h2{font-size:1.2rem;margin:0 0 8px;line-height:1.3}
h3{font-size:1rem;margin:16px 0 6px}
.muted{color:var(--muted)}
.summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px;margin-bottom:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 18px}
.card.accent{border-color:var(--accent);border-width:2px}
.card p{margin:.4em 0;max-width:75ch}
.links{list-style:none;margin:6px 0;padding:0}
.links li{margin:6px 0}
.why{color:var(--muted)}
.notice{background:var(--gap-bg);color:var(--gap-ink);border-radius:8px;padding:8px 12px}
button{font:inherit;font-size:.9rem;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent);font-weight:600}
button.danger{color:var(--bad)}
.mk{font-size:.72rem;border-radius:4px;padding:0 5px;white-space:nowrap}
.mk.gap{background:var(--gap-bg);color:var(--gap-ink)}
.mk.closely{background:var(--read-bg);color:var(--read-ink)}
.mk.cm{background:var(--accent);color:var(--accent-ink)}
.mk.seen{color:var(--ok);background:var(--ok-bg)}
.viewer{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:20px}
.viewer-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px}
.viewer-tools input,.viewer-tools select{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.viewer-tools input{flex:1 1 220px;max-width:360px}
.progress{margin:0 0 0 auto;font-size:.88rem;color:var(--muted)}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:8px}
.tabs button{border:1px solid transparent;border-bottom:none;border-radius:8px 8px 0 0;padding:6px 18px;background:none;font-weight:600;color:var(--muted)}
.tabs button[aria-selected=true]{background:var(--bg);color:var(--ink);border-color:var(--line);box-shadow:inset 0 -3px 0 var(--accent)}
.g-tools,.o-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px;font-size:.88rem}
.g-tools button{min-width:2.2em}
.legend{display:inline-flex;gap:6px;align-items:center}
.lg{display:inline-block;width:30px;height:0;border-top:2px solid var(--muted);margin-left:8px}
.lg.dep{border-top:2px dashed var(--accent)}
.stage{position:relative;height:72vh;min-height:420px;border:1px solid var(--line);border-radius:8px;background:var(--bg);overflow:hidden}
svg.graph{display:block;width:100%;height:100%;touch-action:none;cursor:grab;user-select:none}
svg.graph.panning{cursor:grabbing}
.mini{position:absolute;right:10px;bottom:10px;width:200px;height:120px;background:var(--panel);border:1px solid var(--line);border-radius:6px;opacity:.95;cursor:pointer;touch-action:none}
.mn{fill:var(--line)}
.mn.gap{fill:var(--gap-ink)}
.mn-head{fill:var(--accent)}
.mv{fill:none;stroke:var(--accent);stroke-width:14px}
.gnode{cursor:pointer;outline:none}
.gnode .box{fill:var(--panel);stroke:var(--line);stroke-width:1.5}
.gnode .bar{fill:var(--muted)}
.gnode.risk-high .bar,.gnode.res-fail .bar{fill:var(--bad)}
.gnode.risk-medium .bar{fill:var(--gap-ink)}
.gnode.risk-low .bar,.gnode.res-pass .bar{fill:var(--ok)}
.gnode.gap .box{stroke:var(--gap-ink);stroke-width:3}
.gnode.closely .box{stroke:var(--read-ink);stroke-width:3;stroke-dasharray:7 4}
.gnode.k-feature .box,.gnode.k-group .box{fill:var(--sel)}
.gnode.sel .box,.gnode:focus .box{stroke:var(--accent);stroke-width:4;stroke-dasharray:none}
.gnode text{fill:var(--ink)}
.g-id{font:700 13px var(--mono)}
.g-title{font:13px var(--sans)}
.g-sub{font:12px var(--sans);fill:var(--muted)!important}
.gnode.gap .g-sub{fill:var(--gap-ink)!important;font-weight:700}
.gnode.closely .g-sub{fill:var(--read-ink)!important;font-weight:700}
.gnode.gap.closely .g-sub{fill:var(--gap-ink)!important}
.g-marks{font:700 13px var(--sans);fill:var(--ok)!important}
.gnode.role-criterion rect{fill:var(--code-bg);stroke:none}
.gnode.role-criterion .g-id{font-size:11px}
.gnode.role-criterion .g-sub{font-size:11px}
.gnode.nomatch{opacity:.22}
.edge{fill:none;stroke:var(--muted);stroke-width:1.4}
.edge.dep{stroke:var(--accent);stroke-width:2.2;stroke-dasharray:8 5}
.arrowhead{fill:var(--accent)}
.dimmed .gnode:not(.hl){opacity:.25}
.dimmed .edge:not(.hl){opacity:.07}
.edge.hl{stroke-width:2.6}
.edge.dep.hl{stroke-width:3}
.band.collapsed .gnode:not(.role-head),.band.collapsed .edge{display:none}
.lane-toggle{cursor:pointer;outline:none}
.lane-toggle rect{fill:var(--panel);stroke:var(--line);stroke-width:1.5}
.lane-toggle:focus rect{stroke:var(--accent);stroke-width:3}
.lane-toggle text{font:700 18px var(--sans);fill:var(--ink)}
#outline,#outline ul{list-style:none;margin:0;padding:0}
#outline ul{margin-left:16px;border-left:1px solid var(--line)}
#outline .line{display:flex;align-items:baseline;gap:6px;padding:4px 8px;border-radius:6px;cursor:pointer;min-width:0}
#outline .line:hover{background:var(--sel)}
#outline li:focus{outline:none}
#outline li:focus>.line{outline:3px solid var(--accent);outline-offset:-1px}
#outline li[aria-selected=true]>.line{background:var(--sel);box-shadow:inset 3px 0 0 var(--accent)}
.tw{width:1em;flex:none;color:var(--muted);text-align:center}
li[aria-expanded=false]>.line>.tw::before{content:"\25B8"}
li[aria-expanded=true]>.line>.tw::before{content:"\25BE"}
.rid{font-weight:600;white-space:nowrap}
.ttl{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;flex:1 1 auto}
.ttl.section{font-weight:600;color:var(--muted)}
.marks{display:inline-flex;gap:4px;flex:none}
.hint{font-size:.8rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:4px 14px;margin:10px 0 0}
kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 5px;background:var(--bg)}
section{margin-bottom:20px}
.tbl{overflow-x:auto;margin:8px 0;max-width:100%}
table{border-collapse:collapse;font-size:.9rem}
th,td{border:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}
th{background:var(--code-bg)}
pre{background:var(--code-bg);padding:10px;overflow:auto;border-radius:6px;max-width:100%}
figure{margin:10px 0}
figcaption{font-family:var(--mono);font-size:.85rem;color:var(--muted)}
.dag-text ul{margin:6px 0;padding-left:20px}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(400px,100vw);background:var(--panel);border-left:1px solid var(--line);padding:16px;overflow:auto;z-index:30;box-shadow:-6px 0 18px rgba(0,0,0,.25)}
.drawer-head{display:flex;justify-content:space-between;align-items:center;gap:8px}
.drawer h2{margin:0}
#comments{list-style:none;padding:0;margin:0}
#comments li{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:8px 0;background:var(--bg)}
#comments .lbl{display:block;text-align:left;border:none;background:none;padding:0;color:var(--accent);font-weight:600;text-decoration:underline}
#comments p{margin:4px 0;overflow-wrap:anywhere}
fieldset.verdict{border:1px solid var(--line);border-radius:8px;margin:12px 0;padding:8px 12px}
fieldset.verdict label{display:block;padding:3px 0}
#preview{width:100%;font-size:.8rem;background:var(--code-bg);color:var(--ink);border:1px solid var(--line);border-radius:6px}
#toast{min-height:1.5em;font-weight:600;color:var(--ok)}
dialog#node-modal{width:min(2000px,85vw);height:90vh;max-width:none;max-height:none;padding:0;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--ink);overflow:hidden}
dialog#node-modal[open]{display:flex;flex-direction:column}
dialog::backdrop{background:rgba(0,0,0,.5)}
.m-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 20px;border-bottom:1px solid var(--line);flex:none}
#m-crumbs ol{list-style:none;display:flex;flex-wrap:wrap;gap:2px 4px;margin:0;padding:0;font-size:.85rem}
#m-crumbs li+li::before{content:"\203A";color:var(--muted);margin-right:4px}
#m-crumbs button{border:none;background:none;padding:0;color:var(--accent);text-decoration:underline;max-width:34ch;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#m-crumbs button:disabled{color:var(--muted);text-decoration:none;cursor:default}
#m-body{overflow:auto;padding:20px 28px 32px;flex:1 1 auto}
#m-body>h2,#m-body>.kindlabel,#m-body>.chips{max-width:none}
.m-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px;margin-top:10px}
.m-grid.single{grid-template-columns:minmax(0,1fr)}
.col{min-width:0}
.col>*{max-width:75ch}
#m-body h2{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.kindlabel{font-size:.85rem;color:var(--muted);margin:0}
dl{margin:10px 0}
dt{font-weight:600;font-size:.88rem;color:var(--muted);margin-top:10px}
dd{margin:2px 0 0}
.clamp{display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden;margin:0}
.clamp.clampable{cursor:pointer}
.clamp.open{display:block;-webkit-line-clamp:unset}
.linkgroup h4{margin:12px 0 4px;font-size:.9rem;color:var(--muted)}
.linkgroup ul{list-style:none;margin:4px 0;padding:0}
.linkgroup li{margin:3px 0}
.linkgroup button{text-align:left;border:1px solid var(--line);width:100%;display:flex;gap:8px;align-items:baseline}
.linkgroup button .ttl{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0}
.cform{border-top:1px solid var(--line);margin-top:18px;padding-top:6px}
.cform label{display:block;font-weight:600;margin-top:10px}
.cform textarea{width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.saved{color:var(--ok);font-weight:600}
@media (max-width:900px){
.stage{height:60vh}
.mini{display:none}
dialog#node-modal{width:96vw;height:92vh}
.m-grid{grid-template-columns:minmax(0,1fr)}
#m-body{padding:14px 16px 24px}
.progress{margin-left:0;width:100%}
}
@media (prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}

.ocontent{margin:4px 0 12px 22px;max-width:80ch}
.card2{background:var(--bg);border:1px solid var(--line);border-left:5px solid var(--muted);border-radius:8px;padding:10px 14px;margin:10px 0}
.card2.k-requirement{border-left-color:var(--accent)}
.card2.k-task{border-left-color:var(--ok)}
.card2.k-test{border-left-color:var(--read-ink)}
.card2.k-decision,.card2.k-assumption{border-left-color:var(--gap-ink)}
.card2 header{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline}
.card2 .kl{font-size:.78rem;color:var(--muted);text-transform:none}
.card2 .ct{font-weight:600}
.card2 .chips{margin:6px 0}
.card2 dl{margin:6px 0}
.full{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}
.subrow{border-top:1px solid var(--line);padding:6px 0;margin-top:6px}
.subhead{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}
.subtext{overflow-wrap:anywhere}
.subtext .arrow{color:var(--muted)}
.strip{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:6px}
button.small{font-size:.8rem;padding:2px 9px}
button.secondary{background:none;color:var(--muted)}
.seenbox{font-size:.85rem;color:var(--muted);display:inline-flex;gap:4px;align-items:center}
.cblock{margin-top:6px}
.cform2 label{display:block;font-weight:600;margin-top:8px}
.cform2 textarea{display:block;width:100%;font:inherit;font-weight:400;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.comment-box{border-left:4px solid var(--accent);background:var(--panel);padding:6px 12px;margin:6px 0}
.comment-box p{margin:2px 0}
.tgroup{margin:14px 0}
.tgroup>h4{margin:0 0 4px;font-size:.9rem;color:var(--muted)}
.tindent{margin-left:22px;border-left:2px solid var(--line);padding-left:12px}
.gapnote{background:var(--gap-bg);color:var(--gap-ink);border-radius:6px;padding:6px 10px;margin:8px 0;font-weight:600}
#m-back{flex:none}
.m-head nav{flex:1 1 auto;min-width:0}
#m-title:focus,#m-title:focus-visible{outline:none}
"""

JS = r"""
(function () {
'use strict';
var meta = JSON.parse(document.getElementById('hrs-meta').textContent);
var S = meta.S, N = meta.nodes, G = meta.graph, KEY = 'hrs-review:' + meta.scope + ':' + meta.hash;
function $(s, r) { return (r || document).querySelector(s); }
function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
function fmt(t, o) { return t.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function clip(t, n) { return t.length > n ? t.slice(0, n - 1) + '…' : t; }
function label(k) { var n = N[k]; return n.id + ' ' + n.title; }

// ---------------------------------------------------------------- state kept in the browser
var state = { comments: [], verdict: '', seen: {} };
try {
  var raw = localStorage.getItem(KEY);
  if (raw) { var p = JSON.parse(raw); state.comments = p.comments || []; state.verdict = p.verdict || ''; state.seen = p.seen || {}; }
} catch (e) {}
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
function cmOf(k) { for (var i = 0; i < state.comments.length; i++) { if (state.comments[i].k === k) return state.comments[i]; } return null; }

var curK = null, curEl = null;
var search = $('#search'), filter = $('#filter');

// ---------------------------------------------------------------- cards: the content of a node, shown in full
var CLAMPED = { fld_why: 1, fld_findings: 1, fld_you_said: 1 };
function chipEl(text, cls) { return el('span', 'chip ' + (cls || ''), text); }
function clamp(text) {
  var p = el('p', 'clamp', text);
  p.addEventListener('click', toggleClamp);
  p.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleClamp.call(p); } });
  return p;
}
function toggleClamp() { if (!this.classList.contains('clampable')) return; var o = this.classList.toggle('open'); this.title = o ? S.js_show_less : S.js_show_more; }
function armClamps(root) {
  $$('.clamp', root).forEach(function (p) {
    if (p.scrollHeight > p.clientHeight + 2) { p.classList.add('clampable'); p.tabIndex = 0; p.setAttribute('role', 'button'); p.title = S.js_show_more; }
  });
}
function sameModal(node) { return modal.open && modal.contains(node); }
function seenBox(k) {
  var lab = el('label', 'seenbox'), cb = el('input'); cb.type = 'checkbox'; cb.checked = !!state.seen[k]; cb.setAttribute('data-seen-k', k);
  cb.addEventListener('change', function () { toggleSeen(k, cb.checked); });
  lab.appendChild(cb); lab.appendChild(document.createTextNode(' ' + S.js_seen));
  return lab;
}
function commentBlock(k) {
  var wrap = el('div', 'cblock'), shown = el('div', 'cshown'), form = el('div', 'cform2');
  wrap.setAttribute('data-ck', k); form.hidden = true;
  var l1 = el('label', '', S.box_wrong), t1 = el('textarea'); t1.rows = 3; t1.placeholder = S.box_wrong_ph;
  var l2 = el('label', '', S.box_change), t2 = el('textarea'); t2.rows = 3; t2.placeholder = S.box_change_ph;
  l1.appendChild(t1); l2.appendChild(t2);
  var row = el('div', 'actions'), sv = el('button', 'primary', S.box_save), rm = el('button', 'danger', S.box_remove), st = el('span', 'saved');
  sv.type = 'button'; rm.type = 'button'; st.setAttribute('role', 'status');
  sv.addEventListener('click', function () {
    var wrong = t1.value.trim(), change = t2.value.trim();
    if (!wrong) { t1.focus(); return; }
    var ex = cmOf(k);
    if (ex) { ex.wrong = wrong; ex.change = change; } else { state.comments.push({ k: k, wrong: wrong, change: change }); }
    save(); refreshMarks(k); renderPanel(); applyFilter(); st.textContent = S.js_saved;
  });
  rm.addEventListener('click', function () { removeComment(k); st.textContent = ''; });
  row.appendChild(sv); row.appendChild(rm); row.appendChild(st);
  [l1, l2, row].forEach(function (x) { form.appendChild(x); });
  wrap.refresh = function () {
    var c = cmOf(k); shown.textContent = '';
    if (c) {
      var b = el('div', 'comment-box'); b.appendChild(el('strong', '', S.js_comment_exists));
      b.appendChild(el('p', '', c.wrong)); if (c.change) b.appendChild(el('p', 'muted', '→ ' + c.change));
      shown.appendChild(b);
    }
    rm.hidden = !c; t1.value = c ? c.wrong : ''; t2.value = c ? c.change : '';
  };
  wrap.toggle = function (show) { form.hidden = show === undefined ? !form.hidden : !show; if (!form.hidden) t1.focus(); };
  wrap.appendChild(shown); wrap.appendChild(form); wrap.refresh();
  return wrap;
}
// the strip under a card or a row: looked at, comment, open. The comment form opens in place.
function strip(k, o) {
  o = o || {};
  var n = N[k], box = el('div', 'strip'), cb = null;
  box.appendChild(seenBox(k));
  var wrap = el('div', 'stripwrap');
  if (n.ed) {
    cb = commentBlock(k);
    var b = el('button', 'small', S.js_comment_short); b.type = 'button'; b.setAttribute('aria-label', S.js_card_comment + ': ' + n.id);
    b.addEventListener('click', function () { cb.toggle(); });
    box.appendChild(b);
  }
  if (o.open !== false) {
    var ob = el('button', 'small secondary', S.js_open); ob.type = 'button'; ob.setAttribute('aria-label', S.js_open + ': ' + label(k));
    ob.addEventListener('click', function () { if (sameModal(ob)) goNode(k); else openModal(k, { opener: ob }); });
    box.appendChild(ob);
  }
  wrap.appendChild(box);
  if (cb) wrap.appendChild(cb);
  wrap.commentBlock = cb;
  return wrap;
}
function fieldsEl(n) {
  var dl = el('dl');
  n.fields.forEach(function (f) {
    if (f[0] === 'fld_pass_criteria' && n.kind === 'test') return;
    dl.appendChild(el('dt', '', S[f[0]]));
    [].concat(f[1]).forEach(function (v) {
      var dd = el('dd'); dd.appendChild(CLAMPED[f[0]] ? clamp(v) : el('p', 'full', v)); dl.appendChild(dd);
    });
  });
  return dl.childNodes.length ? dl : null;
}
function commentName(s) {
  if (s.kind === 'criterion') return fmt(S.js_comment_criterion, { id: s.id });
  if (s.kind === 'step') return fmt(S.js_comment_step, { n: s.part.split(':')[1], id: s.id });
  return fmt(S.js_comment_ac, { id: s.id });
}
// a row inside a card: its comment control sits next to its own label. The card has the one control row.
function subRow(sk) {
  var s = N[sk], row = el('div', 'subrow k-' + s.kind), head = el('div', 'subhead'), body = el('div', 'subtext');
  row.setAttribute('data-row', sk);
  var cb = s.ed ? commentBlock(sk) : null;
  if (s.kind === 'acceptance') { head.appendChild(el('code', 'rid', s.id)); body.appendChild(el('span', 'full', s.title)); }
  else if (s.kind === 'criterion') { head.appendChild(el('strong', '', S.pass_criteria)); body.appendChild(el('span', 'full', s.fields[0][1])); }
  else {
    head.appendChild(el('strong', '', S.step.replace('{n}', s.part.split(':')[1])));
    body.appendChild(el('span', 'full', s.fields[0][1])); body.appendChild(el('span', 'arrow', ' \u2192 ')); body.appendChild(el('span', 'full', s.fields[1][1]));
  }
  if (cb) {
    var b = el('button', 'small', S.js_comment_short); b.type = 'button'; b.setAttribute('aria-label', commentName(s));
    b.addEventListener('click', function () { cb.toggle(); });
    head.appendChild(b);
  }
  row.appendChild(head); row.appendChild(body);
  if (cb) row.appendChild(cb);
  return row;
}
function cardEl(k, o) {
  o = o || {};
  var n = N[k], c = el('article', 'card2 k-' + n.kind);
  c.setAttribute('data-card', k);
  if (!o.noHead) {
    var h = el('header');
    h.appendChild(el('span', 'kl', S['kind_' + n.kind])); h.appendChild(el('code', 'rid', n.id)); h.appendChild(el('strong', 'ct', n.title));
    c.appendChild(h);
  }
  var chips = el('div', 'chips');
  n.chips.forEach(function (x) { if (x[0]) chips.appendChild(chipEl(x[0], x[1])); });
  n.gaps.forEach(function (g) { chips.appendChild(chipEl('⚠ ' + S[g], 'gap')); });
  if (n.closely) chips.appendChild(chipEl('◆ ' + S.mark_closely, 'closely'));
  if (chips.childNodes.length) c.appendChild(chips);
  var dl = fieldsEl(n); if (dl) c.appendChild(dl);
  if (n.kind !== 'requirement') n.subs.forEach(function (sk) { if (N[sk]) c.appendChild(subRow(sk)); });
  else n.subs.forEach(function (sk) { if (N[sk]) c.appendChild(subRow(sk)); });
  c.appendChild(strip(k, { open: o.open }));
  return c;
}
// a requirement: each acceptance criterion with the tests that name it, then the other tests, then the tasks
// returns [left, right]: the criteria with their tests on the left, the tasks on the right
function traceParts(k) {
  var n = N[k], left = el('div', 'trace'), right = el('div', 'trace');
  (n.trace || []).forEach(function (t) {
    if (t[0] === 'ac') {
      var g = el('section', 'tgroup');
      g.appendChild(cardEl(t[1]));
      var inner = el('div', 'tindent');
      if (!t[2].length) inner.appendChild(el('p', 'gapnote', '\u26A0 ' + S.js_ac_no_test));
      t[2].forEach(function (tk) { inner.appendChild(cardEl(tk)); });
      g.appendChild(inner); left.appendChild(g);
    } else if (t[2].length) {
      var g2 = el('section', 'tgroup');
      g2.appendChild(el('h4', '', S[t[0] === 'tests' ? 'rel_tests_other' : 'rel_tasks']));
      t[2].forEach(function (ck) { g2.appendChild(cardEl(ck)); });
      (t[0] === 'tests' ? left : right).appendChild(g2);
    }
  });
  return [left, right];
}
function traceEl(k) {
  var parts = traceParts(k), root = el('div', 'trace');
  while (parts[0].firstChild) root.appendChild(parts[0].firstChild);
  while (parts[1].firstChild) root.appendChild(parts[1].firstChild);
  return root;
}

// ---------------------------------------------------------------- the outline
var outline = $('#outline'), items = $$('#outline li'), byKey = {}, curLi = null;
items.forEach(function (li) { var k = li.getAttribute('data-k'); if (k && !byKey[k]) byKey[k] = li; });
function kids(li) { var ul = li.querySelector(':scope > ul'); return ul ? $$(':scope > li', ul) : []; }
function contentOf(li) { return li.querySelector(':scope > .ocontent'); }
function expandable(li) { return !!(li.querySelector(':scope > ul') || contentOf(li)); }
function parentLi(li) { return li.parentElement ? li.parentElement.closest('li') : null; }
function isOpen(li) { return li.getAttribute('aria-expanded') === 'true'; }
function fillContent(li, oc) {
  var k = li.getAttribute('data-k'); oc.setAttribute('data-filled', '1');
  oc.appendChild(N[k].kind === 'requirement' ? traceEl(k) : cardEl(k, { noHead: true }));
  armClamps(oc);
}
function setOpen(li, open) {
  var ul = li.querySelector(':scope > ul'), oc = contentOf(li);
  if (!ul && !oc) return;
  li.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (ul) ul.hidden = !open;
  if (oc) { oc.hidden = !open; if (open && !oc.getAttribute('data-filled')) fillContent(li, oc); }
}
function reveal(li) { for (var p = parentLi(li); p; p = parentLi(p)) { if (!isOpen(p)) setOpen(p, true); } }
function visibleItems() {
  return items.filter(function (li) {
    if (li.hidden) return false;
    for (var p = parentLi(li); p; p = parentLi(p)) { if (!isOpen(p) || p.hidden) return false; }
    return true;
  });
}
function selectLi(li, focus) {
  if (!li) return;
  if (curLi) { curLi.setAttribute('aria-selected', 'false'); curLi.tabIndex = -1; }
  curLi = li; li.setAttribute('aria-selected', 'true'); li.tabIndex = 0;
  if (focus !== false) li.focus({ preventScroll: true });
  li.scrollIntoView({ block: 'nearest' });
  var k = li.getAttribute('data-k');
  if (k) { curK = k; curEl = li; highlight(k); }
}
outline.addEventListener('click', function (e) {
  var line = e.target.closest('.line'); if (!line) return;
  var li = line.parentElement;
  if (e.target.classList.contains('tw')) { if (expandable(li)) setOpen(li, !isOpen(li)); selectLi(li); return; }
  selectLi(li);
  var k = li.getAttribute('data-k');
  if (k) openModal(k, { opener: li, li: li }); else if (expandable(li)) setOpen(li, !isOpen(li));
});
outline.addEventListener('keydown', function (e) {
  var li = e.target.closest('li'); if (!li || e.target !== li) return;
  var vis = visibleItems(), i = vis.indexOf(li), key = e.key, used = true;
  if (key === 'ArrowDown' || key === 'j') selectLi(vis[Math.min(i + 1, vis.length - 1)]);
  else if (key === 'ArrowUp' || key === 'k') selectLi(vis[Math.max(i - 1, 0)]);
  else if (key === 'Home') selectLi(vis[0]);
  else if (key === 'End') selectLi(vis[vis.length - 1]);
  else if (key === 'ArrowRight') { if (expandable(li) && !isOpen(li)) setOpen(li, true); else if (kids(li).length) selectLi(kids(li)[0]); }
  else if (key === 'ArrowLeft') { if (expandable(li) && isOpen(li)) setOpen(li, false); else if (parentLi(li)) selectLi(parentLi(li)); }
  else if (key === 'Enter' || key === ' ') { var k = li.getAttribute('data-k'); if (k) openModal(k, { opener: li, li: li }); else if (expandable(li)) setOpen(li, !isOpen(li)); }
  else used = false;
  if (used) e.preventDefault();
});
$('#expand-all').addEventListener('click', function () { items.forEach(function (li) { if (expandable(li)) setOpen(li, true); }); });
$('#collapse-all').addEventListener('click', function () { items.forEach(function (li) { if (expandable(li)) setOpen(li, false); }); });
if (items.length) { items[0].tabIndex = 0; }

// ---------------------------------------------------------------- the graph
var svg = $('#graph'), world = $('#world'), stage = $('#stage'), mini = $('#mini');
var gel = {}, gmeta = {}, bands = {}, view = { x: 0, y: 0, k: 1 }, totalH = 0, NS = 'http://www.w3.org/2000/svg';
$$('.gnode', svg).forEach(function (g) { gel[g.getAttribute('data-k')] = g; });
G.nodes.forEach(function (n) { gmeta[n.k] = n; });
G.bands.forEach(function (b) { b.el = $('.band[data-band="' + b.id.replace(/"/g, '') + '"]', svg); b.cy = 0; bands[b.id] = b; });
var out = {}, inn = {};
G.edges.forEach(function (e) { (out[e.a] = out[e.a] || []).push(e.b); (inn[e.b] = inn[e.b] || []).push(e.a); });
var edgeEls = $$('.edge', svg);

function layoutBands() {
  var y = 0;
  G.bands.forEach(function (b) {
    b.cy = y;
    b.el.setAttribute('transform', 'translate(0 ' + y + ')');
    b.el.classList.toggle('collapsed', !b.open);
    var tg = $('.lane-toggle', b.el);
    if (tg) { tg.setAttribute('aria-expanded', b.open ? 'true' : 'false'); $('text', tg).textContent = b.open ? '−' : '+'; }
    y += (b.open ? b.h : b.ch) + G.gap;
  });
  totalH = Math.max(0, y - G.gap);
  drawMini();
}
function absPos(k) { var n = gmeta[k], b = bands[n.band]; return { x: n.x, y: n.y + b.cy, w: n.w, h: n.h }; }
function shown(k) { var n = gmeta[k]; if (!n) return false; var b = bands[n.band]; return b.open || n.role === 'head'; }
function applyView() {
  world.setAttribute('transform', 'translate(' + view.x + ' ' + view.y + ') scale(' + view.k + ')');
  updateMiniView();
}
function size() { var r = svg.getBoundingClientRect(); return { w: r.width, h: r.height }; }
function fit(min) {
  var s = size(), cw = G.w + G.pad, ch = totalH + G.pad;
  var k = Math.min(s.w / (cw + G.pad), s.h / (ch + G.pad), 1);
  if (min) k = Math.max(k, min);
  view.k = k; view.x = G.pad * k + Math.max(0, (s.w - (cw + G.pad) * k) / 2); view.y = G.pad * k * 0.5;
  applyView();
}
function zoomAt(cx, cy, f) {
  var r = svg.getBoundingClientRect(), px = cx - r.left, py = cy - r.top;
  var nk = Math.max(0.12, Math.min(2.5, view.k * f)), q = nk / view.k;
  view.x = px - (px - view.x) * q; view.y = py - (py - view.y) * q; view.k = nk; applyView();
}
function zoomCenter(f) { var r = svg.getBoundingClientRect(); zoomAt(r.left + r.width / 2, r.top + r.height / 2, f); }
function centerOn(k) {
  var a = absPos(k), s = size();
  view.x = s.w / 2 - (a.x + a.w / 2) * view.k; view.y = s.h / 2 - (a.y + a.h / 2) * view.k; applyView();
}
function ensureVisible(k) {
  var a = absPos(k), s = size(), m = 24;
  var l = view.x + a.x * view.k, t = view.y + a.y * view.k, r = l + a.w * view.k, b = t + a.h * view.k;
  if (l < m) view.x += m - l; else if (r > s.w - m) view.x -= r - (s.w - m);
  if (t < m) view.y += m - t; else if (b > s.h - m) view.y -= b - (s.h - m);
  applyView();
}
$('#zoom-in').addEventListener('click', function () { zoomCenter(1.25); });
$('#zoom-out').addEventListener('click', function () { zoomCenter(0.8); });
$('#zoom-fit').addEventListener('click', function () { fit(0); });
svg.addEventListener('wheel', function (e) { e.preventDefault(); zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.12 : 1 / 1.12); }, { passive: false });
var pointers = {}, drag = null, pinch = null;
svg.addEventListener('pointerdown', function (e) {
  if (e.target.closest('.gnode') || e.target.closest('.lane-toggle')) return;
  pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
  svg.setPointerCapture(e.pointerId);
  var ids = Object.keys(pointers);
  if (ids.length === 1) drag = { x: e.clientX, y: e.clientY };
  else if (ids.length === 2) { drag = null; var a = pointers[ids[0]], b = pointers[ids[1]]; pinch = Math.hypot(a.x - b.x, a.y - b.y); }
  svg.classList.add('panning');
});
svg.addEventListener('pointermove', function (e) {
  if (!pointers[e.pointerId]) return;
  pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
  var ids = Object.keys(pointers);
  if (ids.length === 1 && drag) { view.x += e.clientX - drag.x; view.y += e.clientY - drag.y; drag = { x: e.clientX, y: e.clientY }; applyView(); }
  else if (ids.length === 2 && pinch) {
    var a = pointers[ids[0]], b = pointers[ids[1]], d = Math.hypot(a.x - b.x, a.y - b.y);
    zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / pinch); pinch = d;
  }
});
function endPointer(e) { delete pointers[e.pointerId]; drag = null; pinch = null; if (!Object.keys(pointers).length) svg.classList.remove('panning'); }
svg.addEventListener('pointerup', endPointer);
svg.addEventListener('pointercancel', endPointer);

function pathSet(k) {
  var seen = {}; seen[k] = true;
  [out, inn].forEach(function (adj) {
    var stack = [k], done = {};
    while (stack.length) { var c = stack.pop(); if (done[c]) continue; done[c] = true; (adj[c] || []).forEach(function (n) { seen[n] = true; stack.push(n); }); }
  });
  return seen;
}
function highlight(k) {
  svg.classList.remove('dimmed');
  $$('.hl', svg).forEach(function (n) { n.classList.remove('hl'); });
  if (!k || !gel[k]) return;
  var set = pathSet(k);
  svg.classList.add('dimmed');
  Object.keys(set).forEach(function (n) { if (gel[n]) gel[n].classList.add('hl'); });
  edgeEls.forEach(function (e) { if (set[e.getAttribute('data-a')] && set[e.getAttribute('data-b')]) e.classList.add('hl'); });
  gel[k].classList.add('hl', 'sel');
  $$('.sel', svg).forEach(function (n) { if (n !== gel[k]) n.classList.remove('sel'); });
}
svg.addEventListener('mouseover', function (e) { var g = e.target.closest('.gnode'); if (g) highlight(g.getAttribute('data-k')); });
svg.addEventListener('mouseout', function (e) { if (e.target.closest('.gnode')) highlight(curK); });
svg.addEventListener('focusin', function (e) { var g = e.target.closest('.gnode'); if (g) { var k = g.getAttribute('data-k'); curK = k; curEl = g; highlight(k); } });
svg.addEventListener('click', function (e) {
  var tg = e.target.closest('.lane-toggle');
  if (tg) { toggleBand(tg.getAttribute('data-band')); return; }
  var g = e.target.closest('.gnode');
  if (!g) return;
  var k = g.getAttribute('data-k'); curK = k; curEl = g; highlight(k);
  g.focus({ preventScroll: true });
  openModal(k, { opener: g });
});
function toggleBand(id) {
  var b = bands[id]; if (!b) return;
  b.open = !b.open; layoutBands(); applyFilter();
}
function visibleNodes() { return G.nodes.filter(function (n) { return shown(n.k); }); }
function nearest(k, dir) {
  var a = absPos(k), ax = a.x + a.w / 2, ay = a.y + a.h / 2, best = null, bs = 1e12;
  visibleNodes().forEach(function (n) {
    if (n.k === k) return;
    var b = absPos(n.k), dx = b.x + b.w / 2 - ax, dy = b.y + b.h / 2 - ay, along, across;
    if (dir === 'ArrowRight') { along = dx; across = Math.abs(dy); }
    else if (dir === 'ArrowLeft') { along = -dx; across = Math.abs(dy); }
    else if (dir === 'ArrowDown') { along = dy; across = Math.abs(dx); }
    else { along = -dy; across = Math.abs(dx); }
    if (along <= 4) return;
    var s = along + across * 2.5;
    if (s < bs) { bs = s; best = n.k; }
  });
  return best;
}
function focusGraph(k) {
  if (!gel[k]) return;
  $$('.gnode[tabindex="0"]', svg).forEach(function (g) { g.tabIndex = -1; });
  gel[k].tabIndex = 0; gel[k].focus({ preventScroll: true });
  curK = k; curEl = gel[k]; ensureVisible(k); highlight(k);
}
svg.addEventListener('keydown', function (e) {
  var g = e.target.closest('.gnode'), tg = e.target.closest('.lane-toggle');
  if (tg && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggleBand(tg.getAttribute('data-band')); return; }
  if (!g) return;
  var k = g.getAttribute('data-k');
  if (e.key.indexOf('Arrow') === 0) { e.preventDefault(); var t = nearest(k, e.key); if (t) focusGraph(t); }
  else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openModal(k, { opener: g }); }
  else if (e.key === '+' || e.key === '=') zoomCenter(1.25);
  else if (e.key === '-') zoomCenter(0.8);
  else if (e.key === '0') fit(0);
});
$$('.lane-toggle', svg).forEach(function (t) { t.tabIndex = 0; });
var firstNode = G.nodes.length ? gel[G.nodes[0].k] : null;
if (firstNode) firstNode.tabIndex = 0;

function mkr(tag, attrs) { var e = document.createElementNS(NS, tag); Object.keys(attrs).forEach(function (a) { e.setAttribute(a, attrs[a]); }); return e; }
var miniView = null;
function drawMini() {
  mini.textContent = '';
  var w = G.w + G.pad * 2, h = totalH + G.pad * 2;
  mini.setAttribute('viewBox', (-G.pad) + ' ' + (-G.pad) + ' ' + w + ' ' + h);
  G.nodes.forEach(function (n) {
    if (!shown(n.k) || n.role === 'criterion') return;
    var a = absPos(n.k);
    mini.appendChild(mkr('rect', { x: a.x, y: a.y, width: a.w, height: a.h, rx: 6, 'class': 'mn mn-' + n.role + (gel[n.k].classList.contains('gap') ? ' gap' : '') }));
  });
  miniView = mkr('rect', { 'class': 'mv', rx: 6 });
  mini.appendChild(miniView);
  updateMiniView();
}
function updateMiniView() {
  if (!miniView) return;
  var s = size();
  miniView.setAttribute('x', -view.x / view.k); miniView.setAttribute('y', -view.y / view.k);
  miniView.setAttribute('width', s.w / view.k); miniView.setAttribute('height', s.h / view.k);
}
function miniMove(e) {
  var pt = mini.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
  var p = pt.matrixTransform(mini.getScreenCTM().inverse()), s = size();
  view.x = s.w / 2 - p.x * view.k; view.y = s.h / 2 - p.y * view.k; applyView();
}
var miniDown = false;
mini.addEventListener('pointerdown', function (e) { miniDown = true; mini.setPointerCapture(e.pointerId); miniMove(e); });
mini.addEventListener('pointermove', function (e) { if (miniDown) miniMove(e); });
mini.addEventListener('pointerup', function () { miniDown = false; });

// ---------------------------------------------------------------- tabs
var tabs = { graph: $('#tab-graph'), outline: $('#tab-outline') }, panels = { graph: $('#panel-graph'), outline: $('#panel-outline') };
var fitted = false;
function showTab(name) {
  Object.keys(tabs).forEach(function (n) {
    var on = n === name;
    tabs[n].setAttribute('aria-selected', on ? 'true' : 'false'); tabs[n].tabIndex = on ? 0 : -1; panels[n].hidden = !on;
  });
  if (name === 'graph' && !fitted) { fitted = true; fit(0.55); }
  if (name === 'outline') fillVisible();
}
Object.keys(tabs).forEach(function (n) {
  tabs[n].addEventListener('click', function () { showTab(n); });
  tabs[n].addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { var o = n === 'graph' ? 'outline' : 'graph'; showTab(o); tabs[o].focus(); e.preventDefault(); }
  });
});
function currentTab() { return panels.graph.hidden ? 'outline' : 'graph'; }
function jumpTo(k) {
  if (currentTab() === 'graph') {
    var n = gmeta[k];
    if (n && !bands[n.band].open) { bands[n.band].open = true; layoutBands(); }
    if (gel[k]) { centerOn(k); focusGraph(k); }
  } else if (byKey[k]) { if (byKey[k].hidden) { filter.value = 'all'; search.value = ''; applyFilter(); } reveal(byKey[k]); selectLi(byKey[k]); }
}
function fillVisible() {
  visibleItems().forEach(function (li) { var oc = contentOf(li); if (oc && !oc.hidden && !oc.getAttribute('data-filled')) fillContent(li, oc); });
}

// ---------------------------------------------------------------- looked at, comments, marks and progress
function refreshMarks(k) {
  var c = cmOf(k), seen = !!state.seen[k];
  $$('#outline li[data-k]').forEach(function (li) {
    if (li.getAttribute('data-k') !== k) return;
    var line = li.querySelector(':scope > .line'), cm = line.querySelector('.cm'), sn = line.querySelector('.seen');
    cm.hidden = !c; cm.textContent = c ? '✎ ' + fmt(S.js_comments_n, { n: 1 }) : '';
    sn.hidden = !seen; sn.textContent = seen ? '✓ ' + S.js_seen : '';
  });
  var g = gel[k];
  if (g) {
    g.classList.toggle('seen', seen); g.classList.toggle('cm', !!c);
    var m = $('.g-marks', g); if (m) m.textContent = (seen ? '✓' : '') + (c ? ' ✎' : '');
    g.setAttribute('aria-label', label(k) + (seen ? ', ' + S.js_seen : '') + (c ? ', ' + fmt(S.js_comments_n, { n: 1 }) : ''));
  }
  $$('input[data-seen-k="' + k + '"]').forEach(function (cb) { cb.checked = seen; });
  $$('[data-ck="' + k + '"]').forEach(function (w) { if (w.refresh) w.refresh(); });
}
function toggleSeen(k, on) { if (on) state.seen[k] = true; else delete state.seen[k]; save(); refreshMarks(k); progress(); applyFilter(); }
function trackable(k) { return N[k].kind !== 'criterion' && N[k].kind !== 'step'; }
function progress() {
  var keys = Object.keys(N).filter(trackable), a = 0, cb = 0, cc = 0;
  keys.forEach(function (k) { var s = !!state.seen[k]; if (s) a++; if (N[k].closely) { cb++; if (s) cc++; } });
  var t = fmt(S.js_progress, { a: a, b: keys.length });
  if (cb) t += ' \u00B7 ' + fmt(S.js_progress_closely, { a: cc, b: cb });
  $('#progress').textContent = t;
}

// ---------------------------------------------------------------- filter and search (both tabs)
var timer = null;
function nodeText(n) {
  var own = n.id + ' ' + n.title + ' ' + n.fields.map(function (f) { return [].concat(f[1]).join(' '); }).join(' ');
  return own + ' ' + (n.subs || []).map(function (s) { return N[s] ? N[s].id + ' ' + N[s].title + ' ' + N[s].fields.map(function (f) { return [].concat(f[1]).join(' '); }).join(' ') : ''; }).join(' ');
}
function matchOne(k) {
  var n = N[k], q = search.value.trim().toLowerCase(), f = filter.value;
  if (!n) return false;
  if (f === 'gaps' && !n.gaps.length) return false;
  if (f === 'closely' && !n.closely) return false;
  if (f === 'unseen' && state.seen[k]) return false;
  if (f === 'mine' && !cmOf(k)) return false;
  if (q && nodeText(n).toLowerCase().indexOf(q) < 0) return false;
  return true;
}
function matches(k) {
  if (matchOne(k)) return true;
  var n = N[k]; if (!n) return false;
  var f = filter.value;
  if (f === 'mine' || f === 'unseen') return (n.subs || []).some(function (s) { return N[s] && matchOne(s); }) && f === 'mine';
  return false;
}
function applyFilter() {
  var active = !!(search.value.trim() || filter.value !== 'all'), shownN = 0;
  function walk(li) {
    var any = false;
    kids(li).forEach(function (c) { if (walk(c)) any = true; });
    var k = li.getAttribute('data-k'), self = k ? matches(k) : false, show = !active || self || any;
    li.hidden = !show;
    if (active && any) setOpen(li, true);
    if (show && self && active) shownN++;
    return show;
  }
  $$(':scope > li', outline).forEach(walk);
  Object.keys(gel).forEach(function (k) { gel[k].classList.toggle('nomatch', active && !matchOne(k)); });
  var none = $('#none');
  if (!none) { none = el('p', 'muted', S.js_none); none.id = 'none'; $('#viewer .tabs').insertAdjacentElement('afterend', none); }
  none.hidden = !active || shownN > 0;
}
search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(applyFilter, 120); });
filter.addEventListener('change', applyFilter);

// ---------------------------------------------------------------- the modal
var modal = $('#node-modal'), mbody = $('#m-body'), mcrumbs = $('#m-crumbs'), mback = $('#m-back');
var opener = null, modalK = null, trail = [], startLi = null;
function chainOf(li) { var chain = []; for (var e = li; e; e = parentLi(e)) chain.unshift(e); return chain; }
function openModal(k, o) {
  o = o || {};
  if (!N[k]) return;
  if (!modal.open) {
    opener = o.opener || document.activeElement;
    if (modal.showModal) modal.showModal(); else modal.setAttribute('open', '');
  }
  trail = [k]; startLi = o.li || byKey[k] || null;
  modalK = k; curK = k; highlight(k);
  renderModal(k, !!o.comment);
}
function goNode(k) {
  if (!N[k] || k === modalK) return;
  trail.push(k); modalK = k; curK = k; highlight(k);
  renderModal(k, false);
}
function backNode() {
  if (trail.length < 2) return;
  trail.pop(); modalK = trail[trail.length - 1]; curK = modalK; highlight(modalK);
  renderModal(modalK, false);
}
function closeModal() { if (modal.close) modal.close(); else { modal.removeAttribute('open'); afterClose(); } }
function afterClose() {
  var target = opener && document.contains(opener) && opener.getClientRects().length ? opener : (curEl && document.contains(curEl) ? curEl : null);
  if (target) target.focus({ preventScroll: true });
  modalK = null; startLi = null; opener = null; trail = [];
}
modal.addEventListener('close', afterClose);
modal.addEventListener('click', function (e) { if (e.target === modal) closeModal(); });
modal.addEventListener('keydown', function (e) { if (e.altKey && e.key === 'ArrowLeft') { e.preventDefault(); backNode(); } });
$('#m-close').addEventListener('click', closeModal);
mback.addEventListener('click', backNode);
function crumbButton(text, fn) { var b = el('button', '', clip(text, 48)); b.type = 'button'; if (fn) b.addEventListener('click', fn); else b.disabled = true; var li = el('li'); li.appendChild(b); return li; }
function renderCrumbs() {
  mcrumbs.textContent = '';
  var ol = el('ol');
  if (startLi) {
    chainOf(startLi).slice(0, -1).forEach(function (c) {
      var ck = c.getAttribute('data-k');
      ol.appendChild(crumbButton(ck ? label(ck) : c.querySelector('.ttl').textContent, ck ? function () { openModal(ck, { li: c }); } : null));
    });
  }
  trail.forEach(function (tk, i) {
    var last = i === trail.length - 1;
    ol.appendChild(crumbButton(label(tk), last ? null : function () { trail = trail.slice(0, i + 1); modalK = tk; curK = tk; highlight(tk); renderModal(tk, false); }));
  });
  mcrumbs.appendChild(ol);
  mback.disabled = trail.length < 2;
}
function linkButton(lk) {
  var it = el('li'), b = el('button'); b.type = 'button';
  b.appendChild(el('span', 'rid', N[lk].id)); b.appendChild(el('span', 'ttl', N[lk].title));
  b.addEventListener('click', function () { goNode(lk); });
  it.appendChild(b); return it;
}
var LEFT_LINKS = { depends_on: 1, dependents: 1 };
function sideOf(n, rel) {
  if (n.kind === 'task') return LEFT_LINKS[rel.replace('rel_', '')] ? 'left' : 'right';
  if (n.kind === 'acceptance') return rel === 'rel_requirement' ? 'left' : 'right';
  return 'right';
}
function renderModal(k, focusComment) {
  var n = N[k];
  mbody.textContent = '';
  renderCrumbs();
  mbody.appendChild(el('p', 'kindlabel', S['kind_' + n.kind]));
  var h = el('h2'); h.id = 'm-title'; h.tabIndex = -1; h.appendChild(el('code', 'rid', n.id)); h.appendChild(document.createTextNode(' ' + n.title));
  mbody.appendChild(h);
  var chips = el('div', 'chips');
  n.chips.forEach(function (c) { if (c[0]) chips.appendChild(chipEl(c[0], c[1])); });
  n.gaps.forEach(function (g) { chips.appendChild(chipEl('\u26A0 ' + S[g], 'gap')); });
  if (n.closely) chips.appendChild(chipEl('\u25C6 ' + S.mark_closely, 'closely'));
  if (chips.childNodes.length) mbody.appendChild(chips);
  var grid = el('div', 'm-grid'), left = el('div', 'col'), right = el('div', 'col');
  grid.appendChild(left); grid.appendChild(right); mbody.appendChild(grid);
  var dl = fieldsEl(n); if (dl) left.appendChild(dl);
  if (n.kind === 'test') n.subs.forEach(function (sk) { if (N[sk]) left.appendChild(subRow(sk)); });
  var own = strip(k, { open: false });
  left.appendChild(own);
  if (!n.ed && n.scope !== meta.scope) left.appendChild(el('p', 'muted', S.js_read_only));
  if (n.kind === 'requirement') {
    var parts = traceParts(k); left.appendChild(parts[0]); right.appendChild(parts[1]);
  } else if (n.kind === 'feature' || n.kind === 'group') {
    n.links.forEach(function (l) {
      var g = el('div', 'linkgroup'); g.appendChild(el('h4', '', S[l[0]]));
      var ul = el('ul'); l[1].forEach(function (lk) { if (N[lk]) ul.appendChild(linkButton(lk)); });
      g.appendChild(ul); left.appendChild(g);
    });
  } else {
    n.links.forEach(function (l) {
      var g = el('section', 'tgroup'); g.appendChild(el('h4', '', S[l[0]]));
      l[1].forEach(function (lk) { if (N[lk]) g.appendChild(cardEl(lk)); });
      (sideOf(n, l[0]) === 'left' ? left : right).appendChild(g);
    });
  }
  if (!right.childNodes.length) grid.classList.add('single');
  mbody.scrollTop = 0;
  armClamps(mbody);
  if (focusComment && own.commentBlock) own.commentBlock.toggle(true); else h.focus({ preventScroll: true });
}

// ---------------------------------------------------------------- the review panel (drawer)
var drawer = $('#review-panel'), toggle = $('#review-toggle');
function setDrawer(open) {
  drawer.hidden = !open; toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (open) $('#drawer-close').focus(); else toggle.focus();
}
toggle.addEventListener('click', function () { setDrawer(drawer.hidden); });
$('#drawer-close').addEventListener('click', function () { setDrawer(false); });
function removeComment(k) {
  state.comments = state.comments.filter(function (c) { return c.k !== k; });
  save(); refreshMarks(k); renderPanel(); applyFilter();
}
function renderPanel() {
  var ol = $('#comments'); ol.textContent = '';
  state.comments.forEach(function (c) {
    if (!N[c.k]) return;
    var li = el('li'), b = el('button', 'lbl', label(c.k)); b.type = 'button';
    b.addEventListener('click', function () { jumpTo(c.k); openModal(c.k, { opener: b }); });
    li.appendChild(b);
    li.appendChild(el('p', '', c.wrong));
    if (c.change) li.appendChild(el('p', 'muted', '→ ' + c.change));
    var eb = el('button', '', S.js_edit); eb.type = 'button'; eb.addEventListener('click', function () { jumpTo(c.k); openModal(c.k, { opener: eb, comment: true }); });
    var rb = el('button', 'danger', S.js_remove); rb.type = 'button'; rb.addEventListener('click', function () { removeComment(c.k); });
    li.appendChild(eb); li.appendChild(document.createTextNode(' ')); li.appendChild(rb);
    ol.appendChild(li);
  });
  $('#panel-empty').hidden = state.comments.length > 0;
  $('#panel-count').textContent = String(state.comments.length);
  $('#preview').value = blockText();
}
function partLabel(n) {
  if (!n.part) return '';
  if (n.part === 'criteria') return S.pass_criteria;
  return fmt(S.step, { n: n.part.split(':')[1] });
}
function oneLine(t) { return t.replace(/=>/g, '->').replace(/\[hrs review/gi, '(hrs review').replace(/\s+/g, ' ').trim(); }
function blockText() {
  var lines = ['[hrs review ' + meta.scope + ' plan:' + meta.hash + ']'];
  state.comments.forEach(function (c) {
    var n = N[c.k]; if (!n) return;
    var part = partLabel(n);
    lines.push('- ' + n.id + (part ? ' (' + part + ')' : '') + ': ' + oneLine(c.wrong) + (c.change ? ' => ' + oneLine(c.change) : ''));
  });
  if (state.verdict) lines.push(S.verdict_key + ': ' + (state.verdict === 'approve' ? S.word_approve : S.word_changes));
  return lines.join('\n');
}
$$('input[name=verdict]').forEach(function (r) {
  r.checked = r.value === state.verdict;
  r.addEventListener('change', function () { state.verdict = r.value; save(); $('#preview').value = blockText(); });
});
function toast(t) { $('#toast').textContent = t; }
$('#copy').addEventListener('click', function () {
  if (!state.verdict) { toast(S.js_need_verdict); return; }
  if (state.verdict === 'changes' && !state.comments.length) { toast(S.js_need_comment); return; }
  var text = blockText();
  function fallback() {
    var ta = $('#preview'); ta.value = text; ta.focus(); ta.select();
    var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
    toast(ok ? S.js_copied : S.js_copy_failed);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(function () { toast(S.js_copied); }, fallback);
  } else { fallback(); }
});

// ---------------------------------------------------------------- global keys and links
document.addEventListener('click', function (e) {
  var a = e.target.closest('a[data-k]');
  if (a) { e.preventDefault(); openModal(a.getAttribute('data-k'), { opener: a }); return; }
  var go = e.target.closest('a[href="#review-panel"]');
  if (go) { e.preventDefault(); setDrawer(true); }
});
document.addEventListener('keydown', function (e) {
  var t = e.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT');
  if (e.key === 'Escape') {
    if (modal.open) return;
    if (t === search) { search.value = ''; applyFilter(); search.blur(); return; }
    if (!drawer.hidden) setDrawer(false);
    return;
  }
  if (typing || e.ctrlKey || e.metaKey || e.altKey || modal.open) return;
  if (e.key === '/') { e.preventDefault(); search.focus(); search.select(); }
  else if (e.key === 'c' && curK) { e.preventDefault(); openModal(curK, { opener: curEl || document.activeElement, comment: true }); }
  else if (e.key === 'x' && curK) { e.preventDefault(); toggleSeen(curK, !state.seen[curK]); }
});

// ---------------------------------------------------------------- start
layoutBands();
Object.keys(N).forEach(function (k) { if (state.seen[k] || cmOf(k)) refreshMarks(k); });
progress(); renderPanel();
window.addEventListener('resize', function () { updateMiniView(); });
fitted = true; fit(0.55);
fillVisible();
})();
"""
