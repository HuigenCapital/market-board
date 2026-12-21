'use strict';

const $ = s => document.querySelector(s);
const pad2 = n => (n < 10 ? '0' + n : '' + n);
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function fmtYi(v) {
  const a = Math.abs(v);
  if (a >= 1e8) return (v / 1e8).toFixed(2) + '亿';
  if (a >= 1e4) return (v / 1e4).toFixed(0) + '万';
  return v.toFixed(0);
}
function d2(v) { return v == null ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%'; }
function cls(v) { return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); }
function dshort(d) { d = String(d || ''); return d.length === 8 ? (+d.slice(4, 6)) + '-' + (+d.slice(6, 8)) : d; }

function nameBlock(o) {
  const sub = [o.c, o.ind].filter(Boolean).join(' · ');
  return '<span class="al-name"><span class="al-nm">' + esc(o.n) + '</span>' +
    (sub ? '<span class="al-code">' + esc(sub) + '</span>' : '') + '</span>';
}

async function jget(url, ms) {
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), ms || 9000);
  try {
    const r = await fetch(url, { cache: 'no-store', signal: ctl.signal });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return await r.json();
  } finally { clearTimeout(t); }
}

function tick() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

function renderSerious(d) {
  const box = $('#al-serious');
  const s = d.serious || {};
  const items = s.items || [];
  $('#al-src').textContent = items.length ? ('披露日 ' + dshort(s.date) + ' · ' + items.length + ' 只') : ('披露日 ' + (s.date ? dshort(s.date) : '—'));
  if (!items.length) { box.innerHTML = '<div class="hint">该披露日无「严重异常波动」上榜记录</div>'; return; }
  box.innerHTML = items.map(x => {
    const pc = cls(num(x.pct));
    return '<div class="al-row">' + nameBlock(x) +
      '<span class="al-pct ' + pc + '">' + (num(x.pct) > 0 ? '+' : '') + num(x.pct).toFixed(2) + '%</span>' +
      '<span class="al-why">' + esc(x.why) + '</span>' +
      '<span class="al-amt">' + (x.amt ? fmtYi(x.amt) : '') + '</span>' +
      '</div>';
  }).join('');
}

function renderTrigger(d) {
  const box = $('#al-trg');
  if (!box) return;
  const items = d.trigger || [];
  $('#al-trg-src').textContent = items.length ? (items.length + ' 只') : '';
  if (!items.length) { box.innerHTML = '<div class="hint">明日无个股在涨停幅度内可触发严重异动</div>'; return; }
  box.innerHTML = items.map(r => {
    const pc = cls(num(r.pct));
    return '<div class="al-row trg">' + nameBlock(r) +
      '<span class="al-pct ' + pc + '">' + (num(r.pct) > 0 ? '+' : '') + num(r.pct).toFixed(2) + '%</span>' +
      '<span class="al-need">+' + num(r.need).toFixed(1) + '%</span>' +
      '<span class="al-tpx">' + num(r.tpx).toFixed(2) + '</span>' +
      '<span class="al-why">10日 ' + num(r.c10).toFixed(1) + '%／空间 ' + num(r.need10).toFixed(0) + '%　30日 ' +
      num(r.c30).toFixed(1) + '%／空间 ' + num(r.need30).toFixed(0) + '%　涨停幅度 ' + num(r.cap) + '%</span>' +
      '</div>';
  }).join('');
}

function renderDev(d) {
  const box = $('#al-dev');
  const items = d.dev || [];
  const hh = new Date().getHours();
  $('#al-dev-src').textContent = (d.is_today ? (hh >= 15 ? '收盘' : '实时') : '上一交易日') + ' ' + (d.updated || '').slice(11, 16);
  if (!items.length) { box.innerHTML = '<div class="hint">暂无数据</div>'; return; }
  box.innerHTML = items.map(r => {
    const lc = cls(r.pct);
    return '<div class="al-row">' + nameBlock(r) +
      '<span class="al-pct ' + lc + '">' + (num(r.pct) > 0 ? '+' : '') + num(r.pct).toFixed(2) + '%</span>' +
      '<span class="al-dev ' + cls(r.d10) + '">' + d2(r.d10) + '</span>' +
      '<span class="al-dev ' + cls(r.d30) + '">' + d2(r.d30) + '</span>' +
      '</div>';
  }).join('');
}

function renderMonitor(d) {
  const box = $('#al-monitor');
  const items = d.monitor || [];
  $('#al-mon-src').textContent = items.length ? items.length + ' 只' : '';
  if (!items.length) { box.innerHTML = '<div class="hint">近 40 日无严重异常波动记录</div>'; return; }
  box.innerHTML = items.map(x => {
    const pc = cls(num(x.pct));
    return '<div class="al-row">' + nameBlock(x) +
      '<span class="al-pct ' + pc + '">' + (x.px ? x.px.toFixed(2) + ' ' : '') + (num(x.pct) > 0 ? '+' : '') + num(x.pct).toFixed(2) + '%</span>' +
      '<span class="al-why">最近 ' + dshort(x.last) + '（近 40 日 ' + x.days + ' 次）' + esc(x.why ? ' · ' + x.why : '') + '</span>' +
      '</div>';
  }).join('');
}

async function load() {
  try {
    const d = await jget('data/alert.json?_=' + Date.now());
    renderSerious(d); renderTrigger(d); renderDev(d); renderMonitor(d);
  } catch (e) { }
}

tick();
setInterval(tick, 1000);
load();
setInterval(load, 60000);
