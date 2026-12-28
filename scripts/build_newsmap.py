# -*- coding: utf-8 -*-
"""新闻流 → 板块/产业链映射（纯规则，0 LLM token）v2
用法: python scripts/news_map.py [--start "2026-12-28 07:00"] [--top 40] [--verify 1]
输出: tmp/news_map_MMDD.txt + memory/news_map.jsonl（累积，供 T+1 对账）
"""
import argparse, hashlib, io, json, os, re, time
from datetime import datetime, timezone, timedelta, timezone, timedelta
import requests

S = requests.Session(); S.trust_env = False
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0",
                  "Referer": "https://www.cls.cn/"})

# k=触发词 th=主题 ind=映射板块 pos=产业链环节 d=方向 link=传导链 grp=同事件合并组
RULES = [
 dict(th="地缘冲突/军事打击", k=["精确打击", "空袭", "军事行动", "导弹", "袭击", "开战", "停火", "美军", "以军", "侵略"],
      ind=["军工", "油气", "黄金", "航运"], pos="事件驱动（不落产业链，属风险溢价）", d=0,
      link="风险溢价↑→军工/黄金↑、原油与运价↑；对制造业成本与风险偏好是逆风", grp="GEO"),
 dict(th="古巴/镍钴供应", k=["古巴"], ind=["镍", "钴", "有色金属"],
      pos="上游资源（古巴镍钴，全球储量约 5%，Moa 镍矿）", d=0,
      link="供应扰动→镍价↑→三元前驱体/不锈钢成本↑；钴价联动", grp="GEO"),
 dict(th="出口管制/实体清单", k=["出口管制", "实体清单", "管制清单", "制裁清单", "禁运", "管制法案"],
      ind=["半导体设备", "工业母机", "稀土永磁", "网络安全"], pos="中游设备+上游材料（国产替代）", d=0,
      link="管制→进口替代加速（设备/材料/EDA）→短空长多；被管制方算力受限"),
 dict(th="关税", k=["关税税则", "加征关税", "关税调整", "反倾销税", "关税"], ind=["出口链", "纺织服装", "家电"],
      pos="下游出口（成本/订单转移）", d=0,
      link="加征→出口毛利压缩；我国自主调整税目多为进口暂定税率→利好进口原料用户，需看清单"),
 dict(th="光纤光缆", k=["光纤", "光缆", "预制棒"], ind=["光通信", "光纤预制棒"],
      pos="上游 棒/纤/缆 → 中游 光模块 → 下游 数据中心", d=1,
      link="数据中心资本开支→纤缆需求→棒纤缆利润弹性（本次由统计局利润 +6.6 倍验证）"),
 dict(th="光模块/CPO", k=["光模块", "CPO", "共封装", "光芯片", "光引擎", "光器件"], ind=["光通信", "光芯片"],
      pos="上游 光芯片/激光器 → 中游 封装 → 下游 云厂", d=1,
      link="800G→1.6T 迭代→光芯片/器件先受益，设备/封测跟随"),
 dict(th="电子布/电子纱", k=["电子布", "电子纱", "7628", "2116", "玻纤"], ind=["PCB", "覆铜板", "玻璃纤维"],
      pos="上游 电子纱/电子布 → 中游 CCL → 下游 PCB/服务器", d=1,
      link="电子布涨价→CCL 成本上移并顺势提价→PCB/服务器传导，高端布弹性最大"),
 dict(th="PCB/载板", k=["PCB", "覆铜板", "线路板", "载板"], ind=["PCB"], pos="中游 制造", d=1,
      link="算力→高层板/HDI 紧缺→扩产资本开支"),
 dict(th="存储", k=["存储芯片", "DRAM", "NAND", "HBM", "美光", "海力士", "闪存"], ind=["存储"],
      pos="上游 晶圆/颗粒 → 中游 模组 → 下游 服务器/消费", d=0,
      link="涨价利好颗粒/模组，压制下游整机毛利"),
 dict(th="固态电池", k=["固态电池", "全固态", "硫化物电解质", "干法电极", "等静压"], ind=["电池", "锂电设备"],
      pos="上游 设备/电解质 → 中游 电芯 → 下游 车/eVTOL", d=1,
      link="中试线→量产线（2027H1 招标）→设备先行，硫化物电解质是卡口"),
 dict(th="锂电/反内卷", k=["锂电", "锂电池", "碳酸锂", "隔膜", "电解液"], ind=["电池", "锂电设备"],
      pos="上游 锂盐 → 中游 材料 → 下游 电芯", d=1,
      link="反内卷+扩产理性→价格止跌→材料盈利修复"),
 dict(th="核聚变/核技术", k=["核聚变", "聚变", "托卡马克", "核技术应用", "原子能", "高温超导"], ind=["可控核聚变", "超导", "核电"],
      pos="上游 超导带材/钨/包层 → 中游 磁体/真空室 → 下游 电站", d=1,
      link="政策+招标→超导带材/钨铜/包层第一受益"),
 dict(th="光伏", k=["光伏", "硅料", "硅片", "电池片", "钙钛矿", "光伏玻璃"], ind=["光伏"],
      pos="上游 硅料/玻璃 → 中游 硅片/电池 → 下游 组件/电站", d=0,
      link="产能出海/反内卷→价格修复；出海建厂=设备/玻璃受益"),
 dict(th="风电", k=["风电", "海风", "海上风电", "风机"], ind=["风电"],
      pos="上游 玻纤/叶片/铸锻件 → 中游 整机 → 下游 运营", d=1, link="招标量→整机交付→零部件（主轴/法兰）弹性"),
 dict(th="涨价/提价", k=["涨价", "提价", "涨价函", "上调价格", "惜售"], ind=[], pos="中游 材料/元器件", d=1,
      link="缺货→提价→上游材料与产能方先受益", grp=None),
 dict(th="电力/电网", k=["用电负荷", "电力市场", "电网", "特高压", "迎峰度冬", "供电", "电价"], ind=["电力", "电网设备"],
      pos="上游 煤/风/光 → 中游 电网调度 → 下游 工商业", d=1,
      link="负荷/交易电量↑→容量电价与电网投资→设备（变压器/开关）订单"),
 dict(th="油气", k=["原油", "OPEC", "油价", "布伦特", "WTI", "减产", "天然气"], ind=["油气开采", "油服"],
      pos="上游 开采 → 中游 油服/炼化 → 下游 化工", d=0, link="油价↑→上游利润/油服资本开支↑，化工成本端↑"),
 dict(th="汇金/平准/国家队", k=["汇金", "平准", "国家队", "稳市"], ind=["银行", "红利", "券商"], pos="资金面（非产业链）", d=1,
      link="平准功能强化→宽基 ETF 净流入→权重/红利先承接：指数下限上移、上涨斜率有限", grp="POLICY_FUND"),
 dict(th="央行流动性", k=["逆回购", "MLF", "降准", "降息", "PSL"], ind=["银行", "地产", "券商"], pos="资金面（非产业链）", d=1,
      link="跨年流动性投放→资金利率下行→高股息/利率敏感（地产、券商）"),
 dict(th="美联储/通胀", k=["美联储", "非农", "PCE", "CPI", "点阵图", "加息", "降息", "通胀"], ind=["黄金", "成长股"],
      pos="宏观（无风险利率）", d=0, link="通胀韧性→降息预期下调→金价受压、成长估值分母↑", grp="FED"),
 dict(th="日本央行/日元", k=["日本央行", "日元", "套息"], ind=["出口链"], pos="宏观（汇率/套息）", d=0,
      link="日元加息→套息平仓→全球风险资产去杠杆", grp="FED"),
 dict(th="稀土", k=["稀土", "镨钕", "氧化镨"], ind=["稀土永磁"], pos="上游 冶炼 → 中游 磁材 → 下游 电机/军工", d=1,
      link="配额/出口管制→价格与磁材毛利"),
 dict(th="半导体设备", k=["半导体设备", "光刻机", "刻蚀", "薄膜沉积", "量测", "设备招标"], ind=["半导体设备"],
      pos="上游 零部件 → 中游 整机 → 下游 晶圆厂", d=1, link="晶圆厂扩产/国产化率→设备订单→零部件（阀门/静电吸盘）传导"),
 dict(th="算力/数据中心", k=["算力", "数据中心", "智算", "AIDC", "AI 服务器", "液冷", "电源设备"], ind=["算力硬件", "液冷", "电源设备"],
      pos="上游 电力/冷却 → 中游 服务器/芯片 → 下游 云厂", d=1, link="云厂 capex→服务器/电力设备；电力是新的瓶颈环节"),
 dict(th="机器人/具身智能", k=["机器人", "具身智能", "人形", "减速器", "灵巧手", "丝杠"], ind=["机器人"],
      pos="上游 减速器/丝杠/电机 → 中游 本体 → 下游 场景", d=1, link="出货量→零部件国产化（谐波/行星滚柱丝杠）先受益"),
 dict(th="网络安全", k=["网络安全", "数据安全", "勒索", "网络攻击", "漏洞", "密码", "国密"], ind=["网络安全", "数据安全"],
      pos="中游 设备/软件 → 下游 政企（合规驱动）", d=1, link="攻击事件→排查→合规预算→密码机/安全设备订单"),
 dict(th="创新药", k=["创新药", "临床", "FDA", "医保目录", "集采", "GLP-1", "小核酸"], ind=["创新药", "CXO"],
      pos="上游 原料/CDMO → 中游 药企 → 下游 医保/商保", d=1, link="授权出海（BD）→首付款确认→CXO 订单跟随"),
 dict(th="农业", k=["生猪", "猪肉", "玉米", "大豆", "种业", "粮食", "小麦"], ind=["养殖", "种业"],
      pos="上游 种/饲料 → 中游 养殖 → 下游 食品加工", d=0, link="猪价/粮价→成本与利润再分配"),
 dict(th="航运/运价", k=["运价", "集运", "SCFI", "BDI", "苏伊士", "红海", "绕行"], ind=["航运"], pos="中游 运输（运力供给）", d=1,
      link="欧线运价↑→集运利润弹性；绕行→吨公里需求↑"),
 dict(th="消费/以旧换新", k=["以旧换新", "消费券", "社零", "促消费", "服务消费"], ind=["家电", "汽车", "消费电子"],
      pos="下游 需求端（政策补贴）", d=1, link="补贴→销量前置→龙头受益，透支次年需求"),
 dict(th="地产", k=["房地产", "房贷", "限购", "保交楼", "土地出让", "契税"], ind=["地产", "建材", "家居"],
      pos="下游 终端需求", d=1, link="政策松→销售/竣工→建材/家居后周期"),
 dict(th="贵金属", k=["黄金", "白银", "金价", "银价", "积存金"], ind=["黄金"], pos="上游 资源/冶炼", d=1,
      link="实际利率↓→金价↑→矿企利润弹性"),
 dict(th="电子化学品", k=["光刻胶", "电子特气", "湿电子化学品", "电子树脂", "MLCC"], ind=["电子化学", "被动元件"],
      pos="上游 材料（晶圆厂耗材）", d=1, link="扩产+国产替代→耗材量增，验证看晶圆厂开工率"),
 dict(th="消费电子", k=["手机", "果链", "AI手机", "AI PC", "出货量"], ind=["消费电子"], pos="下游 终端", d=0,
      link="出货量→零组件（光学/结构件）"),
 dict(th="面板", k=["面板", "OLED", "LCD", "稼动率"], ind=["面板"], pos="中游 制造", d=0, link="稼动率/价格→面板利润弹性"),
 dict(th="智能驾驶", k=["智能驾驶", "Robotaxi", "车规", "激光雷达", "FSD", "域控"], ind=["智驾", "汽零"],
      pos="上游 芯片/传感器 → 中游 域控/执行 → 下游 整车", d=1, link="L3 法规→域控/激光雷达上量"),
 dict(th="碳化硅", k=["碳化硅", "SiC", "氮化镓", "衬底"], ind=["碳化硅"], pos="上游 衬底/外延 → 中游 器件 → 下游 车/充电桩",
      d=1, link="8 英寸线→成本下降→车用渗透率↑"),
 dict(th="有色/工业金属", k=["伦铜", "铜价", "电解铝", "镍价", "钴价", "锡价"], ind=["有色金属"], pos="上游 资源", d=0,
      link="供给扰动/美元→金属价→冶炼利润"),
 dict(th="煤炭", k=["煤价", "动力煤", "焦煤"], ind=["煤炭"], pos="上游 资源", d=0, link="供给约束→煤价→高股息"),
 dict(th="数据要素", k=["数据要素", "数据资产入表", "公共数据"], ind=["数据要素"], pos="中游 服务/确权", d=1,
      link="确权/入表→交易所与数据商"),
 dict(th="特种化工/民爆", k=["特种化工", "火炸药", "含能材料", "民爆"], ind=["化工", "民爆"], pos="中游 制造（军品配套）", d=1,
      link="央企整合→含能材料/民爆订单；间接受益军工放量"),
 dict(th="AI 立法/监管", k=["人工智能法", "AI 法", "网信办", "算法备案"], ind=["数据要素", "网络安全"], pos="中游 合规（软约束）", d=0,
      link="立法→合规成本↑、数据确权受益；短期是主题不是业绩"),
 dict(th="区域/自贸", k=["自贸区", "京津冀", "大湾区", "人才签注", "口岸"], ind=["港口", "物流"], pos="中游 流通", d=1,
      link="通关便利→口岸/物流效率，弹性有限、多为情绪"),
]
NOISE = ["收评", "午评", "竞价看龙头", "早间新闻精选", "盘前", "港股午评", "龙虎榜", "大宗交易", "融资余额",
         "电报解读", "风口研报", "ETF", "投资日历", "大事提醒", "三大指数", "板块指数", "低开", "高开",
         "板块表现活跃", "跟涨", "早知道", "快讯", "港股开盘", "美股开盘", "期货收评",
         "这家公司", "这家企业", "该行业", "概念震荡", "概念集体", "板块震荡", "板块拉升", "板块走强",
         "开盘半小时", "盘中", "限售股解禁", "受贿", "提起公诉"]
