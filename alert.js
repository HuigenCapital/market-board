'use strict';

const $ = s => document.querySelector(s);
const pad2 = n => (n < 10 ? '0' + n : '' + n);
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const d2 = v => (v == null || v === '') ? '—' : (num(v) > 0 ? '+' : '') + num(v).toFixed(2) + '%';
const cls = v => num(v) > 0 ? 'up' : (num(v) < 0 ? 'down' : 'flat');
const ymd = d => { d = String(d || ''); return d.length === 8 ? d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8) : d; };
const ymd2 = d => { d = String(d || ''); return d.length === 8 ? d.slice(2, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8) : d; };

let DATA = null;
let TAB = localStorage.getItem('mb_al_tab') || 'serious';
let FLT = localStorage.getItem('mb_al_flt') || 'all';

function tick() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

function setTab(t) {
  TAB = t;
  localStorage.setItem('mb_al_tab', t);
  document.querySelectorAll('.al-tabs .tab').forEach(b => b.classList.toggle('on', b.dataset.t === t));
  ['serious', 'dev', 'mon'].forEach(x => { $('#pane-' + x).style.display = (x === t ? '' : 'none'); });
  render();
}

function setFlt(f) {
  FLT = f;
  localStorage.setItem('mb_al_flt', f);
  document.querySelectorAll('#al-flt .tab').forEach(b => b.classList.toggle('on', b.dataset.f === f));
  render();
}

function nameBlock(o) {
  return '<span class="al-name"><span class="al-nm">' + esc(o.n) + '</span>' +
    '<span class="al-code">' + esc(o.c || '') + '</span></span>';
}

function tag(txt, k) { return '<span class="al-tag ' + (k || '') + '">' + esc(txt) + '</span>'; }

function renderNext() {
  const box = $('#al-next');
  const items = (DATA && DATA.tomorrow) || [];
  $('#al-nem-src').textContent = items.length ? items.length + ' 只' : '';
  if (!items.length) { box.innerHTML = '<div class="hint">明日涨停幅度内无个股可触发严重异动</div>'; return; }
  box.innerHTML = items.map(r => '<div class="al-row">' + nameBlock(r) +
    '<span class="al-pct ' + cls(r.pct) + '">' + d2(r.pct) + '</span>' +
    '<span class="al-num al-hide-sm">' + num(r.px).toFixed(2) + '</span>' +
    '<span class="al-num al-need">' + (r.need == null ? '—' : '+' + num(r.need).toFixed(2) + '%') + '</span>' +
    '<span class="al-num al-hide-sm">' + num(r.tpx).toFixed(2) + '</span>' +
    '<span class="al-c-rule">' + tag(r.rule, 'rule') + '</span>' +
    '</div>').join('');
}

function renderToday() {
  const box = $('#al-today');
  const items = (DATA && DATA.todayTop) || [];
  $('#al-tod-src').textContent = items.length ? items.length + ' 只' : '';
  if (!items.length) { box.innerHTML = '<div class="hint">今日涨停幅度内无个股可触发严重异动</div>'; return; }
  box.innerHTML = items.map(r => '<div class="al-row">' + nameBlock(r) +
    '<span class="al-pct ' + cls(r.pct) + '">' + d2(r.pct) + '</span>' +
    '<span class="al-num al-need">' + (r.tday == null ? '—' : '+' + num(r.tday).toFixed(2) + '%') + '</span>' +
    '<span class="al-num">' + (r.need == null ? '—' : num(r.need).toFixed(2) + '%') + '</span>' +
    '<span class="al-num al-hide-sm">' + num(r.tpx).toFixed(2) + '</span>' +
    '<span class="al-c-rule">' + tag(r.rule, 'rule') + '</span>' +
    '</div>').join('');
}

