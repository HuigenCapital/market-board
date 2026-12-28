'use strict';
(function () {
  var NAV = [
    {
      k: 'notify', n: '🔔 通知', items: [
        ['notify.html', '通知中心'],
        ['newsmap.html', '新闻映射']
      ]
    },
    {
      k: 'stock', n: '股票', items: [
        ['index.html', '大盘'],
        ['tck.html', '题材库'],
        ['ztyy.html', '涨停原因'],
        ['lhb.html', '龙虎榜'],
        ['alert.html', '异动提醒'],
        ['calendar.html', '投资日历'],
        ['review.html', '收盘复盘'],
        ['stock_tf.html', '多级别分析']
      ]
    },
    {
      k: 'fut', n: '期货', items: [
        ['fut.html', '商品看板'],
        ['fut_tf.html', '多级别分析'],
        ['fut_live.html', '盘中异动'],
        ['fut_alert.html', '异动回顾'],
        ['fut_term.html', '期限结构'],
        ['fut_basis.html', '股指基差'],
        ['fut_map.html', '板块映射']
      ]
    }
  ];
  var file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
  if (!file) file = 'index.html';
  var curIdx = 0, found = false;
  NAV.forEach(function (s, i) {
    s.items.forEach(function (it) { if (it[0] === file) { curIdx = i; found = true; } });
  });

  // 展开状态：记录已展开的二级标签 key
  var OPEN = {};
  var savedRaw = null;
  try { savedRaw = localStorage.getItem('mb_open'); } catch (e) { }
  if (savedRaw) {
    try {
      var o = JSON.parse(savedRaw);
      if (o && typeof o === 'object') OPEN = o;
    } catch (e) { }
  }
  if (found) {
    OPEN[NAV[curIdx].k] = true;
  } else if (!savedRaw) {
    OPEN['stock'] = true;
  }

  function render() {
    var el = document.getElementById('side');
    if (!el) return;
    var h = '';
    NAV.forEach(function (s, i) {
      var open = !!OPEN[s.k];
      h += '<div class="side-group' + (open ? ' open' : '') + '">';
      h += '<button class="side-tab' + (i === curIdx ? ' on' : '') + '" data-k="' + s.k + '" data-i="' + i + '">' +
        '<span>' + s.n + '</span><span class="side-caret">' + (open ? '▾' : '▸') + '</span></button>';
      h += '<div class="side-sub">';
      s.items.forEach(function (it) {
        h += '<a class="side-a' + (it[0] === file ? ' on' : '') + '" href="' + it[0] + '">' + it[1] + '</a>';
      });
      h += '</div></div>';
    });
    el.innerHTML = h;
    el.querySelectorAll('.side-tab').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-k');
        OPEN[k] = !OPEN[k];
        try { localStorage.setItem('mb_open', JSON.stringify(OPEN)); } catch (e) { }
        render();
      });
    });
  }
  render();
})();
