# -*- coding: utf-8 -*-
"""A股动态看板 · 收盘复盘数据（无 LLM，纯规则）
产出:
  data/review_YYYYMMDD.json   当日复盘快照
  data/review_index.json      已有复盘的日期列表（最多 90 个）
  data/review_latest.json     最新一份（= 最新日期那份）

内容: 指数收盘/情绪(涨跌家数·涨停·跌停·炸板·封板率·连板梯队) / 上证+中证500 技术面 /
      股指期货基差(IM/IC) / 跨资产 6 组 / 板块资金行业+概念双榜 / 黄历(今·明) / 规则化一句话
依赖: 标准库 + cnlunar（黄历）
"""
import json, os, sys, math, time, urllib.request, datetime, calendar

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_data as bd  # noqa: E402

try:
    import cnlunar
except Exception:
    cnlunar = None

CN_NOW = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
DATA = os.path.join(ROOT, 'data')
os.makedirs(DATA, exist_ok=True)
UA = bd.UA


def get(u, hdr=None, decode='utf-8'):
    h = {'User-Agent': UA}
    if hdr:
        h.update(hdr)
    return urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=25).read().decode(decode, 'ignore')


def jget(u, hdr=None):
    return json.loads(get(u, hdr))


# ---------------- 指数日线 ----------------
def kline(code, n=260):
    u = 'https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param=%s,day,,,%d' % (code, n)
    d = jget(u)
    k = (d.get('data') or {}).get(code) or {}
    arr = k.get('day') or []
    out = []
    for r in arr:
        try:
            out.append({'d': r[0], 'o': float(r[1]), 'c': float(r[2]), 'h': float(r[3]), 'l': float(r[4]), 'v': float(r[5] or 0)})
        except Exception:
            continue
    return out


def tx_quotes(codes):
    t = urllib.request.urlopen(urllib.request.Request('https://qt.gtimg.cn/q=' + ','.join(codes),
                                                     headers={'User-Agent': UA}), timeout=20).read()
    txt = t.decode('gbk', 'ignore')
    out = {}
    for seg in txt.split(';'):
        m = seg.strip()
        if not m.startswith('v_'):
            continue
        name = m[2:m.index('=')]
        f = m[m.index('"') + 1:m.rindex('"')].split('~')
        if len(f) < 38:
            continue
        try:
            out[name] = {'name': f[1], 'px': float(f[3]), 'pre': float(f[4]), 'pct': float(f[32]),
                         'amt': float(f[37] or 0), 'high': float(f[33]), 'low': float(f[34])}
        except Exception:
            continue
    return out


# ---------------- 技术指标 ----------------
def ema(vals, n):
    k = 2.0 / (n + 1)
    e = vals[0]
    out = [e]
    for v in vals[1:]:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


def rsi(closes, n=6):
    up = dn = 0.0
    for i in range(len(closes) - n, len(closes)):
        ch = closes[i] - closes[i - 1]
        if ch >= 0:
            up += ch
        else:
            dn -= ch
    if dn == 0:
        return 100.0
    return 100 - 100 / (1 + up / dn)


def swings(series, w=2):
    """分型（顶/底）点"""
    hi, lo = [], []
    for i in range(w, len(series) - w):
        seg = series[i - w:i + w + 1]
        if series[i]['h'] == max(x['h'] for x in seg):
            hi.append(i)
        if series[i]['l'] == min(x['l'] for x in seg):
            lo.append(i)
    return hi, lo


