# -*- coding: utf-8 -*-
"""金融动态看板 · 投资日历数据
产出: data/calendar.json

覆盖: 当月 + 未来两个月
来源:
  1) 期权/期货交割日 —— 规则计算（股指期货/期权=每月第三个周五；ETF期权=每月第四个周三）
  2) 宏观数据 / 政策会议 / 新股·事件 / 行业会议 —— 东财财经日历 RPT_CPH_FECALENDAR
  3) 公司业绩预约披露 —— 东财 RPT_PUBLIC_BS_APPOIN（+ 法定披露截止日规则）
纯标准库，零依赖。
"""
import json, os, re, time, html as htmlmod, urllib.request, urllib.parse, datetime, calendar

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
CN_NOW = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
os.makedirs(DATA, exist_ok=True)


def get(url, headers=None, retries=3, timeout=40):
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


def em_dc(report, flt, sort=None, stype='1', ps=500, max_pages=40):
    """东财 datacenter 通用分页查询"""
    out = []
    for pg in range(1, max_pages + 1):
        q = {'reportName': report, 'columns': 'ALL', 'filter': flt, 'pageNumber': str(pg), 'pageSize': str(ps),
             'source': 'WEB', 'client': 'WEB'}
        if sort:
            q['sortColumns'] = sort
            q['sortTypes'] = stype
        u = 'https://datacenter-web.eastmoney.com/api/data/v1/get?' + urllib.parse.urlencode(q)
        d = json.loads(get(u, {'Referer': 'https://data.eastmoney.com/'}).decode('utf-8', 'ignore'))
        res = d.get('result') or {}
        rows = res.get('data') or []
        out += rows
        cnt = res.get('count') or 0
        if len(rows) < ps or len(out) >= cnt:
            break
        time.sleep(0.25)
    return out


def month_list(n=3):
    """当月起 n 个月 [(year, month), ...]"""
    today = datetime.datetime.now(CN_NOW).date()
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def nth_weekday(y, m, weekday, n):
    """每月第 n 个星期 weekday（0=周一）"""
    c = calendar.Calendar(firstweekday=0)
    days = [d for d in c.itermonthdates(y, m) if d.month == m and d.weekday() == weekday]
    return days[n - 1] if len(days) >= n else None


# ---------------- 宏观数据分类 ----------------
CN_RULES = [
    ('CPI', '中国 CPI'),
    ('PPI', '中国 PPI'),
    ('非制造业', '中国非制造业PMI'),
    ('PMI', '中国制造业PMI'),
    ('GDP', '中国 GDP'),
    ('社会消费品零售', '中国社零'),
    ('工业增加值', '中国工业增加值'),
    ('固定资产投资', '中国固投'),
    ('城镇调查失业率', '中国失业率'),
    ('进出口', '中国进出口'),
    ('出口金额', '中国进出口'),
    ('社会融资', '中国社融/信贷'),
    ('人民币贷款', '中国社融/信贷'),
    ('M2', '中国货币供应 M1/M2'),
    ('M1', '中国货币供应 M1/M2'),
    ('LPR', 'LPR 报价'),
    ('贷款市场报价利率', 'LPR 报价'),
    ('规模以上工业企业', '中国工业企业利润'),
    ('外汇储备', '中国外汇储备'),
]
US_RULES = [
    ('核心CPI', '美国核心CPI'),
    ('CPI', '美国CPI'),
    ('非农就业', '美国非农就业'),
    ('失业率', '美国失业率'),
    ('ADP', '美国ADP就业'),
    ('ISM', '美国ISM PMI'),
    ('核心PCE', '美国核心PCE'),
    ('PCE', '美国PCE'),
    ('PPI', '美国PPI'),
    ('零售和食品服务', '美国零售'),
    ('GDP', '美国GDP'),
    ('职位空缺', '美国职位空缺'),
    ('消费者信心', '美国消费者信心'),
]


def classify_macro(name, city):
    name = name or ''
    if city == '中国':
        for kw, lab in CN_RULES:
            if kw in name:
                if kw == 'PMI' and '非制造业' in name:
                    continue
                return lab
    elif city == '美国':
        if 'ISM' in name:
            if '制造业' in name:
                return '美国ISM制造业PMI'
            if '服务业' in name:
                return '美国ISM服务业PMI'
            return None
        if '消费者信心' in name or '首次申请失业金' in name or '当周' in name:
            return None   # 周频/初值类噪声
        for kw, lab in US_RULES:
            if kw in name:
                return lab
    return None