function renderRecent() {
  const box = $('#al-recent');
  let items = (DATA && DATA.recent) || [];
  if (FLT === 'trigger') items = items.filter(x => x.status !== '停牌');
  else if (FLT === 'stop') items = items.filter(x => x.status === '停牌');
  $('#al-rec-src').textContent = items.length ? items.length + ' 条' : '';
  if (!items.length) { box.innerHTML = '<div class="hint">近期无记录</div>'; return; }
  box.innerHTML = items.map(x => {
    let st = x.status === '停牌'
      ? tag('停牌', 'stop') + (x.resume ? ' <span class="al-sub">复牌 ' + ymd2(x.resume) + '</span>' : ' <span class="al-sub">停牌中</span>')
      : tag('触发严重异动', 'hot');
    return '<div class="al-row">' + nameBlock(x) +
      '<span class="al-c-date">' + ymd2(x.date) + '</span>' +
      '<span class="al-why">' + st + (x.rule ? ' ' + tag(x.rule, 'rule') : '') + '</span>' +
      '<span class="al-pct ' + cls(x.next) + '">' + d2(x.next) + '</span>' +
      '</div>';
  }).join('');
}

function renderDev() {
  const box = $('#al-dev');
  const items = (DATA && DATA.dev) || [];
  $('#al-dev-src').textContent = (DATA && DATA.is_today ? '今日' : '上一交易日') + ' ' + ((DATA && DATA.updated) || '').slice(11, 16);
  if (!items.length) { box.innerHTML = '<div class="hint">暂无数据</div>'; return; }
  box.innerHTML = items.map(r => {
    const tags = (r.lbc ? tag(r.lbc, 'hot') : '') + (r.days != null ? tag(r.days + '日', '') : '');
    return '<div class="al-row">' +
      '<span class="al-name"><span class="al-nm">' + esc(r.n) + '</span>' +
      '<span class="al-code">' + esc(r.c || '') + (tags ? ' ' + tags : '') + '</span></span>' +
      '<span class="al-pct ' + cls(r.pct) + '">' + d2(r.pct) + '</span>' +
      '<span class="al-num al-hi">' + num(r.dev).toFixed(2) + '%</span>' +
      '<span class="al-num">' + (r.need == null ? '—' : Math.max(0, num(r.need)).toFixed(2) + '%') + '</span>' +
      '<span class="al-c-rule">' + tag(r.rule, 'rule') + '</span>' +
      '</div>';
  }).join('');
}

function monRows(items, isActive) {
  if (!items.length) return '<div class="hint">' + (isActive ? '当前无监管期证券' : '暂无记录') + '</div>';
  return items.map(x => '<div class="al-row">' + nameBlock(x) +
    '<span class="al-c-date al-w2">' + ymd(x.start) + '</span>' +
    '<span class="al-c-date al-w2">' + (x.end ? ymd(x.end) : (x.status || '—')) + '</span>' +
    '</div>').join('');
}

function renderMon() {
  const m = (DATA && DATA.monitor) || {};
  $('#al-mon-on').innerHTML = monRows(m.active || [], true);
  $('#al-mon-hist').innerHTML = monRows(m.hist || [], false);
  $('#al-mon-src').textContent = (m.hist || []).length ? (m.hist.length + ' 只') : '';
}

function render() {
  if (!DATA) return;
  const ix = DATA.idx || {};
  const pxEl = $('#al-idx-px'), chgEl = $('#al-idx-chg');
  if (pxEl) pxEl.textContent = ix.px ? ix.px.toFixed(2) : '—';
  if (chgEl) {
    chgEl.textContent = (ix.chg > 0 ? '+' : '') + num(ix.chg).toFixed(2) + ' ' + (ix.pct > 0 ? '+' : '') + num(ix.pct).toFixed(2) + '%';
    chgEl.className = 'mono ' + cls(ix.pct);
  }
  const dateEl = $('#al-date');
  if (dateEl) dateEl.textContent = ymd(DATA.trade_date);
  $('#al-upd').textContent = '更新 ' + (DATA.updated || '').slice(5, 16);
  if (TAB === 'serious') { renderNext(); renderToday(); renderRecent(); }
  else if (TAB === 'dev') renderDev();
  else renderMon();
}

async function load() {
  try {
    const r = await fetch('data/alert.json?_=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    DATA = await r.json();
    render();
  } catch (e) { }
}

document.querySelectorAll('.al-tabs .tab').forEach(b => b.addEventListener('click', () => setTab(b.dataset.t)));
document.querySelectorAll('#al-flt .tab').forEach(b => b.addEventListener('click', () => setFlt(b.dataset.f)));

tick();
setInterval(tick, 1000);
load();
setInterval(load, 60000);
