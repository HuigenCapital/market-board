'use strict';

const $ = s => document.querySelector(s);
const pad2 = n => (n < 10 ? '0' + n : '' + n);
const num = v => { const n = +v; return isFinite(n) ? n : 0; };
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

const TX_IDX = [['sh000001', '上证'], ['sz399001', '深成'], ['sz399006', '创业板'], ['sh000688', '科创50'], ['sh000905', '中证500'], ['bj899050', '北证50']];
const EM_UT = '7eea3edcaed734bea9cbfc24409ed989';
const CHG_TYPES = '4,8,16,32,64,128,8193,8194,8201,8202,8203,8204,8215,8216';

const TYPE = {
  4: '涨停', 8: '跌停', 16: '打开涨停', 32: '打开跌停', 64: '大单买入', 128: '大单卖出',
  8193: '大笔买入', 8194: '大笔卖出', 8201: '火箭发射', 8202: '快速反弹',
  8203: '高台跳水', 8204: '加速下跌', 8211: '有大买盘', 8212: '有大卖盘',
  8215: '向上缺口', 8216: '向下缺口'
};
const TYPE_SEL = [4, 8, 8201, 8202, 8203, 8204, 8193, 8194, 8215, 8216];

/* ---------------- config ---------------- */
let CFG = Object.assign({
  notifyOn: true,
  types: [4, 8, 8201, 8203, 8204],
  minPct: 3,
  watchPct: 7,
  watch: '510500'
}, JSON.parse(localStorage.getItem('mb_cfg') || '{}'));
CFG.types = (CFG.types || []).map(Number).filter(x => !isNaN(x));

function saveCfg() { localStorage.setItem('mb_cfg', JSON.stringify(CFG)); }

const S = {
  idx: {}, breadth: null, zt: null,
  boards: { hy: null, gn: null }, tab: 'hy',
  chg: [], news: [], slow: null,
  vol: null,
  bchg: [], bpct: { hy: {}, gn: {} }, bts: { hy: 0, gn: 0 },
  seen: new Set(JSON.parse(localStorage.getItem('mb_seen') || '[]')),
  hist: {}, boardPrev: {}, watchNotified: {}
};
let chgFirst = true;

/* ---------------- utils ---------------- */
function isTradingNow() {
  const d = new Date(); const w = d.getDay();
  if (w === 0 || w === 6) return false;
  const m = d.getHours() * 60 + d.getMinutes();
  return (m >= 555 && m <= 695) || (m >= 775 && m <= 905);
}
function mktLabel() {
  const d = new Date(); const w = d.getDay();
  if (w === 0 || w === 6) return ['休市', ''];
  const m = d.getHours() * 60 + d.getMinutes();
  if (m >= 570 && m <= 690) return ['交易中', 'open'];
  if (m >= 690 && m <= 780) return ['午间休市', 'noon'];
  if (m > 780 && m <= 900) return ['交易中', 'open'];
  if (m >= 555 && m < 570) return ['集合竞价', 'open'];
  return ['休市', ''];
}
function hhmmss(tm) { tm = String(tm || '').padStart(6, '0'); return tm.slice(0, 2) + ':' + tm.slice(2, 4) + ':' + tm.slice(4, 6); }