MEET_TYPES = ('行业会议', '高峰论坛', '其他会议', '颁奖会议')
STATS_CACHE = {}

# 国家统计局发布日程表 → 分类标签（用于补充东财日历未覆盖的月份）
STATS_MAP = [
    ('国民经济运行情况', '中国 社零/工业增加值/固投'),
    ('采购经理指数', '中国 PMI'),
    ('居民消费价格指数', '中国 CPI'),
    ('工业生产者价格指数', '中国 PPI'),
    ('工业经济效益', '中国工业企业利润'),
    ('商品住宅销售价格', '中国70城房价'),
]


def stats_schedule():
    """解析国家统计局《主要统计信息发布日程表》-> {(year, month, label): [(day, time)]}"""
    out = {}
    try:
        h = get('https://www.stats.gov.cn/sj/fbrc/bnxxfb/').decode('utf-8', 'ignore')
        m0 = re.search(r'(20\d\d)年国家统计局主要统计信息发布日程表', h)
        if not m0:
            return out
        year = int(m0.group(1))
        seg = h[m0.start():m0.start() + 400000]
        trs = re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S)
        rows = []
        for t in trs:
            tds = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', t, re.S)
            cells = [htmlmod.unescape(re.sub(r'<[^>]+>', ' ', x)).replace('\xa0', ' ').strip() for x in tds]
            cells = [' '.join(c.split()) for c in cells]
            rows.append(cells)
        for i, cells in enumerate(rows):
            if len(cells) < 9 or not re.match(r'^\d+$', cells[0] or '') or not cells[1]:
                continue
            content = cells[1]
            vals = cells[2:14]
            tme = ''
            for j in range(i + 1, min(i + 3, len(rows))):
                c2 = rows[j]
                if not c2:
                    continue
                if re.match(r'^\d{1,2}:\d{2}$', c2[0] or ''):
                    tme = c2[0]
                    break
                if re.match(r'^\d+$', c2[0] or ''):
                    break
            lab = None
            for kw, lb in STATS_MAP:
                if kw in content:
                    lab = lb
                    break
            if not lab:
                continue
            for mi, v in enumerate(vals):
                for dd in re.findall(r'(\d{1,2})\s*/', v or ''):
                    out.setdefault((year, mi + 1, lab), []).append((int(dd), tme))
    except Exception as e:
        print('统计局日程失败', e)
    return out



def hm(s):
    """'2026-12-09 09:30:00' -> '09:30'"""
    s = s or ''
    return s[11:16] if len(s) >= 16 else ''


