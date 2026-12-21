'use strict';

const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const pctStr = v => (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%';
const cls = v => (v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'));
const fmtAmt = v => (v >= 10000 ? (v / 10000).toFixed(2) + '万亿' : Math.round(v) + '亿');
const fmtNet = v => (v / 1e8 >= 0 ? '+' : '') + (v / 1e8).toFixed(2) + '亿';

const S = { dates: [], cur: null, data: null };

function loadDates() {
  return fetch('data/review_index.json?_=' + Date.now())
    .then(r => r.json())
    .then(d => { S.dates = (d.dates || []).slice().sort(); });
}
function show(date) {
  S.cur = date;
  fetch('data/review_' + date + '.json?_=' + Date.now())
    .then(r => r.json())
    .then(d => { S.data = d; render(); });
}

function render() {
  const d = S.data;
  if (!d) return;
  $('#rv-date').textContent = d.date.slice(0, 4) + '-' + d.date.slice(4, 6) + '-' + d.date.slice(6, 8);
  $('#rv-updated').textContent = (d.intraday ? '⚠ 盘中快照（未收盘）· ' : '') + '生成 ' + (d.updated || '').slice(5, 16);
  $('#rv-summary').innerHTML = '<b>' + esc(d.summary || '') + '</b>' +
    (d.prev_date ? '<div class="hint">上一交易日 ' + esc(d.prev_date) + '：' + esc(d.prev_summary || '') + '</div>' : '');

  // 指数
  const idx = d.indices || [];
  $('#rv-idx').innerHTML = idx.map(x => (
    '<div class="idx"><div class="nm">' + esc(x.n) + '</div>' +
    '<div class="px ' + cls(x.pct) + '">' + x.px.toFixed(2) + '</div>' +
    '<div class="sub ' + cls(x.pct) + '">' + pctStr(x.pct) +
    '<span class="amt">' + (x.amt ? fmtAmt(x.amt) : '') + (x.amt_chg != null ? ' ' + (x.amt_chg > 0 ? '+' : '') + x.amt_chg + '%' : '') + '</span></div></div>'
  )).join('');

  // 涨跌家数
  const b = d.breadth;
  if (b) {
    const tot = b.up + b.flat + b.down || 1;
    $('#rv-breadth').innerHTML =
      '<div class="bbar"><span class="bu" style="width:' + (b.up / tot * 100).toFixed(1) + '%"></span>' +
      '<span class="bf" style="width:' + (b.flat / tot * 100).toFixed(1) + '%"></span>' +
      '<span class="bd" style="width:' + (b.down / tot * 100).toFixed(1) + '%"></span></div>' +
      '<div class="btext"><span class="up">涨 <b>' + b.up + '</b></span><span class="flat">平 <b>' + b.flat + '</b></span>' +
      '<span class="down">跌 <b>' + b.down + '</b></span></div>';
  } else { $('#rv-breadth').innerHTML = ''; }

  // 涨停 / 连板梯队
  const z = d.zt;
  if (z) {
    const lad = (z.ladder || []).map(l =>
      '<div class="rv-lad"><span class="rv-lb">' + l.days + '板</span><span class="rv-cnt">' + l.cnt + ' 家</span>' +
      '<span class="rv-names">' + esc((l.names || []).join('、')) + (l.cnt > (l.names || []).length ? ' …' : '') + '</span></div>').join('');
    $('#rv-zt').innerHTML =
      '<div class="rv-ztline">涨停 <b class="up">' + z.count + '</b>' +
      (z.count_prev != null ? '<span class="hint">(前 ' + z.count_prev + ')</span>' : '') +
      ' ｜ 跌停 <b class="down">' + z.dt + '</b> ｜ 炸板 <b>' + z.zb + '</b> ｜ 封板率 <b>' + (z.seal == null ? '-' : z.seal + '%') + '</b>' +
      ' ｜ 最高 <b>' + (z.max_board || '-') + ' 板</b></div>' + lad;
  } else { $('#rv-zt').innerHTML = ''; }

  // 技术面
  renderTech('#rv-tech-sh', (d.tech || {})['sh000001']);
  renderTech('#rv-tech-zz', (d.tech || {})['sh000905']);

  // 基差
  const bs = d.basis || {};
  const brow = (lab, x) => {
    if (!x) return '';
    return '<div class="rv-kv"><span class="k">' + lab + '（' + esc(x.code.replace('CFF_', '')) + '）</span>' +
      '<span class="v">' + x.px.toFixed(1) + '</span>' +
      '<span class="v ' + (x.prem_pct < 0 ? 'down' : 'up') + '">贴水 ' + x.prem_pct.toFixed(2) + '%</span>' +
      '<span class="hint">' + (x.prem_pct_chg != null ? '环比 ' + (x.prem_pct_chg > 0 ? '+' : '') + x.prem_pct_chg + 'pct' : '') + '</span>' +
      '<span class="hint">' + (x.expiry ? '交割 ' + x.expiry + (x.days != null ? '（' + x.days + '天）' : '') : '') + '</span></div>';
  };
  $('#rv-basis').innerHTML =
    '<div class="hint" style="margin-bottom:4px">现货：中证1000 / 中证500 ｜ 负值=贴水</div>' +
    brow('IM', bs.im) + brow('IC', bs.ic) +
    (bs.im || bs.ic ? '' : '<span class="hint">基差数据缺失</span>');

  // 跨资产
  const cross = d.cross || [];
  const groups = [['风险', '风险偏好'], ['金', '贵金属'], ['油', '原油'], ['中国', '中国资产']];
  $('#rv-cross').innerHTML = groups.map(([g, lab]) => {
    const arr = cross.filter(x => x.g === g);
    if (!arr.length) return '';
    return '<div class="rv-cg"><div class="rv-cgl">' + lab + '</div>' +
      arr.map(x => '<span class="rv-ci"><span class="n">' + esc(x.n) + '</span> ' + x.v +
        ' <span class="' + cls(x.pct) + '">' + pctStr(x.pct) + '</span></span>').join('') + '</div>';
  }).join('');

  // 板块资金
  const bd = d.boards || {};
  const brow2 = arr => (arr || []).map(x =>
    '<div class="brow"><span class="bn">' + esc(x.n) + '</span><span class="bp ' + cls(x.pct) + '">' + pctStr(x.pct) + '</span>' +
    '<span class="bv ' + (x.net >= 0 ? 'pos' : 'neg') + '">' + fmtNet(x.net) + '</span></div>').join('');
  $('#rv-hy-in').innerHTML = brow2((bd.hy || {}).in);
  $('#rv-hy-out').innerHTML = brow2((bd.hy || {}).out);
  $('#rv-gn-in').innerHTML = brow2((bd.gn || {}).in);
  $('#rv-gn-out').innerHTML = brow2((bd.gn || {}).out);

  // 黄历
  const hl = d.huangli || {};
  const hbox = (lab, x) => {
    if (!x) return '';
    return '<div class="rv-hlb"><div class="rv-hlt">' + lab + ' ' + esc(x.date) + '</div>' +
      '<div>' + esc(x.gz) + ' ｜ ' + esc(x.officer) + '日 ｜ ' + esc(x.clash) + (x.lose ? ' ｜ 煞' + esc(x.lose) : '') + '</div>' +
      '<div class="hint">宜：' + esc((x.good || []).join('、') || '-') + '</div>' +
      '<div class="hint">忌：' + esc((x.bad || []).join('、') || '-') + '</div>' +
      '<div class="rv-hours">' + (x.hours || []).map(h => '<span class="' + (h.ok === '吉' ? 'up' : 'down') + '">' + esc(h.h) + ' ' + esc(h.ok) + '</span>').join('') + '</div></div>';
  };
  $('#rv-hl').innerHTML = hbox('今日', hl.today) + hbox('明日', hl.next);
}

function renderTech(sel, t) {
  const el = $(sel);
  if (!t || t.err) { el.innerHTML = '<div class="card-h">技术面</div><span class="hint">数据缺失</span>'; return; }
  const maLine = (k) => {
    if (t.ma[k] == null) return '';
    const d = (t.close / t.ma[k] - 1) * 100;
    return '<div class="rv-ma"><span>MA' + k + '</span><b>' + t.ma[k].toFixed(2) + '</b><span class="' + cls(d) + '">' + (d > 0 ? '+' : '') + d.toFixed(2) + '%</span></div>';
  };
  const gaps = (t.gaps || []).map(g =>
    '<span class="rv-gap">' + (g.dir === 'up' ? '向上缺口 ' : '向下缺口 ') + g.from + '-' + g.to + '（' + g.d.slice(5) + '）</span>').join('');
  el.innerHTML =
    '<div class="card-h">' + esc(t.n) + ' <span class="hint">' + esc(t.c) + '</span></div>' +
    '<div class="rv-tline"><b class="' + cls(t.pct) + '">' + t.close.toFixed(2) + ' ' + pctStr(t.pct) + '</b>' +
    '<span class="hint">5日 ' + pctStr(t.pct5) + ' ｜ 20日 ' + pctStr(t.pct20) + '</span></div>' +
    '<div class="rv-mas">' + ['5', '10', '20', '60', '120'].map(maLine).join('') + '</div>' +
    '<div class="rv-tags">' + (t.trend || []).map(x => '<span class="rv-tag">' + esc(x) + '</span>').join('') + '</div>' +
    '<div class="rv-kv"><span class="k">MACD</span><span>DIF ' + t.macd.dif + ' / DEA ' + t.macd.dea + ' / 柱 ' + t.macd.bar + '（前 ' + t.macd.prev_bar + '）</span></div>' +
    '<div class="rv-kv"><span class="k">KDJ</span><span>K ' + t.kdj.k + ' / D ' + t.kdj.d + ' / J ' + t.kdj.j + ' ｜ RSI6 ' + t.rsi6 + ' ｜ 量比 ' + t.vr + '</span></div>' +
    '<div class="rv-kv"><span class="k">区间</span><span>20日高低 ' + t.lo20 + ' / ' + t.hi20 + ' ｜ 60日高低 ' + t.lo60 + ' / ' + t.hi60 + '</span></div>' +
    '<div class="rv-kv"><span class="k">压力</span><span>' + (t.res || []).join(' / ') + '</span></div>' +
    '<div class="rv-kv"><span class="k">支撑</span><span>' + (t.sup || []).join(' / ') + '</span></div>' +
    (t.zhongshu ? '<div class="rv-kv"><span class="k">中枢(估算)</span><span>' + t.zhongshu.zc + ' - ' + t.zhongshu.zg + '</span></div>' : '') +
    (gaps ? '<div class="rv-kv"><span class="k">缺口</span><span>' + gaps + '</span></div>' : '');
}

function step(delta) {
  const i = S.dates.indexOf(S.cur);
  const j = i + delta;
  if (j < 0 || j >= S.dates.length) return;
  show(S.dates[j]);
}

(function init() {
  $('#rv-prev').addEventListener('click', () => step(-1));
  $('#rv-next').addEventListener('click', () => step(1));
  loadDates().then(() => {
    if (!S.dates.length) { $('#rv-summary').textContent = '暂无复盘数据'; return; }
    show(S.dates[S.dates.length - 1]);
  }).catch(e => { $('#rv-summary').textContent = '加载失败：' + e.message; });
  setInterval(() => {
    const d = new Date();
    $('#clock').textContent = d.toTimeString().slice(0, 8);
  }, 1000);
})();