async function jget(url, ms) {
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), ms || 9000);
  try {
    const r = await fetch(url, { cache: 'no-store', signal: ctl.signal });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return await r.json();
  } finally { clearTimeout(t); }
}
async function txGet(codes) {
  const r = await fetch('https://qt.gtimg.cn/q=' + codes.join(','), { cache: 'no-store' });
  const buf = await r.arrayBuffer();
  const txt = new TextDecoder('gbk').decode(buf);
  const out = {};
  txt.split(';').forEach(seg => {
    const m = seg.match(/v_([a-z0-9]+)="([^"]*)"/);
    if (!m) return;
    const f = m[2].split('~');
    if (f.length < 38) return;
    out[m[1]] = {
      name: f[1], code: f[2], px: num(f[3]), pre: num(f[4]), open: num(f[5]),
      chg: num(f[31]), pct: num(f[32]), high: num(f[33]), low: num(f[34]), amt: num(f[37])
    };
  });
  return out;
}
function normCode(c) {
  c = String(c).trim().toLowerCase();
  if (/^(sh|sz|bj)\d+/.test(c)) return c;
  if (/^\d{6}$/.test(c)) {
    if ('569'.indexOf(c[0]) >= 0) return 'sh' + c;
    if ('0123'.indexOf(c[0]) >= 0) return 'sz' + c;
    return 'bj' + c;
  }
  return null;
}
function watchCodes() {
  return String(CFG.watch || '').split(/[,\s，]+/).map(normCode).filter(Boolean);
}
function fmtYi(v) {
  const a = Math.abs(v);
  if (a >= 1e8) return (v / 1e8).toFixed(2) + '亿';
  if (a >= 1e4) return (v / 1e4).toFixed(0) + '万';
  return v.toFixed(0);
}

/* ---------------- toast + notification ---------------- */
let lastNote = {};
function toast(title, body) {
  const el = document.createElement('div');
  el.className = 'toast';
  el.innerHTML = '<div class="tt">' + esc(title) + '</div>' + (body ? '<div>' + esc(body) + '</div>' : '');
  $('#toasts').appendChild(el);
  setTimeout(() => { el.remove(); }, 8000);
  const box = $('#toasts');
  while (box.children.length > 6) box.firstChild.remove();
}
/* 通知中心（notify.html）开着时，其他页不再重复弹；本页在 iframe 里（即通知中心内部）照常弹 */
function hubAlive() {
  try { const h = +localStorage.getItem('mb_hub'); return h && (Date.now() - h) < 45000; } catch (e) { return false; }
}
function logAlert(src, title, body) {
  try {
    const a = JSON.parse(localStorage.getItem('mb_log') || '[]');
    a.unshift({ t: Date.now(), s: src, ti: title, bd: body || '' });
    localStorage.setItem('mb_log', JSON.stringify(a.slice(0, 40)));
  } catch (e) { }
}
function notify(title, body, tag) {
  const now = Date.now();
  if (!CFG.notifyOn) return;            // 总开关关闭：连页面内 toast 也不弹
  if (tag && lastNote[tag] && now - lastNote[tag] < 60000) return;
  if (tag) lastNote[tag] = now;
  toast(title, body);
  if (window.self === window.top && hubAlive()) return;   // 通知中心在值 → 系统弹窗交给它，避免重复
  logAlert('stock', title, body);
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  try { new Notification(title, { body: body || '', tag: tag || undefined, silent: false }); } catch (e) { }
}
async function askNotify() {
  if (!('Notification' in window)) { toast('此浏览器不支持系统通知', '请用 Chrome/Edge 打开'); return; }
  const perm = Notification.permission;
  // 已开 → 再点一下就是关（不用去设置里改再刷新）
  if (perm === 'granted' && CFG.notifyOn) {
    CFG.notifyOn = false; saveCfg(); paintBell(); paintSettings();
    toast('通知已关闭', '浏览器授权仍保留，点「🔕 通知已关」可随时再开');
    return;
  }
  if (perm === 'granted') {
    CFG.notifyOn = true; saveCfg(); paintBell(); paintSettings();
    toast('通知已开启', '页面打开期间会弹窗提醒');
    return;
  }
  if (perm === 'denied') {
    toast('通知已被浏览器屏蔽', '地址栏左侧 🔒 → 网站设置 → 通知 → 允许');
    return;
  }
  const p = await Notification.requestPermission();
  if (p === 'granted') { CFG.notifyOn = true; saveCfg(); paintBell(); paintSettings(); toast('通知已开启', '页面打开期间会弹窗提醒'); }
  else toast('通知权限未授予', '在浏览器地址栏左侧可重新允许');
}
function paintBell() {
  const b = $('#btn-bell');
  if (!('Notification' in window)) { b.textContent = '🔔 不支持通知'; return; }
  const granted = Notification.permission === 'granted';
  const on = granted && CFG.notifyOn;
  if (on) {
    b.textContent = '🔔 已开 · 点此关闭';
    b.style.borderColor = '#2b6e46';
    b.title = '点击即关闭通知';
  } else if (granted) {
    b.textContent = '🔕 已关 · 点此开启';
    b.style.borderColor = '';
    b.title = '点击即重新开启通知';
  } else {
    b.textContent = '🔔 开启通知';
    b.style.borderColor = '';
    b.title = '点击授权并开启浏览器通知';
  }
}