def build_month(y, m):
    mdays = calendar.monthrange(y, m)[1]
    first = datetime.date(y, m, 1)
    last = datetime.date(y, m, mdays)
    ds, de = first.strftime('%Y-%m-%d'), last.strftime('%Y-%m-%d')
    ev = {}

    def add(day, item):
        ev.setdefault(day, []).append(item)

    # ---- 1. 交割日 ----
    d3 = nth_weekday(y, m, 4, 3)   # 第三个周五
    if d3:
        add(d3.strftime('%Y-%m-%d'), {
            'k': 'expiry', 't': '股指期货/期权交割日',
            's': 'IF/IH/IC/IM 当月合约最后交易日；股指期权 IO/HO/MO 同日到期（遇法定节假日顺延）'
                 + ('；本月含季月合约' if m in (3, 6, 9, 12) else '')
        })
    d4 = nth_weekday(y, m, 2, 4)   # 第四个周三
    if d4:
        add(d4.strftime('%Y-%m-%d'), {
            'k': 'expiry', 't': 'ETF期权到期日',
            's': '50ETF / 300ETF / 500ETF / 创业板ETF / 科创50ETF 等期权合约到期日（遇法定节假日顺延）'
        })

    # ---- 2. 东财财经日历 ----
    rows = []
    try:
        rows = em_dc('RPT_CPH_FECALENDAR', "(END_DATE>='%s')(START_DATE<='%s')" % (ds, de), sort='START_DATE')
    except Exception as e:
        print('财经日历失败', y, m, e)

    seen_policy, seen_other, seen_meet = set(), set(), set()
    seen_macro = {}
    for r in rows:
        sd = (r.get('START_DATE') or '')[:10]
        if not sd or sd < ds:      # 上月延续过来的多日事件跳过
            continue
        if sd > de:
            continue
        stc = r.get('STD_TYPE_CODE')
        ftype = r.get('FE_TYPE') or ''
        fname = (r.get('FE_NAME') or '').strip()
        content = (r.get('CONTENT') or '').strip()
        city = (r.get('CITY') or '').strip()

        # 经济数据
        if stc == '2':
            lab = classify_macro(fname, city)
            if lab:
                key = (sd, lab)
                t = hm(r.get('START_DATE'))
                if key in seen_macro:
                    if t and (not seen_macro[key].get('tm') or t < seen_macro[key]['tm']):
                        seen_macro[key]['tm'] = t
                    continue
                it = {'k': 'macro', 't': lab}
                if t:
                    it['tm'] = t
                it['s'] = fname[:80]
                seen_macro[key] = it
                add(sd, it)
            continue

        # 政策会议
        if stc == '1' and (ftype in ('中央政治局会议', '国务院常务会议', '美联储议息会议')
                           or any(k in fname for k in ('政治局', '国务院常务', '国常会', '中央经济', '两会', '全会'))):
            if fname in seen_policy:
                continue
            seen_policy.add(fname)
            it = {'k': 'policy', 't': fname[:50]}
            if content:
                it['s'] = content[:150]
            add(sd, it)
            continue

        # 行业会议（可选过滤：默认前端关闭该分类）
        if ftype in MEET_TYPES:
            if fname in seen_meet:
                continue
            seen_meet.add(fname)
            it = {'k': 'meeting', 't': fname[:56]}
            if content:
                it['s'] = content[:120]
            add(sd, it)
            continue

        # 新股申购 / 其他
        if stc == '3' or stc is None:
            short = fname[:70]
            if short in seen_other:
                continue
            seen_other.add(short)
            it = {'k': 'other', 't': short}
            if content:
                it['s'] = content[:120]
            add(sd, it)
            continue

        # 其他类型会议但名字像政策（兜底）
        if stc == '1' and any(k in fname for k in ('政治局', '国务院', '央行', '证监会')):
            if fname in seen_policy:
                continue
            seen_policy.add(fname)
            it = {'k': 'policy', 't': fname[:50]}
            if content:
                it['s'] = content[:150]
            add(sd, it)

    # 东财日历未覆盖的中国数据：用统计局官方日程表补齐
    stats = STATS_CACHE
    if stats:
        have = set(it.get('t') for items in ev.values() for it in items if it.get('k') == 'macro')
        for (yy, mm, lab), arr in stats.items():
            if yy != y or mm != m or lab in have:
                continue
            for dd, tme in arr:
                day = '%04d-%02d-%02d' % (y, m, dd)
                if day < ds or day > de:
                    continue
                it = {'k': 'macro', 't': lab, 's': '国家统计局发布日程'}
                if tme:
                    it['tm'] = tme
                add(day, it)
                have.add(lab)

    # LPR 兜底（东财日历偶尔缺项）
    has_lpr = any(it.get('t') == 'LPR 报价' for items in ev.values() for it in items)
    if not has_lpr:
        d20 = datetime.date(y, m, 20)
        while d20.weekday() >= 5:
            d20 += datetime.timedelta(days=1)
        if d20.month == m:
            add(d20.strftime('%Y-%m-%d'), {'k': 'macro', 't': 'LPR 报价', 'tm': '09:00', 's': '1年期 / 5年期以上 LPR（每月20日，遇节假日顺延）'})

    # ---- 3. 公司业绩预约披露 ----
    try:
        ap = em_dc('RPT_PUBLIC_BS_APPOIN', "(APPOINT_PUBLISH_DATE>='%s')(APPOINT_PUBLISH_DATE<='%s')(IS_PUBLISH=\"0\")" % (ds, de),
                   sort='APPOINT_PUBLISH_DATE')
        byday = {}
        for r in ap:
            sd = (r.get('APPOINT_PUBLISH_DATE') or '')[:10]
            code = str(r.get('SECURITY_CODE') or '')
            nm = str(r.get('SECURITY_NAME_ABBR') or '')
            rt = str(r.get('REPORT_TYPE_NAME') or '')
            if not sd or not code:
                continue
            byday.setdefault(sd, []).append((code, nm, rt))
        for sd, arr in byday.items():
            arr.sort(key=lambda x: x[0])
            reft = arr[0][2] if arr[0][2] else '定期报告'
            it = {'k': 'earn', 't': '业绩披露 %d 家' % len(arr), 'n': len(arr),
                  's': '预约披露：' + reft, 'items': [[c, n] for c, n, _ in arr[:60]]}
            add(sd, it)
    except Exception as e:
        print('预约披露失败', y, m, e)

    # ---- 4. 法定披露截止日 / 年度固定节点 ----
    stat = {
        (1, 31): ('年报业绩预告截止日', '年报业绩预告（净利为负/扭亏/变动50%以上等）披露截止'),
        (4, 30): ('年报 + 一季报披露截止日', '全部A股年报与一季报披露截止'),
        (8, 31): ('中报披露截止日', '全部A股半年报披露截止'),
        (10, 31): ('三季报披露截止日', '全部A股三季报披露截止'),
        (3, 4): ('全国政协会议开幕（预计）', '两会例行，3月4日政协、3月5日人大（以官方公布为准）'),
        (3, 5): ('全国人大会议开幕（预计）', '《政府工作报告》发布，GDP目标/赤字率等'),
    }
    for (mm, dd), (ttl, det) in stat.items():
        if mm != m:
            continue
        day = datetime.date(y, m, dd)
        if day > last:
            continue
        add(day.strftime('%Y-%m-%d'), {'k': 'policy' if '会议' in ttl else 'earn', 't': ttl, 's': det})

    # 排序：优先级 + 时间
    order = {'expiry': 0, 'policy': 1, 'macro': 2, 'earn': 3, 'other': 4, 'meeting': 5}
    for sd in ev:
        ev[sd].sort(key=lambda it: (order.get(it['k'], 9), it.get('tm') or ''))
    return ev


