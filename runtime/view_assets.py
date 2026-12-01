"""CSS and script of the review page. No string a human reads is written here: the script reads them from the
table of the page's language (`hrs-meta`, key `S`)."""

CSS = r"""
:root{--surface:#FFFFFF;--focus:#F6F6F7;--line:#E6E7EA;--strong:#C9CED6;--text:#15171C;--text2:#525866;--text3:#868C98;
--accent:#B4441C;--on-accent:#FFFFFF;--gap:#9A5B00;
--sans:"IBM Plex Sans KR",Pretendard,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif;
--mono:"IBM Plex Mono",ui-monospace,Consolas,monospace}
@media (prefers-color-scheme:dark){:root{--surface:#1A1C1F;--focus:#1F2124;--line:#2A2C30;--strong:#3D4148;--text:#ECEDEF;
--text2:#A9AEB7;--text3:#757A85;--accent:#E5713F;--on-accent:#1A0E08;--gap:#F2B84B}}
*{box-sizing:border-box}
html{color-scheme:light dark}
body{margin:0;background:var(--surface);color:var(--text);font:15px/1.6 var(--sans);word-break:keep-all;overflow-wrap:break-word}
[hidden]{display:none!important}
code,kbd,.id,.fid{font-family:var(--mono);font-size:12px}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}
a{color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:8px;top:-60px;background:var(--accent);color:var(--on-accent);padding:6px 10px;border-radius:6px;z-index:50}
.skip:focus{top:8px}
.top{display:flex;align-items:center;gap:14px;height:56px;padding:0 40px;border-bottom:1px solid var(--line);background:var(--surface);position:sticky;top:0;z-index:20}
.fid{color:var(--text3);letter-spacing:.02em}
.top h1{margin:0;font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.gate{font-size:13px;color:var(--text2);white-space:nowrap}
.sp{flex:1}
.link{font-size:13px;color:var(--text2);text-decoration:none;padding:4px 0}
.link:hover{color:var(--text)}
.body{display:grid;grid-template-columns:280px minmax(0,860px);gap:48px;padding:0 40px;max-width:1240px;margin:0 auto}
.rail{position:sticky;top:56px;align-self:start;height:calc(100vh - 56px - 72px);padding:40px 0 20px;overflow:auto}
.rail .cap{font-size:12px;color:var(--text3);margin:0 0 14px}
.step{display:flex;align-items:center;gap:10px;height:40px;padding:0 6px 0 12px;text-decoration:none;color:var(--text2);border-left:2px solid transparent;font-size:14px}
.step .sn{font:12px var(--mono);color:var(--text3);width:14px}
.step .stt{flex:1}
.step .sc{font:12px var(--mono);color:var(--text3)}
.step .sc.done{color:var(--text2)}
.step.cur{background:var(--focus);border-left-color:var(--accent);color:var(--text);font-weight:600}
.prog{margin:26px 0 0 12px;font-size:13px;color:var(--text2)}
.pbar{height:2px;background:var(--line);margin-top:8px}
.pbar i{display:block;height:2px;background:var(--text3);width:0}
.keys{margin:26px 0 0 12px;display:grid;gap:8px;font-size:13px;color:var(--text3)}
.keys span{display:flex;gap:10px;align-items:center}
kbd{min-width:22px;text-align:center;border:1px solid var(--line);border-radius:4px;padding:0 6px;color:var(--text2);background:none}
main{padding:40px 0 120px;min-width:0}
.cap{font-size:12px;color:var(--text3)}
.lead{margin:0 0 56px}
.lead blockquote{margin:8px 0 14px;color:var(--text2);font-size:15px}
.lead .big{margin:0;font-size:22px;font-weight:600;line-height:1.5}
.sec{margin:0 0 56px}
.sh{display:flex;align-items:baseline;gap:12px}
.sh .sn{font:12px var(--mono);color:var(--text3);width:16px}
.sh h2{margin:0;font-size:18px;font-weight:600;flex:1}
.cnt{font:12px var(--mono);color:var(--text3)}
.hint{margin:6px 0 14px 28px;font-size:14px;color:var(--text2)}
.rows{border-top:1px solid var(--line)}
.row{position:relative;display:grid;grid-template-columns:20px minmax(0,1fr) auto;column-gap:12px;padding:14px 16px 14px 16px;border-bottom:1px solid var(--line);border-left:2px solid transparent}
.row.focus{background:var(--focus);border-left-color:var(--accent)}
.row:focus{outline:none}
.row.static{padding-left:48px}
.glyph{width:20px;height:20px;margin-top:2px;display:block}
.glyph svg{display:none;width:18px;height:18px;fill:none;stroke:var(--text3);stroke-width:1.3;stroke-linecap:round;stroke-linejoin:round}
.row[data-state=empty] .g-empty,.row[data-state=ok] .g-ok,.row[data-state=cm] .g-cm,.row[data-state=gap] .g-gap{display:block}
.row[data-state=cm] .glyph svg{stroke:var(--accent)}
.row[data-state=gap] .glyph svg{stroke:var(--gap)}
.row.static .glyph{visibility:hidden}
.line{display:flex;gap:10px;align-items:baseline}
.id{color:var(--text3);white-space:nowrap}
.tag{font-size:12px;color:var(--text3)}
.stmt{font-size:15px}
.meta{font-size:13px;color:var(--text3);margin-top:2px}
.gapmsg{font-size:13px;color:var(--gap);margin-top:2px;font-weight:600}
.acts{display:flex;gap:18px;align-items:flex-start;font-size:13px;color:var(--text3);white-space:nowrap}
.act:hover{color:var(--text)}
.act.on{color:var(--text2)}
.act.cm,.act[data-act=comment].cm{color:var(--accent);font-weight:600}
.act[data-act=enter]{color:var(--accent);font-weight:600}
.sub{display:grid;grid-template-columns:200px minmax(0,1fr);gap:12px;margin:10px 0 0 14px;padding-left:12px;border-left:2px solid var(--line)}
.subl{display:flex;flex-direction:column;gap:2px}
.subl code{color:var(--text2)}
.sm{font-size:12px;color:var(--text3)}
.subr{font-size:14px}
.crit{margin-right:8px}
.muted{color:var(--text3);margin-right:8px}
.res{font-weight:600;font-size:14px}
.res-fail,.res-stale,.res-none,.res-notrun{color:var(--accent)}
.sub.final{grid-template-columns:200px minmax(0,1fr)}
.steps{margin:6px 0 0;padding:0;list-style:none;font-size:13px;color:var(--text2)}
.steps li{padding:2px 0}
.steps .sn{font:12px var(--mono);color:var(--text3);margin-right:6px}
.steps .ar{color:var(--text3)}
.subact{font-size:12px;color:var(--text3);margin-left:8px;opacity:0}
.sub:hover .subact,.row.focus .subact,.subact:focus-visible,.steps li:hover .subact{opacity:1}
.subact:hover{color:var(--accent)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:24px}
.two p{margin:2px 0}
.round .line{align-items:baseline}
.resp{margin:10px 0 0 0;padding-left:12px;border-left:2px solid var(--accent)}
.resp.none{border-left-color:var(--strong);color:var(--text3);font-size:14px}
.changed{font-weight:600}
.before{color:var(--text3);text-decoration:line-through;margin-top:4px;font-size:14px}
.after{margin-top:2px;font-size:14px}
.cmshow{margin-top:8px;font-size:13px;color:var(--text2)}
.cmline code{color:var(--accent)}
.cform{grid-column:2 / 4;margin:12px 0 0;border:1px solid var(--accent);border-radius:6px;padding:14px 16px;background:none}
.cf-head{display:flex;gap:12px;align-items:center;margin-bottom:8px}
.cf-target{font-size:13px;color:var(--accent);font-weight:600}
.cform select{font:13px var(--mono);color:var(--text2);background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:2px 6px;max-width:60%}
.cform label{display:block;font-size:12px;color:var(--text3);margin-top:8px}
.cform textarea{display:block;width:100%;margin-top:4px;font:15px/1.6 var(--sans);color:var(--text);background:var(--surface);border:0;border-bottom:1px solid var(--strong);padding:4px 0;resize:vertical}
.cform textarea:focus{outline:none;border-bottom-color:var(--accent)}
.cf-act{display:flex;gap:16px;align-items:center;margin-top:12px}
.btn{font-size:14px;padding:6px 16px;border:1px solid var(--strong);border-radius:6px;background:none;color:var(--text)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent);font-weight:600}
.btn.text{border-color:transparent;color:var(--text2);padding:6px 4px}
.btn:disabled{background:var(--focus);border-color:var(--line);color:var(--text3);cursor:not-allowed}
.fold{display:flex;gap:10px;align-items:center;width:100%;text-align:left;padding:14px 16px 14px 20px;font-size:13px;color:var(--text3);border-bottom:1px solid var(--line)}
.fold:hover{color:var(--text2)}
.chev{width:7px;height:7px;border-right:1.3px solid var(--text3);border-bottom:1.3px solid var(--text3);transform:rotate(-45deg);margin:0 6px 0 1px;flex:none}
.fold[aria-expanded=true] .chev{transform:rotate(45deg)}
.foldsec{margin:0 0 0}
.foldsec .fold{border-top:1px solid var(--line);font-size:15px;color:var(--text2)}
.foldsec+.foldsec .fold{border-top:0}
.foldbody .row{background:none}
.tbl{overflow-x:auto;margin-top:6px}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th{font-size:12px;font-weight:400;color:var(--text3);text-align:right;padding:8px 8px 8px 0;border-bottom:1px solid var(--line)}
td{padding:10px 8px 10px 0;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal;padding-left:16px}
tr.total td{font-weight:600}
.bar{position:sticky;bottom:0;background:var(--surface);border-top:1px solid var(--line);z-index:20}
.bin{display:flex;align-items:center;gap:22px;height:72px;padding:0 40px;max-width:1240px;margin:0 auto}
.bin .bc,.bin .br{font-size:14px}
.bin .bc{color:var(--text2)}
.bin .bc.on{color:var(--accent);font-weight:600}
.bin .br{color:var(--text2)}
.bin .bnote{font-size:13px;color:var(--text3)}
.linkb{font-size:14px;color:var(--text2)}
.linkb:hover{color:var(--text)}
#preview{position:sticky;bottom:72px;margin:0;padding:12px 40px;max-height:30vh;overflow:auto;background:var(--surface);border-top:1px solid var(--line);font:12px/1.6 var(--mono);white-space:pre-wrap}
#toast{position:fixed;bottom:84px;right:40px;font-size:13px;color:var(--text2);background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:6px 12px}
#toast:empty{display:none}
#graph-view{padding:16px 40px 40px}
.gtools{display:flex;gap:12px;align-items:center;margin-bottom:10px;font-size:13px;color:var(--text2);flex-wrap:wrap}
.gtools .btn{padding:3px 12px}
.legend{display:inline-flex;gap:8px;align-items:center}
.lg{display:inline-block;width:30px;height:0;border-top:2px solid var(--text3);margin-left:8px}
.lg.dep{border-top:2px dashed var(--accent)}
.stage{position:relative;height:calc(100vh - 56px - 120px);min-height:420px;border:1px solid var(--line);border-radius:6px;overflow:hidden}
svg.graph{display:block;width:100%;height:100%;touch-action:none;cursor:grab;user-select:none}
svg.graph.panning{cursor:grabbing}
.mini{position:absolute;right:10px;bottom:10px;width:200px;height:120px;background:var(--surface);border:1px solid var(--line);border-radius:6px;cursor:pointer;touch-action:none}
.mn{fill:var(--strong)}
.mn.gap{fill:var(--gap)}
.mn-head{fill:var(--accent)}
.mv{fill:none;stroke:var(--accent);stroke-width:14px}
.gnode{cursor:pointer;outline:none}
.gnode .box{fill:var(--surface);stroke:var(--strong);stroke-width:1.5}
.gnode .bar{fill:var(--text3)}
.gnode.gap .box{stroke:var(--gap);stroke-width:2.5}
.gnode.closely .box{stroke:var(--accent);stroke-width:2.5;stroke-dasharray:6 4}
.gnode.k-feature .box,.gnode.k-group .box{fill:var(--focus)}
.gnode.sel .box,.gnode:focus .box{stroke:var(--accent);stroke-width:3.5;stroke-dasharray:none}
.gnode text{fill:var(--text)}
.g-id{font:600 12px var(--mono)}
.g-title{font:13px var(--sans)}
.g-sub{font:12px var(--sans);fill:var(--text3)!important}
.gnode.gap .g-sub{fill:var(--gap)!important;font-weight:600}
.gnode.closely .g-sub{fill:var(--accent)!important;font-weight:600}
.g-marks{font:600 12px var(--sans);fill:var(--text2)!important}
.gnode.role-criterion rect{fill:var(--focus);stroke:none}
.gnode.role-criterion .g-id{font-size:11px}
.gnode.role-criterion .g-sub{font-size:11px}
.edge{fill:none;stroke:var(--text3);stroke-width:1.3}
.edge.dep{stroke:var(--accent);stroke-width:2;stroke-dasharray:8 5}
.arrowhead{fill:var(--accent)}
.dimmed .gnode:not(.hl){opacity:.25}
.dimmed .edge:not(.hl){opacity:.07}
.edge.hl{stroke-width:2.4}
.band.collapsed .gnode:not(.role-head),.band.collapsed .edge{display:none}
.lane-toggle{cursor:pointer;outline:none}
.lane-toggle rect{fill:var(--surface);stroke:var(--strong);stroke-width:1.5}
.lane-toggle:focus rect{stroke:var(--accent);stroke-width:3}
.lane-toggle text{font:600 18px var(--sans);fill:var(--text)}
@media (max-width:1000px){
.body{grid-template-columns:minmax(0,1fr);gap:0;padding:0 20px}
.rail{position:static;height:auto;padding:20px 0 0}
.keys{display:none}
.top{padding:0 20px}
.bin{padding:0 20px;gap:12px;flex-wrap:wrap;height:auto;min-height:72px;padding-top:8px;padding-bottom:8px}
.sub,.sub.final{grid-template-columns:1fr}
.acts{grid-column:2;margin-top:6px}
.row{grid-template-columns:20px minmax(0,1fr)}
.cform{grid-column:1 / 3}
.two{grid-template-columns:1fr}
#graph-view{padding:12px 20px}
}
@media (prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}
"""