/* ---------------- 大盘 ---------------- */
async function loadIdx() {
  const codes = TX_IDX.map(x => x[0]).concat(watchCodes());
  const d = await txGet(codes);
  S.idx = d;
  renderIdx(); renderVol(); renderWatch(); checkIdxMove(); checkWatch();
}
/* 已交易分钟数（0-240） */
function elapsedMin() {
  const d = new Date(); const w = d.getDay();
  if (w === 0 || w === 6) return 240;
  const m = d.getHours() * 60 + d.getMinutes();
  if (m < 570) return 0;
  if (m <= 690) return m - 570;
  if (m < 780) return 120;
  if (m <= 900) return 120 + (m - 780);
  return 240;
}
function fmtDate(d) { return d.length === 8 ? (+d.slice(4, 6)) + '-' + (+d.slice(6, 8)) : d; }
function renderVol() {
  const v = S.vol;
  const elT = $('#v-today'), elD = $('#v-diff'), elY = $('#v-yday'), elE = $('#v-est'), elW = $('#v-estwrap');
  if (!elT) return;
  if (!v || !v.amt) { elT.textContent = '-'; elD.textContent = '-'; elE.textContent = '-'; return; }
  const t = num(v.amt);
  elT.textContent = Math.round(t).toLocaleString() + '亿';
  elT.title = '行情日 ' + fmtDate(String(v.d || ''));
  // 昨日 = hist 里比 d 早的最近一天
  const hist = v.hist || {};
  const keys = Object.keys(hist).filter(k => String(k) < String(v.d)).sort();
  const y = keys.length ? num(hist[keys[keys.length - 1]]) : 0;
  if (y > 0) {
    const dv = t - y, dp = y ? dv / y * 100 : 0;
    elD.textContent = (dv > 0 ? '+' : '') + Math.round(dv).toLocaleString() + '亿 (' + (dp > 0 ? '+' : '') + dp.toFixed(1) + '%)';
    elD.className = dv > 0 ? 'up' : (dv < 0 ? 'down' : 'flat');
    elY.textContent = '昨 ' + Math.round(y).toLocaleString() + '亿（' + fmtDate(keys[keys.length - 1]) + '）';
  } else {
    elD.textContent = '-'; elD.className = ''; elY.textContent = '';
  }
  const d = new Date();
  const today = d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate());
  const em = elapsedMin();
  if (String(v.d) !== today || em >= 240) {
    elW.firstChild.textContent = '全天 ';
    elE.textContent = Math.round(t).toLocaleString() + '亿';
  } else if (em >= 5) {
    elW.firstChild.textContent = '预计全天 ';
    elE.textContent = '≈' + Math.round(t * 240 / em).toLocaleString() + '亿';
  } else {
    elW.firstChild.textContent = '预计全天 ';
    elE.textContent = '开盘后测算';
  }
}
/* 昨日成交额已改由 slow.json 的 turnover.hist 提供（见 renderVol） */
function renderIdx() {
  const el = $('#idx-grid');
  let html = '';
  TX_IDX.forEach(([code, nm]) => {
    const it = S.idx[code];
    if (!it) { html += '<div class="idx"><div class="nm">' + nm + '</div><div class="px">-</div></div>'; return; }
    const cls = it.pct > 0 ? 'up' : (it.pct < 0 ? 'down' : 'flat');
    html += '<div class="idx"><div class="nm">' + nm + '</div>' +
      '<div class="px ' + cls + '">' + it.px.toFixed(2) + '</div>' +
      '<div class="sub ' + cls + '">' + (it.pct > 0 ? '+' : '') + it.pct.toFixed(2) + '%' +
      '<span class="amt">' + (it.amt ? (it.amt / 1e4).toFixed(0) + '亿' : '') + '</span></div></div>';
  });
  el.innerHTML = html;
}
function checkIdxMove() {
  const now = Date.now();
  [['sh000001', '上证'], ['sz399006', '创业板']].forEach(([c, nm]) => {
    const it = S.idx[c]; if (!it) return;
    const h = S.hist[c] = (S.hist[c] || []);
    h.push([now, it.pct]);
    while (h.length && now - h[0][0] > 240000) h.shift();
    if (!isTradingNow() || h.length < 4) return;
    const dv = it.pct - h[0][1];
    if (Math.abs(dv) >= 0.6) {
      notify('指数异动 · ' + nm, (dv > 0 ? '+' : '') + dv.toFixed(2) + '% / 3分钟，现 ' + it.pct.toFixed(2) + '%', 'idx-' + c);
      h.length = 0;
    }
  });
}

