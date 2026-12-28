'use strict';
(function () {
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  };
  var S = { data: null, f: 'all', names: null };

  function clock() {
    var d = new Date(), p = function (n) { return n < 10 ? '0' + n : '' + n; };
    var el = $('#clock'); if (el) el.textContent = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  }

  function watchSet() {
    var out = [];
    var add = function (x) {
      var c = String(x || '').replace(/^(sh|sz|bj)/i, '').trim();
      if (/^\d{6}$/.test(c) && out.indexOf(c) < 0) out.push(c);
    };
    try {
      var o = JSON.parse(localStorage.getItem('mb_cfg') || '{}') || {};
      String(o.watch || '').split(/[,\s，]+/).filter(Boolean).forEach(add);
    } catch (e) { }
    try {
      var st = JSON.parse(localStorage.getItem('mb_stf') || '{}') || {};
      (st.fav || []).forEach(add);
    } catch (e) { }
    return out;
  }

  function pctSpan(p) {
    if (p == null) return '<span style="color:#6b7280">—</span>';
    var c = p > 0 ? '#ff6b6b' : (p < 0 ? '#34d399' : '#9aa4b2');
    return '<span style="color:' + c + '">' + (p > 0 ? '+' : '') + p.toFixed(2) + '%</span>';
  }

  /* 自选股在本簇的命中：① 映射表里就有（stk）② 正文直接提到名字/代码 */
  function watchHits(it, W, NAMES) {
    var out = [];
    (it.stk || []).forEach(function (s) {
      if (W.indexOf(s[0]) >= 0) out.push([s[0], s[1], s[2], 'stk']);
    });
    var txt = (it.txt || it.head || '');
    W.forEach(function (c) {
      if (out.some(function (x) { return x[0] === c; })) return;
      var nm = NAMES[c];
      var hitTxt = (nm && nm.length >= 3 && txt.indexOf(nm) >= 0) || txt.indexOf(c) >= 0;
      if (hitTxt) out.push([c, nm || c, null, 'txt']);
    });
    return out;
  }

  function saveWatch(v) {
    try {
      var o = JSON.parse(localStorage.getItem('mb_cfg') || '{}') || {};
      o.watch = v;
      localStorage.setItem('mb_cfg', JSON.stringify(o));
    } catch (e) { }
  }

  function bindWatchInput() {
    var inp = $('#nm-win'), btn = $('#nm-wsave'), msg = $('#nm-wmsg');
    if (!inp || inp._b) return;
    inp._b = 1;
    inp.value = watchSet().join(',');
    if (btn) btn.onclick = function () {
      var v = inp.value.trim();
      saveWatch(v);
      if (msg) { msg.textContent = '已保存'; setTimeout(function () { msg.textContent = '—'; }, 1500); }
      render();
    };
  }

  function render() {
    var d = S.data; if (!d) return;
    bindWatchInput();
    var W = watchSet(), NAMES = S.names || {};
    var allHits = {};

    $('#nm-upd').textContent = '更新 ' + d.updated + '｜今日电报 ' + d.total + ' 条｜事件簇 ' + d.clusters;
    var items = d.items.filter(function (it) {
      if (S.f === 'all') return true;
      if (S.f === 'push') return it.pushed;
      return it.lvl === S.f;
    });

    items.forEach(function (it) { it._hits = watchHits(it, W, NAMES); });
    items.forEach(function (it) {
      it._hits.forEach(function (h) {
        if (!allHits[h[0]]) allHits[h[0]] = [h[0], h[1], h[2], it.theme, it.lvl];
      });
    });
    var hits = Object.keys(allHits).map(function (k) { return allHits[k]; });

    $('#nm-stat').textContent = 'S ' + d.counts.S + ' · A ' + d.counts.A + ' · B ' + d.counts.B + ' · 未命中 ' + d.unmatched +
      ' · 自选 ' + W.length + ' 只' + (hits.length ? '（命中 ' + hits.length + '）' : '');

    var wb = $('#nm-watch');
    if (wb) {
      if (hits.length) {
        wb.innerHTML = '<b>★ 自选相关</b>　' + hits.map(function (h) {
          return '<a href="stock_tf.html?code=' + h[0] + '" style="color:#e5e7eb;text-decoration:none;margin-right:10px">' +
            esc(h[1]) + ' ' + pctSpan(h[2]) + '<span style="color:#6b7280">（' + esc(h[3]) + '）</span></a>';
        }).join('');
        wb.style.display = 'block';
      } else { wb.style.display = 'none'; }
    }

    $('#nm-n').textContent = '共 ' + items.length + ' 条';
    if (!items.length) { $('#nm-list').innerHTML = '<div class="nm-empty">暂无</div>'; return; }

    $('#nm-list').innerHTML = items.map(function (it) {
      var chips = (it.ind && it.ind.length ? it.ind : ['泛涨价']).map(function (x) {
        return '<span class="tg">' + esc(x) + '</span>';
      }).join(' ');

      var hitCodes = it._hits.map(function (h) { return h[0]; });
      var stk = it._hits.map(function (h) {
        return '<a href="stock_tf.html?code=' + h[0] + '" style="color:#e5e7eb;text-decoration:none;margin-right:9px;font-weight:700">★' +
          esc(h[1]) + ' ' + pctSpan(h[2]) + '</a>';
      }).join('') + (it.stk || []).filter(function (s) { return hitCodes.indexOf(s[0]) < 0; }).map(function (s) {
        var col = s[2] > 0 ? '#ff6b6b' : (s[2] < 0 ? '#34d399' : '#9aa4b2');
        return '<a href="stock_tf.html?code=' + s[0] + '" style="color:' + col + ';text-decoration:none;margin-right:9px">' +
          esc(s[1]) + ' ' + (s[2] > 0 ? '+' : '') + s[2].toFixed(2) + '%</a>';
      }).join('');

      var pos = (it.pos || []).map(function (p, i) {
        return '<div class="nm-row"><b>环节</b>　' + esc(p) + '</div>' +
          '<div class="nm-row"><b>传导</b>　' + esc((it.link || [])[i] || '') + '</div>';
      }).join('');

      var dirCls = it.arrow === '利多' ? 'up' : (it.arrow === '利空' ? 'dn' : 'bi');
      return '<div class="nm-it"><div class="lv ' + it.lvl + '">' + it.lvl + '</div><div class="bd">' +
        '<div class="nm-h"><span class="tm">' + esc(it.t) + '</span><span class="th">' + esc(it.theme) + '</span>' +
        '<span class="dir ' + dirCls + '">' + esc(it.arrow) + '</span>' +
        '<span class="cnt">' + esc(it.t2) + ' 末次 · ' + it.n + ' 条</span>' +
        (it.pushed ? '<span class="tg">已推送</span>' : '') +
        (it.fgn ? '<span class="tg">含外盘 ' + it.fgn + '</span>' : '') + '</div>' +
        '<div class="nm-row">' + esc(it.head) + '</div>' +
        '<div class="nm-row"><b>映射</b>　' + chips + '</div>' +
        (stk ? '<div class="nm-row"><b>个股</b>　' + stk + '</div>' : '') + pos +
        '<div class="nm-row nm-v"><b>盘面</b>　' + esc(it.verify) + '</div>' +
        '</div></div>';
    }).join('');

    var fg = d.foreign || [];
    $('#nm-fgn').textContent = fg.length ? (fg.length + ' 条' + (fg[0] ? '｜最新 ' + fg[0].t : '')) : '';
    $('#nm-fglist').innerHTML = fg.length ? fg.map(function (x) {
      return '<div class="nm-row" style="display:flex;gap:8px;align-items:baseline">' +
        '<span class="mono" style="color:#6b7280;font-size:11.5px;flex:none">' + esc(x.t) + '</span>' +
        '<span style="color:#818cf8;font-size:11.5px;flex:none">' + esc(x.src) + '</span>' +
        '<span style="flex:1"><a href="' + esc(x.u || '#') + '" target="_blank" rel="noopener" style="color:#d8dee9;text-decoration:none">' +
        esc(x.zh || x.tt) + '</a>' + (x.zh ? ' <span style="color:#6b7280;font-size:11px" title="英文原文">· ' + esc(x.tt) + '</span>' : '') +
        (x.th ? ' <span class="tg">' + esc(x.th) + '</span>' : '') + '</span></div>';
    }).join('') : '<span class="hint">—</span>';

    var un = d.unmatched_list || [];
    $('#nm-un').textContent = un.length ? '最近 ' + un.length + ' 条' : '';
    $('#nm-unlist').innerHTML = un.length ? un.map(function (x) { return '<div>' + esc(x) + '</div>'; }).join('') : '<span class="hint">—</span>';
  }

  async function loadNames() {
    if (S.names) return S.names;
    try {
      var r = await fetch('stock_list.json', { cache: 'force-cache' });
      var a = await r.json();
      var m = {}; a.forEach(function (x) { m[x.c] = String(x.n || '').replace(/\s+/g, ''); });
      S.names = m;
    } catch (e) { S.names = {}; }
    return S.names;
  }

  async function load() {
    try {
      var r = await fetch('data/newsmap.json?_=' + Date.now(), { cache: 'no-store' });
      if (!r.ok) throw new Error('http ' + r.status);
      S.data = await r.json();
      await loadNames();
      render();
      var _i = $('#nm-win'); if (_i) _i.value = watchSet().join(',');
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