def analyze(code, name, ds=None):
    s = kline(code)
    if ds:
        lim = ds[:4] + '-' + ds[4:6] + '-' + ds[6:8]
        s = [x for x in s if x['d'] <= lim]
    if len(s) < 60:
        return {'n': name, 'c': code, 'err': '数据不足'}
    closes = [x['c'] for x in s]
    highs = [x['h'] for x in s]
    lows = [x['l'] for x in s]
    vols = [x['v'] for x in s]
    c = closes[-1]
    ma = {}
    for n in (5, 10, 20, 60, 120):
        if len(closes) >= n:
            ma[str(n)] = round(sum(closes[-n:]) / n, 2)
    pct = round((c / closes[-2] - 1) * 100, 2)
    pct5 = round((c / closes[-6] - 1) * 100, 2)
    pct20 = round((c / closes[-21] - 1) * 100, 2)

    # MACD
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    dif = [a - b for a, b in zip(e12, e26)]
    dea = ema(dif, 9)
    bar = [2 * (a - b) for a, b in zip(dif, dea)]
    # KDJ
    k = d = 50.0
    for i in range(8, len(closes)):
        lw = min(lows[i - 8:i + 1])
        hw = max(highs[i - 8:i + 1])
        rsv = 50 if hw == lw else (closes[i] - lw) / (hw - lw) * 100
        k = 2 / 3 * k + 1 / 3 * rsv
        d = 2 / 3 * d + 1 / 3 * k
    j = 3 * k - 2 * d

    vr = vols[-1] / (sum(vols[-6:-1]) / 5) if sum(vols[-6:-1]) else 0
    hi20, lo20 = max(highs[-20:]), min(lows[-20:])
    hi60, lo60 = max(highs[-60:]), min(lows[-60:])

    # 缺口（近 15 日，未回补）
    gaps = []
    for i in range(len(s) - 15, len(s)):
        if i < 1:
            continue
        if lows[i] > highs[i - 1] * 1.002:
            bottom, top = highs[i - 1], lows[i]
            filled = any(lows[j] <= bottom for j in range(i + 1, len(s)))
            if not filled:
                gaps.append({'dir': 'up', 'd': s[i]['d'], 'from': round(bottom, 1), 'to': round(top, 1)})
        if highs[i] < lows[i - 1] * 0.998:
            top, bottom = lows[i - 1], highs[i]
            filled = any(highs[j] >= top for j in range(i + 1, len(s)))
            if not filled:
                gaps.append({'dir': 'dn', 'd': s[i]['d'], 'from': round(bottom, 1), 'to': round(top, 1)})

    # 摆动点 -> 支撑 / 压力
    hi, lo = swings(s[-120:], 2)
    base = len(s) - 120
    sw_hi = [round(s[-120:][i]['h'], 1) for i in hi]
    sw_lo = [round(s[-120:][i]['l'], 1) for i in lo]
    res = sorted([x for x in sw_hi if x > c])[:2]
    sup = sorted([x for x in sw_lo if x < c], reverse=True)[:2]

    # 简化缠论：用最近 3 个摆动高/低构筑中枢
    zg = zc = None
    if len(sw_hi) >= 2 and len(sw_lo) >= 2:
        zh = sorted(sw_hi[-2:])
        zl = sorted(sw_lo[-2:])
        zg = round(min(sw_hi[-2:]), 1)
        zc = round(max(sw_lo[-2:]), 1)

    trend = []
    if len(ma) >= 4:
        if ma['5'] > ma['10'] > ma['20'] > ma['60']:
            trend.append('均线多头排列')
        elif ma['5'] < ma['10'] < ma['20'] < ma['60']:
            trend.append('均线空头排列')
        else:
            trend.append('均线纠缠/震荡')
    if '20' in ma:
        trend.append('价在MA20%s' % ('上方' if c > ma['20'] else '下方'))
        trend.append('价在MA60%s' % ('上方' if c > ma['60'] else '下方'))
    if dif[-1] > dea[-1]:
        trend.append('MACD金叉(柱%.2f)' % bar[-1])
    else:
        trend.append('MACD死叉(柱%.2f)' % bar[-1])
    trend.append('量能%+.0f%%(5日均)' % ((vr - 1) * 100))

    return {
        'n': name, 'c': code, 'close': round(c, 2), 'pct': pct, 'pct5': pct5, 'pct20': pct20,
        'ma': ma, 'macd': {'dif': round(dif[-1], 2), 'dea': round(dea[-1], 2), 'bar': round(bar[-1], 2),
                           'prev_bar': round(bar[-2], 2)},
        'kdj': {'k': round(k, 1), 'd': round(d, 1), 'j': round(j, 1)},
        'rsi6': round(rsi(closes, 6), 1),
        'vr': round(vr, 2),
        'hi20': round(hi20, 2), 'lo20': round(lo20, 2), 'hi60': round(hi60, 2), 'lo60': round(lo60, 2),
        'gaps': gaps, 'res': res, 'sup': sup,
        'zhongshu': {'zg': zg, 'zc': zc} if zg and zc else None,
        'trend': trend,
        'note': '简化缠论：最近两个摆动高/低构成中枢区间，仅供参考'
    }