/* ---------------- 涨跌家数 + 涨停 ---------------- */
async function loadBreadth() {
  try {
    const d = await jget('https://push2delay.eastmoney.com/api/qt/ulist.np/get?secids=1.000001,0.399106&fields=f104,f105,f106');
    let diff = (d.data && d.data.diff) || [];
    if (!Array.isArray(diff)) diff = Object.values(diff);
    let up = 0, dn = 0, fl = 0;
    diff.forEach(x => { up += num(x.f104); dn += num(x.f105); fl += num(x.f106); });
    if (up + dn + fl > 0) { S.breadth = { up: up, down: dn, flat: fl }; }
  } catch (e) { /* 用 slow 兜底 */ }
  renderBreadth();
}
function renderBreadth() {
  const b = S.breadth || (S.slow && S.slow.breadth);
  if (b) {
    const tot = b.up + b.flat + b.down || 1;
    $('#b-up').style.width = (b.up / tot * 100).toFixed(1) + '%';
    $('#b-flat').style.width = (b.flat / tot * 100).toFixed(1) + '%';
    $('#b-dn').style.width = (b.down / tot * 100).toFixed(1) + '%';
    $('#n-up').textContent = b.up; $('#n-flat').textContent = b.flat; $('#n-dn').textContent = b.down;
  }
  const z = S.zt || (S.slow && S.slow.zt);
  if (z) {
    $('#n-zt').textContent = z.count; $('#n-dt').textContent = z.dt;
    $('#n-zb').textContent = z.zb; $('#n-fb').textContent = z.seal == null ? '-' : z.seal + '%';
  }
}

