# -*- coding: utf-8 -*-
"""期货新闻映射：从 data/news.json（财联社电报，build_data 每轮已抓）按品种关键词匹配 → data/fut_news.json

零额外网络请求、零 LLM：纯关键词规则，Actions 每轮几十毫秒。
输出 items: [{id, ts, t, ti, tags:[code...], imp}]
"""
import json, os, time, datetime

CN = datetime.timezone(datetime.timedelta(hours=8))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
NEWS_IN = os.path.join(DATA, 'news.json')
OUT = os.path.join(DATA, 'fut_news.json')

KEEP_H = 36   # 保留 36 小时
MAX = 160

# 品种 -> 关键词（避免单字误匹配：如「锡」会在「无锡」里命中，「镍」「铅」同理）
KW = {
    'AU': ['金价', '黄金', '伦敦金', 'COMEX金', '沪金', '央行购金', '金价上涨', '金价下跌'],
    'AG': ['银价', '白银', '沪银', '现货银'],
    'CU': ['铜价', '沪铜', '伦铜', '铜矿', '精铜', '铜精矿', '铜加工费', 'TC/RC'],
    'AL': ['铝价', '沪铝', '伦铝', '电解铝', '氧化铝'],
    'ZN': ['锌价', '沪锌', '锌锭', '镀锌'],
    'PB': ['铅价', '沪铅', '再生铅', '铅锭'],
    'NI': ['镍价', '沪镍', '伦镍', '镍矿', '印尼镍', '镍铁', '镍中间品'],
    'SN': ['锡价', '沪锡', '伦锡', '锡矿', '精锡', '焊锡', '佤邦'],
    'AO': ['氧化铝'],
    'BC': ['废铜', '再生铜'],
    'SS': ['不锈钢', '镍铁'],
    'RB': ['螺纹钢', '钢材', '钢价', '钢厂', '建材成交'],
    'HC': ['热卷', '热轧'],
    'I': ['铁矿石', '铁矿', '普氏', '澳矿', '四大矿山'],
    'J': ['焦炭', '焦化', '焦企'],
    'JM': ['焦煤', '炼焦煤', '主焦煤', '蒙古煤'],
    'SF': ['硅铁'],
    'SM': ['锰硅', '硅锰', '锰矿'],
    'LC': ['碳酸锂', '锂盐', '锂矿', '锂辉石', '盐湖提锂'],
    'PS': ['多晶硅', '硅料'],
    'SI': ['工业硅'],
    'SC': ['原油', 'OPEC', '布伦特', 'WTI', 'EIA', '页岩油', '油价', '炼厂'],
    'FU': ['燃料油', '船燃', '高硫'],
    'BU': ['沥青'],
    'LU': ['低硫燃料油', '低硫'],
    'RU': ['橡胶', '天然橡胶', '胶价', '割胶'],
    'NR': ['20号胶'],
    'BR': ['丁二烯', '顺丁'],
    'TA': ['PTA', '精对苯二甲酸'],
    'MA': ['甲醇'],
    'EG': ['乙二醇'],
    'PP': ['聚丙烯'],
    'L': ['聚乙烯', 'LLDPE'],
    'V': ['PVC', '电石'],
    'EB': ['苯乙烯'],
    'PG': ['液化气', 'LPG', '液化石油气'],
    'PX': ['对二甲苯', 'PX'],
    'PR': ['瓶片'],
    'SH': ['烧碱'],
    'UR': ['尿素'],
    'SP': ['纸浆'],
    'FG': ['浮法玻璃', '玻璃价格', '玻璃现货', '玻璃产能'],
    'SA': ['纯碱'],
    'C': ['玉米'],
    'CS': ['淀粉'],
    'M': ['豆粕'],
    'Y': ['豆油'],
    'A': ['大豆'],
    'B': ['豆二'],
    'P': ['棕榈油', '棕油', 'MPOB'],
    'OI': ['菜油', '菜籽油'],
    'RM': ['菜粕'],
    'RS': ['菜籽'],
    'CF': ['棉花', '郑棉', '棉价'],
    'CY': ['棉纱'],
    'SR': ['白糖', '原糖', '糖价', 'UNICA'],
    'JD': ['鸡蛋', '蛋价'],
    'LH': ['生猪', '猪价', '能繁母猪'],
    'AP': ['苹果'],
    'CJ': ['红枣'],
    'PK': ['花生'],
    'LG': ['原木'],
}

# 容易误伤的高频词，出现时要求同时命中更具体的词（暂不启用，留作调参口）
SKIP_PAT = ['无锡', '锡林郭勒']


def scan(text):
    t = text
    for s in SKIP_PAT:
        t = t.replace(s, '')
    tags = []
    for code, kws in KW.items():
        for k in kws:
            if k in t:
                tags.append(code)
                break
    return tags


def load_src():
    try:
        with open(NEWS_IN, encoding='utf-8') as f:
            return (json.load(f) or {}).get('items') or []
    except Exception:
        return []


def update(stamp=None):
    src = load_src()
    now = int(time.time())
    out = []
    seen = set()
    for it in src:
        sid = str(it.get('id') or '')
        if not sid or sid in seen:
            continue
        txt = (it.get('text') or '').strip()
        if not txt:
            continue
        ts = int(it.get('ts') or 0)
        if ts < now - KEEP_H * 3600:
            continue
        tags = scan(txt)
        if not tags:
            continue
        seen.add(sid)
        out.append({
            'id': sid, 'ts': ts,
            't': datetime.datetime.fromtimestamp(ts, CN).strftime('%H:%M'),
            'ti': txt[:150],
            'tags': tags[:4],
            'imp': int(it.get('imp') or 0),
        })
    out.sort(key=lambda x: -x['ts'])
    out = out[:MAX]
    obj = {'updated': stamp or datetime.datetime.now(CN).strftime('%Y-%m-%d %H:%M:%S'), 'items': out}
    old = None
    try:
        with open(OUT, encoding='utf-8') as f:
            old = json.load(f)
    except Exception:
        pass
    if old and old.get('items') == out:
        return len(out)
    try:
        with open(OUT, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    except Exception:
        pass
    return len(out)


if __name__ == '__main__':
    print('fut_news', update())
