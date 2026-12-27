# -*- coding: utf-8 -*-
import urllib.request, json, sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = 'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_zz=/InnerFuturesNewService.'

def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'})
    return urllib.request.urlopen(r, timeout=20).read().decode('utf-8', 'ignore')

def parse_jsonp(s):
    m = re.search(r'=\((.*)\);?\s*$', s, re.S)
    return json.loads(m.group(1)) if m else None

for sym in ['AG0', 'RB0', 'IF0', 'IM0', 'LH0', 'SC0']:
    for t in [1, 5, 15, 30, 60]:
        u = BASE + 'getFewMinLine?symbol=' + sym + '&type=' + str(t)
        try:
            arr = parse_jsonp(get(u))
            if arr:
                print(sym, t, 'n=%d' % len(arr), arr[0]['d'], '->', arr[-1]['d'])
            else:
                print(sym, t, 'no-parse')
        except Exception as e:
            print(sym, t, 'ERR', repr(e)[:80])

for sym in ['AG0', 'IF0', 'RB0']:
    try:
        a = parse_jsonp(get(BASE + 'getDailyKLine?symbol=' + sym))
        print('daily', sym, len(a), a[0]['d'], '->', a[-1]['d'], a[-1])
    except Exception as e:
        print('daily', sym, 'ERR', repr(e)[:80])
