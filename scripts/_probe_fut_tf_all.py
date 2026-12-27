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

d = json.load(open(r'C:\Users\ElliotCai\.openclaw\workspace\projects\market-board\data\fut.json', encoding='utf-8'))
codes = [x['c'] for x in d['board']] + ['IF', 'IH', 'IC', 'IM']
bad = []
for c in codes:
    try:
        a = pj(get(BASE + 'getFewMinLine?symbol=' + c + '0&type=5'))
        if not a or len(a) < 10:
            bad.append((c, 'empty'))
        else:
            last = a[-1]
            print(c + '0', len(a), last['d'], last['c'])
    except Exception as e:
        bad.append((c, repr(e)[:60]))
print('BAD:', bad)
