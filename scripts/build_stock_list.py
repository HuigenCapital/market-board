# -*- coding: utf-8 -*-
"""生成全 A 股清单 stock_list.json（新浪 hs_a 节点翻页，本机可通）"""
import json, urllib.request, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = ('https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/'
        'Market_Center.getHQNodeData?page={pn}&num=100&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=page')


def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'})
    return urllib.request.urlopen(r, timeout=20).read().decode('gbk', 'ignore')


out, seen = [], set()
pn = 1
while pn <= 70:
    try:
        s = get(BASE.format(pn=pn))
        arr = json.loads(s) if s.strip().startswith('[') else []
    except Exception as e:
        print('page', pn, 'err', repr(e)[:80])
        pn += 1
        continue
    if not arr:
        break
    for x in arr:
        sym = x.get('symbol', '')
        name = x.get('name', '')
        code = x.get('code', '')
        if not sym or not code or code in seen:
            continue
        seen.add(code)
        m = 'sh' if sym.startswith('sh') else ('bj' if sym.startswith('bj') else 'sz')
        out.append({'c': code, 'n': name, 'm': m})
    print('page', pn, 'n', len(arr), 'total', len(out))
    if len(arr) < 100:
        break
    pn += 1

out.sort(key=lambda x: x['c'])
p = r'C:\Users\ElliotCai\.openclaw\workspace\projects\market-board\stock_list.json'
t = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
io.open(p, 'w', encoding='utf-8').write(t)
print('saved', len(out), 'bytes', len(t))
print(out[:2], out[-2:])
