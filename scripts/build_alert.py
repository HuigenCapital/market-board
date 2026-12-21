# -*- coding: utf-8 -*-
"""异动提醒 数据构建（由 build_data.py 每分钟顺带调用，纯标准库）

产出 data/alert.json:
  serious  严重异动（交易所口径，来自龙虎榜「严重异常」上榜原因，当日/最近披露日）
  monitor  重点监控观察池（近 30 日出现过严重异常的个股，含发生日期与次数）
  dev      热门股偏离值（涨幅榜前 25 + 上述名单，实时价格 vs 指数同区间涨跌）
  hist     历史累积（存 data/alert_pool.json，含 kline 缓存，避免每分钟重复拉日线）

口径说明:
  偏离值 = 个股 N 日涨幅 − 对应指数 N 日涨幅；N=3/10（交易日，前复权收盘）
  基准指数: 沪主板->上证指数, 深主板->深证成指, 创业板->创业板指, 科创板->科创50, 北交所->北证50
  阈值仅为常见参考线（3日 ±20%/±30%、10日 100%），最终以交易所公告为准
"""
import json, os, sys, time, datetime, urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
EM_UT = '7eea3edcaed734bea9cbfc24409ed989'
CN_NOW = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
POOL_FILE = os.path.join(DATA, 'alert_pool.json')
OUT_FILE = os.path.join(DATA, 'alert.json')

IDX = {'sh': 'sh000001', 'sz': 'sz399001', 'cy': 'sz399006', 'kc': 'sh000688', 'bj': 'bj899050'}
IDX_CODE = sorted(set(IDX.values())) + ['sz399001']
NEED_BARS = 32      # 至少 31 根前复权收盘（算 30 日累计偏离）
KEEP_POOL_DAYS = 40


def get(url, headers=None, retries=2, timeout=12, sleep=1.2):
    h = {'User-Agent': UA}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read()
        except Exception as e:
            last = e
            time.sleep(sleep * (i + 1))
    raise RuntimeError('GET fail %s (%s)' % (url[:110], last))


def jget(url, headers=None, **kw):
    return json.loads(get(url, headers, **kw).decode('utf-8', 'ignore'))


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f) or default
    except Exception:
        return default


def save_if_changed(path, obj):
    """除 updated 外内容没变就不写盘（避免空提交）"""
    old = None
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f)
    except Exception:
        pass
    a = dict(obj)
    b = dict(old or {})
    a.pop('updated', None)
    b.pop('updated', None)
    if old is not None and json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False):
        return False
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    return True


def cn_code(c):
    c = str(c).strip()
    if c[:2] in ('sh', 'sz', 'bj'):
        return c
    if c[0] in '569':
        return 'sh' + c
    if c[0] in '0123':
        return 'sz' + c
    return 'bj' + c


def bench_of(code):
    if code.startswith('sh688'):
        return IDX['kc']
    if code.startswith('sz300') or code.startswith('sz301'):
        return IDX['cy']
    if code.startswith('bj'):
        return IDX['bj']
    if code.startswith('sh'):
        return IDX['sh']
    return IDX['sz']


# ---------------- 涨幅榜（热门池来源） ----------------
def fetch_top_gainers(pz=25):
    u = ('https://push2delay.eastmoney.com/api/qt/clist/get?pn=1&pz=%d&po=1&np=1&fltt=2&invt=2&fid=f3'
         '&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23&fields=f2,f3,f12,f14' % pz)
    try:
        d = jget(u, {'Referer': 'https://quote.eastmoney.com/'})
        diff = (d.get('data') or {}).get('diff') or []
        if not isinstance(diff, list):
            diff = list(diff.values())
        out = []
        for x in diff:
            n = str(x.get('f14') or '')
            if not n or 'ST' in n or '退' in n:
                continue
            out.append({'c': cn_code(x.get('f12')), 'n': n, 'pct': x.get('f3')})
        if out:
            return out
    except Exception as e:
        print('gainers em fail', e)
    # 新浪涨幅榜兜底
    su = ('https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData'
          '?page=1&num=%d&sort=changepercent&asc=0&node=hs_a&symbol=&_s_r_a=page' % (pz + 10))
    raw = get(su, {'Referer': 'https://finance.sina.com.cn/'}).decode('gbk', 'ignore')
    arr = json.loads(raw) if raw.strip().startswith('[') else []
    out = []
    for x in arr:
        n = str(x.get('name') or '')
        if not n or 'ST' in n or '退' in n:
            continue
        out.append({'c': cn_code(x.get('symbol') or x.get('code')), 'n': n, 'pct': float(x.get('changepercent') or 0)})
        if len(out) >= pz:
            break
    return out


