'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const pad2 = n => (n < 10 ? '0' + n : '' + n);

const DC = 'https://datacenter-web.eastmoney.com/api/data/v1/get?';
let ROWS = [], DATE = '', SORT = 'net', Q = '', OPEN = {}, SEATS = {};

function fmtDate(d) { return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); }
function yi(v) {
  v = num(v); const a = Math.abs(v);
  if (a >= 1e8) return (v / 1e8).toFixed(2) + '亿';
  if (a >= 1e4) return (v / 1e4).toFixed(0) + '万';
  return v.toFixed(0);
}
function cls(v) { v = num(v); return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); }

async function dc(report, filter, sortCol, sortType, ps) {
  const q = new URLSearchParams({
    reportName: report, columns: 'ALL', filter: filter, pageNumber: '1',
    pageSize: String(ps || 200), sortColumns: sortCol, sortTypes: String(sortType == null ? -1 : sortType)
  });
  const r = await fetch(DC + q.toString(), { cache: 'no-store' });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const d = await r.json();
  return ((d.result || {}).data) || [];
}

function norm(r) {
  return {
    c: r.SECURITY_CODE, n: r.SECURITY_NAME_ABBR,
    pct: r.CHANGE_RATE, px: r.CLOSE_PRICE,
    net: r.BILLBOARD_NET_AMT, buy: r.BILLBOARD_BUY_AMT, sell: r.BILLBOARD_SELL_AMT,
    amt: r.ACCUM_AMOUNT, turn: r.TURNOVERRATE,
    why: r.EXPLANATION, note: r.EXPLAIN, seats: null
  };
}

/* 接口按「上榜原因」一行一条，同一只股票会重复出现 → 按代码合并成一只一行 */
function mergeRows(rows) {
  const MULTI = /连续|严重异常|累计/;
  const g = new Map();
  rows.forEach(r => {
    const k = r.c;
    if (!g.has(k)) g.set(k, []);
    g.get(k).push(r);
  });
  const out = [];
  g.forEach(arr => {
    arr.sort((a, b) => {
      const ma = MULTI.test(a.why || '') ? 1 : 0, mb = MULTI.test(b.why || '') ? 1 : 0;
      if (ma !== mb) return ma - mb;
      return Math.abs(num(b.net)) - Math.abs(num(a.net));
    });
    const p = Object.assign({}, arr[0]);
    p.list = arr.map(x => ({ why: x.why, note: x.note, net: x.net, buy: x.buy, sell: x.sell, amt: x.amt, turn: x.turn }));
    out.push(p);
  });
  return out;
}

async function fetchDate() {
  for (let i = 0; i < 10; i++) {
    const d = new Date(Date.now() - i * 86400000);
    if (d.getDay() === 0 || d.getDay() === 6) continue;
    const ds = fmtDate(d);
    try {
      const rows = await dc('RPT_DAILYBILLBOARD_DETAILSNEW', "(TRADE_DATE='" + ds + "')", 'BILLBOARD_NET_AMT', -1, 1);
      if (rows.length) return ds;
    } catch (e) { }
  }
  return null;
}

async function loadLive() {
  DATE = await fetchDate();
  if (!DATE) throw new Error('no date');
  const rows = await dc('RPT_DAILYBILLBOARD_DETAILSNEW', "(TRADE_DATE='" + DATE + "')", 'BILLBOARD_NET_AMT', -1, 300);
  ROWS = mergeRows(rows.map(norm));
  $('#lhb-src').textContent = '实时';
}

async function loadSnap() {
  const r = await fetch('data/lhb.json?_=' + Date.now(), { cache: 'no-store' });
  const d = await r.json();
  if (!d || !d.rows) throw new Error('no snapshot');
  DATE = d.date; ROWS = d.rows;
  (ROWS || []).forEach(x => { if (x.seats) SEATS[x.c] = x.seats; });
  $('#lhb-src').textContent = '快照 ' + (d.updated || '').slice(11, 16);
}

function sorted() {
  const q = Q.trim().toLowerCase();
  let a = ROWS.filter(x => !q || String(x.n).toLowerCase().indexOf(q) >= 0 || String(x.c).indexOf(q) >= 0 || String(x.why || '').toLowerCase().indexOf(q) >= 0);
  a = a.slice();
  if (SORT === 'net') a.sort((x, y) => num(y.net) - num(x.net));
  else if (SORT === 'netasc') a.sort((x, y) => num(x.net) - num(y.net));
  else if (SORT === 'pct') a.sort((x, y) => num(y.pct) - num(x.pct));
  else if (SORT === 'turn') a.sort((x, y) => num(y.turn) - num(x.turn));
  else if (SORT === 'amt') a.sort((x, y) => num(y.amt) - num(x.amt));
  return a;
}

