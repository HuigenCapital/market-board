# -*- coding: utf-8 -*-
"""金融动态看板 数据构建（Actions 定时跑，纯标准库，零依赖）

产出:
  data/slow.json  涨跌家数 / 涨停跌停炸板 / 行业·概念资金双榜 / 全市场异动
  data/news.json  财联社电报（增量累积，保留 24h，最多 300 条）
"""
import json, os, time, hashlib, urllib.request, datetime

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
EM_UT = '7eea3edcaed734bea9cbfc24409ed989'
BAD_BOARD = ('昨日', '首板', '连板', '涨停', '融资融券', '标普', 'MSCI', '富时', '转债', '预盈预增',
             'HS300', '上证', '深证', '重仓', '机构', 'QFII', '沪股通', '深股通', '同花顺', '东方财富',
             '全A', 'A股', '等权', '中位数', '平均股价', '转融券标的')
CHG_TYPES = '4,8,16,32,64,128,8193,8194,8201,8202,8203,8204,8211,8212,8215,8216'
CN_NOW = datetime.timezone(datetime.timedelta(hours=8))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
os.makedirs(DATA, exist_ok=True)


def get(url, headers=None, retries=3, timeout=12):
    h = {'User-Agent': UA}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError('GET fail %s (%s)' % (url[:100], last))


def jget(url, headers=None):
    return json.loads(get(url, headers).decode('utf-8', 'ignore'))


# ---------------- 交易日探测 ----------------
def trade_date_candidates():
    now = datetime.datetime.now(CN_NOW)
    out = []
    d = now.date()
    for _ in range(8):
        if d.weekday() < 5:
            out.append(d.strftime('%Y%m%d'))
        d -= datetime.timedelta(days=1)
    return out


def find_trade_date():
    """用涨停池 tc 探测最近一个有数据的交易日"""
    for ds in trade_date_candidates():
        try:
            d = jget('https://push2ex.eastmoney.com/getTopicZTPool?ut=%s&dpt=wz.ztzt&Pageindex=0&pagesize=1&sort=fbt:asc&date=%s'
                     % (EM_UT, ds), {'Referer': 'https://quote.eastmoney.com/'})
            data = d.get('data')
            if data:
                return ds
        except Exception:
            continue
    return None


# ---------------- 涨跌家数 ----------------
def fetch_breadth():
    d = jget('https://push2delay.eastmoney.com/api/qt/ulist.np/get?secids=1.000001,0.399106&fields=f104,f105,f106,f12,f14',
             {'Referer': 'https://quote.eastmoney.com/'})
    diff = (d.get('data') or {}).get('diff') or []
    if isinstance(diff, dict):
        diff = list(diff.values())
    up = dn = fl = 0
    for it in diff:
        up += int(it.get('f104') or 0)
        dn += int(it.get('f105') or 0)
        fl += int(it.get('f106') or 0)
    if up + dn + fl == 0:
        raise RuntimeError('empty breadth')
    return {'up': up, 'down': dn, 'flat': fl}


def fetch_breadth_sina():
    """东财被封时的备胎：新浪 hs_a 分页
    (asc=0 倒序找上涨数, asc=1 升序找下跌数, 遇 0 即停)"""
    base = 'http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center'
    hdr = {'Referer': 'http://finance.sina.com.cn/'}

    def count(asc):
        n = 0
        for page in range(1, 60):
            u = '%s.getHQNodeData?page=%d&num=100&sort=changepercent&asc=%d&node=hs_a' % (base, page, asc)
            try:
                txt = get(u, hdr, retries=2, timeout=10).decode('gbk', 'ignore').strip()
                arr = json.loads(txt) if txt and txt != 'null' else []
            except Exception:
                break
            if not arr:
                break
            stop = False
            for it in arr:
                cp = float(it.get('changepercent') or 0)
                if (asc == 0 and cp > 0) or (asc == 1 and cp < 0):
                    n += 1
                else:
                    stop = True
            if stop:
                break
            time.sleep(0.25)
        return n

    up = count(0)
    dn = count(1)
    if up + dn == 0:
        raise RuntimeError('sina breadth empty')
    fl = 0
    try:
        t = get(base + '.getHQNodeStockCount?node=hs_a', hdr, retries=2, timeout=10).decode('utf-8', 'ignore')
        tot = int(json.loads(t))
        if tot > up + dn:
            fl = tot - up - dn
    except Exception:
        pass
    return {'up': up, 'down': dn, 'flat': fl}


# ---------------- 涨停/跌停/炸板 ----------------
def fetch_pool(kind, ds):
    url = 'https://push2ex.eastmoney.com/get%s?ut=%s&dpt=wz.ztzt&Pageindex=0&pagesize=200&sort=fbt:asc&date=%s' % (kind, EM_UT, ds)
    d = jget(url, {'Referer': 'https://quote.eastmoney.com/'})
    data = d.get('data') or {}
    return data.get('tc', 0), (data.get('pool') or [])


