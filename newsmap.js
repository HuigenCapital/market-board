'use strict';
(function () {
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  };
  var S = { data: null, f: 'all', seenS: null };

  function clock() {
    var d = new Date(), p = function (n) { return n < 10 ? '0' + n : '' + n; };
    var el = $('#clock'); if (el) el.textContent = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  }

  function dirCls(a) { return a === '利多' ? 'up' : (a === '利空' ? 'dn' : 'bi'); }

  function render() {
    var d = S.data; if (!d) return;
    $('#nm-upd').textContent = '更新 ' + d.updated + '｜今日电报 ' + d.total + ' 条｜事件簇 ' + d.clusters;
    $('#nm-stat').textContent = 'S ' + d.counts.S + ' · A ' + d.counts.A + ' · B ' + d.counts.B + ' · 未命中 ' + d.unmatched;
    var items = d.items.filter(function (it) {
      if (S.f === 'all') return true;
      if (S.f === 'push') return it.pushed;
      return it.lvl === S.f;
    });
    $('#nm-n').textContent = '共 ' + items.length + ' 条';
    if (!items.length) { $('#nm-list').innerHTML = '<div class="nm-empty">暂无</div>'; return; }
    $('#nm-list').innerHTML = items.map(function (it) {
      var chips = (it.ind && it.ind.length ? it.ind : ['泛涨价']).map(function (x) {
        return '<span class="tg">' + esc(x) + '</span>';
      }).join(' ');
      var pos = (it.pos || []).map(function (p, i) {
        return '<div class="nm-row"><b>环节</b>　' + esc(p) + '</div>' +
          '<div class="nm-row"><b>传导</b>　' + esc((it.link || [])[i] || '') + '</div>';
      }).join('');
      return '<div class="nm-it"><div class="lv ' + it.lvl + '">' + it.lvl + '</div><div class="bd">' +
        '<div class="nm-h"><span class="tm">' + esc(it.t) + '</span><span class="th">' + esc(it.theme) + '</span>' +
        '<span class="dir ' + dirCls(it.arrow) + '">' + esc(it.arrow) + '</span>' +
        '<span class="cnt">' + esc(it.t2) + ' 末次 · ' + it.n + ' 条</span>' +
        (it.pushed ? '<span class="tg">已推送</span>' : '') + '</div>' +
        '<div class="nm-row">' + esc(it.head) + '</div>' +
        '<div class="nm-row"><b>映射</b>　' + chips + '</div>' + pos +
        '<div class="nm-row nm-v"><b>盘面</b>　' + esc(it.verify) + '</div>' +
        '</div></div>';
    }).join('');
    var un = d.unmatched_list || [];
    $('#nm-un').textContent = un.length ? '最近 ' + un.length + ' 条' : '';
    $('#nm-unlist').innerHTML = un.length ? un.map(function (x) { return '<div>' + esc(x) + '</div>'; }).join('') : '<span class="hint">—</span>';
  }

  function alertNewS(d) {
    var s = d.items.filter(function (it) { return it.lvl === 'S'; }).map(function (it) { return it.t + it.theme; });
    if (S.seenS === null) { S.seenS = s; return; }
    var fresh = s.filter(function (x) { return S.seenS.indexOf(x) < 0; });
    S.seenS = s;
    if (!fresh.length || !('Notification' in window) || Notification.permission !== 'granted') return;
    fresh.slice(0, 2).forEach(function (x) {
      try { new Notification('新闻映射 S 级', { body: x, tag: x }); } catch (e) { }
    });
  }

  async function load() {
    try {
      var r = await fetch('data/newsmap.json?_=' + Date.now(), { cache: 'no-store' });
      if (!r.ok) throw new Error('http ' + r.status);
      S.data = await r.json();
      alertNewS(S.data);
      render();
    } catch (e) {
      $('#nm-list').innerHTML = '<div class="nm-empty">暂无数据（' + esc(e.message) + '）</div>';
    }
  }

  document.addEventListener('click', function (ev) {
    var b = ev.target.closest && ev.target.closest('.nm-bar .tab');
    if (!b) return;
    document.querySelectorAll('.nm-bar .tab').forEach(function (x) { x.classList.remove('on'); });
    b.classList.add('on'); S.f = b.getAttribute('data-f'); render();
  });

  clock(); setInterval(clock, 1000);
  load();
  setInterval(load, 60000);
})();
