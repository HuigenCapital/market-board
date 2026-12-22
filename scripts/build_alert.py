# -*- coding: utf-8 -*-
"""异动提醒 数据构建 v2（口径对齐开盘啦「异动提醒」）

产出 data/alert.json:
  tomorrow  明日涨幅至涨停即可触发「严重异动」的个股（需涨 <= 涨停幅度）
  todayTop  今日涨幅至涨停即可触发「严重异动」的个股（触发价相对昨收 <= 涨停幅度）
  recent    近期严重异动记录（触发严重异动 / 停牌，含次日涨幅）
  dev       热门股偏离值（按 偏离值/阈值 完成度排序，主导规则 10日100% / 30日200%）
  monitor   重点监控：监管期证券（监管中）+ 历史监管证券（按严重异动次日 +10 个交易日推算）

口径（已用开盘啦 2026-12-22 截图逐条校验）:
  涨幅偏离值 = (现价/窗口最低收盘 - 1) - (基准指数同期涨幅)
    窗口取 N 个交易日 = N+1 根收盘（含今日），基准取窗口内最低收盘那天
    基准指数: 沪主板→上证指数 / 科创板→科创50 / 深主板→深证综指 / 创业板→创业板综 / 北交所→北证50
  严重异动阈值: 10日 +100% / 30日 +200%（反向 10日 -50% / 30日 -70%）
  偏离值空间(需涨%) = (1+阈值+指数涨幅) / (1+当前偏离+指数涨幅) - 1
  监管期 = 严重异动次一交易日起 10 个交易日（停牌核查的从复牌日起算）

数据:
  data/alert_pool.json  持久池（股票名单 / 日线缓存 / 事件记录），跨日滚动
  data/alert.json       前端读取
"""
import json, os, sys, time, datetime, urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
EM_UT = '7eea3edcaed734bea9cbfc24409ed989'
CN = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
POOL_FILE = os.path.join(DATA, 'alert_pool.json')
OUT_FILE = os.path.join(DATA, 'alert.json')
LHB_FILE = os.path.join(DATA, 'lhb.json')

KLINE_N = 62          # 日线缓存根数（≈3 个月）
SCAN_DAYS = 40        # 事件扫描回看交易日数
POOL_MAX = 110        # 池子上限
KEEP_EVENT_DAYS = 80  # 事件保留天数
KEEP_STOCK_DAYS = 40  # 无热度股票保留天数
KLINE_PER_RUN = 15    # 每轮最多补多少只日线
KLINE_SLEEP = 0.32

IDX_MAIN = 'sh000001'
IDX_ALL = ['sh000001', 'sh000688', 'sz399106', 'sz399102', 'bj899050']
# 开盘啦样本里出现过的近期严重异动/监管期个股，用于历史初始化
SEED = ['sh688489', 'sh603030', 'sz301391', 'sz002685', 'sz002148']

RULES_UP = [(10, 100, '10日100%'), (30, 200, '30日200%')]
RULES_DN = [(10, -50, '10日-50%'), (30, -70, '30日-70%')]


# ---------------- 基础 ----------------
def get(url, headers=None, retries=2, timeout=12, sleep=1.0):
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


def save_if_changed(path, obj, skip=('updated',)):
    old = None
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f)
    except Exception:
        pass
    a = dict(obj)
    b = dict(old or {})
    for k in skip:
        a.pop(k, None)
        b.pop(k, None)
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


def bench_of(c):
    if c.startswith('sh688'):
        return 'sh000688'
    if c.startswith('sz30'):
        return 'sz399102'
    if c.startswith('bj'):
        return 'bj899050'
    if c.startswith('sh'):
        return 'sh000001'
    return 'sz399106'


def cap_of(code, name):
    if 'ST' in (name or ''):
        return 5
    if code.startswith('bj'):
        return 30
    if code.startswith('sh688') or code.startswith('sz300') or code.startswith('sz301'):
        return 20
    return 10


def dminus(d, n):
    """YYYYMMDD 减 n 天"""
    try:
        dt = datetime.datetime.strptime(d, '%Y%m%d') - datetime.timedelta(days=n)
        return dt.strftime('%Y%m%d')
    except Exception:
        return d