/* ---------------- 板块资金 ---------------- */
function filterBoards(arr) {
  const bad = ['昨日', '首板', '连板', '涨停', '融资融券', '标普', 'MSCI', '富时', '转债', '预盈预增', 'HS300', '上证', '深证', '重仓', '机构', 'QFII', '沪股通', '深股通', '同花顺', '东方财富', '茅指数', '宁组合'];
  return arr.map(it => ({
    n: String(it.f14 || ''), c: it.f12,
    pct: num(it.f3), net: num(it.f62), rate: num(it.f184)
  })).filter(x => x.n && !bad.some(k => x.n.indexOf(k) >= 0));
}
async function loadBoards() {
  for (const key of ['hy', 'gn']) {
    const t = key === 'hy' ? 2 : 3;
    try {
      const [a, b] = await Promise.all([
        jget('https://push2delay.eastmoney.com/api/qt/clist/get?pn=1&pz=60&po=1&np=1&fltt=2&invt=2&fid=f62&fs=m:90+t:' + t + '&fields=f12,f14,f3,f62,f184'),
        jget('https://push2delay.eastmoney.com/api/qt/clist/get?pn=1&pz=60&po=0&np=1&fltt=2&invt=2&fid=f62&fs=m:90+t:' + t + '&fields=f12,f14,f3,f62,f184')
      ]);
      let da = (a.data && a.data.diff) || []; if (!Array.isArray(da)) da = Object.values(da);
      let db = (b.data && b.data.diff) || []; if (!Array.isArray(db)) db = Object.values(db);
      const all = filterBoards(da.concat(db));
      if (!all.length) throw new Error('empty');
      const map = {}; all.forEach(x => { map[x.n] = x; });
      const sorted = Object.values(map).sort((x, y) => y.net - x.net);
      S.boards[key] = { in: sorted.slice(0, 10), out: sorted.slice(-10).reverse(), live: true };
      checkBoardMove(key, sorted);
      detectBoardChg(key, sorted);
    } catch (e) {
      const fb = S.slow && S.slow.boards && S.slow.boards[key];
      if (fb) S.boards[key] = { in: fb.in, out: fb.out, live: false };
    }
  }
  renderBoards();
}
/* ---- 板块异动（自算：每次快照对比涨速） ---- */
function pushBchg(x, kind, delta, key) {
  const now = Date.now();
  const k = key + x.n;
  const dup = S.bchg.find(e => e.k === k && now - e.ts < 180000);
  if (dup) {
    dup.ts = now; dup.pct = x.pct; dup.net = x.net; dup.kind = kind; dup.delta = delta;
    S.bchg.sort((a, b) => b.ts - a.ts); renderBchg(); return;
  }
  S.bchg.unshift({ ts: now, k: k, n: x.n, kind: kind, pct: x.pct, net: x.net, delta: delta, tab: key });
  if (S.bchg.length > 60) S.bchg.length = 60;
  renderBchg();
}
function detectBoardChg(key, sorted) {
  const now = Date.now();
  const prev = S.bpct[key] || {};
  const last = S.bts[key] || 0;
  const cur = {};
  sorted.forEach(x => { cur[x.n] = x.pct; });
  if (!last) {
    // 首次快照：先把当前最强/最弱记下来当种子，页面一打开就有内容
    sorted.slice(0, 4).forEach(x => pushBchg(x, '走强', 0, key));
    sorted.slice(-3).forEach(x => { if (x.pct < 0) pushBchg(x, '走弱', 0, key); });
  } else {
    const dt = Math.max(15000, now - last);
    sorted.forEach(x => {
      const p0 = prev[x.n]; if (p0 == null) return;
      const dv = x.pct - p0;
      const spd = dv / (dt / 60000);              // 折算成 %/分钟
      if (spd >= 0.6) pushBchg(x, '急拉', dv, key);
      else if (spd <= -0.6) pushBchg(x, '跳水', dv, key);
    });
  }
  S.bpct[key] = cur; S.bts[key] = now;
}
function renderBchg() {
  const el = $('#bchg-list'); if (!el) return;
  const src = $('#bchg-src');
  if (src) src.textContent = (S.boards.hy && S.boards.hy.live) ? '实时' : '快照';
  if (!S.bchg.length) { el.innerHTML = '<span class="hint">每 30 秒对比板块快照，自动标记急拉/跳水…</span>'; return; }
  el.innerHTML = S.bchg.slice(0, 50).map(e => {
    const d = new Date(e.ts);
    const hm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    const buy = e.kind === '急拉' || e.kind === '走强';
    const cls = e.pct > 0 ? 'up' : (e.pct < 0 ? 'down' : 'flat');
    return '<div class="fitem"><span class="ft">' + hm + '</span>' +
      '<span class="fn">' + esc(e.n) + '</span>' +
      '<span class="fl ' + (buy ? 'buy' : 'sell') + '">' + e.kind + '</span>' +
      '<span class="fv ' + (e.net >= 0 ? 'pos' : 'neg') + '">' + (e.net > 0 ? '+' : '') + fmtYi(e.net) + '</span>' +
      '<span class="fp ' + cls + '">' + (e.pct > 0 ? '+' : '') + e.pct.toFixed(2) + '%</span></div>';
  }).join('');
}
function checkBoardMove(key, sorted) {
  const now = Date.now();
  const top = sorted.slice(0, 6).map(x => x.n);
  const prev = S.boardPrev[key] || { top: [], ts: 0 };
  if (isTradingNow() && prev.top.length && now - prev.ts > 60000) {
    top.forEach(n => {
      if (prev.top.indexOf(n) < 0) {
        const it = sorted.find(x => x.n === n);
        if (it && it.pct >= 1.5) notify('板块异动 · ' + n, '新进入资金流入前6，涨 ' + it.pct.toFixed(2) + '% 主力 ' + fmtYi(it.net), 'board-' + key + '-' + n);
      }
    });
  }
  S.boardPrev[key] = { top: top, ts: now };
}
function renderBoards() {
  const b = S.boards[S.tab];
  const srcEl = $('#board-src');
  if (srcEl) srcEl.textContent = b ? (b.live ? '实时' : '快照') : '';
  const build = (arr) => arr.map(x => {
    const cls = x.pct > 0 ? 'up' : (x.pct < 0 ? 'down' : 'flat');
    return '<div class="brow"><span class="bn">' + esc(x.n) + '</span><span class="bp ' + cls + '">' +
      (x.pct > 0 ? '+' : '') + x.pct.toFixed(2) + '%</span><span class="bv ' + (x.net >= 0 ? 'pos' : 'neg') + '">' +
      (x.net > 0 ? '+' : '') + fmtYi(x.net) + '</span></div>';
  }).join('');
  if (b) {
    $('#b-in').innerHTML = build(b.in);
    $('#b-out').innerHTML = build(b.out);
  }
  renderBchg();
}