NOISE_HARD = ["这家公司", "这家企业", "该行业", "风口研报", "电报解读", "投资日历", "这家", "该公司",
              "①", "②", "一、", "仅作参考"]
S_LEVEL = ["国务院", "国常会", "政治局", "中央经济工作会议", "央行", "证监会", "美联储", "精确打击", "军事打击",
           "出口管制", "关税", "统计局", "商务部", "外交部", "日本央行", "原子能机构", "人工智能法"]
A_LEVEL = ["工信部", "发改委", "财政部", "能源局", "海关总署", "印发", "征求意见", "协会", "欧盟", "签署", "协议",
           "涨停", "涨价", "提价", "运价", "利润", "投产", "注册资本"]
FOREIGN = ["日本", "美国", "美联储", "欧盟", "欧洲", "伊朗", "以色列", "乌克兰", "俄罗斯",
           "港交所", "港股", "信达生物"]


def fetch_cls(t0):
    last, got = "", []
    for _ in range(22):
        p = {"appName": "CailianpressWeb", "os": "web", "sv": "7.7.5", "last_time": last,
             "refresh_type": "1", "rn": "50"}
        qs = "&".join(f"{k}={p[k]}" for k in sorted(p))
        sg = hashlib.md5(hashlib.sha1(qs.encode()).hexdigest().encode()).hexdigest()
        try:
            r = S.get(f"https://www.cls.cn/v1/roll/get_roll_list?{qs}&sign={sg}", timeout=12).json()
        except Exception:
            break
        arr = (r.get("data") or {}).get("roll_data") or []
        if not arr:
            break
        got += arr
        last = str(arr[-1]["ctime"])
        if int(last) < t0:
            break
        time.sleep(0.25)
    seen, out = set(), []
    for it in got:
        if it.get("id") in seen:
            continue
        seen.add(it.get("id"))
        ts = int(it.get("ctime", 0))
        if ts < t0:
            continue
        txt = ((it.get("title") or "") + " " + (it.get("content") or "")).replace("\n", " ").strip()
        txt = re.sub(r"^财联社\d+月\d+日电，?", "", txt)
        txt = re.sub(r"【.*?】", "", txt).strip()
        out.append((ts, txt))
    return sorted(out)


