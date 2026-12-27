'use strict';
(function () {
  var $ = function (s) { return document.querySelector(s); };
  var num = function (v) { var n = +v; return isFinite(n) ? n : 0; };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };
  var cls = function (v) { var n = num(v); return n > 0 ? 'up' : (n < 0 ? 'down' : 'flat'); };
  var p2 = function (v) { return (v == null || v === '') ? '—' : (num(v) > 0 ? '+' : '') + num(v).toFixed(2) + '%'; };
  var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
  function fmtPx(v) {
    var n = num(v);
    if (n >= 10000) return n.toFixed(0);
    if (n >= 1000) return n.toFixed(1);
    return n.toFixed(2);
  }
  function tick() {
    var d = new Date();
    var el = $('#clock');
    if (el) el.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }

  /* ---------- 通知开关（同大盘页逻辑） ---------- */
  var CFG = { notifyOn: true };
  try {
    var raw = localStorage.getItem('mb_futcfg');
    if (raw) { var o = JSON.parse(raw); if (o && typeof o === 'object') CFG.notifyOn = o.notifyOn !== false; }
  } catch (e) { }
  function saveCfg() { try { localStorage.setItem('mb_futcfg', JSON.stringify(CFG)); } catch (e) { } }
  function toast(msg, sub) {
    var box = $('#toasts');
    if (!box) return;
    var el = document.createElement('div');
    el.className = 'toast';
    el.innerHTML = '<div class="tt">' + esc(msg) + '</div>' + (sub ? '<div>' + esc(sub) + '</div>' : '');
    box.appendChild(el);
    setTimeout(function () { el.remove(); }, 6000);
    while (box.children.length > 4) box.firstChild.remove();
  }
  function paintBell() {
    var b = $('#btn-bell');
    if (!b) return;
    if (!('Notification' in window)) { b.textContent = '🔔 不支持通知'; return; }
    var granted = Notification.permission === 'granted';
    var on = granted && CFG.notifyOn;
    b.classList.toggle('on', on);
    if (on) { b.textContent = '🔔 期货通知已开'; b.title = '点击关闭通知'; }
    else if (granted) { b.textContent = '🔔 期货通知已关'; b.title = '点击重新开启通知'; }
    else { b.textContent = '🔔 开启期货通知'; b.title = '点击授权浏览器通知'; }
  }
  function askNotify() {
    if (!('Notification' in window)) { toast('本浏览器不支持系统通知', '换 Chrome/Edge 试试'); return; }
    var perm = Notification.permission;
    if (perm === 'granted' && CFG.notifyOn) {
      CFG.notifyOn = false; saveCfg(); paintBell();
      toast('期货通知已关闭', '页面内的红标提示仍会显示');
      return;
    }
    if (perm === 'granted') {
      CFG.notifyOn = true; saveCfg(); paintBell();
      toast('期货通知已开启', '页面打开期间会弹系统通知');
      return;
    }
    if (perm === 'denied') { toast('通知已被浏览器禁止', '地址栏 🔒 → 网站设置 → 通知 → 允许'); return; }
    Notification.requestPermission().then(function (p) {
      if (p === 'granted') { CFG.notifyOn = true; saveCfg(); paintBell(); toast('期货通知已开启', '页面打开期间会弹系统通知'); }
      else toast('通知权限未授予', '可以再点一次铃铛重新授权');
    });
  }
  function hubAlive() {
    try { var h = +localStorage.getItem('mb_hub'); return h && (Date.now() - h) < 45000; } catch (e) { return false; }
  }
  function logAlert(title, body) {
    try {
      var a = JSON.parse(localStorage.getItem('mb_log') || '[]');
      a.unshift({ t: Date.now(), s: 'fut', ti: title, bd: body || '' });
      localStorage.setItem('mb_log', JSON.stringify(a.slice(0, 40)));
    } catch (e) { }
  }
  function notify(title, body, tag) {
    if (!CFG.notifyOn) return;
    if (window.self === window.top && hubAlive()) return;   // 通知中心在值 → 交给它弹
    logAlert(title, body);
    if (!('Notification' in window) || Notification.permission !== 'granted') return;
    try { new Notification(title, { body: body || '', tag: tag || undefined, silent: false }); } catch (e) { }
  }

  /* ---------- 数据渲染 ---------- */
  var DATA = null;
  var NEWS = [];
  var SEEN_KEY = 'fut_seen';
  var EV_KEY = 'fut_evs';

  /* 事件旁挂新闻：同品种 + 时间窗 [事件前30分钟, 事件后2分钟] */
  function newsFor(e) {
    var ts = num(e.ts), out = [];
    for (var i = 0; i < NEWS.length && out.length < 2; i++) {
      var n = NEWS[i];
      if (!n.tags || n.tags.indexOf(e.c) < 0) continue;
      var nts = num(n.ts);
      if (ts && (nts > ts + 120 || nts < ts - 1800)) continue;
      out.push(n);
    }
    return out;
  }

  function renderEvents() {
    var box = $('#fl-events');
    if (!box) return;
    var items = (DATA && DATA.events) || [];
    if (!items.length) { box.innerHTML = '<div class="hint">暂无盘中异动（交易时段每分钟扫描）</div>'; return; }
    box.innerHTML = items.slice(0, 40).map(function (e) {
      var k = /跌|减仓/.test(e.ty) ? 'stop' : 'hot';
      var ns = newsFor(e);
      var nhtml = ns.length ? '<div class="fl-news">' + ns.map(function (n) {
        return '<span class="fl-nfeed"><i>📰</i>' + esc(n.t || '') + ' ' + esc(n.ti || '') + '</span>';
      }).join('') + '</div>' : '';
      return '<div class="fl-ev"><div class="al-row">' +
        '<span class="al-c-date">' + esc(e.t || '') + '</span>' +
        '<span class="al-name"><span class="al-nm">' + esc(e.n) + '</span><span class="al-code">' + esc(e.c) + ' ' + esc(e.g || '') + '</span></span>' +
        '<span class="al-why"><span class="al-tag ' + k + '">' + esc(e.ty) + '</span></span>' +
        '<span class="al-pct ' + cls(e.v) + '">' + p2(e.v) + '</span>' +
        '<span class="al-num al-hide-sm">' + fmtPx(e.px) + '</span>' +
        '</div>' + nhtml + '</div>';
    }).join('');
  }

  function renderMovers() {
    var box = $('#fl-movers');
    if (!box) return;
    var items = (DATA && DATA.movers) || [];
    if (!items.length) { box.innerHTML = '<div class="hint">3 分钟窗口内无显著波动</div>'; return; }
    box.innerHTML = items.map(function (r) {
      return '<div class="al-row">' +
        '<span class="al-name"><span class="al-nm">' + esc(r.n) + '</span><span class="al-code">' + esc(r.c) + ' ' + esc(r.g) + '</span></span>' +
        '<span class="al-num">' + fmtPx(r.px) + '</span>' +
        '<span class="al-num fut-strong ' + cls(r.chg3) + '">' + p2(r.chg3) + '</span>' +
        '<span class="al-num al-hide-sm ' + cls(r.chg5) + '">' + p2(r.chg5) + '</span>' +
        '<span class="al-num ' + cls(r.pct) + '">' + p2(r.pct) + '</span>' +
        '<span class="al-num al-hide-sm ' + cls(r.oi3) + '">' + p2(r.oi3) + '</span>' +
        '</div>';
    }).join('');
  }

  function dayRows(items, isUp) {
    if (!items || !items.length) return '<div class="hint">暂无数据</div>';
    return items.slice(0, 8).map(function (r) {
      return '<div class="al-row">' +
        '<span class="al-name"><span class="al-nm">' + esc(r.n) + '</span><span class="al-code">' + esc(r.c) + ' ' + esc(r.g) + '</span></span>' +
        '<span class="al-num">' + fmtPx(r.px) + '</span>' +
        '<span class="al-num fut-strong ' + cls(r.pct) + '">' + p2(r.pct) + '</span>' +
        '<span class="al-num al-hide-sm ' + cls(r.oi_pct) + '">' + p2(r.oi_pct) + '</span>' +
        '</div>';
    }).join('');
  }

  function renderIdx() {
    var box = $('#fl-idx');
    if (!box) return;
    var items = (DATA && DATA.idx) || [];
    if (!items.length) { box.innerHTML = '<div class="hint">暂无数据</div>'; return; }
    box.innerHTML = items.map(function (r) {
      return '<div class="al-row">' +
        '<span class="al-name"><span class="al-nm">' + esc(r.c) + '</span><span class="al-code">' + esc(r.n) + '</span></span>' +
        '<span class="al-num">' + fmtPx(r.px) + '</span>' +
        '<span class="al-num fut-strong ' + cls(r.pct) + '">' + p2(r.pct) + '</span>' +
        '</div>';
    }).join('');
  }

  function render() {
    if (!DATA) return;
    var up = $('#fut-upd');
    if (up) up.textContent = '更新 ' + (DATA.updated || '').slice(5, 16);
    var se = $('#fut-sess');
    if (se) { se.textContent = DATA.session || '休市'; se.className = 'badge' + (DATA.session === '休市' ? '' : ' open'); }
    renderEvents(); renderMovers(); renderIdx();
    var u = $('#fl-up'), d = $('#fl-dn');
    if (u) u.innerHTML = dayRows((DATA.day_up || []).filter(function (x) { return num(x.pct) > 0; }), true);
    if (d) d.innerHTML = dayRows((DATA.day_dn || []).filter(function (x) { return num(x.pct) < 0; }), false);
  }

  function handleNotify() {
    var items = (DATA && DATA.events) || [];
    var rawSeen = localStorage.getItem(SEEN_KEY);
    var seen;
    try { seen = JSON.parse(rawSeen || '[]'); } catch (e) { seen = []; }
    if (!rawSeen) {
      // 首次打开不补弹历史，直接标记为已读
      localStorage.setItem(SEEN_KEY, JSON.stringify(items.map(function (e) { return e.id; }).slice(0, 200)));
      return;
    }
    var fresh = items.filter(function (e) { return seen.indexOf(e.id) < 0; });
    if (!fresh.length) return;
    fresh.slice(0, 3).forEach(function (e) {
      notify('期货异动 · ' + e.n + ' ' + e.ty,
        (num(e.v) > 0 ? '+' : '') + num(e.v).toFixed(2) + '%  现价 ' + fmtPx(e.px) + '  日涨跌 ' + p2(e.pct), 'fut-' + e.c + '-' + e.ty);
    });
    var merged = fresh.map(function (e) { return e.id; }).concat(seen).slice(0, 300);
    localStorage.setItem(SEEN_KEY, JSON.stringify(merged));
  }

  function load() {
    fetch('data/fut_live.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) { DATA = j; render(); handleNotify(); })
      .catch(function () { });
  }

  function loadNews() {
    fetch('data/fut_news.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) { NEWS = (j && j.items) || []; renderEvents(); })
      .catch(function () { });
  }

  var bell = $('#btn-bell');
  if (bell) { bell.addEventListener('click', askNotify); paintBell(); }
  tick();
  setInterval(tick, 1000);
  load();
  loadNews();
  setInterval(load, 30000);
  setInterval(loadNews, 60000);
})();