/* ---------------- 盘中异动 ---------------- */
function chgPct(it) {
  const p = String(it.i || '').split(',').map(Number).filter(x => !isNaN(x));
  if (!p.length) return null;
  if ([64, 128, 8193, 8194].indexOf(+it.t) >= 0) return p.length >= 3 ? p[2] : null;
  return p[p.length - 1];
}
async function loadChg() {
  try {
    const d = await jget('https://push2ex.eastmoney.com/getAllStockChanges?type=' + CHG_TYPES + '&ut=' + EM_UT + '&dpt=wzchanges&pageindex=0&pagesize=60');
    const arr = (d.data && d.data.allstock) || [];
    if (arr.length) {
      applyChg(arr.map(x => ({ tm: String(x.tm || '0').padStart(6, '0'), c: x.c, n: x.n, t: x.t, i: x.i })));
      $('#chg-src').textContent = '实时';
    }
  } catch (e) {
    if (!S.chg.length && S.slow && S.slow.chg) { S.chg = S.slow.chg; $('#chg-src').textContent = '快照'; }
    else if (S.chg.length) $('#chg-src').textContent = '快照';
  }
  renderChg();
}
function applyChg(arr) {
  S.chg = arr;
  const fresh = [];
  arr.forEach(it => {
    const k = it.c + '|' + it.t + '|' + it.tm;
    if (!S.seen.has(k)) { S.seen.add(k); fresh.push(it); }
  });
  if (S.seen.size > 5000) { S.seen = new Set(arr.map(it => it.c + '|' + it.t + '|' + it.tm)); }
  try { localStorage.setItem('mb_seen', JSON.stringify(Array.from(S.seen).slice(-2500))); } catch (e) { }
  if (chgFirst) { chgFirst = false; return; }
  if (!CFG.notifyOn) return;
  fresh.forEach(it => {
    const t = +it.t;
    if (CFG.types.indexOf(t) < 0) return;
    const p = chgPct(it);
    if (p != null && [8201, 8203, 8204].indexOf(t) >= 0 && Math.abs(p) * 100 < CFG.minPct) return;
    const lbl = TYPE[t] || ('异动 ' + t);
    const pt = p != null ? ' ' + (p > 0 ? '+' : '') + (p * 100).toFixed(2) + '%' : '';
    notify((it.n || it.c) + ' · ' + lbl, lbl + pt, 'chg-' + it.c + '-' + t);
  });
}
function renderChg() {
  // 列表也只显示已勾选的异动类型，和通知保持一致
  const shown = S.chg.filter(it => CFG.types.indexOf(+it.t) >= 0);
  $('#chg-list').innerHTML = shown.slice(0, 60).map(it => {
    const t = +it.t; const lbl = TYPE[t] || ('异动' + t);
    const p = chgPct(it);
    const cls = p == null ? 'flat' : (p > 0 ? 'up' : 'down');
    const isBuy = [8193, 64, 8201, 8202, 8215, 4].indexOf(t) >= 0;
    return '<div class="fitem"><span class="ft">' + hhmmss(it.tm) + '</span>' +
      '<span class="fn">' + esc(it.n) + '</span>' +
      '<span class="fl ' + (isBuy ? 'buy' : 'sell') + '">' + esc(lbl) + '</span>' +
      '<span class="fp ' + cls + '">' + (p != null ? (p > 0 ? '+' : '') + (p * 100).toFixed(2) + '%' : '') + '</span></div>';
  }).join('');
}