# ---------------- 行情源 ----------------
def fetch_gainers(pz=60):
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
            if not n or '退' in n:
                continue
            out.append({'c': cn_code(x.get('f12')), 'n': n, 'pct': x.get('f3')})
        if out:
            return out
    except Exception as e:
        print('gainers em fail', str(e)[:80])
    try:
        su = ('https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData'
              '?page=1&num=%d&sort=changepercent&asc=0&node=hs_a&symbol=&_s_r_a=page' % (pz + 20))
        raw = get(su, {'Referer': 'https://finance.sina.com.cn/'}).decode('gbk', 'ignore')
        arr = json.loads(raw) if raw.strip().startswith('[') else []
        out = []
        for x in arr:
            n = str(x.get('name') or '')
            if not n or '退' in n:
                continue
            out.append({'c': cn_code(x.get('symbol') or x.get('code')), 'n': n, 'pct': float(x.get('changepercent') or 0)})
            if len(out) >= pz:
                break
        return out
    except Exception as e:
        print('gainers sina fail', str(e)[:80])
        return []


def fetch_zt(date):
    """当日涨停池（东财 push2ex）：code -> {'n','lbc'}"""
    u = ('https://push2ex.eastmoney.com/getTopicZTPool?ut=%s&dpt=wz.ztzt&Pageindex=0&pagesize=200'
         '&sort=fbt:asc&date=%s' % (EM_UT, date))
    try:
        d = jget(u, {'Referer': 'https://quote.eastmoney.com/'})
        pool = (d.get('data') or {}).get('pool') or []
        out = {}
        for x in pool:
            c = cn_code(x.get('c'))
            try:
                lbc = int(x.get('lbc') or 1)
            except Exception:
                lbc = 1
            out[c] = {'n': str(x.get('n') or ''), 'lbc': lbc}
        return out
    except Exception as e:
        print('zt fail', str(e)[:80])
        return {}


def batch_quote(codes):
    out = {}
    for i in range(0, len(codes), 60):
        part = codes[i:i + 60]
        try:
            raw = get('https://qt.gtimg.cn/q=' + ','.join(part)).decode('gbk', 'ignore')
        except Exception as e:
            print('quote fail', str(e)[:60])
            continue
        for seg in raw.split(';'):
            if '~' not in seg:
                continue
            m = seg.split('=')[0].strip().replace('v_', '')
            f = seg.split('"')[1].split('~') if '"' in seg else []
            if len(f) < 38:
                continue
            try:
                out[m] = {'px': float(f[3] or 0), 'pct': float(f[32] or 0), 'pre': float(f[4] or 0),
                          'n': f[1], 'd': (f[30] or '')[:8].replace('-', '')}
            except Exception:
                continue
    return out


def fetch_kline(code, n=KLINE_N):
    """腾讯前复权日线 → {'d','dt','c'}；失败用新浪（不复权）兜底"""
    try:
        u = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=%s,day,,,%d,qfq' % (code, n)
        d = jget(u, retries=1, sleep=0.3, timeout=8)
        node = (d.get('data') or {}).get(code) or {}
        arr = node.get('qfqday') or node.get('day') or []
        dt, cl = [], []
        for r in arr:
            try:
                dt.append(str(r[0])[:10].replace('-', ''))
                cl.append(round(float(r[2]), 3))
            except Exception:
                continue
        if len(cl) >= 10:
            return {'d': dt[-1], 'dt': dt, 'c': cl}
    except Exception as e:
        print('tx kline fail', code, str(e)[:50])
    try:
        su = ('https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData'
              '?symbol=%s&scale=240&ma=no&datalen=%d' % (code, n))
        raw = get(su, {'Referer': 'https://finance.sina.com.cn/'}, retries=1, timeout=8).decode('utf-8', 'ignore')
        arr = json.loads(raw) if raw.strip().startswith('[') else []
        dt = [str(x.get('day'))[:10].replace('-', '') for x in arr if x.get('close')]
        cl = [round(float(x.get('close')), 3) for x in arr if x.get('close')]
        if len(cl) >= 10:
            return {'d': dt[-1], 'dt': dt, 'c': cl}
    except Exception as e:
        print('sina kline fail', code, str(e)[:50])
    return None


