'use strict';
/* 全站小挂件：访问人数（不蒜子，0 token）+ 反馈按钮（复制到剪贴板 / GitHub Issue，0 后端） */
(function () {
  function el(tag, cls, css) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (css) e.setAttribute('style', css);
    return e;
  }

  /* ---------- 访问人数 ---------- */
  function visits() {
    var hdr = document.querySelector('header .hstat') || document.querySelector('header');
    if (!hdr) return;
    if (document.getElementById('bz-visits')) return;
    var sp = el('span', 'mono', 'margin-left:10px;font-size:11px;white-space:nowrap');
    sp.id = 'bz-visits';
    sp.innerHTML =
      '<span id="busuanzi_container_site_pv" style="display:none">访问 <span id="busuanzi_value_site_pv">…</span></span>' +
      ' · <span id="busuanzi_container_site_uv" style="display:none">访客 <span id="busuanzi_value_site_uv">…</span></span>';
    hdr.appendChild(sp);
    var s = el('script');
    s.src = 'https://busuanzi.ibruce.info/busuanzi/2.3/busuanzi.pure.mini.js';
    s.defer = true;
    s.referrerPolicy = 'no-referrer-when-downgrade';
    document.head.appendChild(s);
  }

  /* ---------- 反馈 ---------- */
  var TAGS = ['页面打不开/白屏', '数据不对/过期', '看不懂/想加说明', '想要新功能', '其他'];

  function copy(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(text); });
      }
    } catch (e) { }
    return Promise.resolve(fallback(text));
  }

  function fallback(text) {
    try {
      var ta = el('textarea');
      ta.value = text;
      ta.style.position = 'fixed'; ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  function modal() {
    if (document.getElementById('fb-mask')) return;
    var mask = el('div', '', 'position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:200;display:flex;align-items:center;justify-content:center;padding:16px');
    mask.id = 'fb-mask';
    var box = el('div', '', 'background:#141824;border:1px solid #2c3448;border-radius:10px;padding:14px;width:min(420px,94vw);max-height:86vh;overflow:auto;display:flex;flex-direction:column;gap:9px;font-size:13px;color:#d8dee9');
    box.innerHTML =
      '<div style="font-weight:700;font-size:14px">💬 问题反馈</div>' +
      '<div style="color:#8b95a7;font-size:12px;line-height:1.6">选一下类型、写清哪里不对，然后任选一条路发出去：<b>GitHub Issue</b>（需 GitHub 账号）或<b>发邮件</b>（主题和正文已帮你填好）。</div>' +
      '<div id="fb-tags" style="display:flex;flex-wrap:wrap;gap:6px"></div>' +
      '<textarea id="fb-txt" placeholder="具体哪一处不对？比如：新闻映射 10:20 那条板块写错了 / 大盘页某个数字和软件对不上" style="width:100%;min-height:96px;background:#1a1f2e;border:1px solid #2c3448;border-radius:6px;color:#e5e7eb;padding:8px;font:13px/1.5 inherit;resize:vertical"></textarea>' +
      '<div id="fb-meta" style="color:#6b7280;font-size:11px;word-break:break-all"></div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">' +
      '<a id="fb-issue" target="_blank" rel="noopener" style="background:#2563eb;color:#fff;border-radius:6px;padding:7px 14px;font-size:13px;text-decoration:none">去 GitHub 提 Issue</a>' +
      '<a id="fb-mail" style="color:#7aa7ff;font-size:12.5px;text-decoration:none">用邮件发（elliotcai1027@163.com）→</a>' +
      '<button id="fb-cancel" style="margin-left:auto;background:none;border:1px solid #2c3448;color:#9aa4b2;border-radius:6px;padding:5px 10px;font-size:12px;cursor:pointer">关闭</button>' +
      '</div>';
    mask.appendChild(box);
    document.body.appendChild(mask);

    var page = location.pathname.split('/').pop() || 'index.html';
    var stamp = new Date().toLocaleString('zh-CN', { hour12: false });
    var picked = '';

    var tagBox = box.querySelector('#fb-tags');
    TAGS.forEach(function (t) {
      var b = el('button', 'fb-tag', 'background:#1a1f2e;border:1px solid #2c3448;color:#9aa4b2;border-radius:12px;padding:3px 10px;font-size:12px;cursor:pointer');
      b.textContent = t;
      b.onclick = function () {
        Array.prototype.forEach.call(tagBox.children, function (c) { c.style.borderColor = '#2c3448'; c.style.color = '#9aa4b2'; });
        b.style.borderColor = '#2563eb'; b.style.color = '#cfe3ff';
        picked = t;
        sync();
      };
      tagBox.appendChild(b);
    });

    function body() {
      var t = box.querySelector('#fb-txt').value.trim();
      return '【看板反馈】' + (picked ? '[' + picked + '] ' : '') + t;
    }
    function full() {
      return body() + '\n页面：' + location.href + '\n时间：' + stamp + '\n设备：' + navigator.userAgent.slice(0, 90);
    }
    function sync() {
      box.querySelector('#fb-meta').textContent = '来自页面 ' + page + ' · ' + stamp;
      var iu = 'https://github.com/HuigenCapital/market-board/issues/new?title=' +
        encodeURIComponent('[反馈] ' + (picked || '看板问题')) + '&body=' + encodeURIComponent(full());
      box.querySelector('#fb-issue').href = iu;
      box.querySelector('#fb-mail').href = 'mailto:elliotcai1027@163.com?subject=' +
        encodeURIComponent('[看板反馈] ' + (picked || '问题反馈')) + '&body=' + encodeURIComponent(full());
    }
    box.querySelector('#fb-txt').addEventListener('input', sync);
    sync();

    box.querySelector('#fb-issue').addEventListener('click', function () {
      if (!box.querySelector('#fb-txt').value.trim()) { box.querySelector('#fb-txt').focus(); }
    });
    box.querySelector('#fb-cancel').onclick = function () { mask.remove(); };
    mask.onclick = function (e) { if (e.target === mask) mask.remove(); };
  }

  function fbButton() {
    if (document.getElementById('fb-btn')) return;
    var b = el('button', '', 'position:fixed;right:12px;bottom:14px;z-index:150;background:#1e2433;border:1px solid #2c3448;color:#cbd5e1;border-radius:18px;padding:6px 12px;font-size:12.5px;box-shadow:0 4px 14px rgba(0,0,0,.4);cursor:pointer');
    b.id = 'fb-btn';
    b.textContent = '💬 反馈';
    b.onclick = modal;
    document.body.appendChild(b);
  }

  function boot() { visits(); fbButton(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
