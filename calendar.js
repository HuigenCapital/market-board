'use strict';

const $ = s => document.querySelector(s);
const pad2 = n => (n < 10 ? '0' + n : '' + n);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmtVal = v => (Math.abs(v) >= 1000 ? (+v).toFixed(2).replace(/\.00$/, '') : String(+v.toFixed(3)));

const CATS = [
  { k: 'expiry', n: '交割日', c: '#f59e0b' },
  { k: 'macro', n: '宏观数据', c: '#60a5fa' },
  { k: 'policy', n: '政策会议', c: '#c084fc' },
  { k: 'earn', n: '公司业绩', c: '#f472b6' },
  { k: 'other', n: '新股/事件', c: '#9aa4b2' },
  { k: 'meeting', n: '行业会议', c: '#2dd4bf' }
];
const CAT = {}; CATS.forEach(c => { CAT[c.k] = c; });
const DEFAULT_CATS = ['expiry', 'macro', 'policy', 'earn', 'other'];

const WD = ['日', '一', '二', '三', '四', '五', '六'];

const S = {
  data: null,
  y: 0, m: 0,
  cats: new Set(JSON.parse(localStorage.getItem('mb_cal_cats') || 'null') || DEFAULT_CATS),
  sel: null,
  watch: new Set()
};

function todayStr() {
  const d = new Date();
  return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
}
function ds(y, m, d) { return y + '-' + pad2(m) + '-' + pad2(d); }

function loadWatch() {
  try {
    const cfg = JSON.parse(localStorage.getItem('mb_cfg') || '{}');
    String(cfg.watch || '').split(/[,\s，]+/).forEach(w => {
      const m = String(w).trim().match(/(\d{6})/);
      if (m) S.watch.add(m[1]);
    });
  } catch (e) { }
}

function eventsOf(day) {
  return (S.data && S.data.events && S.data.events[day]) || [];
}
function visEvents(day) {
  return eventsOf(day).filter(e => S.cats.has(e.k));
}
function isWatchEvent(e) {
  if (e.k !== 'earn' || !e.items || !S.watch.size) return false;
  return e.items.some(it => S.watch.has(String(it[0])));
}
function shortText(e) {
  if (e.k === 'earn' && e.n) return '业绩 ' + e.n + '家';
  const t = e.t || '';
  return t.length > 13 ? t.slice(0, 13) + '…' : t;
}

function renderTitle() {
  $('#cal-title').textContent = S.y + '年' + S.m + '月';
  $('#cal-updated').textContent = S.data && S.data.updated ? '更新 ' + S.data.updated.slice(5, 16) : '';
}
function renderFilters() {
  const ym = S.y + '-' + pad2(S.m);
  const cnt = {};
  CATS.forEach(c => { cnt[c.k] = 0; });
  if (S.data && S.data.events) {
    Object.keys(S.data.events).forEach(day => {
      if (day.slice(0, 7) !== ym) return;
      S.data.events[day].forEach(e => { if (cnt[e.k] != null) cnt[e.k]++; });
    });
  }
  $('#cal-filters').innerHTML = CATS.map(c => {
    const on = S.cats.has(c.k);
    return '<button class="cal-fcat' + (on ? ' on' : '') + '" data-k="' + c.k + '" style="--cc:' + c.c + '">' +
      '<i></i>' + c.n + '<span class="n">' + cnt[c.k] + '</span></button>';
  }).join('');
  document.querySelectorAll('.cal-fcat').forEach(b => b.addEventListener('click', () => {
    const k = b.getAttribute('data-k');
    if (S.cats.has(k)) S.cats.delete(k); else S.cats.add(k);
    localStorage.setItem('mb_cal_cats', JSON.stringify(Array.from(S.cats)));
    render();
  }));
  $('#cal-legend').innerHTML = CATS.map(c => '<span class="cl"><i style="background:' + c.c + '"></i>' + c.n + '</span>').join('') +
    (S.watch.size ? '<span class="cl"><i style="background:#ff5c5c"></i>自选股业绩日标 ★</span>' : '');
}

