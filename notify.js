'use strict';
(function () {
  var $ = function (s) { return document.querySelector(s); };
  var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
  function readCfg(key) { try { return JSON.parse(localStorage.getItem(key) || '{}') || {}; } catch (e) { return {}; } }
  function writeOn(key, on) {
    var o = readCfg(key); o.notifyOn = !!on;
    try { localStorage.setItem(key, JSON.stringify(o)); } catch (e) { }
  }
  function stOn() { return readCfg('mb_cfg').notifyOn !== false; }
  function fuOn() { return readCfg('mb_futcfg').notifyOn !== false; }
  function nsOn() { return readCfg('mb_nmcfg').notifyOn !== false; }

  var fStock = $('#ny-f-stock'), fFut = $('#ny-f-fut'), fNews = $('#ny-f-news');

  function reloadFrames() {
    try { fStock.src = 'index.html?_=' + Date.now(); } catch (e) { }
    try { fFut.src = 'fut_live.html?_=' + Date.now(); } catch (e) { }
    try { fNews.src = 'newsmap.html?_=' + Date.now(); } catch (e) { }
  }

  function paint() {
    var perm = ('Notification' in window) ? Notification.permission : 'unsupported';
    var s = stOn(), f = fuOn(), n = nsOn();
    var b = $('#ny-btn'), st = $('#ny-state'), live = $('#ny-live');
    if (perm === 'unsupported') { b.textContent = '不支持通知'; st.textContent = '此浏览器不支持系统通知'; st.className = 'ny-state ny-bad'; return; }
    var anyOn = s || f || n;
    if (perm === 'granted' && anyOn) {
      b.textContent = '🔕 关闭通知'; b.classList.remove('primary');
      st.textContent = '已开启：' + (s ? '股票✓ ' : '股票✗ ') + (f ? '期货✓ ' : '期货✗ ') + (n ? '新闻✓' : '新闻✗');
      st.className = 'ny-state ny-st';
    } else if (perm === 'granted') {
      b.textContent = '🔔 开启通知'; b.classList.add('primary');
      st.textContent = '已授权但通知关着'; st.className = 'ny-state ny-off';
    } else if (perm === 'denied') {
      b.textContent = '通知被浏览器屏蔽';
      st.textContent = '地址栏左侧 🔒 → 网站设置 → 通知 → 允许'; st.className = 'ny-state ny-bad';
    } else {
      b.textContent = '🔔 开启通知'; b.classList.add('primary');
      st.textContent = '尚未授权'; st.className = 'ny-state ny-off';
    }
    $('#ny-stock').checked = s;
    $('#ny-fut').checked = f;
    $('#ny-news').checked = n;
    live.textContent = '本页心跳 ' + new Date().toTimeString().slice(0, 8) + ' · 子页：股票' +
      (fStock.dataset.ok === '1' ? '✓' : '…') + ' 期货' + (fFut.dataset.ok === '1' ? '✓' : '…') +
      ' 新闻' + (fNews.dataset.ok === '1' ? '✓' : '…') +
      (perm === 'granted' && anyOn ? '' : ' · 当前未生效');
  }

  function toggle() {
    if (!('Notification' in window)) return;
    var perm = Notification.permission;
    if (perm === 'granted' && (stOn() || fuOn() || nsOn())) {
      writeOn('mb_cfg', 0); writeOn('mb_futcfg', 0); writeOn('mb_nmcfg', 0);
      paint(); reloadFrames(); return;
    }
    if (perm === 'granted') {
      writeOn('mb_cfg', 1); writeOn('mb_futcfg', 1); writeOn('mb_nmcfg', 1);
      paint(); reloadFrames(); return;
    }
    if (perm === 'denied') { alert('通知已被浏览器屏蔽：地址栏左侧 🔒 → 网站设置 → 通知 → 允许'); return; }
    Notification.requestPermission().then(function (p) {
      if (p === 'granted') { writeOn('mb_cfg', 1); writeOn('mb_futcfg', 1); writeOn('mb_nmcfg', 1); reloadFrames(); }
      paint();
    });
  }

  function renderLog() {
    var box = $('#ny-list'); if (!box) return;
    var a = [];
    try { a = JSON.parse(localStorage.getItem('mb_log') || '[]') || []; } catch (e) { a = []; }
    if (!a.length) { box.innerHTML = '<div class="hint">暂无（开启后这里会滚动记录每条已弹提醒）</div>'; return; }
    box.innerHTML = a.map(function (x) {
      var d = new Date(x.t || 0);
      var tm = pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
      return '<div class="ny-it"><span class="tm">' + tm + '</span>' +
        '<span class="sd ' + (x.s === 'fut' ? 'f' : (x.s === 'news' ? 'n' : 's')) + '">' +
        (x.s === 'fut' ? '期货' : (x.s === 'news' ? '新闻' : '股票')) + '</span>' +
        '<span><span class="ti">' + String(x.ti || '').replace(/[<>&]/g, '') + '</span> ' +
        '<span class="bd">' + String(x.bd || '').replace(/[<>&]/g, '') + '</span></span></div>';
    }).join('');
  }

  function tick() {
    var d = new Date(), el = $('#clock');
    if (el) el.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
    var wd = d.getDay(), m = d.getHours() * 60 + d.getMinutes(), on = false;
    if (wd >= 1 && wd <= 5) on = (m >= 540 && m <= 690) || (m >= 780 && m <= 900) || m >= 1260 || m < 150;
    var b = $('#mkt');
    if (b) { b.textContent = on ? '交易时段' : '休市'; b.className = 'badge' + (on ? ' open' : ''); }
  }

  function boot() {
    if (fStock) fStock.addEventListener('load', function () { fStock.dataset.ok = '1'; paint(); });
    if (fFut) fFut.addEventListener('load', function () { fFut.dataset.ok = '1'; paint(); });
    if (fNews) fNews.addEventListener('load', function () { fNews.dataset.ok = '1'; paint(); });
    $('#ny-btn').addEventListener('click', toggle);
    $('#ny-stock').addEventListener('change', function () { writeOn('mb_cfg', this.checked ? 1 : 0); paint(); reloadFrames(); });
    $('#ny-fut').addEventListener('change', function () { writeOn('mb_futcfg', this.checked ? 1 : 0); paint(); reloadFrames(); });
    $('#ny-news').addEventListener('change', function () { writeOn('mb_nmcfg', this.checked ? 1 : 0); paint(); reloadFrames(); });

    // 心跳：告诉其他页面「通知中心在值」，避免重复弹
    function beat() { try { localStorage.setItem('mb_hub', String(Date.now())); } catch (e) { } }
    beat(); setInterval(beat, 10000);

    tick(); setInterval(tick, 1000); paint();
    renderLog(); setInterval(renderLog, 3000);
    window.addEventListener('storage', function (ev) { if (ev.key === 'mb_log') renderLog(); });
    setInterval(paint, 15000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