def market_ctx():
    mv, zt = {}, {}
    try:
        s2 = requests.Session(); s2.trust_env = False
        s2.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
        for bt in ("hy", "gn"):
            rows = []
            for off in range(0, 200, 50):
                r = s2.get("https://proxy.finance.qq.com/cgi/cgi-bin/rank/pt/getRank",
                           params={"board_type": bt, "sort_type": "price", "direct": "down",
                                   "offset": off, "count": 50}, timeout=10).json()
                rows += (r.get("data") or {}).get("rank_list") or []
            for x in rows:
                mv[x["name"]] = (float(x.get("zdf") or 0), float(x.get("zljlr") or 0) / 1e4)
    except Exception:
        pass
    try:
        r = requests.get("https://push2ex.eastmoney.com/getTopicZTPool",
                         params={"ut": "7eea3edcaed734bea9cbfc24409ed989", "dpt": "wz.ztzt",
                                 "Pageindex": "0", "pagesize": "200", "sort": "fbt:asc",
                                 "date": datetime.now().strftime("%Y%m%d")},
                         headers={"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"},
                         timeout=10).json()
        for x in ((r.get("data") or {}).get("pool") or []):
            h = x.get("hybk") or "?"
            zt[h] = zt.get(h, 0) + 1
    except Exception:
        pass
    return mv, zt