function renderGrid() {
  const first = new Date(S.y, S.m - 1, 1);
  const offset = (first.getDay() + 6) % 7;   // 周一为首列
  const days = new Date(S.y, S.m, 0).getDate();
  const today = todayStr();
  const cells = [];
  for (let i = 0; i < offset; i++) cells.push('<div class="cal-cell out"></div>');
  for (let d = 1; d <= days; d++) {
    const day = ds(S.y, S.m, d);
    const wd = new Date(S.y, S.m - 1, d).getDay();
    const evs = visEvents(day);
    const all = eventsOf(day);
    const hit = all.some(isWatchEvent);
    const isToday = day === today;
    let chips = '';
    evs.slice(0, 3).forEach(e => {
      const c = CAT[e.k] ? CAT[e.k].c : '#9aa4b2';
      chips += '<span class="cal-ev" style="--cc:' + c + '" title="' + esc(e.t) + '">' + esc(shortText(e)) + '</span>';
    });
    if (evs.length > 3) chips += '<span class="cal-more">+' + (evs.length - 3) + '</span>';
    cells.push('<div class="cal-cell' + (wd === 0 || wd === 6 ? ' we' : '') + (isToday ? ' today' : '') +
      (S.sel === day ? ' sel' : '') + (hit ? ' hit' : '') + '" data-d="' + day + '">' +
      '<div class="cal-dnum">' + d + (hit ? '<span class="cal-star">★</span>' : '') +
      (evs.length ? '<span class="cal-cnt">' + evs.length + '</span>' : '') + '</div>' +
      '<div class="cal-evs">' + chips + '</div></div>');
  }
  const tail = (7 - ((offset + days) % 7)) % 7;
  for (let i = 0; i < tail; i++) cells.push('<div class="cal-cell out"></div>');
  $('#cal-grid').innerHTML = cells.join('');
  document.querySelectorAll('.cal-cell[data-d]').forEach(el => el.addEventListener('click', () => {
    S.sel = el.getAttribute('data-d');
    renderGrid(); renderDetail();
  }));
}

function renderDetail() {
  const day = S.sel;
  const el = $('#cal-detail');
  if (!day) { el.innerHTML = '<span class="hint">点击日历中的日期查看当日事件</span>'; $('#cal-day').textContent = ''; return; }
  const parts = day.split('-');
  const d = new Date(+parts[0], +parts[1] - 1, +parts[2]);
  $('#cal-day').textContent = (+parts[1]) + '月' + (+parts[2]) + '日 周' + WD[d.getDay()];
  const all = eventsOf(day);
  if (!all.length) { el.innerHTML = '<span class="hint">当日无登记事件</span>'; return; }
  el.innerHTML = all.map(e => {
    const c = CAT[e.k] || { n: e.k, c: '#9aa4b2' };
    const w = isWatchEvent(e) ? '<span class="cal-wtag">★ 自选</span>' : '';
    let items = '';
    if (e.k === 'earn' && e.items && e.items.length) {
      const names = e.items.map(it => {
        const on = S.watch.has(String(it[0]));
        return '<span class="cal-st' + (on ? ' on' : '') + '">' + esc(it[1]) + '</span>';
      }).join('');
      items = '<div class="cal-stocks">' + names + (e.n > e.items.length ? '<span class="hint">等 ' + e.n + ' 家</span>' : '') + '</div>';
    }
    const dim = !S.cats.has(e.k) ? ' dim' : '';
    let val = '';
    if (e.k === 'macro' && (e.a != null || e.p != null)) {
      const f = v => (v == null ? '—' : esc(fmtVal(v)));
      val = '<div class="cal-val">公布 <b>' + f(e.a) + '</b><span class="sep">｜</span>预期 ' + f(e.f) +
            '<span class="sep">｜</span>前值 ' + f(e.p) + '</div>';
    }
    return '<div class="cal-ditem' + dim + '">' +
      '<div class="cal-dh"><span class="cal-badge" style="background:' + c.c + '22;color:' + c.c + ';border-color:' + c.c + '55">' + esc(c.n) + '</span>' +
      (e.tm ? '<span class="cal-tm">' + esc(e.tm) + '</span>' : '') +
      '<span class="cal-dt">' + esc(e.t) + '</span>' + w + '</div>' +
      (e.s ? '<div class="cal-ds">' + esc(e.s) + '</div>' : '') + val + items + '</div>';
  }).join('');
}

function render() {
  renderTitle(); renderFilters(); renderGrid(); renderDetail();
}

function shiftMonth(delta) {
  let m = S.m + delta, y = S.y;
  if (m < 1) { m = 12; y--; }
  if (m > 12) { m = 1; y++; }
  S.y = y; S.m = m; S.sel = null;
  render();
}

(function init() {
  const t = todayStr().split('-').map(Number);
  S.y = t[0]; S.m = t[1];
  S.sel = todayStr();
  loadWatch();
  $('#cal-prev').addEventListener('click', () => shiftMonth(-1));
  $('#cal-next').addEventListener('click', () => shiftMonth(1));
  $('#cal-today').addEventListener('click', () => {
    S.y = t[0]; S.m = t[1]; S.sel = todayStr(); render();
  });
  fetch('data/calendar.json?_=' + Date.now())
    .then(r => r.json())
    .then(d => {
      S.data = d;
      render();
    })
    .catch(e => { $('#cal-detail').innerHTML = '<span class="hint">日历数据加载失败（需先构建 data/calendar.json）</span>'; });
  render();
})();