function seatHtml(code) {
  const s = SEATS[code];
  if (!s) return '<div class="hint">席位加载中…</div>';
  const half = (arr, title) => '<div class="seat-col"><div class="seat-h">' + title + '</div>' + (arr || []).map(x =>
    '<div class="seat-row"><span class="seat-d" title="' + esc(x.d) + '">' + esc(x.d) + '</span>' +
    '<span class="seat-n ' + cls(x.n) + '">' + (num(x.n) > 0 ? '+' : '') + yi(x.n) + '</span></div>').join('') + '</div>';
  return '<div class="seats">' + half(s.buy, '买入席位（前5）') + half(s.sell, '卖出席位（前5）') + '</div>';
}

function render() {
  const arr = sorted();
  let h = '';
  if (!arr.length) {
    $('#lhb-list').innerHTML = '<section class="card"><span class="hint">无数据</span></section>';
    return;
  }
  arr.forEach((x, i) => {
    const open = !!OPEN[x.c];
    h += '<section class="card lhb-card" data-code="' + esc(x.c) + '">' +
      '<div class="lhb-row">' +
      '<div class="lhb-l1"><span class="lhb-i">' + (i + 1) + '</span><span class="lhb-name">' + esc(x.n) + '</span><span class="lhb-code">' + esc(x.c) + '</span>' +
      '<span class="lhb-pct ' + cls(x.pct) + '">' + (num(x.pct) > 0 ? '+' : '') + num(x.pct).toFixed(2) + '%</span></div>' +
      '<div class="lhb-l2"><span>净额 <b class="' + cls(x.net) + '">' + (num(x.net) > 0 ? '+' : '') + yi(x.net) + '</b></span>' +
      '<span>买 ' + yi(x.buy) + ' / 卖 ' + yi(x.sell) + '</span>' +
      '<span>成交 ' + yi(x.amt) + '</span><span>换手 ' + num(x.turn).toFixed(1) + '%</span></div>' +
      '<div class="lhb-why">' + esc(x.why || '') + (x.note ? ' <span class="hint">' + esc(x.note) + '</span>' : '') +
      ((x.list || []).length > 1 ? '<span class="lhb-mtag">共 ' + x.list.length + ' 个上榜原因</span>' : '') + '</div>' +
      ((x.list || []).length > 1 ? '<div class="lhb-mlist">' + x.list.map(r2 =>
        '<div class="lhb-mrow"><span class="lhb-mwhy">' + esc(r2.why || '') + '</span>' +
        '<span class="' + cls(r2.net) + '">' + (num(r2.net) > 0 ? '+' : '') + yi(r2.net) + '</span></div>').join('') + '</div>' : '') +
      '</div>' + (open ? seatHtml(x.c) : '') + '</section>';
  });
  $('#lhb-list').innerHTML = h;
  document.querySelectorAll('.lhb-card').forEach(el => el.addEventListener('click', async ev => {
    if (ev.target.closest('.seats')) return;
    const code = el.getAttribute('data-code');
    OPEN[code] = !OPEN[code];
    if (OPEN[code] && !SEATS[code]) {
      render();
      try {
        const flt = "(TRADE_DATE='" + DATE + "')(SECURITY_CODE=\"" + code + "\")";
        const [bs, ss] = await Promise.all([
          dc('RPT_BILLBOARD_DAILYDETAILSBUY', flt, 'BUY', -1, 10),
          dc('RPT_BILLBOARD_DAILYDETAILSSELL', flt, 'SELL', -1, 10)
        ]);
        SEATS[code] = {
          buy: bs.slice(0, 5).map(s => ({ d: s.OPERATEDEPT_NAME, b: s.BUY, s: s.SELL, n: s.NET })),
          sell: ss.slice(0, 5).map(s => ({ d: s.OPERATEDEPT_NAME, b: s.BUY, s: s.SELL, n: s.NET }))
        };
      } catch (e) { SEATS[code] = { buy: [], sell: [] }; }
      render();
    } else {
      render();
    }
  }));
}

function tickClock() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

async function init() {
  tickClock(); setInterval(tickClock, 1000);
  try { await loadLive(); } catch (e) { try { await loadSnap(); } catch (e2) { $('#lhb-list').innerHTML = '<section class="card"><span class="hint">数据加载失败</span></section>'; return; } }
  $('#lhb-date').textContent = DATE ? ('交易日 ' + DATE) : '';
  render();
  document.querySelectorAll('#lhb-sorts .tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('#lhb-sorts .tab').forEach(x => x.classList.remove('on'));
    b.classList.add('on'); SORT = b.getAttribute('data-sort'); render();
  }));
  $('#lhb-q').addEventListener('input', e => { Q = e.target.value || ''; render(); });
}

init();