def fetch_zt(ds):
    tc, pool = fetch_pool('TopicZTPool', ds)
    zb, _ = fetch_pool('TopicZBPool', ds)
    dt, _ = fetch_pool('TopicDTPool', ds)
    top = []
    for it in pool[:12]:
        top.append({
            'c': it.get('c'), 'n': it.get('n'),
            'pct': it.get('zdp'), 'days': it.get('lbc'),
            'hy': it.get('hybk'), 'time': it.get('fbt'),
        })
    seal = round(tc / (tc + zb) * 100, 1) if (tc + zb) > 0 else None
    return {'count': tc, 'zb': zb, 'dt': dt, 'seal': seal, 'top': top}


# ---------------- 板块资金双榜 ----------------
def fetch_board(t, pz=60):
    def one(po):
        url = ('https://push2delay.eastmoney.com/api/qt/clist/get?pn=1&pz=%d&po=%d&np=1&fltt=2&invt=2&fid=f62&fs=m:90+t:%d'
               '&fields=f12,f14,f3,f62,f184' % (pz, po, t))
        d = jget(url, {'Referer': 'https://quote.eastmoney.com/'})
        diff = (d.get('data') or {}).get('diff') or []
        if isinstance(diff, dict):
            diff = list(diff.values())
        return diff

    def clean(arr):
        out = []
        bad = BAD_BOARD
        for it in arr:
            nm = str(it.get('f14') or '')
            if any(b in nm for b in bad):
                continue
            try:
                out.append({'n': nm, 'c': it.get('f12'), 'pct': float(it.get('f3') or 0),
                            'net': float(it.get('f62') or 0), 'rate': float(it.get('f184') or 0)})
            except Exception:
                continue
        return out

    inflow = clean(one(1))
    outflow = clean(one(0))
    # 合并两边（流入榜 po=1 只含净流入，流出榜 po=0 只含净流出）按净额排序
    seen = {}
    for x in inflow + outflow:
        seen[x['n']] = x
    allb = sorted(seen.values(), key=lambda x: x['net'], reverse=True)
    if not allb:
        raise RuntimeError('board empty')
    return {'in': allb[:10], 'out': sorted(allb, key=lambda x: x['net'])[:10]}


def fetch_board_sina(fl):
    """东财被封时的备胎：新浪 bkzj (fl=9 行业, fl=10 概念)"""
    hdr = {'Referer': 'http://finance.sina.com.cn/'}
    inflow, outflow = [], []
    for asc in (0, 1):
        u = ('http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssl_bkzj_bk?page=1&num=100'
             '&sort=netamount&asc=%d&fenlei=%d' % (asc, fl))
        txt = get(u, hdr).decode('gbk', 'replace')
        arr = json.loads(txt.replace("'", '"'))
        for x in arr:
            nm = str(x.get('name') or '')
            if not nm or any(b in nm for b in BAD_BOARD):
                continue
            rec = {'n': nm, 'c': '', 'pct': float(x.get('avg_changeratio') or 0) * 100,
                   'net': float(x.get('netamount') or 0), 'rate': float(x.get('ratioamount') or 0) * 100}
            (inflow if asc == 0 else outflow).append(rec)
        time.sleep(0.3)
    inflow.sort(key=lambda x: x['net'], reverse=True)
    outflow.sort(key=lambda x: x['net'])
    if not inflow:
        raise RuntimeError('sina board empty')
    return {'in': inflow[:10], 'out': outflow[:10]}


# ---------------- 全市场异动 ----------------
def fetch_chg(pagesize=80):
    url = ('https://push2ex.eastmoney.com/getAllStockChanges?type=%s&ut=%s&dpt=wzchanges&pageindex=0&pagesize=%d'
           % (CHG_TYPES, EM_UT, pagesize))
    d = jget(url, {'Referer': 'https://quote.eastmoney.com/'})
    arr = ((d.get('data') or {}).get('allstock')) or []
    out = []
    for it in arr:
        tm = str(it.get('tm') or '000000').zfill(6)
        out.append({'tm': tm, 'c': it.get('c'), 'n': it.get('n'), 't': it.get('t'), 'i': it.get('i')})
    return out