def verify(tokens, mv, zt):
    hits = []
    for tk in tokens:
        best = None
        for name, (zdf, net) in mv.items():
            if tk and (tk in name or name in tk):
                if best is None or abs(zdf) > abs(best[1]):
                    best = (name, zdf, net)
        for name, c in zt.items():
            if tk and (tk in name or name in tk):
                hits.append(f"涨停 {name}×{c}")
        if best:
            hits.append(f"{best[0]} {best[1]:+.2f}%/{best[2]:+.1f}亿")
    return "；".join(dict.fromkeys(hits)) or "无对应板块数据（可能今日未发酵）"


def build_clusters(items):
    clusters, unmatched, dropped = {}, [], 0
    clusters, unmatched, dropped = {}, [], 0
    for ts, txt in items:
        if len(txt) < 12:
            continue
        if any(n in txt[:40] for n in NOISE):
            dropped += 1
            continue
        if any(n in txt[:240] for n in NOISE_HARD):
            dropped += 1
            continue
        head = txt[:120]
        hits = []
        for i, r in enumerate(RULES):
            km = [k for k in r["k"] if k in head]
            if km:
                if r["th"] == "涨价/提价" and not re.search(r"(每米|元/|吨|片|面板|存储|玻纤|水泥|纸|化工品|现货)", head):
                    continue
                if r["th"] == "涨价/提价" and any(w in head for w in ["美联储", "通胀"]):
                    continue
                if r["th"] == "贵金属" and not re.search(r"金价|盎司|黄金期货|现货黄金|购金|积存金|黄金价格|黄金业务|央行", head):
                    continue
                hits.append((max(len(k) for k in km), i))
        if not hits:
            if any(w in txt for w in ["政策", "规划", "意见", "方案", "出口", "进口", "产量", "库存",
                                      "产能", "订单", "法规", "草案", "补贴", "标准"]) and not re.search(r"个股|公司|董事长|总裁", txt[:40]):
                unmatched.append((ts, txt))
            else:
                dropped += 1
            continue
        hits.sort(key=lambda x: -x[0])
        picked = [hits[0][1]]
        if len(hits) > 1 and hits[1][0] >= 3 and RULES[hits[1][1]].get("grp") != RULES[hits[0][1]].get("grp"):
            picked.append(hits[1][1])
        lvl = "S" if any(w in head for w in S_LEVEL) else ("A" if any(w in head for w in A_LEVEL) else "B")
        for i in picked:
            c = clusters.setdefault(i, dict(first=ts, last=ts, n=0, lvl=lvl, txt=txt, all=[], best=None))
            c["last"] = ts
            c["n"] += 1
            c["all"].append((ts, txt))
            if lvl == "S" and (c["best"] is None or ts <= c["best"][0]):
                c["best"] = (ts, txt, lvl)
            if lvl == "B" and c["best"] is not None:
                pass
            rank = {"S": 0, "A": 1, "B": 2}
            if rank[lvl] < rank[c["lvl"]]:
                c["lvl"] = lvl
    # 同组事件合并（GEO: 地缘 + 古巴；FED: 美联储 + 日本央行）
    merged = {}
    for i, c in clusters.items():
        key = RULES[i].get("grp") or f"R{i}"
        m = merged.setdefault(key, dict(rules=[], first=c["first"], last=c["last"], n=0, lvl=c["lvl"],
                                        txt=c["txt"], all=[]))
        m["rules"].append(i)
        m["first"] = min(m["first"], c["first"])
        m["last"] = max(m["last"], c["last"])
        m["n"] += c["n"]
        m["all"] += c["all"]
        if {"S": 0, "A": 1, "B": 2}[c["lvl"]] < {"S": 0, "A": 1, "B": 2}[m["lvl"]]:
            m["lvl"] = c["lvl"]
            m["txt"] = c["txt"]
    return merged, unmatched, dropped