# ---------------- 股指期货基差 ----------------
def fut_quote(code):
    try:
        t = get('http://hq.sinajs.cn/list=' + code, {'Referer': 'https://finance.sina.com.cn'}, decode='gbk')
    except Exception:
        return None
    i = t.find('"')
    j = t.rfind('"')
    if i < 0:
        return None
    f = t[i + 1:j].split(',')
    if len(f) < 15 or not f[3]:
        return None
    try:
        return {'code': code, 'px': float(f[3]), 'pre_settle': float(f[13] or 0), 'date': f[-2] if len(f) > 2 else ''}
    except Exception:
        return None


def find_front_month(prefix, ds):
    """找当日仍在交易、最近交割的合约"""
    today = datetime.datetime.strptime(ds, '%Y%m%d').date()
    cands = []
    y, m = today.year, today.month
    for _ in range(4):
        cands.append('%s%02d%02d' % (prefix, y % 100, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    lim = ds[:4] + '-' + ds[4:6] + '-' + ds[6:8]
    for code in cands:
        q = fut_quote('CFF_' + code)
        if q and q['px'] and (q.get('date') or '')[:10] == lim:
            # 交割日 = 合约月第三个周五
            yy = 2000 + int(code[-4:-2])
            mm = int(code[-2:])
            fr = nth_weekday(yy, mm, 4, 3)
            return q, fr
    return None, None


def nth_weekday(y, m, weekday, n):
    days = [d for d in calendar.Calendar(firstweekday=0).itermonthdates(y, m) if d.month == m and d.weekday() == weekday]
    return days[n - 1] if len(days) >= n else None


def build_basis(ds, spot):
    out = {}
    for key, prefix, spotcode in (('im', 'IM', 'sh000852'), ('ic', 'IC', 'sh000905')):
        q, fr = find_front_month(prefix, ds)
        if not q:
            continue
        sp = (spot.get(spotcode) or {}).get('px')
        if not sp:
            continue
        today = datetime.datetime.strptime(ds, '%Y%m%d').date()
        out[key] = {
            'code': q['code'], 'px': q['px'], 'spot': sp,
            'prem': round(q['px'] - sp, 2),
            'prem_pct': round((q['px'] - sp) / sp * 100, 2),
            'expiry': fr.strftime('%Y-%m-%d') if fr else None,
            'days': (fr - today).days if fr else None,
        }
    return out


# ---------------- 跨资产 ----------------
def parse_hf(txt):
    i = txt.find('"')
    j = txt.rfind('"')
    f = txt[i + 1:j].split(',') if i >= 0 else []
    return f


def build_cross():
    codes = ['hf_VX', 'DINIW', 'hf_XAU', 'nf_AU0', 'hf_OIL', 'hf_CL', 'hf_CHA50CFD', 'rt_hkHSI', 'rt_hkHSTECH']
    try:
        raw = get('http://hq.sinajs.cn/list=' + ','.join(codes), {'Referer': 'https://finance.sina.com.cn'}, decode='gbk')
    except Exception as e:
        print('cross fail', e)
        return []
    lines = {}
    for ln in raw.strip().split('\n'):
        k = ln.split('=')[0].replace('var hq_str_', '').strip()
        lines[k] = ln
    meta = [('hf_VX', 'VIX', '风险'), ('DINIW', '美元指数', '风险'), ('hf_XAU', '伦敦金', '金'), ('nf_AU0', '沪金主连', '金'),
            ('hf_OIL', '布油', '油'), ('hf_CL', 'WTI', '油'), ('hf_CHA50CFD', 'A50期货', '中国'), ('rt_hkHSI', '恒指', '中国'), ('rt_hkHSTECH', '恒生科技', '中国')]
    out = []
    for code, label, grp in meta:
        ln = lines.get(code)
        if not ln:
            continue
        f = parse_hf(ln)
        try:
            if code.startswith('hf_'):
                last, prev = float(f[0]), float(f[7])
            elif code == 'DINIW':
                last, prev = float(f[1]), float(f[5])
            elif code == 'nf_AU0':
                last, prev = float(f[8]), float(f[10])
            elif code.startswith('rt_hk'):
                last, pct = float(f[6]), float(f[8])
                out.append({'k': code, 'n': label, 'g': grp, 'v': round(last, 2), 'pct': round(pct, 2)})
                continue
            else:
                continue
            pct = (last - prev) / prev * 100 if prev else 0
            out.append({'k': code, 'n': label, 'g': grp, 'v': round(last, 2), 'pct': round(pct, 2)})
        except Exception:
            continue
    return out


# ---------------- 黄历 ----------------
def ganzhi_day(d):
    if cnlunar is None:
        return None
    try:
        dt = datetime.datetime(d.year, d.month, d.day, 15, 0)
        a = cnlunar.Lunar(dt, godType='8char')
        hours = []
        try:
            lk = a.get_twohourLuckyList()
            names = ['子 23-01', '丑 01-03', '寅 03-05', '卯 05-07', '辰 07-09', '巳 09-11',
                     '午 11-13', '未 13-15', '申 15-17', '酉 17-19', '戌 19-21', '亥 21-23']
            for i, ch in enumerate(lk[:12]):
                hours.append({'h': names[i], 'ok': str(ch)})
        except Exception:
            pass
        gt = a.goodThing
        bt = a.badThing
        if isinstance(gt, str):
            gt = [x for x in gt.replace('、', ' ').split() if x]
        if isinstance(bt, str):
            bt = [x for x in bt.replace('、', ' ').split() if x]
        return {
            'date': d.strftime('%Y-%m-%d'),
            'gz': (a.year8Char + ' ' + a.month8Char + ' ' + a.day8Char),
            'day_gz': a.day8Char,
            'officer': a.today12DayOfficer,
            'clash': a.chineseZodiacClash,
            'lose': getattr(a, 'zodiacLose', '') or '',
            'good': gt[:6], 'bad': bt[:6],
            'hours': hours,
        }
    except Exception as e:
        print('huangli fail', e)
        return None


# ---------------- 一句话定性 ----------------
def one_liner(idx_sh, br, zt):
    parts = []
    if idx_sh:
        parts.append('上证 %+0.2f%%' % idx_sh.get('pct', 0))
    if br:
        tot = br['up'] + br['down'] or 1
        parts.append('涨跌 %d/%d' % (br['up'], br['down']))
        ratio = br['up'] / tot
    else:
        ratio = 0.5
    if zt:
        parts.append('涨停 %d 家(封板率 %s%%, 最高 %s 板)' % (zt['count'], zt['seal'] if zt['seal'] is not None else '-', zt.get('max_board') or '-'))
        parts.append('跌停 %d' % zt['dt'])
    if idx_sh and br:
        pct = idx_sh.get('pct', 0)
        if pct > 0.5 and ratio > 0.65:
            tone = '普涨修复'
        elif pct > 0.2 and ratio > 0.5:
            tone = '震荡偏强'
        elif pct < -0.5 and ratio < 0.35:
            tone = '普跌走弱'
        elif pct < -0.2:
            tone = '震荡偏弱'
        else:
            tone = '窄幅震荡'
        if zt and zt['seal'] is not None and zt['seal'] < 60 and zt['count'] >= 40:
            tone += '·封板率偏低(分歧)'
        parts.append('定性：' + tone)
    return '，'.join(parts)


def save(name, obj):
    with open(os.path.join(DATA, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def load_json(name):
    try:
        with open(os.path.join(DATA, name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def main(target=None):
    ds = target or bd.find_trade_date()
    if not ds:
        raise SystemExit('无法确定交易日')
    stamp = datetime.datetime.now(CN_NOW).strftime('%Y-%m-%d %H:%M:%S')
    day = datetime.datetime.strptime(ds, '%Y%m%d').date()
    print('trade_date', ds)

    rev = {'date': ds, 'updated': stamp}
    today_s = datetime.datetime.now(CN_NOW).strftime('%Y%m%d')
    is_today = (ds == today_s)
    intraday = is_today and datetime.datetime.now(CN_NOW).hour < 15
    rev['is_today'] = is_today
    rev['intraday'] = bool(intraday)

    # 指数快照（像素优先：日K 截到目标日，避免历史日期被当成当日）
    q = {}
    try:
        q = tx_quotes(['sh000001', 'sz399001', 'sz399006', 'sh000688', 'sh000905', 'sh000852'])
    except Exception as e:
        print('idx quote fail', e)
    idx_out = []
    lim = ds[:4] + '-' + ds[4:6] + '-' + ds[6:8]
    for code, nm in (('sh000001', '上证'), ('sz399001', '深成'), ('sz399006', '创业板'), ('sh000688', '科创50'), ('sh000905', '中证500')):
        try:
            s = [x for x in kline(code, 30) if x['d'] <= lim]
            if len(s) < 2:
                continue
            px, pct = s[-1]['c'], (s[-1]['c'] / s[-2]['c'] - 1) * 100
            it = {'c': code, 'n': nm, 'px': round(px, 2), 'pct': round(pct, 2)}
            if is_today and code in q:
                it['amt'] = round(q[code]['amt'] / 1e4, 0)
            idx_out.append(it)
        except Exception as e:
            print('idx fail', nm, e)
    rev['indices'] = idx_out

    # 涨跌家数（只有当日可取；历史复盘置空）
    br = None
    if is_today:
        try:
            br = bd.fetch_breadth()
        except Exception as e:
            print('breadth em fail', e)
            try:
                br = bd.fetch_breadth_sina()
            except Exception as e2:
                print('breadth sina fail', e2)
    rev['breadth'] = br

    # 涨停/跌停/炸板/连板梯队
    zt = None
    cp, zb, dt = 0, 0, 0
    try:
        tc, pool = bd.fetch_pool('TopicZTPool', ds)
        zb, _ = bd.fetch_pool('TopicZBPool', ds)
        dt, _ = bd.fetch_pool('TopicDTPool', ds)
        lad = {}
        for it in pool:
            d = int(it.get('lbc') or 1)
            lad.setdefault(d, []).append(str(it.get('n') or ''))
        ladder = []
        for d in sorted(lad, reverse=True):
            ladder.append({'days': d, 'cnt': len(lad[d]), 'names': lad[d][:8]})
        zt = {'count': tc, 'dt': dt, 'zb': zb,
              'seal': round(tc / (tc + zb) * 100, 1) if (tc + zb) > 0 else None,
              'max_board': max(lad) if lad else 0,
              'ladder': ladder[:10]}
    except Exception as e:
        print('zt fail', e)
    rev['zt'] = zt

    # 技术面：上证 + 中证500
    tech = {}
    for code, nm in (('sh000001', '上证指数'), ('sh000905', '中证500')):
        try:
            tech[code] = analyze(code, nm, ds)
            print('tech', nm, 'ok')
        except Exception as e:
            print('tech fail', nm, e)
    rev['tech'] = tech

    # 基差
    try:
        spot_px = {}
        for sc in ('sh000852', 'sh000905'):
            try:
                sv = [x for x in kline(sc, 30) if x['d'] <= lim]
                if sv:
                    spot_px[sc] = {'px': sv[-1]['c']}
            except Exception:
                pass
            if sc not in spot_px and is_today and sc in q:
                spot_px[sc] = {'px': q[sc]['px']}
        rev['basis'] = build_basis(ds, spot_px)
    except Exception as e:
        print('basis fail', e)
        rev['basis'] = {}

    # 跨资产（实时报价，仅当日保留）
    if is_today:
        try:
            rev['cross'] = build_cross()
        except Exception as e:
            print('cross fail', e)
            rev['cross'] = []
    else:
        rev['cross'] = []

    # 板块资金
    boards = {}
    for key, t, fl in (('hy', 2, 9), ('gn', 3, 10)):
        try:
            b = bd.fetch_board(t)
            boards[key] = {'in': b['in'][:5], 'out': b['out'][:5]}
        except Exception as e:
            print('board em fail', key, e)
            try:
                b = bd.fetch_board_sina(fl)
                boards[key] = {'in': b['in'][:5], 'out': b['out'][:5]}
            except Exception as e2:
                print('board sina fail', key, e2)
    rev['boards'] = boards

    # 黄历
    rev['huangli'] = {'today': ganzhi_day(day), 'next': ganzhi_day(day + datetime.timedelta(days=1))}

    # 一句话
    idx_sh = None
    for x in rev.get('indices') or []:
        if x['c'] == 'sh000001':
            idx_sh = x
    rev['summary'] = one_liner(idx_sh, br, zt)

    # 与上一交易日的环比（基差 / 成交额 / 涨停）
    prev = None
    idx_prev = load_json('review_index.json') or {}
    prev_dates = [d for d in (idx_prev.get('dates') or []) if d < ds]
    if not prev_dates and ds != today_s:
        print('no prev review, skip compare')
    if prev_dates:
        prev = load_json('review_%s.json' % prev_dates[-1])
    if prev:
        rev['prev_date'] = prev.get('date')
        # 基差环比（仅同一合约才比较，换月则不标环比）
        for k in ('im', 'ic'):
            a = (rev.get('basis') or {}).get(k)
            b = (prev.get('basis') or {}).get(k)
            if a and b and a.get('code') == b.get('code') and b.get('prem_pct') is not None:
                a['prem_pct_prev'] = b.get('prem_pct')
                a['prem_pct_chg'] = round(a['prem_pct'] - (b.get('prem_pct') or 0), 2)
        # 上证成交额环比
        psh = next((x for x in (prev.get('indices') or []) if x['c'] == 'sh000001'), None)
        if psh and idx_sh and psh.get('amt') and idx_sh.get('amt'):
            idx_sh['amt_chg'] = round((idx_sh['amt'] / psh['amt'] - 1) * 100, 1)
        # 涨停数环比
        if zt and prev.get('zt'):
            zt['count_prev'] = prev['zt'].get('count')
        rev['prev_summary'] = prev.get('summary')

    # 落盘
    save('review_%s.json' % ds, rev)
    dates = sorted(set((idx_prev.get('dates') or []) + [ds]))[-90:]
    save('review_index.json', {'updated': stamp, 'dates': dates})
    save('review_latest.json', rev)
    print('saved review_%s.json  dates=%d' % (ds, len(dates)))
    print('summary:', rev['summary'])


if __name__ == '__main__':
    tgt = sys.argv[1] if len(sys.argv) > 1 else None
    main(tgt)