# ---------------- 财联社电报 ----------------
def fetch_cls(rn=50):
    p = {'appName': 'CailianpressWeb', 'last_time': '', 'os': 'web', 'refresh_type': '1', 'rn': str(rn), 'sv': '7.7.5'}
    qs = '&'.join('%s=%s' % (k, p[k]) for k in sorted(p))
    sg = hashlib.md5(hashlib.sha1(qs.encode()).hexdigest().encode()).hexdigest()
    url = 'https://www.cls.cn/v1/roll/get_roll_list?%s&sign=%s' % (qs, sg)
    d = jget(url, {'Referer': 'https://www.cls.cn/'})
    arr = (d.get('data') or {}).get('roll_data') or []
    out = []
    for it in arr:
        cid = it.get('id') or it.get('roll_id')
        if not cid:
            continue
        ts = int(it.get('ctime') or 0)
        txt = ((it.get('title') or '') + ' ' + (it.get('content') or '')).strip()
        txt = ' '.join(txt.split())
        out.append({'id': str(cid), 'ts': ts, 'text': txt[:400], 'imp': 1 if it.get('level') == 'A' else 0})
    return out


def save(name, obj):
    p = os.path.join(DATA, name)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def save_smart(name, obj):
    """内容（除 updated 时间戳）没变就不写盘 → 避免每分钟产生空提交。
    返回 True=已写入, False=未变。"""
    p = os.path.join(DATA, name)
    old = None
    try:
        with open(p, encoding='utf-8') as f:
            old = json.load(f)
    except Exception:
        pass
    a = dict(obj)
    a.pop('updated', None)
    b = dict(old or {})
    b.pop('updated', None)
    if old is not None and a == b:
        return False
    save(name, obj)
    return True


# ---------------- 涨停原因（domekj 复盘网 聚合，含原因长文本） ----------------
def jsons_in(html):
    import re as _re
    out = {}
    pat = r'(?:window\.(__BOOT__)|(?:const|let|var)\s+([A-Za-z_$][\w$]*))\s*=\s*'
    for m in _re.finditer(pat, html):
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


# ---------------- 两市成交额 ----------------
def fetch_turnover():
    """腾讯指数快照：沪市=上证指数 amt，深市=深证成指 amt（=深证综指口径），单位万元→亿
    用 f[30] 里的行情时间当交易日 key（盘前未开盘时拿到的还是上一交易日的数据）"""
    raw = get('https://qt.gtimg.cn/q=sh000001,sz399001').decode('gbk', 'ignore')
    amt = 0.0
    d = ''
    for seg in raw.split(';'):
        if '~' not in seg:
            continue
        f = seg.split('"')[1].split('~')
        if len(f) < 38:
            continue
        amt += float(f[37] or 0) / 1e4
        if not d:
            d = (f[30] or '')[:8]
    if amt <= 0:
        raise RuntimeError('turnover empty')
    return d, round(amt, 1)


def fetch_turnover_hist():
    """腾讯分时接口返最近 5 个交易日：末行累积成交额 = 当日全天成交额（元）
    用来把 hist 补齐（首次上车也能拿到昨天/前天的对比基数）"""
    tot = {}
    for code in ('sh000001', 'sz399001'):
        d = jget('https://web.ifzq.gtimg.cn/appstock/app/day/query?code=' + code)
        days = (((d.get('data') or {}).get(code) or {}).get('data') or [])
        for day in days:
            rows = day.get('data') or []
            if not rows:
                continue
            try:
                amt = float(rows[-1].split()[-1]) / 1e8
            except Exception:
                continue
            ds = str(day.get('date') or '')
            if ds and amt > 0:
                tot[ds] = round(tot.get(ds, 0) + amt, 1)
    return tot


def fetch_ztyy():
    html = get('https://gp.domekj.top/ztyy.php', {'Referer': 'https://gp.domekj.top/'}, timeout=30).decode('utf-8', 'replace')
    pd = jsons_in(html).get('plateData') or {}
    if not pd:
        raise RuntimeError('ztyy empty')
    plates = []
    for p in pd.get('list') or []:
        stocks = []
        for r in (p.get('StockList') or []):
            try:
                ts = int(r[6] or 0)
                tstr = (datetime.datetime.fromtimestamp(ts, CN_NOW).strftime('%H:%M:%S') if ts > 0 else '')
            except Exception:
                tstr = ''
            stocks.append({
                'c': str(r[0]), 'n': str(r[1]), 'pct': r[4], 't': tstr, 'lbc': str(r[9] or ''),
                'seal': r[8] or 0, 'net': r[12] or 0, 'amt': r[13] or 0, 'turn': r[14] or 0,
                'fcap': r[15] or 0, 'tag': str(r[11] or ''), 'why': str(r[17] or '').replace('\n', ' ')
            })
        plates.append({'n': str(p.get('ZSName') or ''), 'c': str(p.get('ZSCode') or ''),
                       'num': p.get('num') or len(stocks), 'explain': str(p.get('TCExplain') or ''), 'stocks': stocks})
    plates.sort(key=lambda x: -(x.get('num') or 0))
    return {'date': str(pd.get('date') or ''), 'nums': pd.get('nums') or {}, 'plates': plates}


