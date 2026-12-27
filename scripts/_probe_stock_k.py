# -*- coding: utf-8 -*-
import urllib.request, json, sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def get(u, enc='utf-8'):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'})
    resp = urllib.request.urlopen(r, timeout=20)
    return resp.read().decode(enc, 'ignore'), dict(resp.headers)

# 1) 新浪股票分钟 JSONP
for sc in [1, 5, 15, 30, 60, 240, 1200, 7200]:
    u = 'https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20_x=/CN_MarketDataService.getKLineData?symbol=sh600000&scale=' + str(sc) + '&ma=no&datalen=1023'
    try:
        s, h = get(u)
        m = re.search(r'=\((.*)\);?\s*$', s, re.S)
        arr = json.loads(m.group(1)) if m else None
        print('sina scale', sc, 'n', len(arr) if arr else 0, (arr[0] if arr else s[:80]), '->', (arr[-1] if arr else ''))
    except Exception as e:
        print('sina scale', sc, 'ERR', repr(e)[:90])

# 2) 腾讯 fqkline 是否带 CORS 头
for param in ['sh600000,m5,,,320,qfq', 'sh600000,m1,,,320,qfq', 'sh600000,m60,,,320,qfq', 'sh600000,day,,,320,qfq']:
    u = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=' + param
    try:
        s, h = get(u)
        j = json.loads(s)
        d = j.get('data', {}).get('sh600000', {})
        key = [k for k in d.keys() if 'qfq' in k or k in ('m5', 'm1', 'day')]
        print('tencent', param, 'acao', h.get('Access-Control-Allow-Origin'), 'keys', list(d.keys())[:6], 'len', len(d.get(key[0], [])) if key else 0)
    except Exception as e:
        print('tencent', param, 'ERR', repr(e)[:90])