VALUE_COUNTRY = {'美国': 'USANEW', '德国': 'GER', '瑞士': 'CH', '日本': 'JPAN', '英国': 'BRITAIN',
                 '澳大利亚': 'AUSTRALIA', '欧元区': 'EURONEW', '加拿大': 'CA', '中国香港': 'HK'}

# 中国指标（东财按行业分表，字段各异）→ (reportName, 字段, 是否指数型)
CN_FIELD = {
    '中国:CPI:累计同比': ('RPT_ECONOMY_CPI', 'NATIONAL_ACCUMULATE', True),
    '中国:PPI:全部工业品:累计同比': ('RPT_ECONOMY_PPI', 'BASE_ACCUMULATE', True),
    '中国:工业增加值:同比': ('RPT_ECONOMY_INDUS_GROW', 'BASE_SAME', False),
    '中国:社会消费品零售总额:同比': ('RPT_ECONOMY_TOTAL_RETAIL', 'RETAIL_TOTAL_SAME', False),
    '中国:央行外汇储备': ('RPT_ECONOMY_GOLD_CURRENCY', 'FOREX', False),
    '中国:利润总额:规模以上工业企业:累计同比': ('RPT_ECONOMY_INCOME', 'ACCUMULATE_SAME', False),
}


def _norm_period(s):
    return (s or '').replace('份', '').strip()


def _dc_rows(report, ps=500, sort='REPORT_DATE'):
    url = ('https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=%s&columns=ALL&pageNumber=1'
           '&pageSize=%d&sortColumns=%s&sortTypes=-1&source=WEB&client=WEB' % (report, ps, sort))
    d = json.loads(get(url))
    return (d.get('result') or {}).get('data') or []


# 日历指标名 → 东财海外值表指标名（名字不同则补不上）
OVERSEA_ALIAS = {
    '美国:年化实际GDP:终值': ('美国:GDP:2017价:季调:环比', '美国:GDP:2017价:季调'),
    '美国:年化实际GDP:初值': ('美国:GDP:2017价:季调:环比',),
    '美国:年化实际GDP:修正值': ('美国:GDP:2017价:季调:环比',),
}