/* ---------------- 新闻流 ---------------- */
async function loadNews() {
  try {
    const d = await jget('data/news.json?_=' + Date.now());
    if (d && d.items) {
      S.news = d.items;
      // 显示「最新一条电报的时间」，而不是文件写入时间（没新消息时文件不重写）
      const t0 = (d.items[0] || {}).ts || 0;
      const dd = new Date(t0 * 1000);
      $('#news-src').textContent = t0 ? ('最新 ' + pad2(dd.getHours()) + ':' + pad2(dd.getMinutes())) : '';
      $('#news-src').title = '数据文件更新于 ' + (d.updated || '');
    }
  } catch (e) { }
  renderNews();
}
function renderNews() {
  $('#news-list').innerHTML = S.news.slice(0, 80).map(it => {
    const d = new Date((it.ts || 0) * 1000);
    const hm = it.ts ? pad2(d.getHours()) + ':' + pad2(d.getMinutes()) : '--:--';
    return '<div class="nitem' + (it.imp ? ' imp' : '') + '">' +
      (it.imp ? '<span class="nd"></span>' : '') +
      '<span class="nt">' + hm + '</span><span class="nx">' + esc(it.text) + '</span></div>';
  }).join('');
}

/* ---------------- 自选 ---------------- */
function renderWatch() {
  const codes = watchCodes();
  if (!codes.length) { $('#watch-list').innerHTML = '<span class="hint">点「编辑」添加代码（如 510500,603690,300145）</span>'; return; }
  $('#watch-list').innerHTML = codes.map(c => {
    const it = S.idx[c];
    if (!it) return '<div class="witem"><div class="wn">' + c + '</div><div class="wp">-</div><div class="wc flat">-</div></div>';
    const cls = it.pct > 0 ? 'up' : (it.pct < 0 ? 'down' : 'flat');
    return '<div class="witem"><div class="wn">' + esc(it.name) + '</div>' +
      '<div class="wp ' + cls + '">' + it.px.toFixed(2) + '</div>' +
      '<div class="wc ' + cls + '">' + (it.pct > 0 ? '+' : '') + it.pct.toFixed(2) + '%</div></div>';
  }).join('');
}
function checkWatch() {
  if (!isTradingNow() || !CFG.notifyOn) return;
  const day = new Date().toISOString().slice(0, 10);
  watchCodes().forEach(c => {
    const it = S.idx[c]; if (!it || !it.pct) return;
    const k = c + '|' + day;
    if (Math.abs(it.pct) >= CFG.watchPct && !S.watchNotified[k]) {
      S.watchNotified[k] = 1;
      notify('自选异动 · ' + it.name, (it.pct > 0 ? '+' : '') + it.pct.toFixed(2) + '% 现价 ' + it.px.toFixed(2), 'w-' + c);
    }
  });
}