# ---------------- 偏离值 ----------------
def dev_of(cl, ids, imap, w, thr):
    """窗口 N 日 = w+1 根收盘，基准取窗口内最低（thr>0）或最高（thr<0）收盘那天
    返回 (dev%, idxret, days_since_base, need%)，数据不足返回 None"""
    if len(cl) < w + 1:
        return None
    seg = cl[-(w + 1):]
    dts = ids[-(w + 1):]
    vals = [imap.get(d) for d in dts]
    if any(v is None for v in vals):
        return None
    j = seg.index(min(seg)) if thr > 0 else seg.index(max(seg))
    base = seg[j]
    ib = vals[j]
    inow = vals[-1]
    if not base or not ib:
        return None
    idxret = inow / ib - 1
    dev = (cl[-1] / base - 1 - idxret) * 100
    denom = 1 + dev / 100.0 + idxret
    need = None
    if denom > 0:
        need = ((1 + thr / 100.0 + idxret) / denom - 1) * 100
    return dev, idxret, len(seg) - 1 - j, need


def lbc_tag(cl, cap):
    """连板标签：今日 N连板 / 昨N连板"""
    def lim(i):
        try:
            return (cl[i] / cl[i - 1] - 1) * 100 >= cap - 0.6
        except Exception:
            return False
    n = 0
    i = len(cl) - 1
    while i >= 1 and lim(i):
        n += 1
        i -= 1
    if n >= 1:
        return ('%d连板' % n) if n >= 2 else '首板'
    m = 0
    i = len(cl) - 2
    while i >= 1 and lim(i):
        m += 1
        i -= 1
    if m >= 1:
        return ('昨%d连板' % m) if m >= 2 else '昨首板'
    return ''


def series_of(k, q, qd):
    """缓存日线 + 今日实时价 → 日期/收盘序列"""
    dt = list(k.get('dt') or [])
    cl = list(k.get('c') or [])
    if qd and q and q.get('px') and q.get('d') == qd and (not dt or dt[-1] < qd):
        dt.append(qd)
        cl.append(round(float(q['px']), 3))
    return dt, cl


