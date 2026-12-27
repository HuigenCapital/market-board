# -*- coding: utf-8 -*-
import urllib.request, json, sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
B = 'https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20_x=/CN_MarketDataService.getKLineData?symbol='

def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'})
    return urllib.request.urlopen(r, timeout=20).read().decode('utf-8', 'ignore')

def pj(s):
    m = re.search(r'=\((.*)\);?\s*$', s, re.S)
    return json.loads(m.group(1)) if m else None

# datalen 上限
for sc in [1, 5, 240, 1200, 7200]:
    for dl in [1023, 3000, 6000]:
        try:
            a = pj(get(B + 'sh600000&scale=' + str(sc) + '&ma=no&datalen=' + str(dl)))
            print('scale', sc, 'datalen', dl, 'got', len(a), a[0]['day'], '->', a[-1]['day'])
        except Exception as e:
            print('scale', sc, 'datalen', dl, 'ERR', repr(e)[:80])

# 分钟线时间点分布
a = pj(get(B + 'sh600000&scale=1&ma=no&datalen=1023'))
tms = sorted(set(x['day'][11:16] for x in a))
print('scale1 times', tms[:6], '...', tms[-6:], 'n_times', len(tms))
a5 = pj(get(B + 'sh600000&scale=5&ma=no&datalen=1023'))
print('scale5 times', sorted(set(x['day'][11:16] for x in a5)))
a60 = pj(get(B + 'sh600000&scale=60&ma=no&datalen=1023'))
print('scale60 times', sorted(set(x['day'][11:16] for x in a60)))
# 创业板/北交所/ETF 测试
for sym in ['sz300750', 'sz301311', 'bj920002', 'sh510500', 'sh688489']:
    try:
        a = pj(get(B + sym + '&scale=60&ma=no&datalen=60'))
        print(sym, 'ok', len(a), a[-1]['day'], a[-1]['close'])
    except Exception as e:
        print(sym, 'ERR', repr(e)[:80])