# ---------------- 严重异动（龙虎榜上榜原因） ----------------
def fetch_serious():
    """从 data/lhb.json 的 why 文本里筛「严重异常」条目"""
    d = load_json(os.path.join(DATA, 'lhb.json'), {})
    rows = d.get('rows') or []
    out = []
    for r in rows:
        why = str(r.get('why') or '')
        if '严重异常' in why:
            out.append({
                'c': cn_code(r.get('c')), 'n': r.get('n'), 'pct': r.get('pct'),
                'net': r.get('net'), 'amt': r.get('amt'), 'turn': r.get('turn'), 'why': why
            })
    # 去重（同一只可能多条原因）
    seen, uniq = set(), []
    for x in out:
        if x['c'] in seen:
            continue
        seen.add(x['c'])
        uniq.append(x)
    return str(d.get('date') or ''), uniq


# ---------------- 日线缓存 ----------------
def fetch_closes(code, n=40):
    try:
        u = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=%s,day,,,%d,qfq' % (code, n)
        d = jget(u)
        node = (d.get('data') or {}).get(code) or {}
        arr = node.get('qfqday') or node.get('day') or []
        closes = []
        for r in arr:
            try:
                closes.append(round(float(r[2]), 3))
            except Exception:
                continue
        if len(closes) >= 3:
            return closes[-n:]
    except Exception as e:
        print('tx kline fail', code, e)
    # 新浪兜底（不复权，短窗口可接受）
    su = ('https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData'
          '?symbol=%s&scale=240&ma=no&datalen=%d' % (code, n))
    raw = get(su, {'Referer': 'https://finance.sina.com.cn/'}).decode('utf-8', 'ignore')
    arr = json.loads(raw) if raw.strip().startswith('[') else []
    return [round(float(x.get('close')), 3) for x in arr if x.get('close')][-n:]


def batch_quote(codes):
    """qt.gtimg.cn 批量快照：一次可取几十只"""
    out = {}
    for i in range(0, len(codes), 50):
        part = codes[i:i + 50]
        raw = get('https://qt.gtimg.cn/q=' + ','.join(part)).decode('gbk', 'ignore')
        for seg in raw.split(';'):
            if '~' not in seg:
                continue
            m = seg.split('=')[0].strip().replace('v_', '')
            f = seg.split('"')[1].split('~') if '"' in seg else []
            if len(f) < 38:
                continue
            try:
                out[m] = {'px': float(f[3] or 0), 'pct': float(f[32] or 0), 'pre': float(f[4] or 0),
                          'n': f[1], 'd': (f[30] or '')[:8]}
            except Exception:
                continue
    return out


def fetch_industry(code):
    """所属行业（东财 F10 ssbk）：取 BOARD_RANK=2 的二级行业，退化到 1 / 3"""
    sym = ('SH' if code.startswith('sh') else ('SZ' if code.startswith('sz') else 'BJ')) + code[2:]
    url = 'https://emweb.securities.eastmoney.com/PC_HSF10/CoreConception/PageAjax?code=' + sym
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': 'https://emweb.securities.eastmoney.com/'})
    d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace'))
    boards = d.get('ssbk') or []
    pick = {}
    for b in boards:
        rk = b.get('BOARD_RANK')
        nm = (b.get('BOARD_NAME') or '').strip()
        if rk and nm and rk not in pick:
            pick[rk] = nm
    return pick.get(2) or pick.get(1) or pick.get(3) or ''


def cap_of(code, name):
    """涨跌幅限制（%）：ST 5 / 北交所 30 / 科创创业板 20 / 主板 10"""
    if 'ST' in (name or ''):
        return 5
    if code.startswith('bj'):
        return 30
    if code.startswith('sh688') or code.startswith('sz300') or code.startswith('sz301'):
        return 20
    return 10


def window_dev(cl, icl, n):
    """窗口内最大涨幅偏离（复利）：起点取近 n 个交易日中收盘最低那天（对齐开盘啦口径）

    返回 (已累偏离%, base 价, 指数起点到今天的涨幅, 距低点交易日数)
    """
    n = min(n, len(cl), len(icl))
    if n < 3:
        return None
    w = cl[-n:]
    iw = icl[-n:]
    j = min(range(n), key=lambda k: w[k])
    base = w[j]
    ib = iw[j]
    if not base or not ib or not cl[-1]:
        return None
    idxret = iw[-1] / ib - 1
    dev = (cl[-1] / base - 1 - idxret) * 100
    return dev, base, idxret, n - 1 - j


