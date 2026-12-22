'use strict';
(function () {
  var NAV = [
    {
      k: 'stock', n: '股票', items: [
        ['index.html', '大盘'],
        ['tck.html', '题材库'],
        ['ztyy.html', '涨停原因'],
        ['lhb.html', '龙虎榜'],
        ['alert.html', '异动提醒'],
        ['calendar.html', '投资日历'],
        ['review.html', '收盘复盘']
      ]
    },
    {
      k: 'fut', n: '期货', items: [
        ['fut.html', '商品看板'],
        ['fut_alert.html', '异动提醒'],
        ['fut_term.html', '期限结构'],
        ['fut_basis.html', '股指基差'],
        ['fut_map.html', '板块映射']
      ]
    }
  ];
  var file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
  if (!file) file = 'index.html';
  var cur = 0, found = false;
  NAV.forEach(function (s, i) {
    s.items.forEach(function (it) { if (it[0] === file) { cur = i; found = true; } });
  });
  if (!found) {
    var saved = localStorage.getItem('mb_side');
    if (saved) NAV.forEach(function (s, i) { if (s.k === saved) cur = i; });
  }

  function render() {
    var el = document.getElementById('side');
    if (!el) return;
    var h = '<div class="side-sec-top">';
    NAV.forEach(function (s, i) {
      h += '<button class="side-tab' + (i === cur ? ' on' : '') + '" data-i="' + i + '">' + s.n + '</button>';
    });
    h += '</div><div class="side-items">';
    NAV[cur].items.forEach(function (it) {
      h += '<a class="side-a' + (it[0] === file ? ' on' : '') + '" href="' + it[0] + '">' + it[1] + '</a>';
    });
    h += '</div>';
    el.innerHTML = h;
    el.querySelectorAll('.side-tab').forEach(function (b) {
      b.addEventListener('click', function () {
        cur = +b.getAttribute('data-i');
        localStorage.setItem('mb_side', NAV[cur].k);
        render();
      });
    });
  }
  render();
})();