# ---------------- 主题 → 个股 + 实时报价 ----------------
_TM = None


def theme_map():
    global _TM
    if _TM is None:
        try:
            _TM = json.load(io.open("data/theme_stocks.json", encoding="utf-8"))
        except Exception:
            _TM = {}
    return _TM


def quotes(codes):
    """腾讯批量报价 → {code: [name, price, pct]}"""
    out = {}
    codes = [c for c in dict.fromkeys(codes)][:400]
    for i in range(0, len(codes), 50):
        part = codes[i:i + 50]
        q = ",".join(("sh" if c[0] in "69" else ("bj" if c[0] in "48" else "sz")) + c for c in part)
        if i:
            time.sleep(0.35)
        for _try in range(2):
          try:
            r = S.get("https://qt.gtimg.cn/q=" + q, timeout=10,
                      headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
            r.encoding = "gbk"
            n0 = len(out)
            for line in r.text.split(";"):
                kv = line.strip().split("=")
                if len(kv) != 2 or "~" not in kv[1]:
                    continue
                f = kv[1].strip('"').split("~")
                if len(f) < 33:
                    continue
                out[f[2]] = [f[1], float(f[3] or 0), float(f[32] or 0)]
            if len(out) > n0:
                break
          except Exception:
            time.sleep(0.5)
            continue
    return out


def cluster_stocks(themes, cap=8):
    tm = theme_map()
    codes = []
    for th in themes:
        for c, n in tm.get(th, []):
            if c not in codes:
                codes.append(c)
    if not codes:
        return []
    q = quotes(codes)
    rows = [[c, q[c][0], q[c][2]] for c in codes if c in q][:cap]
    return rows


# ---------------- 外盘 RSS（Reuters / Bloomberg / CNBC / WSJ / MarketWatch） ----------------
# 注意：reuters.com / feeds.bloomberg.com 在中国大陆直连不通（本机 ERR），
# 只有 GitHub Actions runner 能拉到 -> 用 need_actions 标记，本地只在 GITHUB_ACTIONS 下尝试
FOREIGN_SRC = [
    ("Reuters", "https://www.reuters.com/arc/outboundfeeds/rss/category/businessmarkets/?outputType=xml", 1),
    ("Reuters", "https://www.reuters.com/arc/outboundfeeds/rss/category/world/?outputType=xml", 1),
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss", 1),
    ("Bloomberg", "https://feeds.bloomberg.com/politics/news.rss", 1),
    ("CNBC", "https://www.cnbc.com/id/100727362/device/rss/rss.html", 0),
    ("CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html", 0),
    ("WSJ", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", 0),
    ("MarketWatch", "http://feeds.marketwatch.com/marketwatch/marketpulse/", 0),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", 0),
    ("Reuters", "https://news.google.com/rss/search?q=site:reuters.com+when:1d&hl=en-US&gl=US&ceid=US:en", 0),
    ("Bloomberg", "https://news.google.com/rss/search?q=site:bloomberg.com+when:1d&hl=en-US&gl=US&ceid=US:en", 0),
]

EN_NOISE = ["top 10 things", "401(k)", "op-ed", "what to watch", "here's when", "how to",
            "personal finance", "should you", "i'm ", "my brother", "my daughter", "retire", "mortgage rate"]


def _en_noise(tt):
    low = tt.lower()
    return any(k in low for k in EN_NOISE)


EN_RULES = [
    ("地缘冲突/军事打击", ["strike", "missile", "airstrike", "troops", "ceasefire", "declares war", "invasion"]),
    ("出口管制/实体清单", ["export control", "entity list", "sanctions", "sanction", "chip curbs", "tariff"]),
    ("美联储/利率", ["federal reserve", "fed ", "powell", "rate cut", "rate hike", "fomc"]),
    ("日本央行/日元", ["bank of japan", "boj", "yen"]),
    ("美股/纳指", ["s&p", "nasdaq", "dow jones", "wall street", "stocks"]),
    ("油气", ["opec", "crude", "brent", "wti", "oil price", "natural gas"]),
    ("贵金属", ["gold price", "bullion", "silver price", "platinum"]),
    ("人工智能", ["nvidia", "openai", "artificial intelligence", " ai ", "data center"]),
    ("半导体/芯片", ["semiconductor", "chipmaker", "tsmc", "asml", "memory chip"]),
    ("贸易/关税", ["trade deal", "trade war", "wto", "import duty"]),
    ("加密/稳定币", ["bitcoin", "crypto", "stablecoin", "ethereum"]),
]

_FH = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}


def _strip(s):
    import html as _h
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    s = _h.unescape(s)
    s = (s.replace("&amp;", "&").replace("&#039;", "'").replace("&quot;", '"')
         .replace("&#8217;", "'").replace("&#8212;", "—").replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", s).strip()


def fetch_foreign(limit=24):
    """抓外盘 RSS -> [{t, src, tt, u, th}]，按时间倒序。失败源静默跳过。"""
    import email.utils as eut
    on_gh = bool(os.environ.get("GITHUB_ACTIONS"))
    now = time.time()
    rows, seen = [], set()
    for src, url, need_gh in FOREIGN_SRC:
        if need_gh and not on_gh:
            continue
        try:
            r = S.get(url, timeout=(4, 8), headers=_FH)
            if r.status_code != 200:
                continue
            x = r.text
        except Exception:
            continue
        for m in re.finditer(r"<item[^>]*>(.*?)</item>", x, re.S):
            b = m.group(1)
            mt = re.search(r"<title>(.*?)</title>", b, re.S)
            ml = re.search(r"<link>(.*?)</link>", b, re.S)
            md = re.search(r"<pubDate>(.*?)</pubDate>", b, re.S)
            if not mt:
                continue
            tt = _strip(mt.group(1))
            u = _strip(ml.group(1)) if ml else ""
            ts = 0
            if md:
                try:
                    ts = eut.mktime_tz(eut.parsedate_tz(_strip(md.group(1))))
                except Exception:
                    ts = 0
            if not ts or now - ts > 36 * 3600 or ts - now > 7200:
                continue
            tt = re.sub(r"\s+-\s+(Reuters|Bloomberg|CNBC|MarketWatch|The Wall Street Journal|WSJ)(\.com)?$", "", tt)
            if tt in seen or _en_noise(tt):
                continue
            seen.add(tt)
            low = " " + tt.lower() + " "
            th = ""
            for name, kws in EN_RULES:
                if any(k in low for k in kws):
                    th = name
                    break
            _tt = tt[:200]
            rows.append(dict(ts=ts, t=datetime.fromtimestamp(ts, timezone(timedelta(hours=8))).strftime("%m-%d %H:%M"),
                             src=src, tt=_tt, u=u, th=th, zh=translate(_tt)))
    rows.sort(key=lambda z: -z["ts"])
    return rows[:limit]


# ---------------- 外盘翻译（Google 优先（仅海外可用）→ MyMemory 兜底）+ 并入事件簇 ----------------
_TRC = None
_TR_PATH = os.path.join(W, "memory", "foreign_tr.json") if "W" in globals() else "data/foreign_tr.json"
if "W" not in globals():
    _TR_PATH = "data/foreign_tr.json"


def _trc():
    global _TRC
    if _TRC is None:
        try:
            _TRC = json.load(io.open(_TR_PATH, encoding="utf-8"))
        except Exception:
            _TRC = {}
    return _TRC


def _tr_save():
    try:
        json.dump(_trc(), io.open(_TR_PATH, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass


def translate(text):
    """英文 -> 中文。命中缓存直接返回；Google 不通自动降级 MyMemory。"""
    c = _trc()
    if text in c:
        return c[text]
    zh = ""
    try:
        r = S.get("https://translate.googleapis.com/translate_a/single",
                  params={"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": text},
                  timeout=(3, 6), headers=_FH)
        if r.status_code == 200:
            j = r.json()
            zh = "".join(x[0] for x in j[0] if x and x[0])
    except Exception:
        zh = ""
    if not zh:
        try:
            r = S.get("https://api.mymemory.translated.net/get",
                      params={"q": text[:480], "langpair": "en|zh-CN"}, timeout=(4, 10), headers=_FH)
            if r.status_code == 200:
                zh = (r.json().get("responseData") or {}).get("translatedText") or ""
                zh = re.sub(r"\s+", " ", zh).strip()
        except Exception:
            zh = ""
    if zh:
        c[text] = zh
    return zh


def foreign_items(since_ts):
    """外盘新闻转成 (ts, 文本) 供 build_clusters 复用；文本前缀【外盘·源】便于识别与免推微信。"""
    out = []
    for x in fetch_foreign(30):
        if x["ts"] < since_ts:
            continue
        zh = x.get("zh") or translate(x["tt"])
        x["zh"] = zh
        if zh:
            out.append((x["ts"], "【外盘·%s】%s" % (x["src"], zh)))
    _tr_save()
    return out



CN = timezone(timedelta(hours=8))


def now_cn():
    return datetime.now(CN)


def build_json(out="data/newsmap.json"):
    now = now_cn()
    today = now.strftime("%Y-%m-%d")
    t0 = int(datetime.strptime(today + " 07:00", "%Y-%m-%d %H:%M").replace(tzinfo=CN).timestamp())
    items = fetch_cls(t0)
    _fi = foreign_items(t0)
    merged, unmatched, dropped = build_clusters(items + _fi)
    mv, zt = market_ctx()
    _tm = theme_map()
    _allc = []
    for g, m in merged.items():
        m["ths"] = list(dict.fromkeys(RULES[i]["th"] for i in m["rules"]))
        for th in m["ths"]:
            for c, n in _tm.get(th, []):
                if c not in _allc:
                    _allc.append(c)
    _q = quotes(_allc)

    def stk_for(ths):
        seen = []
        for th in ths:
            for c, n in _tm.get(th, []):
                if c in _q and c not in seen:
                    seen.append(c)
        return [[c, _q[c][0], _q[c][2]] for c in seen[:8]]

    rank = {"S": 0, "A": 1, "B": 2}
    order = sorted(merged.items(), key=lambda kv: (rank[kv[1]["lvl"]], kv[1]["first"]))
    out_items = []
    for g, m in order:
        rs = [RULES[i] for i in m["rules"]]
        ind = list(dict.fromkeys(sum([r["ind"] for r in rs], [])))
        dirs = {r["d"] for r in rs}
        arrow = "利多" if dirs == {1} else ("利空" if dirs == {-1} else "双向")
        out_items.append(dict(
            grp=g, lvl=m["lvl"],
            t=datetime.fromtimestamp(m["first"], CN).strftime("%H:%M"),
            t2=datetime.fromtimestamp(m["last"], CN).strftime("%H:%M"),
            n=m["n"], theme="＋".join(dict.fromkeys(RULES[i]["th"] for i in m["rules"])),
            head=re.sub(r"\s+", " ", m["txt"])[:110], txt=re.sub(r"\s+", " ", " ".join(x[1] for x in m.get("all", [])))[:600], ind=ind, arrow=arrow, stk=stk_for(m["ths"]),
                            fgn=sum(1 for _, _t in m.get("all", []) if _t.startswith("【外盘·")),
            verify=verify(ind or [m["txt"][:6]], mv, zt),
            pos=[RULES[i]["pos"] for i in m["rules"]],
            link=[RULES[i]["link"] for i in m["rules"]], pushed=False))
    sig = json.dumps([out_items, len(unmatched), len(items)], ensure_ascii=False, sort_keys=True)
    old = None
    try:
        old = json.load(io.open(out, encoding="utf-8"))
    except Exception:
        old = None
    if old and old.get("sig") == sig:
        print("no change")
        return
    data = dict(date=today, updated=now.strftime("%H:%M"), total=len(items), clusters=len(merged),
                unmatched=len(unmatched), sig=sig,
                foreign=fetch_foreign(26),
                counts={k: sum(1 for m in merged.values() if m["lvl"] == k) for k in "SAB"},
                items=out_items,
                unmatched_list=["｜".join([datetime.fromtimestamp(t, CN).strftime("%H:%M"),
                                          re.sub(r"\s+", " ", x)[:90]]) for t, x in unmatched[:20]])
    io.open(out, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=1))
    print("ok", today, len(out_items), len(unmatched))


if __name__ == "__main__":
    build_json()