def _quarter_variants(pd):
    """2026年09月 → 2026第3季度（东财季度指标用季度写法）"""
    m = re.match(r'^(\d{4})年(\d{1,2})月$', pd or '')
    if not m:
        return []
    return ['%s第%d季度' % (m.group(1), (int(m.group(2)) - 1) // 3 + 1)]


def _oversea_lookup(country_map, nm, pd):
    """先原名，再别名；季度指标同时试 年N月 / 第N季度 两种期间写法"""
    names = (nm,) + tuple(OVERSEA_ALIAS.get(nm, ()))
    periods = (pd,) + tuple(_quarter_variants(pd))
    for cand in names:
        for p in periods:
            v = country_map.get((cand, p))
            if v and (v[0] is not None or v[1] is not None):
                return v
    return None


def hydrate_macro(events):
    """给 macro 事件补上 公布值(a) / 前值(p)。

    海外（美国/欧洲等）：东财 RPT_ECONOMICVALUE_<国别>（VALUE / PRE_VALUE，按 INDICATOR_NAME + 报告期）
    中国：东财 RPT_ECONOMY_* 分表字段（CN_FIELD）
    注：预期值东财公开接口未提供
    """
    need = []          # (event, name, period)
    for day, items in events.items():
        for it in items:
            if it.get('k') != 'macro':
                continue
            m = re.match(r'^(.*?)\(报告期:(\d{4}年\d{1,2}月)\)$', (it.get('s') or '').strip())
            if m:
                need.append((it, m.group(1).strip(), _norm_period(m.group(2))))
    if not need:
        return 0

    # 海外：按国别一次性拉
    country_map = {}    # (name, period) -> (a, p)
    codes = set()
    for it, nm, pd in need:
        cc = VALUE_COUNTRY.get(nm.split(':')[0])
        if cc:
            codes.add(cc)
    for cc in codes:
        try:
            rows = _dc_rows('RPT_ECONOMICVALUE_' + cc, ps=800)
        except Exception as e:
            print('val fail', cc, e)
            continue
        for r in rows:
            k = ((r.get('INDICATOR_NAME') or '').strip(), _norm_period(r.get('REPORT_DATE_CH') or ''))
            if k[0] and k[1] and k not in country_map:
                country_map[k] = (r.get('VALUE'), r.get('PRE_VALUE'))

    # 中国：按表拉一次
    cn_rows = {}        # report -> {期: (value, prev)}
    for it, nm, pd in need:
        spec = CN_FIELD.get(nm)
        if not spec:
            continue
        rp, fld, is_idx = spec
        if rp in cn_rows:
            continue
        try:
            rows = _dc_rows(rp, ps=30)
        except Exception as e:
            print('cn val fail', rp, e)
            cn_rows[rp] = {}
            continue
        tbl = {}
        for i, r in enumerate(rows):
            per = _norm_period(r.get('TIME') or '')
            if not per or per in tbl:
                continue
            v = r.get(fld)
            pv = None
            for r2 in rows[i + 1:]:
                if r2.get(fld) is not None:
                    pv = r2.get(fld)
                    break
            if v is not None and is_idx:
                v = round(float(v) - 100, 2)
            if pv is not None and is_idx:
                pv = round(float(pv) - 100, 2)
            tbl[per] = (v, pv)
        cn_rows[rp] = tbl

    hit = 0
    for it, nm, pd in need:
        spec = CN_FIELD.get(nm)
        if spec:
            v = (cn_rows.get(spec[0]) or {}).get(pd)
        else:
            v = _oversea_lookup(country_map, nm, pd)
        if not v:
            continue
        a, p = v
        if a is not None:
            it['a'] = a
        if p is not None:
            it['p'] = p
        if a is not None or p is not None:
            hit += 1
    return hit


# ---------------- 财联社回填（东财无源的指标：美国 PCE 系列） ----------------
CLS_HEAD = {'Referer': 'https://www.cls.cn/'}
_SIGN = {'上涨': 1, '增长': 1, '上升': 1, '下降': -1, '下跌': -1, '回落': -1, '持平': 0}
_DIR = r'(上涨|增长|上升|下降|下跌|回落|持平)'


def cls_roll_since(t_start, max_pages=40):
    """财联社电报，从当前倒页到 t_start 为止"""
    import hashlib
    out, seen, last = [], set(), ''
    for _ in range(max_pages):
        p = {'appName': 'CailianpressWeb', 'os': 'web', 'sv': '7.7.5', 'last_time': last,
             'refresh_type': '1', 'rn': '50'}
        qs = '&'.join('%s=%s' % (k, p[k]) for k in sorted(p))
        sg = hashlib.md5(hashlib.sha1(qs.encode()).hexdigest().encode()).hexdigest()
        u = 'https://www.cls.cn/v1/roll/get_roll_list?%s&sign=%s' % (qs, sg)
        try:
            d = json.loads(get(u, CLS_HEAD).decode('utf-8', 'ignore'))
        except Exception as e:
            print('cls fail', e)
            break
        arr = (d.get('data') or {}).get('roll_data') or []
        if not arr:
            break
        for it in arr:
            cid = it.get('id')
            if cid in seen:
                continue
            seen.add(cid)
            txt = ((it.get('title') or '') + ' ' + (it.get('content') or '')).replace('\n', ' ')
            out.append((int(it.get('ctime') or 0), txt))
        last = str(arr[-1].get('ctime'))
        if int(last) < t_start:
            break
        time.sleep(0.3)
    return out


def _find_pct(txt, pat):
    m = re.search(pat, txt)
    if not m:
        return None
    d, n = m.group(1), m.group(2)
    if d == '持平' and not n:
        return 0.0
    if not n:
        return None
    try:
        return round(float(n) * _SIGN.get(d, 1), 2)
    except ValueError:
        return None


def _pce_one(txt, core, kind):
    base = '核心PCE' if core else '(?<!核心)PCE'
    return _find_pct(txt, base + r'(?:价格指数|物价指数)?' + kind + _DIR + r'\s*([\d.]+)?')


def hydrate_from_cls(events, days_back=4):
    """东财美国宏观值表没有 PCE 系列，用财联社电报回填（同时补出预期值 f）。

    只填 a 为空、且指标名/说明含 PCE、带发布时间（tm）的海外宏观条目，窗口 [tm-2min, tm+25min]。
    """
    today = datetime.datetime.now(CN_NOW).date()
    gaps = []
    for day, items in events.items():
        try:
            d = datetime.date.fromisoformat(day)
        except ValueError:
            continue
        if d > today or (today - d).days > days_back:
            continue
        for it in items:
            if it.get('k') != 'macro' or it.get('a') is not None or not it.get('tm'):
                continue
            if 'PCE' not in ((it.get('s') or '') + (it.get('t') or '')):
                continue
            gaps.append((day, d, it))
    if not gaps:
        return 0

    by_day = {}
    for day, d, it in gaps:
        by_day.setdefault(day, (d, []))[1].append(it)

    hit = 0
    for day, (d, items) in by_day.items():
        mins = [int(it['tm'][:2]) * 60 + int(it['tm'][3:5]) for it in items]
        t0 = datetime.datetime(d.year, d.month, d.day, 0, 0, tzinfo=CN_NOW).timestamp() + min(mins) * 60 - 600
        print('财社回填 %s：%d 条缺口' % (day, len(items)))
        rolls = cls_roll_since(int(t0))
        for it in items:
            hh, mm = int(it['tm'][:2]), int(it['tm'][3:5])
            w0 = datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=CN_NOW).timestamp() - 120
            w1 = w0 + 1500
            s = it.get('s') or ''
            core = '核心' in s
            kind = '环比' if '环比' in s else '同比'
            for ts, txt in rolls:
                if ts < w0 or ts > w1 or 'PCE' not in txt:
                    continue
                v = _pce_one(txt, core, kind)
                if v is None:
                    continue
                it['a'] = v
                fv = _find_pct(txt, r'(?:预期|预估)(?:为)?' + _DIR + r'\s*([\d.]+)')
                pv = _find_pct(txt, r'前值(?:为)?' + _DIR + r'\s*([\d.]+)')
                if fv is not None:
                    it['f'] = fv
                if pv is not None:
                    it['p'] = pv
                hit += 1
                break
    return hit


def main():
    global STATS_CACHE
    STATS_CACHE = stats_schedule()
    events = {}
    for (y, m) in month_list(3):
        ev = build_month(y, m)
        events.update(ev)
        cnt = sum(len(v) for v in ev.values())
        print('%d-%02d 事件 %d 条（%d 天）' % (y, m, cnt, len(ev)))
    try:
        n = hydrate_macro(events)
        print('宏观数据已公布值回填 %d 条' % n)
    except Exception as e:
        print('hydrate fail', e)
    try:
        n2 = hydrate_from_cls(events)
        print('财联社补录 %d 条（PCE 等东财无源指标）' % n2)
    except Exception as e:
        print('cls hydrate fail', e)
    out = {'updated': datetime.datetime.now(CN_NOW).strftime('%Y-%m-%d %H:%M:%S'),
           'events': events}
    with open(os.path.join(DATA, 'calendar.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print('calendar.json saved, days=%d' % len(events))


if __name__ == '__main__':
    main()
