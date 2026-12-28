'use strict';
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var num = function (v) { var n = +v; return isFinite(n) ? n : 0; };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };
  var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
  var p2 = function (v) {
    if (v == null) return '—';
    if (Math.abs(v) < 0.005) v = 0;
    return (v > 0 ? '+' : '') + v.toFixed(2) + '%';
  };
  var cls = function (v) { return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); };
  var clamp = function (v, a, b) { return v < a ? a : (v > b ? b : v); };
  function fmtPx(v) {
    var n = num(v), av = Math.abs(n);
    if (av >= 10000) return n.toFixed(0);
    if (av >= 1000) return n.toFixed(1);
    return n.toFixed(2);
  }
  function fmtVol(v) {
    var n = num(v);
    if (n >= 100000000) return (n / 100000000).toFixed(2) + '亿';
    if (n >= 10000) return (n / 10000).toFixed(1) + '万';
    return n.toFixed(0);
  }
  function st(t) { // 短时间标签
    var s = String(t || '');
    if (s.length >= 16) return s.slice(5, 16);   // 12-25 10:30
    if (s.length >= 10) return s.slice(5, 10);   // 12-25
    return s;
  }

  /* ---------------- 级别定义 ---------------- */
  var LEVELS = [
    { k: '1', n: '1分', t: 1, kind: '1' }, { k: '2', n: '2分', t: 2, kind: '1', derive: '2' },
    { k: '5', n: '5分', t: 5, kind: '5' },
    { k: '15', n: '15分', t: 15, kind: '15' }, { k: '30', n: '30分', t: 30, kind: '30' },
    { k: '60', n: '60分', t: 60, kind: '60' }, { k: '120', n: '120分', t: 120, kind: '60', derive: '120' },
    { k: 'D', n: '日线', t: 0, kind: '240' },
    { k: 'W', n: '周线', t: 0, kind: '1200' }, { k: 'M', n: '月线', t: 0, kind: '7200' }
  ];
  var LV = {};
  LEVELS.forEach(function (l) { LV[l.k] = l; });
  var MA_COLOR = { '5': '#f0c674', '10': '#4ea1ff', '20': '#c084fc', '60': '#34d399', '120': '#ff9f43', '250': '#e5e7eb' };
  var TTL = { '1': 20000, '5': 30000, '15': 60000, '30': 60000, '60': 120000, '240': 300000, '1200': 600000, '7200': 600000 };

  /* ---------------- 状态 ---------------- */
  var ST = { sym: 'sh600000', lv: ['1', '5', '15', '30', '60', 'D'], ma: { '5': 1, '10': 1, '20': 1, '60': 1, '120': 0, '250': 0 }, fav: [] };
  try {
    var raw = localStorage.getItem('mb_stf');
    if (raw) {
      var o = JSON.parse(raw);
      if (o && typeof o === 'object') {
        if (o.sym) ST.sym = o.sym;
        if (o.lv && o.lv.length === 6) ST.lv = o.lv;
        if (o.ma) ST.ma = o.ma;
        if (o.fav && o.fav.length) ST.fav = o.fav;
        // 老版本存的 ma 没有 120/250，补默认值（关）
        if (ST.ma['120'] == null) ST.ma['120'] = 0;
        if (ST.ma['250'] == null) ST.ma['250'] = 0;
      }
    }
  } catch (e) { }
  function saveST() {
    try {
      localStorage.setItem('mb_stf', JSON.stringify({ sym: ST.sym, lv: ST.lv, ma: ST.ma, fav: ST.fav }));
    } catch (e) { }
  }

  var SYMS = [], GROUP = {};
  var PANELS = [];

  /* ---------------- JSONP ---------------- */
  var jseq = 0;
  var SINA = 'https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20__CB__=/CN_MarketDataService.getKLineData?symbol=';
  function jsonpGet(path, cb) {
    var name = '_jtf' + (++jseq);
    var s = document.createElement('script');
    s.src = SINA.replace('__CB__', name) + path;
    s.async = true;
    var done = false;
    function fin(v) {
      if (done) return; done = true;
      try { delete window[name]; } catch (e) { window[name] = undefined; }
      if (s.parentNode) s.parentNode.removeChild(s);
      cb(v || null);
    }
    s.onload = function () { var v = window[name]; fin(v); };
    s.onerror = function () { fin(null); };
    document.head.appendChild(s);
    setTimeout(function () { fin(null); }, 15000);
  }

  /* ---------------- 数据缓存 ---------------- */
  var CACHE = {};   // sym|kind -> {ts, bars, pend, cbs}
  function fetchBars(sym, kind, force, cb) {
    var key = sym + '|' + kind;
    var ent = CACHE[key];
    var now = Date.now();
    var ttl = TTL[kind] || 60000;
    if (ent && !force && ent.bars && (now - ent.ts) < ttl) { cb(ent.bars); return; }
    if (!ent) ent = CACHE[key] = { ts: 0, bars: null, pend: false, cbs: [] };
    ent.cbs.push(cb);
    if (ent.pend) return;
    ent.pend = true;
    var path = sym + '&scale=' + kind + '&ma=no&datalen=1023';
    jsonpGet(path, function (arr) {
      ent.pend = false;
      if (arr && arr.length) {
        var out = [], i, r;
        for (i = 0; i < arr.length; i++) {
          r = arr[i];
          var o = num(r.open), h = num(r.high), l = num(r.low), c = num(r.close);
          if (!(o > 0) || !(h > 0) || !(l > 0) || !(c > 0)) continue;
          out.push({ t: r.day, o: o, h: h, l: l, c: c, v: num(r.volume), oi: 0 });
        }
        if (kind === '1' || kind === '5' || kind === '15' || kind === '30' || kind === '60') out = sanitize(out);
        if (out.length) { ent.bars = out; ent.ts = Date.now(); }
        else if (arr.length) { // 全是脏数据时宁可不用缓存也不清空旧数据
          ent.ts = Date.now();
        }
      }
      var cbs = ent.cbs; ent.cbs = [];
      for (var j = 0; j < cbs.length; j++) { try { cbs[j](ent.bars); } catch (e) { } }
    });
  }

  /* 扫掉脏 bar：未来时刻、周末、非交易时段（A 股无夜盘） */
  function validBarTime(t) {
    var m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(t || '');
    if (!m) return true;
    var d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
    var ms = d.getTime();
    if (!isFinite(ms)) return true;
    if (ms > Date.now() + 5 * 60000) return false;
    var wd = d.getDay(), mins = (+m[4]) * 60 + (+m[5]);
    if (wd === 0 || wd === 6) return false;      // 周末休市
    if (mins < 565 || mins > 905) return false;  // 9:25 前 / 15:05 后
    if (mins > 690 && mins < 780) return false;  // 午休 11:30-13:00
    return true;
  }
  function sanitize(bars) {
    var out = [], i;
    for (i = 0; i < bars.length; i++) if (validBarTime(bars[i].t)) out.push(bars[i]);
    return out;
  }

  function weekKey(ds) {
    var d = new Date(ds.slice(0, 10) + 'T00:00:00');
    var wd = (d.getDay() + 6) % 7;
    d.setDate(d.getDate() - wd);
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + '周';
  }
  function monthKey(ds) { return ds.slice(0, 7); }

  function agg(bars) {
    var out = [], cur = null, ck = null, i, b, k;
    for (i = 0; i < bars.length; i++) {
      b = bars[i];
      k = agg._fn(b.t);
      if (k !== ck) {
        cur = { t: b.t, pt: k, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v, oi: b.oi };
        out.push(cur); ck = k;
      } else {
        if (b.h > cur.h) cur.h = b.h;
        if (b.l < cur.l) cur.l = b.l;
        cur.c = b.c; cur.v += b.v; cur.oi = b.oi; cur.t = b.t;
      }
    }
    return out;
  }

  function barMs(t) {
    var ms = new Date(String(t).replace(' ', 'T')).getTime();
    return isFinite(ms) ? ms : 0;
  }
  /* 合同粒度重组：新浪无 2 分/120 分 → 1分两两并（2分）/ 60分同半天两两并（120分） */
  function aggMin(bars, n, gapMs) {
    var out = [], cur = null, cnt = 0, prev = null, i, b, ms;
    for (i = 0; i < bars.length; i++) {
      b = bars[i]; ms = barMs(b.t);
      if (!cur || cnt >= n || (prev && ms - prev > gapMs)) {
        cur = { t: b.t, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v, oi: b.oi };
        out.push(cur); cnt = 1;
      } else {
        if (b.h > cur.h) cur.h = b.h;
        if (b.l < cur.l) cur.l = b.l;
        cur.c = b.c; cur.v += b.v; cur.oi = b.oi; cur.t = b.t;
        cnt++;
      }
      prev = ms;
    }
    return out;
  }

  function getBars(sym, lvKey, force, cb) {
    var L = LV[lvKey] || { kind: '240' };
    fetchBars(sym, L.kind, force, function (bars) {
      if (!bars || !bars.length) { cb(null); return; }
      if (L.derive === '2') { cb(aggMin(bars, 2, 61000)); return; }
      if (L.derive === '120') { cb(aggMin(bars, 2, 90 * 60000)); return; }
      cb(bars);
    });
  }

  /* 昨收（日线倒数第二根收盘），子周期面板拿它算当日涨跌幅 */
  function getPrevClose(sym, cb) {
    fetchBars(sym, '240', false, function (bars) {
      if (!bars || bars.length < 2) { cb(0); return; }
      cb(bars[bars.length - 2].c);
    });
  }

  /* ---------------- 指标 ---------------- */
  function maSeries(cl, n) {
    var out = new Array(cl.length), s = 0, i;
    for (i = 0; i < cl.length; i++) {
      s += cl[i];
      if (i >= n) s -= cl[i - n];
      out[i] = i >= n - 1 ? s / n : null;
    }
    return out;
  }
  function emaSeries(arr, n) {
    var out = new Array(arr.length), k = 2 / (n + 1), prev = null, i;
    for (i = 0; i < arr.length; i++) {
      prev = prev == null ? arr[i] : arr[i] * k + prev * (1 - k);
      out[i] = prev;
    }
    return out;
  }

  function pickLevels(list, cnt) {
    list.sort(function (a, b) { return b.v - a.v; });
    var out = [], i, ok, j;
    for (i = 0; i < list.length && out.length < cnt; i++) {
      ok = true;
      for (j = 0; j < out.length; j++) {
        if (Math.abs(list[i].v - out[j].v) / out[j].v < 0.0035) { ok = false; break; }
      }
      if (ok) out.push(list[i]);
    }
    return out;
  }

  function analyze(bars, lvKey, prevClose) {
    var n = bars.length, i, j;
    var last = bars[n - 1];
    var cl = new Array(n);
    for (i = 0; i < n; i++) cl[i] = bars[i].c;

    var maArr = { '5': maSeries(cl, 5), '10': maSeries(cl, 10), '20': maSeries(cl, 20), '60': maSeries(cl, 60), '120': maSeries(cl, 120), '250': maSeries(cl, 250) };
    var ma = { '5': maArr['5'][n - 1], '10': maArr['10'][n - 1], '20': maArr['20'][n - 1], '60': maArr['60'][n - 1], '120': maArr['120'][n - 1], '250': maArr['250'][n - 1] };

    var e12 = emaSeries(cl, 12), e26 = emaSeries(cl, 26);
    var dif = new Array(n);
    for (i = 0; i < n; i++) dif[i] = e12[i] - e26[i];
    var dea = emaSeries(dif, 9);
    var hist = new Array(n);
    for (i = 0; i < n; i++) hist[i] = (dif[i] - dea[i]) * 2;

    var price = last.c;
    var pct;
    if (prevClose && LV[lvKey] && LV[lvKey].t > 0) pct = (price / prevClose - 1) * 100;   // 子周期：当日涨跌（对昨收）
    else pct = n > 1 ? (price / bars[n - 2].c - 1) * 100 : 0;                            // 日/周/月：本根涨跌

    // 量比（若最后一根是正在进行中的 bar，改用上一根已完成的）
    var vIdx = n - 1, vLag = false, lvT = LV[lvKey] ? LV[lvKey].t : 0;
    if (lvT > 0) {
      var lt = new Date(String(last.t).replace(' ', 'T'));
      if (isFinite(lt.getTime()) && (Date.now() - lt.getTime()) < lvT * 60000) {
        if (n > 2) { vIdx = n - 2; vLag = true; }
      }
    }
    var vs = 0, vc = 0;
    for (i = Math.max(0, vIdx - 20); i < vIdx; i++) { vs += bars[i].v; vc++; }
    var vavg = vc ? vs / vc : 0;
    var vrat = vavg > 0 ? bars[vIdx].v / vavg : 0;

    // 均线状态
    var ms;
    if (ma['5'] == null || ma['10'] == null || ma['20'] == null) ms = '数据不足';
    else if (ma['60'] != null && ma['5'] > ma['10'] && ma['10'] > ma['20'] && ma['20'] > ma['60']) ms = '多头排列';
    else if (ma['60'] != null && ma['5'] < ma['10'] && ma['10'] < ma['20'] && ma['20'] < ma['60']) ms = '空头排列';
    else if (ma['5'] > ma['10'] && ma['10'] > ma['20']) ms = '短均线多头';
    else if (ma['5'] < ma['10'] && ma['10'] < ma['20']) ms = '短均线空头';
    else ms = '均线交织';

    var slope20 = (ma['20'] != null && n > 6 && maArr['20'][n - 6] != null)
      ? (ma['20'] / maArr['20'][n - 6] - 1) * 100 : null;

    // MACD 状态
    var dNow = dif[n - 1], deNow = dea[n - 1], hNow = hist[n - 1], hPrev = n > 1 ? hist[n - 2] : 0;
    var dPrev = n > 1 ? dif[n - 2] : dNow, dePrev = n > 1 ? dea[n - 2] : deNow;
    var mstat;
    if (dNow > deNow) mstat = (dPrev <= dePrev) ? '金叉' : '多头';
    else mstat = (dPrev >= dePrev) ? '死叉' : '空头';
    var hdir = hNow > hPrev ? '放大' : '收缩';

    // 摆动高低点
    var swH = [], swL = [];
    for (i = Math.max(2, n - 70); i < n - 2; i++) {
      var b = bars[i], isH = true, isL = true;
      for (j = 1; j <= 2; j++) {
        if (!(b.h > bars[i - j].h && b.h >= bars[i + j].h)) isH = false;
        if (!(b.l < bars[i - j].l && b.l <= bars[i + j].l)) isL = false;
      }
      if (isH) swH.push({ v: b.h, t: b.t });
      if (isL) swL.push({ v: b.l, t: b.t });
    }

    var lo20 = Infinity, hi20 = -Infinity, lo60 = Infinity, hi60 = -Infinity;
    for (i = Math.max(0, n - 20); i < n; i++) { if (bars[i].l < lo20) lo20 = bars[i].l; if (bars[i].h > hi20) hi20 = bars[i].h; }
    for (i = Math.max(0, n - 60); i < n; i++) { if (bars[i].l < lo60) lo60 = bars[i].l; if (bars[i].h > hi60) hi60 = bars[i].h; }

    var sups = [], ress = [];
    swL.forEach(function (s) { if (s.v < price * 0.9985) sups.push({ v: s.v, lab: '前低 ' + st(s.t) }); });
    swH.forEach(function (s) { if (s.v > price * 1.0015) ress.push({ v: s.v, lab: '前高 ' + st(s.t) }); });
    sups.push({ v: lo20, lab: '20根低' }, { v: lo60, lab: '60根低' });
    ress.push({ v: hi20, lab: '20根高' }, { v: hi60, lab: '60根高' });
    if (ma['20'] != null) { if (ma['20'] < price) sups.push({ v: ma['20'], lab: 'MA20' }); else ress.push({ v: ma['20'], lab: 'MA20' }); }
    if (ma['60'] != null) { if (ma['60'] < price) sups.push({ v: ma['60'], lab: 'MA60' }); else ress.push({ v: ma['60'], lab: 'MA60' }); }
    if (ma['120'] != null) { if (ma['120'] < price) sups.push({ v: ma['120'], lab: 'MA120' }); else ress.push({ v: ma['120'], lab: 'MA120' }); }
    if (ma['250'] != null) { if (ma['250'] < price) sups.push({ v: ma['250'], lab: 'MA250' }); else ress.push({ v: ma['250'], lab: 'MA250' }); }

    var supOut = pickLevels(sups, 2);
    var resOut = pickLevels(ress, 2).sort(function (a, b) { return a.v - b.v; });

    // 打分
    var sc = 0;
    function add(cond) { sc += cond ? 1 : -1; }
    if (ma['20'] != null) add(price > ma['20']); 
    if (ma['60'] != null) add(price > ma['60']);
    if (ma['5'] != null && ma['10'] != null) add(ma['5'] > ma['10']);
    if (ma['10'] != null && ma['20'] != null) add(ma['10'] > ma['20']);
    add(slope20 != null ? slope20 > 0 : dNow > deNow);
    add(dNow > deNow);
    add(hNow > hPrev);
    var vd;
    if (sc >= 5) vd = { n: '强多', k: 'up' };
    else if (sc >= 2) vd = { n: '偏多', k: 'up' };
    else if (sc >= -1) vd = { n: '震荡', k: 'flat' };
    else if (sc >= -4) vd = { n: '偏空', k: 'down' };
    else vd = { n: '强空', k: 'down' };

    return {
      n: n, c: price, pct: pct, ma: ma, maArr: maArr, maState: ms, slope20: slope20,
      dif: dNow, dea: deNow, hist: hNow, histPrev: hPrev, mstat: mstat, hdir: hdir,
      vrat: vrat, vratLag: vLag, sup: supOut, res: resOut, vd: vd, score: sc, t: last.t, pt: last.pt
    };
  }

  /* ---------------- 面板 ---------------- */
  function defaultCount(lvKey, n) {
    var c = (lvKey === 'M') ? 96 : (lvKey === 'W' ? 110 : (lvKey === '2' ? 130 : 120));
    return Math.min(c, n);
  }

  function buildGrid() {
    var box = $('#ftf-grid');
    var html = '';
    for (var i = 0; i < 6; i++) {
      html += '<div class="tf-p" data-i="' + i + '">' +
        '<div class="tf-h">' +
        '<select class="tf-lv">' + LEVELS.map(function (l) {
          return '<option value="' + l.k + '">' + l.n + '</option>';
        }).join('') + '</select>' +
        '<span class="tf-px">--</span><span class="tf-pct flat"></span>' +
        '<span class="tf-vd flat">--</span>' +
        '<span class="tf-r"><span class="tf-tm"></span><button class="tf-exp-btn" title="放大/还原">⤢</button></span>' +
        '</div>' +
        '<div class="tf-cv"><canvas></canvas></div>' +
        '<div class="tf-t"></div>' +
        '</div>';
    }
    box.innerHTML = html;
    var els = box.querySelectorAll('.tf-p');
    for (var k = 0; k < els.length; k++) {
      (function (el, idx) {
        var p = {
          i: idx, el: el, cv: $('canvas', el), ctx: $('canvas', el).getContext('2d'),
          lvSel: $('.tf-lv', el), pxEl: $('.tf-px', el), pctEl: $('.tf-pct', el),
          vdEl: $('.tf-vd', el), tmEl: $('.tf-tm', el), txtEl: $('.tf-t', el),
          bars: null, a: null, view: { count: 120, off: 0 }, viewKey: '', hover: -1, geom: null
        };
        PANELS.push(p);
        p.lvSel.value = ST.lv[idx];
        p.lvSel.addEventListener('change', function () {
          ST.lv[idx] = p.lvSel.value; saveST(); loadPanel(idx, false);
        });
        $('.tf-exp-btn', el).addEventListener('click', function () {
          el.classList.toggle('exp');
          setTimeout(function () { drawPanel(p); }, 30);
        });
        bindCanvas(p);
      })(els[k], k);
    }
  }

  function bindCanvas(p) {
    var cv = p.cv, drag = null;
    cv.addEventListener('mousemove', function (ev) {
      var g = p.geom; if (!g) return;
      var r = cv.getBoundingClientRect();
      var mx = ev.clientX - r.left, my = ev.clientY - r.top;
      if (drag) {
        var dx = mx - drag.mx;
        var shift = Math.round(dx / g.cw);
        if (shift !== drag.lastShift) {
          p.view.off = clamp(drag.off0 + shift, 0, Math.max(0, p.a.n - p.view.count));
          drag.lastShift = shift;
          drawPanel(p);
        }
        return;
      }
      var bi = g.start + Math.floor((mx - g.padL) / g.cw);
      if (bi < g.start) bi = g.start;
      if (bi >= g.end) bi = g.end - 1;
      if (bi !== p.hover) { p.hover = bi; drawPanel(p); }
    });
    cv.addEventListener('mouseleave', function () { p.hover = -1; drag = null; drawPanel(p); });
    cv.addEventListener('mousedown', function (ev) {
      var g = p.geom; if (!g) return;
      drag = { mx: ev.clientX, off0: p.view.off, lastShift: 0 };
      ev.preventDefault();
    });
    window.addEventListener('mouseup', function () { drag = null; });
    cv.addEventListener('dblclick', function () {
      if (!p.bars) return;
      p.view.count = defaultCount(ST.lv[p.i], p.bars.length); p.view.off = 0; drawPanel(p);
    });
    cv.addEventListener('wheel', function (ev) {
      if (!p.bars) return;
      ev.preventDefault();
      var f = ev.deltaY > 0 ? 1.15 : 1 / 1.15;
      p.view.count = clamp(Math.round(p.view.count * f), 20, p.bars.length);
      p.view.off = clamp(p.view.off, 0, Math.max(0, p.bars.length - p.view.count));
      drawPanel(p);
    }, { passive: false });
  }

  function loadPanel(i, force) {
    var p = PANELS[i], lvKey = ST.lv[i], sym = ST.sym;
    getBars(sym, lvKey, force, function (bars) {
      if (!bars || !bars.length) {
        p.bars = null;
        p.txtEl.innerHTML = '<div class="tf-row"><i>⚠</i><span>数据获取失败，稍后自动重试</span></div>';
        return;
      }
      p.bars = bars;
      var lvDef = LV[lvKey] || { t: 0 };
      if (!lvDef.t) { finishLoad(p, bars, lvKey, 0); return; }
      getPrevClose(sym, function (pc) { finishLoad(p, bars, lvKey, pc); });
    });
  }

  function finishLoad(p, bars, lvKey, pc) {
    if (p.bars !== bars) return;
    p.a = analyze(bars, lvKey, pc);
    var vk = ST.sym + '|' + lvKey;
    if (p.viewKey !== vk) {
      p.view = { count: defaultCount(lvKey, bars.length), off: 0 };
      p.viewKey = vk;
    }
    paint(p);
    updateSum();
  }

  function paint(p) {
    var a = p.a; if (!a) return;
    p.pxEl.textContent = fmtPx(a.c);
    p.pxEl.className = 'tf-px ' + cls(a.pct);
    p.pctEl.textContent = p2(a.pct);
    p.pctEl.className = 'tf-pct ' + cls(a.pct);
    p.vdEl.textContent = a.vd.n;
    p.vdEl.className = 'tf-vd ' + a.vd.k;
    p.tmEl.textContent = (ST.lv[p.i] === 'W' || ST.lv[p.i] === 'M') ? (a.pt || st(a.t)) : st(a.t);

    var ma = a.ma, pos = [];
    if (ma['20'] != null) pos.push('<em>价/M20 ' + p2((a.c / ma['20'] - 1) * 100) + '</em>');
    if (ma['60'] != null) pos.push('<em>价/M60 ' + p2((a.c / ma['60'] - 1) * 100) + '</em>');
    if (ST.ma['120'] && ma['120'] != null) pos.push('<em>价/M120 ' + p2((a.c / ma['120'] - 1) * 100) + '</em>');
    if (ST.ma['250'] && ma['250'] != null) pos.push('<em>价/M250 ' + p2((a.c / ma['250'] - 1) * 100) + '</em>');
    var sl = a.slope20 != null ? '<em>M20斜率 ' + p2(a.slope20) + '/5根</em>' : '';
    var r1 = '<div class="tf-row"><i>趋势</i><b class="' + (a.vd.k === 'up' ? 'r' : (a.vd.k === 'down' ? 's' : '')) + '">' + esc(a.maState) + '</b>' + pos.join('') + sl + '</div>';
    var r2 = '<div class="tf-row"><i>动能</i><b>' + esc(a.mstat) + '</b><em>DIF ' + a.dif.toFixed(2) + '</em><em>DEA ' + a.dea.toFixed(2) +
      '</em><em>柱 ' + (a.hist >= 0 ? '+' : '') + a.hist.toFixed(2) + ' ' + a.hdir + '</em>' +
      (a.vrat ? '<em>量 ' + a.vrat.toFixed(2) + '×20均' + (a.vratLag ? '(上根)' : '') + '</em>' : '') + '</div>';
    var supH = a.sup.length ? a.sup.map(function (x) { return '<b class="s">' + fmtPx(x.v) + '</b><s>' + esc(x.lab) + '</s>'; }).join('') : '<em>下方无明显支撑</em>';
    var resH = a.res.length ? a.res.map(function (x) { return '<b class="r">' + fmtPx(x.v) + '</b><s>' + esc(x.lab) + '</s>'; }).join('') : '<em>上方无明显压力</em>';
    var r3 = '<div class="tf-row"><i>支撑</i>' + supH + '</div>';
    var r4 = '<div class="tf-row"><i>压力</i>' + resH + '</div>';
    p.txtEl.innerHTML = r1 + r2 + r3 + r4;
    drawPanel(p);
  }

  /* ---------------- 绘图 ---------------- */
  function drawPanel(p) {
    var bars = p.bars, a = p.a;
    if (!bars || !a) return;
    var cv = p.cv, ctx = p.ctx;
    var W = cv.clientWidth, H = cv.clientHeight;
    if (!W || !H) return;
    var dpr = window.devicePixelRatio || 1;
    var pw = Math.round(W * dpr), ph = Math.round(H * dpr);
    if (cv.width !== pw || cv.height !== ph) { cv.width = pw; cv.height = ph; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    var n = bars.length, i, k;
    var padL = 2, padR = 54, padT = 8, padB = 16;
    var volH = Math.round(clamp(H * 0.16, 22, 52));
    var vw = p.view;
    var count = clamp(Math.round(vw.count), 20, n);
    var off = clamp(Math.round(vw.off), 0, Math.max(0, n - count));
    vw.count = count; vw.off = off;
    var end = n - off, start = end - count;
    var plotW = W - padL - padR;
    var priceTop = padT, priceBot = H - padB - volH - 6;
    var volTop = priceBot + 6, volBot = H - padB;
    var cw = plotW / count;
    function X(idx) { return padL + (idx - start + 0.5) * cw; }

    var lo = Infinity, hi = -Infinity, vmax = 0;
    for (i = start; i < end; i++) {
      if (bars[i].l < lo) lo = bars[i].l;
      if (bars[i].h > hi) hi = bars[i].h;
      if (bars[i].v > vmax) vmax = bars[i].v;
    }
    for (k in a.maArr) {
      if (!ST.ma[k]) continue;
      var arr = a.maArr[k];
      for (i = start; i < end; i++) { var mv = arr[i]; if (mv != null) { if (mv < lo) lo = mv; if (mv > hi) hi = mv; } }
    }
    // 支撑压力线若在附近也纳入视野
    a.sup.concat(a.res).forEach(function (x) {
      if (x.v > lo * 0.995 && x.v < hi * 1.005) { if (x.v < lo) lo = x.v; if (x.v > hi) hi = x.v; }
    });
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) return;
    var padP = (hi - lo) * 0.05; lo -= padP; hi += padP;
    function Y(v) { return priceTop + (hi - v) / (hi - lo) * (priceBot - priceTop); }

    p.geom = { start: start, end: end, cw: cw, padL: padL };

    // 网格 + 价格刻度
    ctx.lineWidth = 1;
    ctx.font = '10px -apple-system,Segoe UI,Arial,monospace';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    for (var g = 0; g <= 4; g++) {
      var gv = hi - (hi - lo) * g / 4;
      var gy = Math.round(Y(gv)) + 0.5;
      ctx.strokeStyle = '#1a2030';
      ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(W - padR, gy); ctx.stroke();
      ctx.fillStyle = '#6b7280';
      ctx.fillText(fmtPx(gv), W - padR + 5, gy);
    }

    // 量能
    var bw = Math.min(11, Math.max(1.4, cw * 0.68));
    for (i = start; i < end; i++) {
      var b = bars[i], up = b.c >= b.o;
      var vh = vmax ? (b.v / vmax) * (volBot - volTop) : 0;
      ctx.fillStyle = up ? 'rgba(239,68,68,.42)' : 'rgba(34,197,94,.42)';
      ctx.fillRect(X(i) - bw / 2, volBot - vh, bw, Math.max(1, vh));
    }
    // K 线
    for (i = start; i < end; i++) {
      var b2 = bars[i], up2 = b2.c >= b2.o;
      var col = up2 ? '#ef4444' : '#22c55e';
      ctx.strokeStyle = col; ctx.fillStyle = col;
      ctx.beginPath(); ctx.moveTo(X(i), Y(b2.h)); ctx.lineTo(X(i), Y(b2.l)); ctx.stroke();
      var yo = Y(b2.o), yc = Y(b2.c);
      var top = Math.min(yo, yc), hh = Math.max(1, Math.abs(yc - yo));
      ctx.fillRect(X(i) - bw / 2, top, bw, hh);
    }
    // 均线
    for (k in a.maArr) {
      if (!ST.ma[k]) continue;
      var marr = a.maArr[k];
      ctx.strokeStyle = MA_COLOR[k]; ctx.lineWidth = 1.2;
      ctx.beginPath();
      var started = false;
      for (i = start; i < end; i++) {
        var v2 = marr[i];
        if (v2 == null) { started = false; continue; }
        if (!started) { ctx.moveTo(X(i), Y(v2)); started = true; }
        else ctx.lineTo(X(i), Y(v2));
      }
      ctx.stroke();
    }

    // 支撑 / 压力
    function hline(v, color, label) {
      if (v < lo || v > hi) return;
      var yy = Math.round(Y(v)) + 0.5;
      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = color; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(W - padR, yy); ctx.stroke();
      ctx.restore();
      ctx.fillStyle = color; ctx.textAlign = 'right'; ctx.textBaseline = 'bottom';
      ctx.fillText(label, W - padR - 3, yy - 2);
      ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    }
    a.sup.forEach(function (x) { hline(x.v, 'rgba(52,211,153,.85)', 'S ' + fmtPx(x.v)); });
    a.res.forEach(function (x) { hline(x.v, 'rgba(248,113,113,.85)', 'R ' + fmtPx(x.v)); });

    // 现价线
    var ly = Math.round(Y(a.c)) + 0.5;
    ctx.save(); ctx.setLineDash([2, 3]); ctx.strokeStyle = 'rgba(148,163,184,.45)';
    ctx.beginPath(); ctx.moveTo(padL, ly); ctx.lineTo(W - padR, ly); ctx.stroke(); ctx.restore();

    // 时间刻度
    ctx.fillStyle = '#4b5563'; ctx.font = '10px -apple-system,Segoe UI,Arial,monospace';
    ctx.textBaseline = 'bottom'; ctx.textAlign = 'center';
    var steps = 4;
    for (i = 0; i < steps; i++) {
      var idx = start + Math.round((count - 1) * (i + 0.5) / steps);
      if (idx < 0 || idx >= n) continue;
      var lbl = bars[idx].pt && (ST.lv[p.i] === 'W' || ST.lv[p.i] === 'M') ? bars[idx].pt.replace('周', '') : st(bars[idx].t);
      ctx.fillText(lbl, X(idx), H - 2);
    }

    // 十字光标 + 浮窗
    if (p.hover >= start && p.hover < end) {
      var hb = bars[p.hover], hx = Math.round(X(p.hover)) + 0.5;
      ctx.strokeStyle = 'rgba(148,163,184,.45)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(hx, priceTop); ctx.lineTo(hx, volBot); ctx.stroke();
      var lines = [
        (hb.pt ? hb.pt + '  ' : '') + st(hb.t),
        '开 ' + fmtPx(hb.o) + '  高 ' + fmtPx(hb.h),
        '低 ' + fmtPx(hb.l) + '  收 ' + fmtPx(hb.c),
        '量 ' + fmtVol(hb.v) + (hb.oi ? '  仓 ' + fmtVol(hb.oi) : '')
      ];
      var bwd = 122, bh = lines.length * 13 + 8;
      var bx = (hx + 10 + bwd < W - padR - 2) ? hx + 10 : hx - bwd - 10;
      if (bx < padL) bx = padL + 2;
      var by = priceTop + 2;
      ctx.fillStyle = 'rgba(10,13,20,.92)'; ctx.strokeStyle = '#2c3448';
      ctx.fillRect(bx, by, bwd, bh); ctx.strokeRect(bx, by, bwd, bh);
      ctx.fillStyle = '#cbd5e1'; ctx.font = '10.5px -apple-system,Segoe UI,Arial,monospace'; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
      for (i = 0; i < lines.length; i++) ctx.fillText(lines[i], bx + 6, by + 5 + i * 13);
    }
  }

  /* ---------------- 汇总 ---------------- */
  function updateSum() {
    var box = $('#ftf-sum'); if (!box) return;
    var up = 0, dn = 0, fl = 0, got = 0, h = '';
    PANELS.forEach(function (p, i) {
      var lvKey = ST.lv[i], nm = LV[lvKey] ? LV[lvKey].n : lvKey;
      if (!p.a) { h += '<span class="ftf-chip">' + nm + ' —</span>'; return; }
      got++;
      if (p.a.vd.k === 'up') up++; else if (p.a.vd.k === 'down') dn++; else fl++;
      var c = p.a.vd.k === 'up' ? '#ff5c5c' : (p.a.vd.k === 'down' ? '#22c55e' : '#9aa4b2');
      h += '<span class="ftf-chip">' + nm + '<b style="color:' + c + '">' + p.a.vd.n + '</b></span>';
    });
    var con = '';
    if (got >= 3) {
      if (up >= 5) con = '多级别共振偏多';
      else if (dn >= 5) con = '多级别共振偏空';
      else if (up >= 3 && dn <= 1) con = '偏多主导，尚未一致';
      else if (dn >= 3 && up <= 1) con = '偏空主导，尚未一致';
      else con = '级别分歧，方向未明';
    }
    box.innerHTML = h + (con ? '<span class="hint" style="margin-left:4px">→ ' + con + '</span>' : '');
  }

  /* ---------------- 标的输入（代码/名称，datalist 联想） ---------------- */
  var STOCKS = [], SMAP = {}, NAMEMAP = {};

  function findStock(v) {
    v = String(v == null ? '' : v).trim();
    if (!v) return null;
    if (SMAP[v]) return SMAP[v];
    var low = v.toLowerCase();
    if (SMAP[low]) return SMAP[low];
    if (SMAP[low.replace(/^(sh|sz|bj)/, '')]) return SMAP[low.replace(/^(sh|sz|bj)/, '')];
    for (var i = 0; i < STOCKS.length; i++) if (STOCKS[i].n === v) return STOCKS[i];
    for (var j = 0; j < STOCKS.length; j++) if (STOCKS[j].n.indexOf(v) >= 0) return STOCKS[j];
    return null;
  }

  function fillSymSel() {
    var dl = $('#ftf-symdl');
    if (dl) {
      var h = '';
      for (var i = 0; i < STOCKS.length; i++) {
        h += '<option value="' + STOCKS[i].c + '">' + esc(STOCKS[i].n) + '</option>';
      }
      dl.innerHTML = h;
    }
    var inp = $('#ftf-sym');
    if (inp) inp.value = String(ST.sym || '').replace(/^(sh|sz|bj)/, '');
    showName();
  }

  function showName() {
    var nm = $('#ftf-name');
    if (nm) nm.textContent = (NAMEMAP[ST.sym] || '') + ' ' + String(ST.sym || '').toUpperCase();
  }

  function applySym(sym) {
    ST.sym = sym; saveST();
    for (var i = 0; i < 6; i++) { PANELS[i].bars = null; PANELS[i].a = null; PANELS[i].hover = -1; }
    var inp = $('#ftf-sym');
    if (inp) inp.value = String(sym).replace(/^(sh|sz|bj)/, '');
    showName(); paintFav(); renderAll(false);
  }

  /* 自选下拉：收藏过的标的能看到、能点 */
  function fillFavSel() {
    var sel = $('#ftf-favsel'); if (!sel) return;
    var f = ST.fav || [];
    if (!f.length) {
      sel.style.display = 'none';
      sel.innerHTML = '';
      return;
    }
    var h = '<option value="">★ 自选 ' + f.length + '</option>';
    for (var i = 0; i < f.length; i++) {
      var s = SMAP[f[i]];
      h += '<option value="' + esc(f[i]) + '">' + esc((s ? s.n : '') + ' ' + String(f[i]).replace(/^(sh|sz|bj)/, '')) + '</option>';
    }
    sel.innerHTML = h;
    sel.value = f.indexOf(ST.sym) >= 0 ? ST.sym : '';
    sel.style.display = '';
    sel.onchange = function () {
      if (sel.value && sel.value !== ST.sym) applySym(sel.value);
    };
  }

  function paintFav() {
    var b = $('#ftf-fav');
    if (b) {
      var on = (ST.fav || []).indexOf(ST.sym) >= 0;
      b.textContent = on ? '★ 已收藏' : '☆ 收藏';
      b.classList.toggle('primary', on);
    }
    fillFavSel();
  }

  function fillMaBtns() {
    var box = $('#ftf-ma');
    box.querySelectorAll('button').forEach(function (b) {
      var m = b.getAttribute('data-m');
      b.classList.toggle('on', !!ST.ma[m]);
      b.addEventListener('click', function () {
        ST.ma[m] = ST.ma[m] ? 0 : 1;
        b.classList.toggle('on', !!ST.ma[m]);
        saveST();
        PANELS.forEach(function (p) { paint(p); });
      });
    });
  }

  /* ---------------- 交易时段（A 股：9:30-11:30 / 13:00-15:00） ---------------- */
  function isTrading(d) {
    var wd = d.getDay(), m = d.getHours() * 60 + d.getMinutes();
    if (wd === 0 || wd === 6) return false;
    return (m >= 570 && m <= 690) || (m >= 780 && m <= 900);
  }
  function tickClock() {
    var d = new Date();
    var el = $('#clock');
    if (el) el.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
    var b = $('#ftf-sess');
    if (b) {
      var t = isTrading(d);
      b.textContent = t ? '交易中' : '休市';
      b.className = 'badge' + (t ? ' open' : '');
    }
  }

  /* ---------------- 启动 ---------------- */
  function renderAll(force) {
    for (var i = 0; i < 6; i++) loadPanel(i, force);
    var el = $('#ftf-upd');
    if (el) el.textContent = '更新 ' + new Date().toTimeString().slice(0, 8);
  }

  function initSyms(cb) {
    fetch('stock_list.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (arr) {
        STOCKS = arr || [];
        for (var i = 0; i < STOCKS.length; i++) {
          var s = STOCKS[i], sym = s.m + s.c;
          SMAP[s.c] = s; SMAP[sym] = s; NAMEMAP[sym] = s.n;
        }
        cb();
      })
      .catch(function () { cb(); });
  }

  function boot() {
    buildGrid();
    fillMaBtns();
    // 支持 ?code=301661&n=猎奇智能 直接定位个股（外部页面跳转用）
    (function () {
      try {
        var qs = new URLSearchParams(location.search);
        var c = (qs.get('code') || '').replace(/\D/g, '');
        if (c.length === 6) {
          var m = /^(6|9)/.test(c) ? 'sh' : (/^(4|8)/.test(c) ? 'bj' : 'sz');
          ST.sym = m + c;
          saveST();
        }
      } catch (e) { }
    })();
    initSyms(function () { fillSymSel(); paintFav(); });
    $('#ftf-refresh').addEventListener('click', function () { renderAll(true); });
    var fb = $('#ftf-fav');
    if (fb) fb.addEventListener('click', function () {
      var f = ST.fav || (ST.fav = []), k = f.indexOf(ST.sym);
      if (k >= 0) f.splice(k, 1); else f.unshift(ST.sym);
      saveST(); paintFav();
    });
    var inp = $('#ftf-sym');
    if (inp) inp.addEventListener('change', function () {
      var s = findStock(inp.value);
      if (!s) { inp.value = String(ST.sym).replace(/^(sh|sz|bj)/, ''); return; }
      var sym = s.m + s.c;
      inp.value = s.c;
      if (sym !== ST.sym) applySym(sym);
    });
    tickClock();
    setInterval(tickClock, 1000);
    renderAll(false);
    setInterval(function () {
      if (document.hidden) return;
      if (!isTrading(new Date())) return;
      renderAll(false);
    }, 20000);
    var rt = null;
    window.addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(function () { PANELS.forEach(function (p) { drawPanel(p); }); }, 150);
    });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) renderAll(false);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
