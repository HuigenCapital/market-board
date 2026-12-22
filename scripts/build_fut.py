# -*- coding: utf-8 -*-
"""期货数据构建（商品为主 + 股指）

数据源（均已实测）:
  新浪 nf_  国内期货（主连/具体合约）：名称,时间,开,高,低,昨收,买,卖,最新,昨结,今结,买量,卖量,持仓量,成交量,交易所,品种,日期
  新浪 CFF_ / nf_IF..  中金所股指合约
  新浪 s_sh000300/000016/000905/000852  现货指数
  新浪 hq.sinajs.cn/list=sh600xxx  关联个股
  新浪 getDailyKLine  历史日线（含持仓量），仅用于首次引导 hist 缓存
  中金所 http://www.cffex.com.cn/sj/ccpm/YYYYMM/DD/{IF,IH,IC,IM}_1.csv  会员持仓排名

产出:
  data/fut.json     页面读取（board/alerts/term/basis/members/map）
  data/fut_hist.json 日线快照缓存（code -> [[date, close, oi], ...]）
  data/fut_alert.json 异动事件流水
"""
import json, os, sys, time, datetime, urllib.request, urllib.error

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
CN = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
OUT_FILE = os.path.join(DATA, 'fut.json')
HIST_FILE = os.path.join(DATA, 'fut_hist.json')
ALERT_FILE = os.path.join(DATA, 'fut_alert.json')
LIVE_FILE = os.path.join(DATA, 'fut_live.json')
SNAP_FILE = os.path.join(DATA, 'fut_snap.json')

REF_SINA = {'Referer': 'https://finance.sina.com.cn/'}

# 代码 -> 板块（名称用新浪返回的品种名）
FUT = [
    ('AU', '贵金属'), ('AG', '贵金属'),
    ('CU', '有色'), ('AL', '有色'), ('ZN', '有色'), ('PB', '有色'), ('NI', '有色'), ('SN', '有色'), ('AO', '有色'), ('BC', '有色'),
    ('SS', '黑色'), ('RB', '黑色'), ('HC', '黑色'), ('I', '黑色'), ('J', '黑色'), ('JM', '黑色'), ('SF', '黑色'), ('SM', '黑色'),
    ('LC', '新能源'), ('PS', '新能源'), ('SI', '新能源'),
    ('SC', '能化'), ('FU', '能化'), ('BU', '能化'), ('LU', '能化'), ('RU', '能化'), ('NR', '能化'), ('BR', '能化'),
    ('TA', '能化'), ('MA', '能化'), ('EG', '能化'), ('PP', '能化'), ('L', '能化'), ('V', '能化'), ('EB', '能化'),
    ('PG', '能化'), ('PX', '能化'), ('PR', '能化'), ('SH', '能化'), ('UR', '能化'), ('SP', '能化'),
    ('FG', '建材'), ('SA', '建材'),
    ('C', '农产品'), ('CS', '农产品'), ('M', '农产品'), ('Y', '农产品'), ('A', '农产品'), ('B', '农产品'), ('P', '农产品'),
    ('OI', '农产品'), ('RM', '农产品'), ('RS', '农产品'), ('CF', '农产品'), ('CY', '农产品'), ('SR', '农产品'),
    ('JD', '农产品'), ('LH', '农产品'), ('AP', '农产品'), ('CJ', '农产品'), ('PK', '农产品'), ('LG', '农产品'),
]
GROUP_ORDER = ['贵金属', '有色', '黑色', '新能源', '建材', '能化', '农产品']

IDX_FUT = [('IF', '沪深300', 's_sh000300'), ('IH', '上证50', 's_sh000016'),
           ('IC', '中证500', 's_sh000905'), ('IM', '中证1000', 's_sh000852')]

# 商品 -> A股映射（板块 -> 代表个股）
MAP = [
    ('贵金属', ['sh601899', 'sh600547', 'sh600489', 'sh600988', 'sz002237']),
    ('有色', ['sh601899', 'sh600362', 'sz000630', 'sh600219', 'sz000960', 'sh600111']),
    ('黑色', ['sh600019', 'sz000932', 'sh601088', 'sh600188']),
    ('新能源', ['sz002466', 'sz002460', 'sh688303', 'sh600438']),
    ('建材', ['sz000683', 'sh600586', 'sh600819']),
    ('能化', ['sh601857', 'sh600028', 'sh601808', 'sz002493', 'sh600309']),
    ('农产品', ['sz002714', 'sz000876', 'sh600598', 'sz000911', 'sh600737']),
]