/* ---------------- slow 兜底 ---------------- */
async function loadSlow() {
  try {
    const d = await jget('data/slow.json?_=' + Date.now());
    if (!d) return;
    S.slow = d;
    if (!S.breadth && d.breadth) S.breadth = d.breadth;
    if (!S.zt && d.zt) S.zt = d.zt;
    if (!S.boards.hy && d.boards && d.boards.hy) S.boards.hy = Object.assign({ live: false }, d.boards.hy);
    if (!S.boards.gn && d.boards && d.boards.gn) S.boards.gn = Object.assign({ live: false }, d.boards.gn);
    if (!S.chg.length && d.chg) S.chg = d.chg;
    if (d.turnover) S.vol = d.turnover;
    renderBreadth(); renderBoards(); renderChg(); renderVol();
  } catch (e) { }
}

/* ---------------- settings ---------------- */
function paintSettings() {
  $('#set-on').checked = !!CFG.notifyOn;
  $('#set-pct').value = CFG.minPct;
  $('#set-wpct').value = CFG.watchPct;
  $('#set-types').innerHTML = TYPE_SEL.map(t =>
    '<label><input type="checkbox" value="' + t + '"' + (CFG.types.indexOf(t) >= 0 ? ' checked' : '') + '>' + TYPE[t] + '</label>').join('');
}
function saveSettings() {
  CFG.notifyOn = $('#set-on').checked;
  CFG.minPct = num($('#set-pct').value) || 3;
  CFG.watchPct = num($('#set-wpct').value) || 7;
  const ts = Array.from(document.querySelectorAll('#set-types input:checked')).map(x => +x.value);
  CFG.types = ts;
  saveCfg(); paintBell(); renderChg();
  $('#settings').classList.add('hidden');
}

/* ---------------- 调度 ---------------- */
function loop(name, ms, fn) {
  let busy = false;
  async function tick() {
    if (!busy) {
      busy = true;
      try { await fn(); } catch (e) { console.warn(name, e && e.message); }
      busy = false;
    }
    const iv = isTradingNow() ? ms : Math.max(ms * 2, 60000);
    setTimeout(tick, iv);
  }
  tick();
}

function tickClock() {
  const d = new Date();
  $('#clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  const lb = mktLabel();
  const b = $('#mkt');
  b.textContent = lb[0]; b.className = 'badge ' + lb[1];
}

(function init() {
  paintBell(); paintSettings(); tickClock(); setInterval(tickClock, 1000);

  $('#btn-bell').addEventListener('click', askNotify);
  $('#btn-set').addEventListener('click', () => { paintSettings(); $('#settings').classList.remove('hidden'); });
  $('#btn-close').addEventListener('click', () => $('#settings').classList.add('hidden'));
  $('#btn-save').addEventListener('click', saveSettings);
  $('#btn-watch').addEventListener('click', () => {
    const v = prompt('自选代码（逗号分隔，如 510500,603690,300145）', CFG.watch || '');
    if (v != null) { CFG.watch = v.trim(); saveCfg(); renderWatch(); loadIdx().catch(() => { }); }
  });
  document.querySelectorAll('.tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('on'));
    b.classList.add('on'); S.tab = b.getAttribute('data-tab'); renderBoards();
  }));

  loadSlow(); loadNews(); renderVol(); renderBchg();
  loop('idx', 3000, loadIdx);
  loop('breadth', 15000, loadBreadth);
  loop('boards', 30000, loadBoards);
  loop('chg', 15000, loadChg);
  loop('news', 60000, loadNews);
  loop('slow', 60000, loadSlow);
})();
