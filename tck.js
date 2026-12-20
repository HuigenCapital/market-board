'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const pad2 = n => (n < 10 ? '0' + n : '' + n);

let D = null, CUR = null, Q = '';

function renderList() {
  const q = Q.trim().toLowerCase();
  const arr = (D.themes || []).filter(t => !q || t.name.toLowerCase().indexOf(q) >= 0 || t.id.indexOf(q) >= 0);
  $('#tck-cnt').textContent = (D.updated || '').slice(0, 16) + ' · ' + (D.themes || []).length + ' 个题材';
  $('#tck-list').innerHTML = arr.map((t, i) =>
    '<div class="trow' + (CUR === t.id ? ' on' : '') + '" data-id="' + esc(t.id) + '">' +
    '<span class="ti">' + (i + 1) + '</span>' +
    '<span class="tn">' + esc(t.name) + (t.isnew ? ' <span class="tnew">新</span>' : '') + '</span>' +
    '<span class="tz">' + (t.zt || 0) + '</span></div>').join('');
  document.querySelectorAll('.trow').forEach(el => el.addEventListener('click', () => {
    CUR = el.getAttribute('data-id'); renderList(); renderDetail();
  }));
}

function renderDetail() {
  const t = (D.themes || []).find(x => x.id === CUR);
  if (!t) { $('#tck-detail').innerHTML = '<span class="hint">请选择左侧题材</span>'; return; }
  const dd = (D.detail || {})[CUR];
  let h = '<div class="td-h">' + esc(t.name) + ' <span class="hint">涨停 ' + (t.zt || 0) + ' · ID ' + esc(t.id) + '</span></div>';
  if (!dd) {
    h += '<div class="hint">该题材个股未预载（仅预载涨停数头部 60 个题材）</div>';
    $('#tck-detail').innerHTML = h; return;
  }
  if (dd.brief) h += '<div class="td-brief">' + esc(dd.brief) + '</div>';
  if (dd.intro) h += '<div class="td-intro">' + esc(dd.intro) + '</div>';
  const stocks = dd.stocks || [];
  h += '<div class="card-h" style="margin-top:10px">题材个股 <span class="hint">' + stocks.length + ' 只（按人气值）</span></div>';
  h += stocks.map(s => {
    const tags = (s.tags || []).map(g =>
      '<div class="td-tag"><span class="tg-name">' + esc(g.n) + '</span>' + esc(g.r) + '</div>').join('');
    return '<div class="srow"><div class="srow-h"><span class="sname">' + esc(s.n) + '</span>' +
      '<span class="scode">' + esc(s.c) + '</span>' +
      '<span class="shot">人气 ' + (s.hot || 0) + '</span></div>' + tags + '</div>';
  }).join('');
  $('#tck-detail').innerHTML = h;
}

async function load() {
  try {
    const r = await fetch('data/tck.json?_=' + Date.now(), { cache: 'no-store' });
    D = await r.json();
  } catch (e) { $('#tck-list').innerHTML = '<span class="hint">数据加载失败</span>'; return; }
  if (!CUR) {
    const first = (D.themes || [])[0];
    CUR = first ? first.id : null;
  }
  renderList(); renderDetail();
}

function tickClock() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

(function init() {
  tickClock(); setInterval(tickClock, 1000);
  $('#tck-q').addEventListener('input', e => { Q = e.target.value || ''; renderList(); });
  load();
})();