HIST_KEEP = 40
KLINE_BUDGET = 18
KLINE_PER_RUN = 10
TERM_TTL = 300


def get(url, headers=None, retries=2, timeout=10, sleep=0.8):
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
    raise RuntimeError('GET fail %s (%s)' % (url[:100], last))


def jget(url, headers=None, **kw):
    return json.loads(get(url, headers, **kw).decode('utf-8', 'ignore'))


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f) or default
    except Exception:
        return default


def save_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def fnum(x):
    try:
        return float(x)
    except Exception:
        return 0.0


# ---------------- 新浪行情 ----------------
def sina_nf(codes):
    """codes: ['RB0','CU0',...] -> {code: [fields]}"""
    out = {}
    for i in range(0, len(codes), 50):
        part = codes[i:i + 50]
        try:
            raw = get('https://hq.sinajs.cn/list=' + ','.join('nf_' + c for c in part), REF_SINA).decode('gbk', 'ignore')
        except Exception as e:
            print('sina nf fail', i, str(e)[:60])
            continue
        for seg in raw.split(';'):
            if '="' not in seg:
                continue
            key = seg.split('=')[0].strip().replace('var hq_str_nf_', '')
            body = seg.split('="')[1]
            if not body:
                continue
            out[key] = body.split(',')
    return out


def parse_nf(f):
    """商品：(名称,时间,开,高,低,昨收,买,卖,最新,昨结,今结,买量,卖量,持仓,成交,交易所,品种,日期)"""
    if len(f) < 18:
        return None
    try:
        return {
            'name': f[0], 't': f[1], 'o': fnum(f[2]), 'h': fnum(f[3]), 'l': fnum(f[4]),
            'pre': fnum(f[5]), 'last': fnum(f[8]), 'preset': fnum(f[9]), 'settle': fnum(f[10]),
            'oi': fnum(f[13]), 'vol': fnum(f[14]), 'exch': f[15], 'prod': f[16], 'date': f[17].replace('-', ''),
        }
    except Exception:
        return None


def parse_idx(f):
    """中金所股指：(开,高,低,最新,量,额,持仓,...,昨收 f13,昨结 f14,今结 f16,日期 f36,时间 f37,名称 f49)"""
    if len(f) < 40:
        return None
    try:
        return {
            'name': f[49] if len(f) > 49 else '', 'o': fnum(f[0]), 'h': fnum(f[1]), 'l': fnum(f[2]),
            'last': fnum(f[3]), 'vol': fnum(f[4]), 'oi': fnum(f[6]), 'pre': fnum(f[13]),
            'preset': fnum(f[14]), 'settle': fnum(f[16]), 'date': f[36].replace('-', ''), 't': f[37],
        }
    except Exception:
        return None


def sina_hq(codes):
    """股票/指数快照 -> {code: {'n','px','pre','pct'}}"""
    out = {}
    try:
        raw = get('https://hq.sinajs.cn/list=' + ','.join(codes), REF_SINA).decode('gbk', 'ignore')
    except Exception as e:
        print('sina hq fail', str(e)[:60])
        return out
    for seg in raw.split(';'):
        if '="' not in seg:
            continue
        key = seg.split('=')[0].strip().replace('var hq_str_', '')
        body = seg.split('="')[1]
        if not body:
            continue
        f = body.split(',')
        try:
            if key.startswith('s_sh'):
                # 指数简版：名称,现价,涨跌,涨跌%,量,额
                px = fnum(f[1]); pct = fnum(f[3])
                out[key] = {'n': f[0], 'px': px, 'pct': pct, 'pre': px - fnum(f[2])}
            else:
                px = fnum(f[3]); pre = fnum(f[2])
                out[key] = {'n': f[0], 'px': px, 'pre': pre, 'pct': (px / pre - 1) * 100 if pre else 0}
        except Exception:
            continue
    return out


