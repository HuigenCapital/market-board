# -*- coding: utf-8 -*-
import urllib.request, json, sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
BASE = 'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_zz=/InnerFuturesNewService.'
def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'})
    return urllib.request.urlopen(r, timeout=20).read().decode('utf-8', 'ignore')
def pj(s):
    m = re.search(r'=\((.*)\);?\s*$', s, re.S)
    return json.loads(m.group(1)) if m else None
for t in [1, 5, 15, 60]:
    a = pj(get(BASE + 'getFewMinLine?symbol=AG0&type=' + str(t)))
    print('--- type', t, 'n', len(a))
    for r in a[-6:]:
        print(' ', r['d'], 'o', r['o'], 'h', r['h'], 'l', r['l'], 'c', r['c'], 'v', r['v'])
