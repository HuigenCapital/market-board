'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const pad2 = n => (n < 10 ? '0' + n : '' + n);

let DATA = null, Q = '';

function yi(v) {
  v = num(v);
  const a = Math.abs(v);
  if (a >= 1e8) return (v / 1e8).toFixed(2) + '亿';
  if (a >= 1e4) return (v / 1e4).toFixed(0) + '万';
  return v.toFixed(0);
}
function pctStr(v) { v = num(v); return (v > 0 ? '+' : '') + v.toFixed(2) + '%'; }
function cls(v) { v = num(v); return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); }

function match(s, q) {
  if (!q) return true;
  return String(s || '').toLowerCase().indexOf(q) >= 0;
}

function render() {
  const q = Q.trim().toLowerCase();
  const openAll = $('#zy-open').checked;
  const html = [];
  (DATA.plates || []).forEach(p => {
    const stocks = (p.stocks || []).filter(s =>
      !q || match(s.n, q) || match(s.c, q) || match(s.tag, q) || match(s.why, q) || match(p.n, q));
    if (!stocks.length) return;
    html.push('<section class="card zy-plate"><div class="card-h">' + esc(p.n) + ' <span class="hint">涨停 ' + stocks.length + ' 只</span>' +
      (p.explain ? ' <span class="hint">' + esc(p.explain) + '</span>' : '') + '</div>');
    stocks.forEach(s => {
      html.push('<div class="zy-row">' +
        '<div class="zy-top">' +
        '<span class="zy-name">' + esc(s.n) + ' <span class="zy-code">' + esc(s.c) + '</span></span>' +
        '<span class="zy-pct ' + cls(s.pct) + '">' + pctStr(s.pct) + '</span>' +
        '<span class="zy-lb">' + esc(s.lbc || '-') + '</span>' +
        '<span class="zy-t">' + esc(s.t || '') + '</span>' +
        '<span class="zy-meta">封单 ' + yi(s.seal) + ' · 净额 <b class="' + cls(s.net) + '">' + yi(s.net) + '</b> · 换手 ' + num(s.turn).toFixed(2) + '%</span>' +
        '</div>' +
        '<div class="zy-why' + (openAll ? ' open' : '') + '"><span class="zy-tag">' + esc(s.tag || '') + '</span> ' + esc(s.why || '') + '</div>' +
        '</div>');
    });
    html.push('</section>');
  });
  const ok = html.length > 0;
  $('#zy-list').innerHTML = ok ? html.join('') : '<section class="card"><span class="hint">无匹配结果</span></section>';
  if (ok) {
    document.querySelectorAll('.zy-why').forEach(el => {
      el.addEventListener('click', () => el.classList.toggle('open'));
    });
  }
}

async function load() {
  try {
    const r = await fetch('data/ztyy.json?_=' + Date.now(), { cache: 'no-store' });
    DATA = await r.json();
  } catch (e) { $('#zy-list').innerHTML = '<section class="card"><span class="hint">数据加载失败（Actions 尚未生成 data/ztyy.json）</span></section>'; return; }
  const n = DATA.nums || {};
  $('#zy-date').textContent = DATA.date ? ('交易日 ' + DATA.date) : '';
  $('#zy-upd').textContent = DATA.updated ? ('更新 ' + DATA.updated.slice(11, 16)) : '';
  $('#zy-nums').innerHTML =
    '<span class="up">涨 <b>' + (n.SZJS != null ? n.SZJS : '-') + '</b></span>' +
    '<span class="down">跌 <b>' + (n.XDJS != null ? n.XDJS : '-') + '</b></span>' +
    '<span>涨停 <b>' + (n.ZT != null ? n.ZT : '-') + '</b></span>' +
    '<span>跌停 <b>' + (n.DT != null ? n.DT : '-') + '</b></span>' +
    '<span>炸板率 <b>' + (n.ZBL != null ? Number(n.ZBL).toFixed(1) + '%' : '-') + '</b></span>' +
    '<span>昨日涨幅 <b>' + (n.yestRase != null ? Number(n.yestRase).toFixed(2) + '%' : '-') + '</b></span>';
  render();
  loop();
}

let timer = null;
function loop() {
  clearTimeout(timer);
  const iv = (new Date().getHours() >= 9 && new Date().getHours() < 16) ? 120000 : 600000;
  timer = setTimeout(async () => {
    try { const r = await fetch('data/ztyy.json?_=' + Date.now(), { cache: 'no-store' }); DATA = await r.json(); render(); } catch (e) { }
    loop();
  }, iv);
}

function tickClock() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

(function init() {
  tickClock(); setInterval(tickClock, 1000);
  $('#zy-q').addEventListener('input', e => { Q = e.target.value || ''; render(); });
  $('#zy-open').addEventListener('change', render);
  load();
})();