JS = r"""
(function () {
'use strict';
var meta = JSON.parse(document.getElementById('hrs-meta').textContent);
var S = meta.S, N = meta.nodes, G = meta.graph, T = meta.targets, KEY = 'hrs-review:' + meta.scope + ':' + meta.hash;
var FINAL = meta.mode === 'final';
function $(s, r) { return (r || document).querySelector(s); }
function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
function fmt(t, o) { return t.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

// ---------------------------------------------------------------- what the browser remembers
var state = { comments: [], seen: {}, picks: {} };
try {
  var raw = localStorage.getItem(KEY);
  if (raw) { var p = JSON.parse(raw); state.comments = p.comments || []; state.seen = p.seen || {}; state.picks = p.picks || {}; }
} catch (e) {}
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
function cmOf(k) { for (var i = 0; i < state.comments.length; i++) { if (state.comments[i].k === k) return state.comments[i]; } return null; }
function tlabel(k) { var t = T[k]; return t ? t.id + (t.part ? ' ' + partLabel(t) : '') : k; }
function partLabel(t) {
  if (!t.part) return '';
  if (t.part === 'criteria') return S.pass_criteria;
  return fmt(S.step, { n: t.part.split(':')[1] });
}

// ---------------------------------------------------------------- rows
var rows = $$('.row');
var curRow = null;
function targetsOf(r) { return (r.getAttribute('data-targets') || '').split(' ').filter(Boolean); }
function isOkAct(a) { return a === 'ok'; }
function rowState(r) {
  var k = r.getAttribute('data-k');
  if (targetsOf(r).some(cmOf)) return 'cm';
  if (state.seen[k]) return 'ok';
  return r.hasAttribute('data-gap') ? 'gap' : 'empty';
}
function rowDone(r) { var s = rowState(r); return s === 'ok' || s === 'cm'; }
function refreshRow(r) {
  r.setAttribute('data-state', rowState(r));
  var ok = $('.act[data-act="ok"]', r);
  var pick = state.picks[r.getAttribute('data-k')];
  $$('.act', r).forEach(function (b) {
    var a = b.getAttribute('data-act');
    b.classList.toggle('on', (a === 'ok' && !!state.seen[r.getAttribute('data-k')] && !pick) || (pick === a));
    if (a === 'comment') b.classList.toggle('cm', targetsOf(r).some(cmOf));
  });
  var cm = $('.cmshow', r);
  if (cm) cm.remove();
  var mine = targetsOf(r).map(cmOf).filter(Boolean);
  if (mine.length) {
    var box = el('div', 'cmshow');
    mine.forEach(function (c) { var d = el('div', 'cmline'); d.appendChild(el('code', '', tlabel(c.k))); d.appendChild(document.createTextNode(' ' + c.wrong + (c.change ? ' → ' + c.change : ''))); box.appendChild(d); });
    $('.rb', r).appendChild(box);
  }
}
function counts() {
  var bySec = {}, total = 0, done = 0, decisions = 0;
  rows.forEach(function (r) {
    if (r.hasAttribute('data-count')) {
      var s = r.getAttribute('data-sec'); bySec[s] = bySec[s] || { t: 0, d: 0 };
      bySec[s].t++; total++;
      if (rowDone(r)) { bySec[s].d++; done++; }
    }
    if (r.hasAttribute('data-decision') && !rowDone(r)) decisions++;
  });
  return { bySec: bySec, total: total, done: done, decisions: decisions };
}
function refreshAll() {
  rows.forEach(refreshRow);
  var c = counts();
  $$('[data-cnt]').forEach(function (n) {
    var s = c.bySec[n.getAttribute('data-cnt')];
    if (s && !n.getAttribute('data-keep')) n.textContent = s.d + ' / ' + s.t;
  });
  $$('[data-sc]').forEach(function (n) {
    var s = c.bySec[n.getAttribute('data-sc')];
    n.textContent = s ? (s.t && s.d === s.t ? '✓' : s.d + ' / ' + s.t) : '';
    n.classList.toggle('done', !!(s && s.t && s.d === s.t));
  });
  $('[data-prog-text]').textContent = FINAL ? fmt(S.prog_final, { n: c.decisions }) : fmt(S.prog_text, { a: c.done, b: c.total });
  $('[data-prog-bar]').style.width = (FINAL ? 0 : (c.total ? Math.round(100 * c.done / c.total) : 0)) + '%';
  var n = state.comments.length;
  $('[data-bar-comments]').textContent = n ? fmt(S.bar_comments, { n: n }) : S.bar_no_comments;
  $('[data-bar-comments]').classList.toggle('on', n > 0);
  $('[data-bar-remaining]').textContent = FINAL ? fmt(S.bar_decisions, { n: c.decisions }) : fmt(S.bar_remaining, { n: c.total - c.done });
  var a = $('#copy-approve'), b = $('#copy-changes');
  var blocked = FINAL && c.decisions > 0;
  a.disabled = blocked;
  a.classList.toggle('primary', n === 0 && !blocked);
  b.classList.toggle('primary', n > 0);
  $('[data-bar-note]').textContent = blocked ? S.final_blocked : '';
  $$('g.gnode').forEach(function (g) {
    var k = g.getAttribute('data-k');
    g.classList.toggle('seen', !!state.seen[k]); g.classList.toggle('cm', !!cmOf(k));
    var mk = $('.g-marks', g); if (mk) mk.textContent = (state.seen[k] ? '✓' : '') + (cmOf(k) ? ' ✎' : '');
  });
  renderPreview();
}
function focusRow(r, scroll) {
  if (!r) return;
  if (curRow) { curRow.classList.remove('focus'); curRow.tabIndex = -1; }
  curRow = r; r.classList.add('focus'); r.tabIndex = 0;
  r.focus({ preventScroll: true });
  if (scroll !== false) r.scrollIntoView({ block: 'center', behavior: 'smooth' });
  markStep(r.getAttribute('data-sec'));
}
function visibleRows() { return rows.filter(function (r) { return r.offsetParent !== null; }); }
function toggleSeen(r) {
  var k = r.getAttribute('data-k');
  if (state.seen[k]) { delete state.seen[k]; delete state.picks[k]; } else state.seen[k] = true;
  save(); refreshAll();
}
function pick(r, act, label) {
  var k = r.getAttribute('data-k');
  if (state.picks[k] === act) { delete state.picks[k]; delete state.seen[k]; delete state.picks[k + ':label']; }
  else { state.picks[k] = act; state.picks[k + ':label'] = label; state.seen[k] = true; }
  save(); refreshAll();
}
function unfold(r) {
  for (var p = r.parentElement; p; p = p.parentElement) {
    if (p.classList && p.classList.contains('foldbody') && p.hidden) { p.hidden = false; var b = p.previousElementSibling; if (b) b.setAttribute('aria-expanded', 'true'); }
  }
}
$$('[data-fold]').forEach(function (b) {
  b.addEventListener('click', function () {
    var body = b.nextElementSibling, open = body.hidden;
    body.hidden = !open; b.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
});

// ---------------------------------------------------------------- the comment form, in place
function closeForms() { $$('.cform').forEach(function (f) { f.remove(); }); }
function openForm(r, target) {
  closeForms();
  var ts = targetsOf(r), cur = target || ts[0];
  var f = el('div', 'cform');
  var head = el('div', 'cf-head'), label = el('span', 'cf-target', fmt(S.cf_target, { t: tlabel(cur) }));
  head.appendChild(label);
  var sel = null;
  if (ts.length > 1) {
    sel = el('select'); sel.setAttribute('aria-label', S.cf_pick);
    ts.forEach(function (k) { var o = el('option', '', tlabel(k) + (T[k] && !T[k].part ? ' ' + shortTitle(k) : '')); o.value = k; if (k === cur) o.selected = true; sel.appendChild(o); });
    head.appendChild(sel);
  }
  f.appendChild(head);
  var l1 = el('label', '', S.cf_wrong), t1 = el('textarea'); t1.rows = 2; l1.appendChild(t1);
  var l2 = el('label', '', S.cf_change), t2 = el('textarea'); t2.rows = 2; l2.appendChild(t2);
  f.appendChild(l1); f.appendChild(l2);
  var act = el('div', 'cf-act'), sv = el('button', 'btn primary', S.cf_save), cn = el('button', 'btn text', S.cf_cancel), rm = el('button', 'btn text', S.cf_remove);
  sv.type = cn.type = rm.type = 'button';
  act.appendChild(sv); act.appendChild(cn); act.appendChild(rm); f.appendChild(act);
  function load() {
    var k = sel ? sel.value : cur, c = cmOf(k);
    label.textContent = fmt(S.cf_target, { t: tlabel(k) });
    t1.value = c ? c.wrong : ''; t2.value = c ? c.change : ''; rm.hidden = !c;
  }
  if (sel) sel.addEventListener('change', load);
  load();
  sv.addEventListener('click', function () {
    var k = sel ? sel.value : cur, wrong = t1.value.trim(), change = t2.value.trim();
    if (!wrong) { t1.focus(); return; }
    var ex = cmOf(k);
    if (ex) { ex.wrong = wrong; ex.change = change; } else state.comments.push({ k: k, wrong: wrong, change: change });
    save(); closeForms(); refreshAll(); focusRow(r, false);
  });
  cn.addEventListener('click', function () { closeForms(); focusRow(r, false); });
  rm.addEventListener('click', function () {
    var k = sel ? sel.value : cur;
    state.comments = state.comments.filter(function (c) { return c.k !== k; });
    save(); closeForms(); refreshAll(); focusRow(r, false);
  });
  f.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); closeForms(); focusRow(r, false); } });
  r.appendChild(f);
  t1.focus();
}
function shortTitle(k) { var t = T[k]; return t && t.title ? '— ' + (t.title.length > 40 ? t.title.slice(0, 39) + '…' : t.title) : ''; }

// ---------------------------------------------------------------- clicks and keys
document.addEventListener('click', function (e) {
  var b = e.target.closest('button[data-act]');
  if (!b) { var r0 = e.target.closest('.row'); if (r0 && !e.target.closest('.cform') && !e.target.closest('a')) focusRow(r0, false); return; }
  var r = b.closest('.row'); focusRow(r, false);
  var a = b.getAttribute('data-act');
  if (a === 'comment') openForm(r);
  else if (a === 'comment-at') openForm(r, b.getAttribute('data-target'));
  else if (isOkAct(a)) toggleSeen(r);
  else pick(r, a, b.textContent);
});
document.addEventListener('focusin', function (e) { var r = e.target.closest && e.target.closest('.row'); if (r && r !== curRow) { if (curRow) { curRow.classList.remove('focus'); curRow.tabIndex = -1; } curRow = r; r.classList.add('focus'); r.tabIndex = 0; markStep(r.getAttribute('data-sec')); } });
document.addEventListener('keydown', function (e) {
  var t = e.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT');
  if (e.key === 'Escape') { if (!$('#graph-view').hidden) { showSheet(); } else if (!$('#preview').hidden) { $('#preview').hidden = true; } return; }
  if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
  if (!$('#graph-view').hidden) return;
  var vis = visibleRows(), i = vis.indexOf(curRow);
  if (e.key === 'j' || e.key === 'ArrowDown') { e.preventDefault(); focusRow(vis[Math.min(i + 1, vis.length - 1)] || vis[0]); }
  else if (e.key === 'k' || e.key === 'ArrowUp') { e.preventDefault(); focusRow(vis[Math.max(i - 1, 0)]); }
  else if (e.key === 'o' && curRow) { e.preventDefault(); var okb = $('.act[data-act="ok"]', curRow); if (okb) toggleSeen(curRow); }
  else if (e.key === 'c' && curRow) { e.preventDefault(); openForm(curRow); }
  else if (e.key === 'g') { e.preventDefault(); showGraph(); }
});

// ---------------------------------------------------------------- the rail follows the reading
var steps = $$('.step');
function markStep(sec) { steps.forEach(function (s) { s.classList.toggle('cur', s.getAttribute('data-sec') === sec); }); }
var secs = $$('main section.sec');
window.addEventListener('scroll', function () {
  var best = null, mid = window.innerHeight * 0.35;
  secs.forEach(function (s) { var r = s.getBoundingClientRect(); if (r.top <= mid) best = s; });
  if (best) markStep(best.getAttribute('data-sec'));
}, { passive: true });
steps.forEach(function (s) {
  s.addEventListener('click', function (e) {
    var t = $(s.getAttribute('href')); if (t) { e.preventDefault(); t.scrollIntoView({ behavior: 'smooth', block: 'start' }); var first = $('.row', t); if (first) focusRow(first, false); }
  });
});

// ---------------------------------------------------------------- what gets pasted
function oneLine(t) { return t.replace(/=>/g, '->').replace(/\[hrs review/gi, '(hrs review').replace(/\s+/g, ' ').trim(); }
function blockText(verdict) {
  var lines = ['[hrs review ' + meta.scope + ' plan:' + meta.hash + ']'];
  state.comments.forEach(function (c) {
    var t = T[c.k]; if (!t) return;
    var part = partLabel(t);
    lines.push('- ' + t.id + (part ? ' (' + part + ')' : '') + ': ' + oneLine(c.wrong) + (c.change ? ' => ' + oneLine(c.change) : ''));
  });
  lines.push(S.verdict_key + ': ' + (verdict === 'approve' ? S.word_approve : S.word_changes));
  var picks = Object.keys(state.picks).filter(function (k) { return k.indexOf(':label') < 0 && state.picks[k]; });
  if (picks.length) {
    lines.push('');
    lines.push(S.decisions_label + ':');
    picks.forEach(function (k) { var t = T[k]; if (t) lines.push('- ' + t.id + ' ' + (state.picks[k + ':label'] || state.picks[k])); });
  }
  return lines.join('\n');
}
function currentVerdict() { return state.comments.length ? 'changes' : 'approve'; }
function renderPreview() { var p = $('#preview'); if (p && !p.hidden) p.textContent = blockText(currentVerdict()); }
$('#show-preview').addEventListener('click', function () { var p = $('#preview'); p.hidden = !p.hidden; renderPreview(); });
function toast(t) { var n = $('#toast'); n.textContent = t; clearTimeout(toast.t); toast.t = setTimeout(function () { n.textContent = ''; }, 4000); }
function copy(verdict) {
  if (verdict === 'changes' && !state.comments.length) { toast(S.need_comment); return; }
  var text = blockText(verdict);
  function fallback() {
    var ta = el('textarea'); ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
    ta.remove();
    if (!ok) { var p = $('#preview'); p.hidden = false; p.textContent = text; }
    toast(ok ? S.copied : S.copy_failed);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { toast(S.copied); }, fallback);
  else fallback();
}
$('#copy-approve').addEventListener('click', function () { copy('approve'); });
$('#copy-changes').addEventListener('click', function () { copy('changes'); });

// ---------------------------------------------------------------- the structure view (the graph)
var graphView = $('#graph-view'), sheetView = $('#sheet-view'), svg = $('#graph'), world = $('#world'), mini = $('#mini');
var gel = {}, gmeta = {}, bands = {}, view = { x: 0, y: 0, k: 1 }, totalH = 0, NS = 'http://www.w3.org/2000/svg', graphReady = false, curG = null;
$$('.gnode', svg).forEach(function (g) { gel[g.getAttribute('data-k')] = g; });
G.nodes.forEach(function (n) { gmeta[n.k] = n; });
G.bands.forEach(function (b) { b.el = $('.band[data-band="' + b.id.replace(/"/g, '') + '"]', svg); b.cy = 0; bands[b.id] = b; });
var out = {}, inn = {};
G.edges.forEach(function (e) { (out[e.a] = out[e.a] || []).push(e.b); (inn[e.b] = inn[e.b] || []).push(e.a); });
var edgeEls = $$('.edge', svg);
function label(k) { var n = N[k]; return n ? n.id + ' ' + n.title : k; }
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
function applyView() { world.setAttribute('transform', 'translate(' + view.x + ' ' + view.y + ') scale(' + view.k + ')'); updateMiniView(); }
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
svg.addEventListener('mouseout', function (e) { if (e.target.closest('.gnode')) highlight(curG); });
svg.addEventListener('focusin', function (e) { var g = e.target.closest('.gnode'); if (g) { curG = g.getAttribute('data-k'); highlight(curG); } });
function toRow(k) {
  var r = $('.row[data-k="' + k + '"]') || (function () { var s = $('[data-sub="' + k + '"]'); return s ? s.closest('.row') : null; })();
  showSheet();
  if (r) { unfold(r); focusRow(r); }
}
svg.addEventListener('click', function (e) {
  var tg = e.target.closest('.lane-toggle');
  if (tg) { toggleBand(tg.getAttribute('data-band')); return; }
  var g = e.target.closest('.gnode');
  if (!g) return;
  curG = g.getAttribute('data-k'); highlight(curG);
  toRow(curG);
});
function toggleBand(id) { var b = bands[id]; if (!b) return; b.open = !b.open; layoutBands(); }
function nearest(k, dir) {
  var a = absPos(k), ax = a.x + a.w / 2, ay = a.y + a.h / 2, best = null, bs = 1e12;
  G.nodes.forEach(function (n) {
    if (n.k === k || !shown(n.k)) return;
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
  curG = k; ensureVisible(k); highlight(k);
}
svg.addEventListener('keydown', function (e) {
  var g = e.target.closest('.gnode'), tg = e.target.closest('.lane-toggle');
  if (tg && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggleBand(tg.getAttribute('data-band')); return; }
  if (!g) return;
  var k = g.getAttribute('data-k');
  if (e.key.indexOf('Arrow') === 0) { e.preventDefault(); var t = nearest(k, e.key); if (t) focusGraph(t); }
  else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toRow(k); }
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
function showGraph() {
  sheetView.hidden = true; $('.bar').hidden = true; graphView.hidden = false;
  if (!graphReady) { graphReady = true; layoutBands(); fit(0.55); }
  var k = curRow ? curRow.getAttribute('data-k') : null;
  if (k && gel[k]) focusGraph(k); else if (firstNode) firstNode.focus({ preventScroll: true });
}
function showSheet() { graphView.hidden = true; sheetView.hidden = false; $('.bar').hidden = false; }
$$('[data-show-graph]').forEach(function (b) { b.addEventListener('click', showGraph); });
$$('[data-show-sheet]').forEach(function (b) { b.addEventListener('click', function () { showSheet(); if (curRow) focusRow(curRow, false); }); });
window.addEventListener('resize', function () { if (!graphView.hidden) updateMiniView(); });

// ---------------------------------------------------------------- start
refreshAll();
var first = $('.row[data-count]') || rows[0];
if (first) { first.setAttribute('tabindex', '0'); }
markStep((secs[0] || document.body).getAttribute && secs[0] ? secs[0].getAttribute('data-sec') : '');
})();
"""
