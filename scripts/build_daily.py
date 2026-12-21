# -*- coding: utf-8 -*-
"""金融动态看板 · 日更数据（题材库 + 龙虎榜快照）
产出: data/tck.json / data/lhb.json
纯标准库，零依赖。
"""
import json, os, re, html as htmlmod, time, urllib.request, urllib.parse, datetime

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
CN_NOW = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
os.makedirs(DATA, exist_ok=True)


def get(url, headers=None, retries=3, timeout=30):
    h = {'User-Agent': UA}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read()
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError('GET fail %s (%s)' % (url[:120], last))


def jsons_in(html):
    out = {}
    pat = r'(?:window\.(__BOOT__)|(?:const|let|var)\s+([A-Za-z_$][\w$]*))\s*=\s*'
    for m in re.finditer(pat, html):
        name = m.group(1) or m.group(2)
        start = m.end()
        if start >= len(html) or html[start] not in '{[':
            continue
        depth = 0
        i = start
        in_s = False
        esc = False
        q = ''
        while i < len(html):
            c = html[i]
            if in_s:
                if esc:
                    esc = False
                elif c == '\\':
                    esc = True
                elif c == q:
                    in_s = False
            else:
                if c in '"\'':
                    in_s = True
                    q = c
                elif c in '{[':
                    depth += 1
                elif c in '}]':
                    depth -= 1
                    if depth == 0:
                        break
            i += 1
        try:
            out[name] = json.loads(html[start:i + 1], strict=False)
        except Exception:
            pass
    return out


def strip_html(s):
    s = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', s or '', flags=re.S)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = htmlmod.unescape(s)
    return ' '.join(s.split())


# ---------------- 题材库 ----------------
def build_tck(top_n=60):
    base = 'https://gp.domekj.top/'
    hd = {'Referer': base}
    s = get(base + 'tck.php', hd).decode('utf-8', 'replace')
    lst = (jsons_in(s).get('themeListData') or {}).get('List') or []
    themes = []
    for t in lst:
        themes.append({'id': str(t.get('ID')), 'name': str(t.get('Name') or ''),
                       'zt': int(float(t.get('ZTNum') or 0)), 'up': int(float(t.get('UpNum') or 0)),
                       'isnew': int(t.get('IsNew') or 0)})
    themes.sort(key=lambda x: (-x['zt'], -x['up'], int(x['id'] or 0)))
    picks = [t for t in themes if t['zt'] > 0][:top_n]
    # 不足 top_n 用最新 ID 补
    if len(picks) < top_n:
        ids = set(x['id'] for x in picks)
        for t in themes:
            if t['id'] not in ids:
                picks.append(t)
                if len(picks) >= top_n:
                    break
    detail = {}
    for t in picks:
        try:
            s2 = get(base + 'tck.php?themeId=' + urllib.parse.quote(t['id']), hd).decode('utf-8', 'replace')
            js = jsons_in(s2)
            stocks = []
            for x in (js.get('stockListData') or []):
                tags = []
                for tg in (x.get('Tag') or []):
                    tags.append({'n': str(tg.get('Name') or ''), 'r': ' '.join(str(tg.get('Reason') or '').split())[:200]})
                stocks.append({'c': str(x.get('StockID') or ''), 'n': str(x.get('prod_name') or ''),
                               'hot': x.get('HotNum') or 0, 'tags': tags})
            stocks.sort(key=lambda s: -(s.get('hot') or 0))
            stocks = stocks[:40]
            info = js.get('themeInfoData') or {}
            detail[t['id']] = {'brief': strip_html(info.get('BriefIntro') or '')[:300],
                               'intro': strip_html(info.get('Introduction') or '')[:700],
                               'zt': info.get('ZT') or {}, 'stocks': stocks}
            print('tck', t['id'], t['name'], len(stocks))
        except Exception as e:
            print('tck theme fail', t['id'], e)
        time.sleep(0.25)
    return {'updated': datetime.datetime.now(CN_NOW).strftime('%Y-%m-%d %H:%M:%S'),
            'themes': themes, 'detail': detail}


# ---------------- 龙虎榜 ----------------
def em_datacenter(report, flt, sort_col, sort_type=-1, page_size=200):
    q = {'reportName': report, 'columns': 'ALL', 'filter': flt, 'pageNumber': '1',
         'pageSize': str(page_size), 'sortColumns': sort_col, 'sortTypes': str(sort_type)}
    u = 'https://datacenter-web.eastmoney.com/api/data/v1/get?' + urllib.parse.urlencode(q)
    d = json.loads(get(u, {'Referer': 'https://data.eastmoney.com/'}).decode('utf-8', 'ignore'))
    return ((d.get('result') or {}).get('data')) or []