def fetch_kline(code):
    """新浪内盘期货日K（含持仓量 p）-> [[date, close, oi], ...]"""
    try:
        u = ('https://stock.finance.sina.com.cn/futures/api/jsonp.php/var%20_' + code +
             '=/InnerFuturesNewService.getDailyKLine?symbol=' + code + '0')
        t = get(u, REF_SINA, retries=1, timeout=20).decode('utf-8', 'ignore')
        i = t.find('[')
        j = t.rfind(']')
        if i < 0 or j < 0:
            return None
        arr = json.loads(t[i:j + 1])
        out = []
        for r in arr[-HIST_KEEP:]:
            try:
                out.append([str(r['d']).replace('-', ''), fnum(r['c']), fnum(r.get('p') or 0)])
            except Exception:
                continue
        return out or None
    except Exception as e:
        print('kline fail', code, str(e)[:50])
        return None


# ---------------- 指数/合约工具 ----------------
def month_list(n=15):
    now = datetime.datetime.now(CN)
    y, m = now.year, now.month
    out = []
    for _ in range(n):
        out.append('%02d%02d' % (y % 100, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def third_friday(y, m):
    d = datetime.date(y, m, 1)
    off = (4 - d.weekday()) % 7
    return d + datetime.timedelta(days=off + 14)


def session_of(now):
    hm = now.hour * 60 + now.minute
    if now.weekday() >= 5:
        return '休市'
    if 9 * 60 <= hm < 15 * 60 + 5:
        return '日盘'
    if hm >= 21 * 60 or hm < 2 * 60 + 30:
        return '夜盘'
    return '休市'


def main():
    now = datetime.datetime.now(CN)
    _fk = os.environ.get('FUT_NOW')
    if _fk:
        try:
            now = datetime.datetime.strptime(_fk, '%Y%m%d%H%M').replace(tzinfo=CN)
        except Exception:
            pass
    today = now.strftime('%Y%m%d')
    stamp = now.strftime('%Y-%m-%d %H:%M:%S')
    sess = session_of(now)

    hist = load_json(HIST_FILE, {})
    if not isinstance(hist.get('h'), dict):
        hist = {'v': 1, 'h': {}}
    H = hist['h']
    alert_db = load_json(ALERT_FILE, {})
    if not isinstance(alert_db.get('events'), list):
        alert_db = {'events': []}
    cache = load_json(os.path.join(DATA, 'fut_cache.json'), {})

    # 1) 主连行情
    codes = [c for c, _ in FUT]
    nf = sina_nf([c + '0' for c in codes])
    board = []
    for code, grp in FUT:
        f = nf.get(code + '0')
        if not f:
            continue
        q = parse_nf(f)
        if not q or not q['last']:
            continue
        bars = H.get(code) or []
        # 夜盘时新浪的昨收/昨结算会置 0，回退用缓存里的上一根日线收盘作基准
        base = q['preset'] or q['pre']
        if not base and bars and bars[-1][0] <= q['date']:
            base = bars[-1][1]
        if not base:
            base = q['last']
        pct = (q['last'] / base - 1) * 100 if base else 0
        # 历史锚点：最后一条早于行情日期的记录
        prev = [b for b in bars if b[0] < q['date']]
        oi_chg = d5 = d20 = None
        if prev:
            poi = prev[-1][2]
            if poi:
                oi_chg = (q['oi'] / poi - 1) * 100
            if len(prev) >= 5 and prev[-5][1]:
                d5 = (q['last'] / prev[-5][1] - 1) * 100
            if len(prev) >= 20 and prev[-20][1]:
                d20 = (q['last'] / prev[-20][1] - 1) * 100
        oi_pct = None
        if len(bars) >= 20 and q['oi']:
            arr = sorted(b[2] for b in bars if b[2])
            if arr:
                oi_pct = round(sum(1 for v in arr if v <= q['oi']) * 100.0 / len(arr), 0)
        board.append({
            'c': code, 'n': q['prod'] or q['name'], 'g': grp,
            'px': q['last'], 'pct': round(pct, 2), 'oi': q['oi'], 'oi_pct': round(oi_chg, 2) if oi_chg is not None else None,
            'd5': round(d5, 2) if d5 is not None else None, 'd20': round(d20, 2) if d20 is not None else None,
            'vol': q['vol'], 'oip': oi_pct, 't': q['t'], 'date': q['date'],
        })
    board.sort(key=lambda x: (GROUP_ORDER.index(x['g']) if x['g'] in GROUP_ORDER else 9, -abs(x['pct'])))

    # 2) 历史日线：补齐缺失（引导用）
    t_budget = time.time()
    need = [c for c, _ in FUT if c not in H or len(H.get(c) or []) < 21]
    fetched = 0
    for c in need:
        if fetched >= KLINE_PER_RUN or time.time() - t_budget > KLINE_BUDGET:
            break
        k = fetch_kline(c)
        fetched += 1
        if k:
            H[c] = k
        time.sleep(0.25)
    # 追加今日快照
    added = 0
    for row in board:
        bars = H.setdefault(row['c'], [])
        if not bars or bars[-1][0] < row['date']:
            bars.append([row['date'], row['px'], row['oi']])
            added += 1
        elif bars[-1][0] == row['date']:
            if sess == '夜盘':
                continue  # 夜盘不覆盖当日收盘价，只保留日盘收盘作次日基准
            bars[-1] = [row['date'], row['px'], row['oi']]
        if len(bars) > HIST_KEEP:
            del bars[:len(bars) - HIST_KEEP]

    # 3) 异动事件
    events = alert_db['events']
    have = {(e.get('d'), e.get('c'), e.get('ty')) for e in events}
    new_ev = []
    for r in board:
        def add(ty, val):
            key = (r['date'], r['c'], ty)
            if key in have:
                return
            have.add(key)
            new_ev.append({'d': r['date'], 'c': r['c'], 'n': r['n'], 'g': r['g'], 'ty': ty,
                           'v': round(val, 2), 'px': r['px'], 'ts': float(time.time())})
        if r['pct'] >= 3:
            add('涨≥3%', r['pct'])
        if r['pct'] <= -3:
            add('跌≥3%', r['pct'])
        if r['oi_pct'] is not None and r['oi_pct'] >= 8:
            add('增仓≥8%', r['oi_pct'])
        if r['oi_pct'] is not None and r['oi_pct'] <= -8:
            add('减仓≥8%', r['oi_pct'])
        if r['d5'] is not None and r['d5'] >= 12:
            add('5日涨≥12%', r['d5'])
        if r['d5'] is not None and r['d5'] <= -12:
            add('5日跌≥12%', r['d5'])
    if new_ev:
        events.extend(new_ev)
    cut = (now - datetime.timedelta(days=7)).strftime('%Y%m%d')
    events = [e for e in events if str(e.get('d') or '') >= cut]
    events.sort(key=lambda x: (x.get('d') or '', x.get('ts') or 0), reverse=True)
    alert_db['events'] = events[:200]

    # 4) 期限结构（5 分钟缓存）
    term_rows = cache.get('term') or []
    if time.time() - float(cache.get('term_ts') or 0) > TERM_TTL or not term_rows:
        months = month_list(15)
        cand = []
        for code, _g in FUT:
            for m in months:
                cand.append(code + m)
        q = sina_nf(cand)
        byc = {}
        for k, f in q.items():
            v = parse_nf(f)
            if not v or v['last'] <= 0 or v['oi'] <= 0:
                continue
            code = ''.join(ch for ch in k if ch.isalpha())
            mm = ''.join(ch for ch in k if ch.isdigit())
            byc.setdefault(code, []).append({'m': mm, 'px': v['last'], 'oi': v['oi'], 'pct': (v['last'] / (v['preset'] or v['last']) - 1) * 100 if v['preset'] else 0})
        tdict = {}
        for r in board:
            tdict[r['c']] = r['n']
        term_rows = []
        for code, lst in byc.items():
            lst.sort(key=lambda x: x['m'])
            lst = [x for x in lst if x['oi'] > 0]
            if len(lst) < 2:
                continue
            main_c = max(lst, key=lambda x: x['oi'])
            near = lst[0]
            far = lst[-1]
            term_rows.append({
                'c': code, 'n': tdict.get(code, code),
                'near': near, 'main': main_c, 'far': far,
                'sp1': round((main_c['px'] / near['px'] - 1) * 100, 2) if near['px'] else None,
                'sp2': round((far['px'] / main_c['px'] - 1) * 100, 2) if main_c['px'] else None,
                'cnt': len(lst),
            })
        order = {c: i for i, (c, _g) in enumerate(FUT)}
        term_rows.sort(key=lambda x: order.get(x['c'], 99))
        cache['term'] = term_rows
        cache['term_ts'] = time.time()

    # 5) 股指基差
    basis = []
    idx_live = []
    idxm = {c: m.replace('0', '') for c, m in [(c, c) for c, _n, _s in IDX_FUT]}
    idx_months = month_list(5)
    cq = []
    for c, _n, _s in IDX_FUT:
        for m in idx_months:
            cq.append(c + m)
    q2 = sina_nf(cq)
    spot = sina_hq([s for _c, _n, s in IDX_FUT])
    for c, label, sidx in IDX_FUT:
        sp = spot.get(sidx) or {}
        s_px = sp.get('px') or 0
        rows = []
        for m in idx_months:
            f = q2.get(c + m)
            v = parse_idx(f) if f else None
            if not v or v['last'] <= 0:
                continue
            y = 2000 + int(m[:2]); mo = int(m[2:])
            exp = third_friday(y, mo)
            days = (exp - now.date()).days
            if days < -3:
                continue
            bas = (v['last'] - s_px) if s_px else None
            ann = (bas / s_px * 365 / days * 100) if (bas is not None and s_px and days > 0) else None
            rows.append({'m': m, 'px': v['last'], 'pct': round((v['last'] / (v['preset'] or v['last']) - 1) * 100, 2) if v['preset'] else 0,
                         'oi': v['oi'], 'vol': v['vol'], 'basis': round(bas, 2) if bas is not None else None,
                         'ann': round(ann, 2) if ann is not None else None, 'days': days,
                         'exp': '%04d-%02d-%02d' % (exp.year, exp.month, exp.day)})
        rows.sort(key=lambda x: x['m'])
        basis.append({'c': c, 'n': label, 'spot': s_px, 'spotpct': round(sp.get('pct') or 0, 2), 'rows': rows})
        if rows:
            mr = max(rows, key=lambda x: x.get('vol') or 0)
            idx_live.append({'c': c, 'n': label, 'px': mr['px'], 'pct': mr['pct'], 'oi': mr['oi'], 'm': mr['m']})

    # 6) 中金所会员持仓（每日一次）
    members = cache.get('members') or {}
    if cache.get('members_date') != today and now.hour >= 15:
        md = {}
        hint = {}
        for b in basis:
            rr = [x for x in b['rows'] if x.get('vol')]
            if rr:
                hint[b['c']] = b['c'] + max(rr, key=lambda x: x['vol'])['m']
        for c, _n, _s in IDX_FUT:
            try:
                t = None
                for back in (0, 1, 2, 3, 4):
                    d = now - datetime.timedelta(days=back)
                    url = 'http://www.cffex.com.cn/sj/ccpm/%04d%02d/%02d/%s_1.csv' % (d.year, d.month, d.day, c)
                    try:
                        rawb = get(url, {'Referer': 'http://www.cffex.com.cn/'}, timeout=15, retries=1)
                        tt = rawb.decode('utf-8', 'ignore')
                        if '会员简称' not in tt:
                            tt = rawb.decode('gbk', 'ignore')
                        if '会员简称' in tt:
                            t = tt
                            break
                    except Exception:
                        continue
                if not t:
                    continue
                lines = [l for l in t.replace('\r', '').split('\n') if l.strip()]
                rows = []
                for ln in lines[2:]:
                    p = ln.split(',')
                    if len(p) < 12:
                        continue
                    rows.append(p)
                if not rows:
                    continue
                agg = {}
                for p in rows:
                    try:
                        agg[p[1]] = agg.get(p[1], 0) + abs(fnum(p[4]))
                    except Exception:
                        continue
                mainc = hint.get(c) if hint.get(c) in agg else (max(agg, key=agg.get) if agg else '')
                mem = {}
                for p in rows:
                    if p[1] != mainc:
                        continue
                    for idx_m, idx_v, idx_c in ((3, 4, 5), (6, 7, 8), (9, 10, 11)):
                        nm = p[idx_m].strip()
                        if not nm:
                            continue
                        m0 = mem.setdefault(nm, {'v': 0, 'vchg': 0, 'b': 0, 'bchg': 0, 's': 0, 'schg': 0})
                        kk = {3: 'v', 6: 'b', 9: 's'}[idx_m]
                        m0[kk] = fnum(p[idx_v])
                        m0[kk + 'chg'] = fnum(p[idx_c])
                lst = []
                for nm, v in mem.items():
                    v['nm'] = nm
                    v['net'] = v['b'] - v['s']
                    v['netchg'] = v['bchg'] - v['schg']
                    lst.append(v)
                lst.sort(key=lambda x: -abs(x['net']))
                top = lst[:8]
                tot_b = sum(x['b'] for x in mem.values())
                tot_s = sum(x['s'] for x in mem.values())
                md[c] = {'contract': mainc, 'top': top, 'tot_b': tot_b, 'tot_s': tot_s,
                         'tot_net': tot_b - tot_s,
                         'tot_bchg': sum(x['bchg'] for x in mem.values()),
                         'tot_schg': sum(x['schg'] for x in mem.values())}
            except Exception as e:
                print('cffex fail', c, str(e)[:60])
        if md:
            members = md
            cache['members'] = members
            cache['members_date'] = today

    # 7) 商品 -> A股映射
    map_codes = []
    for g, lst in MAP:
        map_codes += lst
    hq = sina_hq(map_codes)
    gmap = []
    for g, lst in MAP:
        comms = [{'c': r['c'], 'n': r['n'], 'pct': r['pct'], 'px': r['px']} for r in board if r['g'] == g]
        stocks = []
        for sc in lst:
            v = hq.get(sc)
            if v:
                stocks.append({'c': sc, 'n': v['n'], 'px': round(v['px'], 2), 'pct': round(v['pct'], 2)})
        gmap.append({'g': g, 'comms': comms, 'stocks': stocks})

    # 8) 盘中异动（分钟级）
    live = load_json(LIVE_FILE, {})
    if not isinstance(live.get('events'), list):
        live = {'events': []}
    if live.get('day') != today:
        live['day'] = today
        live['keys'] = []
    evs = live['events']
    dkeys = set(live.get('keys') or [])
    snap = load_json(SNAP_FILE, {})
    if snap.get('d') != today or not isinstance(snap.get('s'), dict):
        snap = {'d': today, 's': {}}
    S = snap['s']
    hm = now.strftime('%H%M')
    nowm = now.hour * 60 + now.minute

    live_q = {}
    for r in board:
        live_q[r['c']] = {'n': r['n'], 'g': r['g'], 'px': r['px'], 'pct': r['pct'], 'oi': r['oi'], 'idx': False}
    for r in idx_live:
        live_q[r['c']] = {'n': r['n'] + '股指', 'g': '股指', 'px': r['px'], 'pct': r['pct'], 'oi': r['oi'], 'idx': True}

    if sess != '休市':
        for code, q in live_q.items():
            if q['idx'] and sess != '日盘':
                continue
            lst = S.setdefault(code, [])
            if not lst or lst[-1][0] != hm:
                lst.append([hm, round(q['px'], 3), round(q['oi'], 1)])
            if len(lst) > 150:
                del lst[:len(lst) - 150]

    def _m(h4):
        return int(h4[:2]) * 60 + int(h4[2:])

    def chg_ago(lst, cur, mins):
        if not cur:
            return None
        for s in reversed(lst):
            if s[0] == hm:
                continue
            d = nowm - _m(s[0])
            if d < -600:
                d += 1440
            if d >= mins:
                return (cur / s[1] - 1) * 100 if s[1] else None
            if d < 0:
                break
        return None

    def oi_ago(lst, cur, mins):
        if not cur:
            return None
        for s in reversed(lst):
            if s[0] == hm:
                continue
            d = nowm - _m(s[0])
            if d < -600:
                d += 1440
            if d >= mins:
                return (cur / s[2] - 1) * 100 if s[2] else None
            if d < 0:
                break
        return None

    last_ts = {}
    for e in evs:
        last_ts[(e.get('c'), e.get('ty'))] = e.get('ts') or 0
    new_live = []

    def add_live(code, ty, val, q, cool=1200):
        k = (code, ty)
        if time.time() - float(last_ts.get(k, 0)) < cool:
            return
        last_ts[k] = time.time()
        new_live.append({'id': '%s-%s-%d' % (today, code, int(time.time() * 1000)), 'd': today, 't': now.strftime('%H:%M'),
                         'c': code, 'n': q['n'], 'g': q['g'], 'ty': ty, 'v': round(val, 2), 'px': q['px'],
                         'pct': round(q['pct'], 2), 'ts': time.time()})

    movers = []
    for code, q in live_q.items():
        if q['idx'] and sess != '日盘':
            continue
        lst = S.get(code) or []
        c3 = chg_ago(lst, q['px'], 3)
        c5 = chg_ago(lst, q['px'], 5)
        o3 = oi_ago(lst, q['oi'], 3)
        if sess != '休市' and lst:
            th = 0.4 if q['idx'] else 0.8
            if c3 is not None:
                if c3 >= th:
                    add_live(code, '3分急拉', c3, q)
                elif c3 <= -th:
                    add_live(code, '3分急跌', c3, q)
            if o3 is not None and abs(o3) >= (1.0 if q['idx'] else 2.0):
                add_live(code, '快增仓' if o3 > 0 else '快减仓', o3, q)
            for lv in (2, 4, 6):
                key = '%s|%s|%d' % (today, code, lv)
                if q['pct'] >= lv and key not in dkeys:
                    dkeys.add(key)
                    add_live(code, '涨≥%d%%' % lv, q['pct'], q, cool=0)
                if q['pct'] <= -lv and key not in dkeys:
                    dkeys.add(key)
                    add_live(code, '跌≥%d%%' % lv, q['pct'], q, cool=0)
        movers.append({'c': code, 'n': q['n'], 'g': q['g'], 'px': q['px'], 'pct': round(q['pct'], 2),
                       'chg3': round(c3, 2) if c3 is not None else None,
                       'chg5': round(c5, 2) if c5 is not None else None,
                       'oi3': round(o3, 2) if o3 is not None else None})
    if new_live:
        evs.extend(new_live)
    evs.sort(key=lambda x: -(x.get('ts') or 0))
    evs = [e for e in evs if (e.get('d') or '') >= (now - datetime.timedelta(days=1)).strftime('%Y%m%d')][:120]
    live['events'] = evs
    live['keys'] = sorted(dkeys)
    for k in list(S.keys()):
        if not S[k]:
            del S[k]

    day_sorted = sorted(board, key=lambda x: -x['pct'])
    live_out = {
        'updated': stamp, 'trade_date': today, 'session': sess,
        'idx': idx_live,
        'movers': sorted([m for m in movers if m['chg3'] is not None], key=lambda x: -abs(x['chg3']))[:24],
        'day_up': [{'c': r['c'], 'n': r['n'], 'g': r['g'], 'px': r['px'], 'pct': r['pct'], 'oi_pct': r['oi_pct']} for r in day_sorted[:8]],
        'day_dn': [{'c': r['c'], 'n': r['n'], 'g': r['g'], 'px': r['px'], 'pct': r['pct'], 'oi_pct': r['oi_pct']} for r in day_sorted[-8:][::-1]],
        'events': evs[:60],
    }
    save_json(LIVE_FILE, live_out)
    save_json(SNAP_FILE, snap)

    out = {
        'updated': stamp,
        'trade_date': today,
        'session': sess,
        'board': board,
        'alerts': events[:60],
        'term': term_rows,
        'term_ts': int(cache.get('term_ts') or 0),
        'basis': basis,
        'members': members,
        'map': gmap,
        'hist_n': len(H),
    }
    save_json(OUT_FILE, out)
    save_json(HIST_FILE, hist)
    save_json(ALERT_FILE, alert_db)
    save_json(os.path.join(DATA, 'fut_cache.json'), cache)
    try:
        import fut_news
        n_news = fut_news.update(stamp)
    except Exception as e:
        n_news = 0
        print('fut_news fail', e)
    print('fut board %d alerts %d term %d hist %d new_ev %d live %d news %d' % (len(board), len(events), len(term_rows), len(H), len(new_ev), len(live_out['events']), n_news))


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
