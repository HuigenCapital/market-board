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
  var p0 = function (v) { return (v == null || v === '') ? '—' : (num(v) > 0 ? '+' : '') + num(v).toFixed(0) + '%'; };
  var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
  function tick() {
    var d = new Date();
    var el = $('#clock');
    if (el) el.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }
  function fmtPx(v) {
    var n = num(v);
    if (n >= 10000) return n.toFixed(0);
    if (n >= 1000) return n.toFixed(1);
    return n.toFixed(2);
  }
  function oiStr(v) {
    var n = num(v);
    if (n >= 10000) return (n / 10000).toFixed(1) + '万';
    return n.toFixed(0);
  }
  var DATA = null;
  var NEWS = [];
  var PAGE = document.body.getAttribute('data-page') || 'board';

  function codeName(c) {
    var b = (DATA && DATA.board) || [];
    for (var i = 0; i < b.length; i++) { if (b[i].c === c) return b[i].n; }
    return c;
  }
  function codeOf(n) {
    var b = (DATA && DATA.board) || [];
    for (var i = 0; i < b.length; i++) { if (b[i].n === n) return b[i].c; }
    return n;
  }
  function gnews(codes) {
    var out = [], seen = {};
    for (var i = 0; i < NEWS.length && out.length < 4; i++) {
      var n = NEWS[i], hit = null;
      if (seen[n.id]) continue;
      (n.tags || []).forEach(function (t) { if (!hit && codes.indexOf(t) >= 0) hit = t; });
      if (hit) { seen[n.id] = 1; out.push({ n: n, c: hit }); }
    }
    return out;
  }

  function headRow() {
    return '';
  }

  function renderBoard() {
    var box = $('#fut-board');
    if (!box) return;
    var groups = [];
    var gi = {};
    (DATA.board || []).forEach(function (r) {
      if (!(r.g in gi)) { gi[r.g] = []; groups.push(r.g); }
      gi[r.g].push(r);
    });
    var html = '';
    groups.forEach(function (g) {
      var rows = gi[g];
      var avg = rows.reduce(function (a, b) { return a + num(b.pct); }, 0) / rows.length;
      html += '<div class="card"><div class="card-h">' + esc(g) +
        ' <span class="fut-gavg ' + cls(avg) + '">' + p2(avg) + '</span>' +
        '<span class="hint" style="margin-left:auto">' + rows.length + ' 个品种</span></div>' +
        '<div class="al-head"><span class="al-c-name">品种</span>' +
        '<span class="al-c-num">最新</span>' +
        '<span class="al-c-num">涨跌</span>' +
        '<span class="al-c-num">持仓</span>' +
        '<span class="al-c-num">持仓变化</span>' +
        '<span class="al-c-num al-hide-sm">5日</span>' +
        '<span class="al-c-num al-hide-sm">20日</span></div>' +
        '<div class="al-list">';
      rows.forEach(function (r) {
        html += '<div class="al-row">' +
          '<span class="al-name"><span class="al-nm">' + esc(r.n) + '</span><span class="al-code">' + esc(r.c) + '</span></span>' +
          '<span class="al-num">' + fmtPx(r.px) + '</span>' +
          '<span class="al-num ' + cls(r.pct) + ' fut-strong">' + p2(r.pct) + '</span>' +
          '<span class="al-num">' + oiStr(r.oi) + '</span>' +
          '<span class="al-num ' + cls(r.oi_pct) + '">' + p2(r.oi_pct) + '</span>' +
          '<span class="al-num al-hide-sm ' + cls(r.d5) + '">' + p2(r.d5) + '</span>' +
          '<span class="al-num al-hide-sm ' + cls(r.d20) + '">' + p2(r.d20) + '</span>' +
          '</div>';
      });
      html += '</div></div>';
    });
    box.innerHTML = html;
  }

  function renderAlerts() {
    var box = $('#fut-alerts');
    if (!box) return;
    var items = DATA.alerts || [];
    if (!items.length) { box.innerHTML = '<div class="hint">近 7 日无异动记录</div>'; return; }
    var html = '<div class="al-head"><span class="al-c-name">品种</span><span class="al-c-date">日期</span>' +
      '<span class="al-why">异动类型</span><span class="al-c-num">数值</span></div><div class="al-list">';
    items.forEach(function (e) {
      var up = /涨/.test(e.ty) || (/增仓/.test(e.ty));
      var k = /跌|减仓/.test(e.ty) ? 'stop' : 'hot';
      html += '<div class="al-row">' +
        '<span class="al-name"><span class="al-nm">' + esc(e.n) + '</span><span class="al-code">' + esc(e.c) + ' ' + esc(e.g || '') + '</span></span>' +
        '<span class="al-c-date">' + esc(String(e.d).slice(4, 6) + '-' + String(e.d).slice(6, 8)) + '</span>' +
        '<span class="al-why"><span class="al-tag ' + k + '">' + esc(e.ty) + '</span></span>' +
        '<span class="al-num ' + cls(e.v) + '">' + p0(e.v) + '</span>' +
        '</div>';
    });
    html += '</div>';
    box.innerHTML = html;
  }

  function renderTerm() {
    var box = $('#fut-term');
    if (!box) return;
    var items = DATA.term || [];
    var html = '<div class="al-head"><span class="al-c-name">品种</span>' +
      '<span class="fut-t-cell">近月</span><span class="fut-t-cell">主力</span><span class="fut-t-cell">远月</span>' +
      '<span class="al-c-num">近→主</span><span class="al-c-num">主→远</span></div><div class="al-list">';
    items.forEach(function (t) {
      var st = num(t.sp1) > 0 ? 'back' : 'cont';
      html += '<div class="al-row">' +
        '<span class="al-name"><span class="al-nm">' + esc(t.n) + '</span><span class="al-code">' + esc(t.c) + ' · ' + t.cnt + '合约</span></span>' +
        '<span class="fut-t-cell"><b>' + fmtPx(t.near.px) + '</b><i>' + esc(t.near.m) + '</i></span>' +
        '<span class="fut-t-cell"><b>' + fmtPx(t.main.px) + '</b><i>' + esc(t.main.m) + '</i></span>' +
        '<span class="fut-t-cell"><b>' + fmtPx(t.far.px) + '</b><i>' + esc(t.far.m) + '</i></span>' +
        '<span class="al-num ' + cls(t.sp1) + '">' + p2(t.sp1) + '</span>' +
        '<span class="al-num ' + cls(t.sp2) + '">' + p2(t.sp2) + '</span>' +
        '</div>';
    });
    html += '</div>';
    box.innerHTML = html;
  }

  function renderBasis() {
    var box = $('#fut-basis');
    if (!box) return;
    var html = '';
    (DATA.basis || []).forEach(function (b) {
      var mem = (DATA.members || {})[b.c];
      html += '<div class="card"><div class="card-h">' + esc(b.c) + ' ' + esc(b.n) +
        ' <span class="hint">现货 ' + fmtPx(b.spot) + ' ' + p2(b.spotpct) + '</span>' +
        (mem ? '<span class="hint" style="margin-left:auto">主力 ' + esc(mem.contract) + '</span>' : '') +
        '</div>';
      html += '<div class="al-head"><span class="al-c-name">合约</span><span class="al-c-num">最新</span>' +
        '<span class="al-c-num">基差</span><span class="al-c-num">年化</span>' +
        '<span class="al-c-num al-hide-sm">到期</span><span class="al-c-num al-hide-sm">天数</span></div><div class="al-list">';
      (b.rows || []).forEach(function (r) {
        html += '<div class="al-row">' +
          '<span class="al-name"><span class="al-nm">' + esc(b.c + r.m) + '</span><span class="al-code">' + esc(r.m.slice(0, 2) + '/' + r.m.slice(2)) + ' · 仓 ' + oiStr(r.oi) + '</span></span>' +
          '<span class="al-num">' + fmtPx(r.px) + '</span>' +
          '<span class="al-num ' + cls(r.basis) + '">' + (r.basis == null ? '—' : num(r.basis).toFixed(1)) + '</span>' +
          '<span class="al-num ' + cls(r.ann) + '">' + p2(r.ann) + '</span>' +
          '<span class="al-num al-hide-sm">' + esc(String(r.exp).slice(5)) + '</span>' +
          '<span class="al-num al-hide-sm">' + r.days + '</span>' +
          '</div>';
      });
      html += '</div>';
      if (mem) {
        html += '<div class="fut-sub">前 8 会员净持仓（' + esc(mem.contract) + '）<span class="hint">净 = 多 − 空；合计净 ' +
          (mem.tot_net > 0 ? '+' : '') + mem.tot_net + ' 手，多单 ' + (mem.tot_bchg > 0 ? '+' : '') + mem.tot_bchg +
          ' / 空单 ' + (mem.tot_schg > 0 ? '+' : '') + mem.tot_schg + '</span></div>';
        html += '<div class="al-list">';
        mem.top.forEach(function (m) {
          html += '<div class="al-row fut-mem">' +
            '<span class="al-name"><span class="al-nm">' + esc(m.nm) + '</span></span>' +
            '<span class="al-num ' + cls(m.net) + '">' + (m.net > 0 ? '+' : '') + m.net + '</span>' +
            '<span class="al-num ' + cls(m.netchg) + '">' + (m.netchg > 0 ? '+' : '') + m.netchg + '</span>' +
            '<span class="al-num al-hide-sm">' + m.v + '</span>' +
            '</div>';
        });
        html += '</div>';
      }
      html += '</div>';
    });
    box.innerHTML = html;
  }

  function renderMap() {
    var box = $('#fut-map');
    if (!box) return;
    var html = '';
    (DATA.map || []).forEach(function (g) {
      html += '<div class="card"><div class="card-h">' + esc(g.g) + '</div>';
      html += '<div class="fut-chips">';
      (g.comms || []).forEach(function (c) {
        html += '<span class="fut-chip ' + cls(c.pct) + '">' + esc(c.n) + ' ' + p2(c.pct) + '</span>';
      });
      html += '</div>';
      var ns = gnews((g.comms || []).map(function (c) { return c.c || codeOf(c.n); }));
      if (ns.length) {
        html += '<div class="fl-news fut-mnews">' + ns.map(function (x) {
          return '<span class="fl-nfeed"><i>📰</i>' + esc(x.n.t || '') + ' <b>' + esc(codeName(x.c)) + '</b> ' + esc(x.n.ti || '') + '</span>';
        }).join('') + '</div>';
      }
      html += '<div class="al-list">';
      (g.stocks || []).forEach(function (s) {
        html += '<div class="al-row">' +
          '<span class="al-name"><span class="al-nm">' + esc(s.n) + '</span><span class="al-code">' + esc(s.c) + '</span></span>' +
          '<span class="al-num">' + num(s.px).toFixed(2) + '</span>' +
          '<span class="al-num ' + cls(s.pct) + '">' + p2(s.pct) + '</span>' +
          '</div>';
      });
      html += '</div></div>';
    });
    box.innerHTML = html;
  }

  function render() {
    if (!DATA) return;
    var up = $('#fut-upd');
    if (up) up.textContent = '更新 ' + (DATA.updated || '').slice(5, 16);
    var se = $('#fut-sess');
    if (se) { se.textContent = DATA.session || '休市'; se.className = 'badge' + (DATA.session === '休市' ? '' : ' open'); }
    if (PAGE === 'board') renderBoard();
    else if (PAGE === 'alerts') renderAlerts();
    else if (PAGE === 'term') renderTerm();
    else if (PAGE === 'basis') renderBasis();
    else if (PAGE === 'map') renderMap();
  }

  function load() {
    fetch('data/fut.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) { DATA = j; render(); })
      .catch(function () { });
  }

  function loadNews() {
    fetch('data/fut_news.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) { NEWS = (j && j.items) || []; render(); })
      .catch(function () { });
  }

  tick();
  setInterval(tick, 1000);
  load();
  if (PAGE === 'map') { loadNews(); setInterval(loadNews, 120000); }
  setInterval(load, 60000);
})();