def main():
    now = datetime.datetime.now(CN)
    stamp = now.strftime('%Y-%m-%d %H:%M:%S')
    today = now.strftime('%Y%m%d')
    hm = now.hour * 60 + now.minute

    pool = load_json(POOL_FILE, {})
    if pool.get('v') != 2:
        pool = {'v': 2, 'stocks': {}, 'k': {}, 'idx': {}, 'events': [], 'kt': {}}
    for key, dv in (('stocks', {}), ('k', {}), ('idx', {}), ('kt', {})):
        if not isinstance(pool.get(key), dict):
            pool[key] = dv
    if not isinstance(pool.get('events'), list):
        pool['events'] = []

    # ---- 数据源 ----
    gainers = fetch_gainers(60)
    # 交易日判断先看指数快照
    quotes = batch_quote([IDX_MAIN] + IDX_ALL)
    q0 = quotes.get(IDX_MAIN) or {}
    qd = str(q0.get('d') or '')
    after_close = hm >= 15 * 60 + 5
    if qd == today and after_close:
        target = today
    elif qd == today:
        idt = (pool['idx'].get(IDX_MAIN) or {}).get('dt') or []
        prevs = [d for d in idt if d < today]
        target = prevs[-1] if prevs else today
    else:
        target = qd or today

    zt = fetch_zt(today if qd == today else (qd or today)) if qd else {}

    names = {}
    for g in gainers:
        names[g['c']] = g['n']
    for c, v in zt.items():
        names.setdefault(c, v['n'])

    # ---- 池子成员 ----
    stocks = pool['stocks']
    ev_recent = {e.get('c') for e in pool['events'] if str(e.get('date') or '') >= dminus(today, KEEP_EVENT_DAYS)}
    cand = set(SEED) | set(stocks.keys()) | set(names.keys()) | ev_recent | set(pool['k'].keys())
    for c in cand:
        rec = stocks.get(c) or {'first': today, 'last': today}
        rec['n'] = names.get(c) or rec.get('n') or ''
        if c in names:
            rec['last'] = today
        rec.setdefault('first', today)
        rec.setdefault('last', today)
        stocks[c] = rec

    codes_all = sorted(stocks.keys())
    quotes.update(batch_quote(codes_all))

    # ---- 指数日线（仅当过期时拉） ----
    for ic in IDX_ALL:
        cur = pool['idx'].get(ic) or {}
        if cur.get('d') != target:
            k = fetch_kline(ic)
            if k:
                pool['idx'][ic] = k
                time.sleep(0.25)

    # 指数序列/日期映射
    idx_maps = {}
    for ic in IDX_ALL:
        dt, cl = series_of(pool['idx'].get(ic) or {}, quotes.get(ic) or {}, qd)
        idx_maps[ic] = {'dt': dt, 'm': dict(zip(dt, cl)), 'cl': cl}
    main_dt = idx_maps[IDX_MAIN]['dt']
    main_m = idx_maps[IDX_MAIN]['m']

    # ---- 个股日线补全（盘中不补，避免拿到盘中假收盘） ----
    if after_close or qd != today:
        kt = pool['kt']
        stale = []
        seedset = set(SEED) | ev_recent
        for c in codes_all:
            k = pool['k'].get(c) or {}
            if k.get('d') == target:
                continue
            if kt.get(c) == today:
                continue
            q = quotes.get(c) or {}
            if not q.get('px'):
                continue
            pri = 0 if c in seedset else (1 if c in names else 2)
            stale.append((pri, c))
        stale.sort()
        n = 0
        t_budget = time.time()
        for _, c in stale:
            if n >= KLINE_PER_RUN:
                break
            if time.time() - t_budget > 25:
                print('kline time budget reached', n)
                break
            k = fetch_kline(c)
            kt[c] = today
            if k:
                pool['k'][c] = k
            n += 1
            time.sleep(KLINE_SLEEP)
        # 清理 kt（只留今天）
        for c in list(kt.keys()):
            if not kt[c] == today:
                kt.pop(c, None)

    # ---- 逐股计算 ----
    rows = []
    for c in codes_all:
        q = quotes.get(c) or {}
        if not q.get('px'):
            continue
        k = pool['k'].get(c) or {}
        if not k.get('c'):
            continue
        dt, cl = series_of(k, q, qd)
        if not cl or not dt or len(cl) < 11:
            continue
        if k.get('d') != target and k.get('d') != prev_of(main_dt, today):
            # 日线不齐（盘中网络失败等），跳过避免错算
            continue
        ic = bench_of(c)
        im = idx_maps[ic]['m']
        name = q.get('n') or (stocks.get(c) or {}).get('n') or ''
        cap = cap_of(c, name)
        best = None
        for w, thr, tag in RULES_UP + RULES_DN:
            r = dev_of(cl, dt, im, w, thr)
            if not r:
                continue
            dev, idxret, days, need = r
            comp = (dev / thr) if thr > 0 else (abs(dev) / abs(thr))
            item = {'rule': tag, 'w': w, 'thr': thr, 'dev': round(dev, 2), 'need': need, 'days': days,
                    'idxret': idxret, 'comp': comp}
            if best is None or comp > best['comp']:
                best = item
        if not best:
            continue
        need = best['need']
        tpx = round(q['px'] * (1 + need / 100.0), 2) if need is not None else None
        row = {
            'c': c, 'n': name, 'px': round(q['px'], 2), 'pct': round(q['pct'], 2), 'pre': q.get('pre') or 0,
            'cap': cap, 'rule': best['rule'], 'dev': best['dev'],
            'need': round(need, 2) if need is not None else None, 'tpx': tpx,
            'days': best['days'], 'comp': round(best['comp'], 3),
            'lbc': lbc_tag(cl, cap),
            'hot': c in names,
        }
        rows.append(row)

    # ---- 事件扫描（近 SCAN_DAYS 交易日）----
    events = pool['events']
    stored = {(e.get('c'), e.get('date')): e for e in events}
    fresh = []
    scan_dates = main_dt[-SCAN_DAYS:] if len(main_dt) > SCAN_DAYS else main_dt
    scan_from = scan_dates[0] if scan_dates else ''
    for row in rows:
        c = row['c']
        name = row['n']
        k = pool['k'].get(c) or {}
        q = quotes.get(c) or {}
        dt, cl = series_of(k, q, qd)
        smap = dict(zip(dt, cl))
        ic = bench_of(c)
        im = idx_maps[ic]['m']
        # 用主指数日历逐日
        prev_hit = {}
        for t, d in enumerate(main_dt):
            if d < scan_from:
                continue
            if d not in smap:
                continue
            for w, thr, tag in RULES_UP + RULES_DN:
                ws = main_dt[max(0, t - w):t + 1]
                if len(ws) < w + 1:
                    continue
                if any(x not in smap for x in ws):
                    prev_hit[tag] = False
                    continue
                seg = [smap[x] for x in ws]
                iv = [im.get(x) for x in ws]
                if any(v is None for v in iv):
                    continue
                j = seg.index(min(seg)) if thr > 0 else seg.index(max(seg))
                dev = (seg[-1] / seg[j] - 1 - (iv[-1] / iv[j] - 1)) * 100
                hit = dev >= thr if thr > 0 else dev <= thr
                if hit and not prev_hit.get(tag):
                    nxt = main_dt[t + 1] if t + 1 < len(main_dt) else None
                    next_pct = None
                    if nxt and nxt in smap:
                        next_pct = round((smap[nxt] / seg[-1] - 1) * 100, 2)
                    fresh.append({'c': c, 'n': name, 'date': d, 'rule': tag, 'status': '触发严重异动',
                                  'next': next_pct, 'resume': '', 'src': 'calc'})
                prev_hit[tag] = hit
        # 停牌事件：有缺口且停牌前偏离接近阈值
        if len(dt) >= 12:
            for i in range(1, len(main_dt)):
                d = main_dt[i]
                if d <= dt[0] or d >= dt[-1] or d in smap:
                    continue
                # 缺口首日
                if main_dt[i - 1] not in smap:
                    continue
                pdates = [x for x in main_dt[:i] if x in smap]
                if len(pdates) < 11:
                    continue
                pcl = [smap[x] for x in pdates]
                pdt = pdates
                r10 = dev_of(pcl, pdt, im, 10, 100)
                r30 = dev_of(pcl, pdt, im, 30, 200)
                near = (r10 and r10[0] >= 90) or (r30 and r30[0] >= 180)
                if not near:
                    continue
                # 复牌日
                resume = None
                for x in dt:
                    if x > d:
                        resume = x
                        break
                next_pct = None
                if resume:
                    next_pct = round((smap[resume] / pcl[-1] - 1) * 100, 2)
                fresh.append({'c': c, 'n': name, 'date': d, 'rule': '停牌核查',
                              'status': '停牌', 'next': next_pct, 'resume': resume or '', 'src': 'calc'})
                break

    # 龙虎榜「严重异常」补充（当日披露）
    try:
        lhb = load_json(LHB_FILE, {})
        ld = str(lhb.get('date') or '').replace('-', '')
        for r in (lhb.get('rows') or []):
            why = str(r.get('why') or '')
            if '严重异常' not in why:
                continue
            c = cn_code(r.get('c'))
            fresh.append({'c': c, 'n': r.get('n') or '', 'date': ld, 'rule': '龙虎榜严重异常',
                          'status': '触发严重异动', 'next': None, 'resume': '', 'src': 'lhb'})
    except Exception as e:
        print('lhb supplement fail', str(e)[:60])

    # 合并：新事件进表，老事件补全 next/resume，同股同日 calc 优先
    for f in fresh:
        key = (f['c'], f['date'])
        old = stored.get(key)
        if old is None:
            stored[key] = f
            continue
        if old.get('src') == 'lhb' and f.get('src') == 'calc':
            stored[key] = f
            continue
        if old.get('next') is None and f.get('next') is not None:
            old['next'] = f['next']
        if not old.get('resume') and f.get('resume'):
            old['resume'] = f['resume']
    # 清理过旧事件
    cut = dminus(today, KEEP_EVENT_DAYS)
    events = [e for e in stored.values() if str(e.get('date') or '') >= cut]
    events = sorted(events, key=lambda x: (x.get('date') or '', x.get('c') or ''), reverse=True)
    pool['events'] = events

    # ---- 监管期推算（次日 + 10 个交易日）----
    cal = list(main_dt)
    d0 = datetime.datetime.strptime(cal[-1], '%Y%m%d') if cal else None
    guard = 0
    while d0 and len(cal) < len(main_dt) + 40 and guard < 80:
        d0 += datetime.timedelta(days=1)
        guard += 1
        if d0.weekday() < 5:
            cal.append(d0.strftime('%Y%m%d'))
    cal_idx = {d: i for i, d in enumerate(cal)}
    active, hist_mon = [], []
    for e in events:
        d = e.get('date') or ''
        if e.get('status') == '停牌' and not e.get('resume'):
            active.append({'c': e['c'], 'n': e.get('n') or '', 'start': d, 'end': '', 'rule': e.get('rule') or '',
                           'status': '停牌中'})
            continue
        base_d = e.get('resume') if e.get('status') == '停牌' else d
        i = cal_idx.get(base_d)
        if i is None:
            # base_d 不在日历（如非交易日记录）→ 找下一个日历日
            nxt = [x for x in cal if x > base_d]
            i = cal_idx.get(nxt[0]) if nxt else None
        elif e.get('status') != '停牌':
            i = i + 1   # 正常事件：次一交易日起算；停牌事件：复牌日起算
        if i is None or i >= len(cal):
            continue
        start = cal[i]
        end = cal[min(i + 9, len(cal) - 1)]
        item = {'c': e['c'], 'n': e.get('n') or '', 'start': start, 'end': end, 'rule': e.get('rule') or ''}
        if start <= today <= end:
            active.append(item)
        else:
            hist_mon.append(item)
    active.sort(key=lambda x: x.get('end') or '99999999')
    hist_mon.sort(key=lambda x: x.get('start') or '', reverse=True)

    # ---- 输出列表 ----
    dev_list, trig_next, trig_today = [], [], []
    for r in rows:
        up = r['rule'] in ('10日100%', '30日200%')
        if up and (r['comp'] >= 0.15 or r['hot']):
            dev_list.append(r)
        if r.get('need') is not None and r['need'] > 0 and r['comp'] < 1:
            if up and r['need'] <= r['cap']:
                trig_next.append(r)
            pre = r.get('pre') or 0
            if pre and r['tpx'] and (r['tpx'] > r['px']):
                tday = (r['tpx'] / pre - 1) * 100
                if 0 < tday <= r['cap'] and up:
                    it = dict(r)
                    it['tday'] = round(tday, 2)
                    trig_today.append(it)
    dev_list.sort(key=lambda x: -x['comp'])
    trig_next.sort(key=lambda x: x['need'])
    trig_today.sort(key=lambda x: x['tday'])

    recent = [{'c': e['c'], 'n': e.get('n') or '', 'date': e.get('date') or '', 'rule': e.get('rule') or '',
               'status': e.get('status') or '', 'next': e.get('next'), 'resume': e.get('resume') or ''}
              for e in events[:40]]

    idx_out = {'n': '上证', 'px': round(q0.get('px') or 0, 2), 'pct': round(q0.get('pct') or 0, 2),
               'chg': round((q0.get('px') or 0) - (q0.get('pre') or 0), 2)}

    out = {
        'updated': stamp,
        'trade_date': today,
        'qd': qd,
        'is_today': qd == today,
        'idx': idx_out,
        'tomorrow': trig_next[:40],
        'todayTop': trig_today[:40],
        'recent': recent,
        'dev': dev_list[:40],
        'monitor': {'active': active[:40], 'hist': hist_mon[:40]},
    }

    # ---- 池子瘦身 ----
    keep = set(SEED) | set(ev_recent) | set(names.keys())
    if len(stocks) > POOL_MAX:
        cut_d = dminus(today, KEEP_STOCK_DAYS)
        drop = sorted([c for c in stocks if c not in keep and (stocks[c].get('last') or '') < cut_d])
        for c in drop:
            stocks.pop(c, None)
            pool['k'].pop(c, None)
    # 事件涉及的个股必须在池
    for e in events:
        if e.get('c') not in stocks:
            stocks[e['c']] = {'n': e.get('n') or '', 'first': today, 'last': today}

    ch1 = save_if_changed(OUT_FILE, out)
    ch2 = save_if_changed(POOL_FILE, pool, skip=())
    print('alert v2 rows', len(rows), 'dev', len(dev_list), 'next', len(trig_next), 'today', len(trig_today),
          'events', len(events), 'active', len(active), 'pool', len(stocks), '| out', 'saved' if ch1 else 'same',
          '| pool', 'saved' if ch2 else 'same')


def prev_of(dt_list, today):
    ps = [d for d in (dt_list or []) if d < today]
    return ps[-1] if ps else ''


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