def merge_lhb(rows):
    """同一只股票可能因多个上榜原因出现多条（原因是接口按「原因」一行一条）。
    合并成一只一行：主记录取「单日榜」里 |净额| 最大的，其余存 list 供前端展示。"""
    g, order = {}, []
    for r in rows:
        k = r.get('c')
        if k not in g:
            g[k] = []
            order.append(k)
        g[k].append(r)
    out = []
    for k in order:
        arr = g[k]
        arr.sort(key=lambda x: (1 if any(m in (x.get('why') or '') for m in ('连续', '严重异常', '累计')) else 0,
                                -abs(x.get('net') or 0)))
        p = dict(arr[0])
        p['list'] = [{'why': x.get('why'), 'note': x.get('note'), 'net': x.get('net'), 'buy': x.get('buy'),
                      'sell': x.get('sell'), 'amt': x.get('amt'), 'turn': x.get('turn')} for x in arr]
        out.append(p)
    return out


def build_lhb():
    rows, ds = [], None
    for i in range(10):
        d = (datetime.datetime.now(CN_NOW).date() - datetime.timedelta(days=i))
        if d.weekday() >= 5:
            continue
        dstr = d.strftime('%Y-%m-%d')
        try:
            rows = em_datacenter('RPT_DAILYBILLBOARD_DETAILSNEW', "(TRADE_DATE='%s')" % dstr, 'BILLBOARD_NET_AMT')
        except Exception as e:
            print('lhb date try fail', dstr, e)
            rows = []
        if rows:
            ds = dstr
            break
    if not rows:
        raise RuntimeError('lhb empty')
    out = []
    for r in rows:
        out.append({
            'c': r.get('SECURITY_CODE'), 'n': r.get('SECURITY_NAME_ABBR'),
            'pct': r.get('CHANGE_RATE'), 'px': r.get('CLOSE_PRICE'),
            'net': r.get('BILLBOARD_NET_AMT'), 'buy': r.get('BILLBOARD_BUY_AMT'), 'sell': r.get('BILLBOARD_SELL_AMT'),
            'amt': r.get('ACCUM_AMOUNT'), 'turn': r.get('TURNOVERRATE'),
            'why': r.get('EXPLANATION'), 'note': r.get('EXPLAIN'),
            'ratio': r.get('DEAL_AMOUNT_RATIO'), 'fcap': r.get('FREE_MARKET_CAP'),
            'seats': None
        })
    # 席位：净额前 15
    out = merge_lhb(out)
    print('lhb merged rows', len(rows), '->', len(out))
    top = sorted(out, key=lambda x: -abs(x.get('net') or 0))[:15]
    for x in top:
        try:
            flt = "(TRADE_DATE='%s')(SECURITY_CODE=\"%s\")" % (ds, x['c'])
            bs = em_datacenter('RPT_BILLBOARD_DAILYDETAILSBUY', flt, 'BUY', -1, 10)
            ss = em_datacenter('RPT_BILLBOARD_DAILYDETAILSSELL', flt, 'SELL', -1, 10)
            x['seats'] = {
                'buy': [{'d': s.get('OPERATEDEPT_NAME'), 'b': s.get('BUY'), 's': s.get('SELL'), 'n': s.get('NET')} for s in bs[:6]],
                'sell': [{'d': s.get('OPERATEDEPT_NAME'), 'b': s.get('BUY'), 's': s.get('SELL'), 'n': s.get('NET')} for s in ss[:6]],
            }
            time.sleep(0.2)
        except Exception as e:
            print('seat fail', x['c'], e)
    return {'updated': datetime.datetime.now(CN_NOW).strftime('%Y-%m-%d %H:%M:%S'), 'date': ds, 'rows': out}


def save(name, obj):
    with open(os.path.join(DATA, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def main():
    try:
        t = build_tck()
        save('tck.json', t)
        print('tck saved themes=%d detail=%d' % (len(t['themes']), len(t['detail'])))
    except Exception as e:
        print('tck fail', e)
    try:
        l = build_lhb()
        save('lhb.json', l)
        print('lhb saved date=%s rows=%d' % (l['date'], len(l['rows'])))
    except Exception as e:
        print('lhb fail', e)


if __name__ == '__main__':
    main()