def main():
    now = datetime.datetime.now(CN_NOW)
    stamp = now.strftime('%Y-%m-%d %H:%M:%S')

    slow = {'updated': stamp, 'trade_date': None, 'breadth': None, 'zt': None,
            'boards': {'hy': None, 'gn': None}, 'chg': []}
    try:
        ds = find_trade_date()
        slow['trade_date'] = ds
        if ds:
            slow['zt'] = fetch_zt(ds)
        print('trade_date', ds, 'zt', slow['zt'] and slow['zt']['count'])
    except Exception as e:
        print('zt fail', e)

    try:
        slow['breadth'] = fetch_breadth()
        print('breadth ok(em)', slow['breadth'])
    except Exception as e:
        print('breadth em fail', e)
        try:
            slow['breadth'] = fetch_breadth_sina()
            print('breadth ok(sina)', slow['breadth'])
        except Exception as e2:
            print('breadth sina fail', e2)

    try:
        slow['chg'] = fetch_chg()
        print('chg ok', len(slow['chg']))
    except Exception as e:
        print('chg fail', e)

    for key, t, fl in (('hy', 2, 9), ('gn', 3, 10)):
        try:
            slow['boards'][key] = fetch_board(t)
            print('board', key, 'ok(em)', len(slow['boards'][key]['in']), len(slow['boards'][key]['out']))
        except Exception as e:
            print('board', key, 'em fail', e)
            try:
                slow['boards'][key] = fetch_board_sina(fl)
                print('board', key, 'ok(sina)', len(slow['boards'][key]['in']), len(slow['boards'][key]['out']))
            except Exception as e2:
                print('board', key, 'sina fail', e2)

    prev_slow = {}
    try:
        with open(os.path.join(DATA, 'slow.json'), encoding='utf-8') as f:
            prev_slow = json.load(f)
    except Exception:
        pass
    for k in ('breadth', 'zt', 'boards', 'chg'):
        if not slow.get(k) and prev_slow.get(k):
            slow[k] = prev_slow[k]
    if not slow.get('trade_date'):
        slow['trade_date'] = prev_slow.get('trade_date')

    # ---- 两市成交额 + 历史（前端算「较昨日」用）----
    try:
        pkv = (prev_slow.get('turnover') or {})
        hist = dict(pkv.get('hist') or {})
        try:
            for k2, v2 in fetch_turnover_hist().items():
                hist[k2] = v2
        except Exception as e:
            print('turnover hist fail', e)
        td, amt = fetch_turnover()
        if td:
            hist[td] = amt
        slow['turnover'] = {'d': td, 'amt': amt,
                            'hist': dict(sorted(hist.items())[-40:])}
        print('turnover', td, amt, 'hist', len(slow['turnover']['hist']),
              'prev', list(slow['turnover']['hist'].items())[-2:])
    except Exception as e:
        print('turnover fail', e)
        if prev_slow.get('turnover'):
            slow['turnover'] = prev_slow['turnover']
    print('slow saved' if save_smart('slow.json', slow) else 'slow unchanged')

    # ---- news ----
    items, old = [], []
    try:
        with open(os.path.join(DATA, 'news.json'), encoding='utf-8') as f:
            old = (json.load(f) or {}).get('items') or []
    except Exception:
        pass
    try:
        fresh = fetch_cls()
        print('cls ok', len(fresh))
    except Exception as e:
        print('cls fail', e)
        fresh = []
    seen = set()
    allit = fresh + old
    now_ts = int(time.time())
    for it in allit:
        if it['id'] in seen:
            continue
        seen.add(it['id'])
        if it['ts'] < now_ts - 86400 * 2:
            continue
        items.append(it)
    items.sort(key=lambda x: x['ts'], reverse=True)
    items = items[:300]
    print('news saved' if save_smart('news.json', {'updated': stamp, 'items': items}) else 'news unchanged', len(items))

    try:
        z = fetch_ztyy()
        z['updated'] = stamp
        print('ztyy saved' if save_smart('ztyy.json', z) else 'ztyy unchanged', z['date'], len(z['plates']), sum(len(p['stocks']) for p in z['plates']))
    except Exception as e:
        print('ztyy fail', e)

    # ---- 异动提醒（严重异动/偏离值/监管期观察）----
    try:
        import build_alert
        build_alert.main()
    except Exception as e:
        print('alert fail', e)

    # ---- 期货数据（商品主力/异动/期限结构/股指基差/板块映射）----
    try:
        import build_fut
        build_fut.main()
    except Exception as e:
        print('fut fail', e)


if __name__ == '__main__':
    main()