def need_pct(cl, icl, n, thr):
    """明日需涨多少（%）才能让 n 日偏离值累计达到 thr（→ 严重异动）"""
    r = window_dev(cl, icl, n)
    if not r:
        return None, None
    dev, base, idxret, _ = r
    need = ((base / cl[-1]) * (1 + thr / 100.0 + idxret) - 1) * 100
    return round(need, 2), round(dev, 2)


def main():
    now = datetime.datetime.now(CN_NOW)
    stamp = now.strftime('%Y-%m-%d %H:%M:%S')
    today = now.strftime('%Y%m%d')

    pool = load_json(POOL_FILE, {'date': '', 'stocks': {}, 'idx': {}, 'hist': {}})
    if not isinstance(pool, dict):
        pool = {'date': '', 'stocks': {}, 'idx': {}, 'hist': {}}
    pool.setdefault('stocks', {})
    pool.setdefault('idx', {})
    pool.setdefault('hist', {})
    pool.setdefault('ind', {})
    if pool.get('date') != today:
        # 跨日：清掉旧 stock 缓存（保留 hist / ind）
        pool['stocks'] = {}
        pool['idx'] = {}
        pool['date'] = today

    lhb_date, serious = fetch_serious()
    lhb_date = str(lhb_date or '').replace('-', '')
    hist = pool['hist']

    # 严重异动入历史（按日期记录）
    for it in serious:
        k = it['c']
        rec = hist.get(k) or {'n': it['n'], 'dates': [], 'why': ''}
        rec['n'] = it['n'] or rec.get('n') or ''
        rec['why'] = it['why'] or rec.get('why') or ''
        if lhb_date and lhb_date not in rec['dates']:
            rec['dates'] = sorted((rec['dates'] + [lhb_date])[-6:])
        hist[k] = rec
    # 清理太久的历史
    cut = (now - datetime.timedelta(days=KEEP_POOL_DAYS)).strftime('%Y%m%d')
    hist = {k: v for k, v in hist.items() if (v.get('dates') or [''])[-1] >= cut}
    pool['hist'] = hist

    # 热门池：涨幅榜 + 严重异动 + 观察名单
    try:
        gainers = fetch_top_gainers()
    except Exception as e:
        print('gainers fail', e)
        gainers = []
    pool_codes = []
    meta = {}
    for g in gainers:
        if g['c'] not in meta:
            meta[g['c']] = g['n']
            pool_codes.append(g['c'])
    for it in serious:
        if it['c'] not in meta:
            meta[it['c']] = it['n']
            pool_codes.append(it['c'])
    for k, v in hist.items():
        if k not in meta:
            meta[k] = v.get('n') or ''
            pool_codes.append(k)

    # 批量快照
    quotes = {}
    try:
        quotes = batch_quote(pool_codes + IDX_CODE)
    except Exception as e:
        print('quote fail', e)

    # 所属板块（东财 F10 核心题材 ssbk，取二级行业；缓存永久不重复拉）
    ind = pool['ind']
    for c in pool_codes:
        if ind.get(c):
            continue
        try:
            ind[c] = fetch_industry(c) or ''
            time.sleep(0.25)
        except Exception as e:
            print('ind fail', c, e)
            time.sleep(0.5)

    # 指数日线（缓存）
    for ic in IDX_CODE:
        if len(pool['idx'].get(ic) or []) < NEED_BARS:
            try:
                pool['idx'][ic] = fetch_closes(ic)
                time.sleep(0.4)
            except Exception as e:
                print('idx kline fail', ic, e)

    # 个股日线（缓存，缺的补，单轮最多补 12 只）
    fetched = 0
    for c in pool_codes:
        got = pool['stocks'].get(c)
        if got and len(got.get('c') or []) >= NEED_BARS:
            continue
        if fetched >= 12:
            break
        try:
            cl = fetch_closes(c)
            if len(cl) >= 3:
                pool['stocks'][c] = {'n': meta.get(c, ''), 'c': cl}
            fetched += 1
            time.sleep(0.35)
        except Exception as e:
            print('kline fail', c, e)
            time.sleep(0.6)

    # 算偏离值
    dev = []
    for c in pool_codes:
        q = quotes.get(c)
        if not q or not q['px']:
            continue
        st = pool['stocks'].get(c)
        if not st:
            continue
        cl = st['c'] or []
        ic = bench_of(c)
        icl = (pool['idx'].get(ic) or [])
        iq = quotes.get(ic) or {}
        ipx = iq.get('px') or (icl[-1] if icl else 0)
        if len(cl) < 4 or len(icl) < 4 or not ipx:
            continue
        try:
            p3 = (q['px'] / cl[-4] - 1) * 100
            i3 = (ipx / icl[-4] - 1) * 100
            p10 = (q['px'] / cl[-11] - 1) * 100 if len(cl) >= 11 and len(icl) >= 11 else None
            i10 = (ipx / icl[-11] - 1) * 100 if len(icl) >= 11 else None
            p30 = (q['px'] / cl[-31] - 1) * 100 if len(cl) >= 31 and len(icl) >= 31 else None
            i30 = (ipx / icl[-31] - 1) * 100 if len(icl) >= 31 else None
        except Exception:
            continue
        row = {
            'c': c, 'n': q['n'] or st.get('n') or meta.get(c, ''), 'px': q['px'], 'pct': q['pct'],
            'ind': ind.get(c) or '',
            'd3': round(p3 - i3, 2), 'p3': round(p3, 2), 'i3': round(i3, 2), 'bench': ic,
        }
        if p10 is not None and i10 is not None:
            row['d10'] = round(p10 - i10, 2)
            row['p10'] = round(p10, 2)
            row['i10'] = round(i10, 2)
        if p30 is not None and i30 is not None:
            row['d30'] = round(p30 - i30, 2)
            row['p30'] = round(p30, 2)
            row['i30'] = round(i30, 2)
        dev.append(row)
    # 排序：按距严重异动线的完成度（10日/100% 与 30日/200% 取大）
    def _prog(x):
        a = x.get('d10')
        b = x.get('d30')
        return max((a or 0) / 100.0, (b or 0) / 200.0)
    dev.sort(key=lambda x: -_prog(x))

    # 观察池（近 30 日严重异动）
    monitor = []
    for k, v in hist.items():
        ds = v.get('dates') or []
        if not ds:
            continue
        q = quotes.get(k) or {}
        monitor.append({'c': k, 'n': v.get('n') or q.get('n') or '', 'last': ds[-1],
                        'ind': ind.get(k) or '',
                        'days': len(ds), 'why': v.get('why') or '', 'px': q.get('px'), 'pct': q.get('pct')})
    monitor.sort(key=lambda x: x['last'], reverse=True)

    # ---- 明日触发严重异动所需涨幅（10日累计100% / 30日累计200%）----
    trigger = []
    for c in pool_codes:
        q = quotes.get(c)
        st = pool['stocks'].get(c)
        if not q or not q['px'] or not st:
            continue
        cl = st.get('c') or []
        ic = bench_of(c)
        icl = pool['idx'].get(ic) or []
        if len(cl) < NEED_BARS or len(icl) < NEED_BARS:
            continue
        name = q['n'] or st.get('n') or meta.get(c, '')
        need10, c10 = need_pct(cl, icl, 10, 100)
        need30, c30 = need_pct(cl, icl, 30, 200)
        if need10 is None or need30 is None:
            continue
        need = min(need10, need30)
        cap = cap_of(c, name)
        if need > cap:
            continue          # 明日就算涨停也触发不了 → 不显示
        trigger.append({
            'c': c, 'n': name, 'px': q['px'], 'pct': q['pct'], 'ind': ind.get(c) or '',
            'c10': c10, 'c30': c30,
            'need10': need10, 'need30': need30, 'need': need,
            'tpx': round(q['px'] * (1 + need / 100), 2), 'cap': cap,
            'ok': need <= cap,
        })
    trigger.sort(key=lambda x: x['need'])

    for it in serious:
        it['ind'] = ind.get(it['c']) or ''

    out = {
        'updated': stamp,
        'trade_date': today,
        'is_today': str(quotes.get(IDX['sh'], {}).get('d') or '') == today,
        'serious': {'date': lhb_date, 'items': serious},
        'monitor': monitor[:40],
        'dev': dev[:40],
        'trigger': trigger[:40],
    }
    ch1 = save_if_changed(OUT_FILE, out)
    ch2 = save_if_changed(POOL_FILE, pool)
    print('alert', 'serious', len(serious), 'monitor', len(monitor), 'dev', len(dev), 'trigger', len(trigger),
          'saved' if ch1 else 'unchanged', '| pool', 'saved' if ch2 else 'unchanged')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
