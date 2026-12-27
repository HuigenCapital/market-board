# 金融动态看板

零依赖静态看板（GitHub Pages）。行情为浏览器直连公开行情接口，新闻/兜底快照由 GitHub Actions 定时生成。
**运行时不消耗任何 token**，数据接口均免费无 key。

## 部署步骤（一次性）

1. GitHub 新建 **public** 仓库，例如 `market-board`
2. 把本目录全部文件上传到仓库根目录（保留 `.github/`、`data/`、`scripts/` 目录结构）
3. 仓库 **Settings → Actions → General → Workflow permissions** → 选 **Read and write permissions** → Save
4. 仓库 **Settings → Pages** → Source 选 **GitHub Actions**（不要选 Deploy from a branch）→ 由 `.github/workflows/pages.yml` 部署
   - 自定义 pages.yml 的意义：legacy 的 pages-build-deployment 碰到相邻提交会互相 cancel（数据 1 分钟一提交时几乎排不上，站点内容会滞后几分钟）；改用 concurrency 排队后串行部署，稳定 ≤ 1-2 分钟
   - 注意：**用 GITHUB_TOKEN 推的 commit 不会自动触发其它 workflow**（只有 workflow_dispatch / repository_dispatch 例外），所以各数据 workflow 在 push 成功后都会 dispatch 一次 `pages.yml`（见 `PAGES_WF_ID` 环境变量，若重建了 pages.yml 要改成新 id）
5. 等 1-2 分钟，访问 `https://<你的用户名>.github.io/market-board/`
6. 打开页面 → 点右上 `🔔 开启通知` → 允许浏览器通知（建议 Chrome / Edge）

Actions 会自动跑三个 workflow：
- `update.yml`：北京时间 08:00-23:59 约 **1 分钟**一档（cron 只是“接力棒”，作业内部自循环 ≈5.5 小时、每轮 60s，不依赖 cron 是否漏触发），凌晨（00:00-07:59）作业自循环 1 小时；内容无实质变化时不写盘（不产生空提交）。产出 `slow.json` 涨停池/资金/异动 + `news.json` + `ztyy.json` + `alert.json`（异动提醒，由 `scripts/build_alert.py` 顺带跑）。
- `update-daily.yml`：北京时间 16:30 与 19:30（`tck.json` 题材库 + `lhb.json` 龙虎榜快照）。
- `update-calendar.yml`：北京时间每天 07:00（`calendar.json` 投资日历，覆盖当月 + 未来两个月）。
- `update-review.yml`：北京时间 15:45 与 16:15（`review_YYYYMMDD.json` 收盘复盘，需 `pip install cnlunar`）。

## 页面模块

| 模块 | 数据源 | 刷新 | 说明 |
|---|---|---|---|
| 大盘 6 指数 + 成交额 | 腾讯 qt.gtimg.cn（CORS `*`） | 3s | 上证/深成/创业板/科创50/中证500/北证50 |
| 涨跌家数 | 东财 push2delay ulist（失败回退 `slow.json`） | 15s | 沪深全市场 |
| 涨停/跌停/炸板/封板率 | 东财 push2ex 涨停池（Actions 生成） | 60s（slow.json） | 非交易日自动取最近交易日 |
| 行业/概念主力资金双榜 | 东财 push2delay clist（po=1+po=0 合并，失败回退新浪/快照） | 30s | Top10 流入 / Top10 流出 |
| 自选监控 | 腾讯 qt.gtimg.cn（与指数同一请求） | 3s | 点「编辑」填代码；涨跌超阈值弹窗 |
| 盘中异动 | 东财 push2ex getAllStockChanges | 15s | 涨停/跌停/火箭发射/高台跳水/大笔买卖等 |
| 新闻流 | 财联社电报（Actions 抓取 → `data/news.json`） | 60s | 保留 48h 内最多 300 条，红色圆点=重要；数据文件 08:00-24:00 约 1 分钟一档 |
| 题材库 `tck.html` | 复盘网聚合（Actions 日更 → `data/tck.json`） | 日更 | 256 个题材按涨停数排序；预载 Top60 题材个股+人气值+细分理由 |
| 涨停原因 `ztyy.html` | 复盘网聚合（Actions 5 分钟 → `data/ztyy.json`） | 2-10min | 按板块分组，每只带连板/时间/封单/净额/换手/原因长文本，可搜索 |
| 龙虎榜 `lhb.html` | 东财 datacenter（浏览器直连，CORS `*`）+ `data/lhb.json` 兜底 | 实时 | 全市场净买额排序、上榜原因、点击行展开买卖席位前 5；**按股票合并去重**（接口是一条原因一行，同一只股票会重复出现；主记录取单日榜，其他原因收在卡片内小行） |
| 投资日历 `calendar.html` | `data/calendar.json`（Actions 每日 07:00 生成：东财财经日历 `RPT_CPH_FECALENDAR` + 业绩预约披露 `RPT_PUBLIC_BS_APPOIN` + 统计局发布日程 + 交割日规则） | 日更 | 月历视图；含股指期货/期权交割日（每月第三个周五）、ETF期权到期日（每月第四个周三）、中国/美国宏观数据、政策会议（政治局/国常会/FOMC）、公司业绩预约披露（法定截止日）、新股申购；支持分类开关、点击日期看详情，自选股业绩日标 ★（读 index 的自选配置） |
| 收盘复盘 `review.html` | `data/review_YYYYMMDD.json`（Actions 15:45/16:15 生成：腾讯指数日K + 东财涨停池/资金 + 新浪期货基差/跨资产 + cnlunar 黄历） | 日更 | 无 LLM，纯规则：指数/涨跌家数/涨停跌停炸板封板率/连板梯队、上证+中证500 技术面（MA/MACD/KDJ/RSI/量比/20·60日高低/缺口/支撑压力/中枢估算）、IM·IC 基差与环比、跨资产 6 组、行业+概念资金 Top5、黄历（今·明）；可回看历史日期 |
| 期货多级别 `fut_tf.html` | 新浪期货 JSONP（浏览器直连，零 key 零 token）：`getFewMinLine`（1/5/15/30/60分）+ `getDailyKLine`（日线，周/月前端聚合） | 盘中 20s（按级别 TTL） | 选品种出 6 个面板（默认 1/5/15/30/60分+日，每面板可下拉切周/月），K线+MA5/10/20/60（可开关）+支撑/压力虚线，每级别给 趋势/动能/支撑/压力 四行判定与五档结论（强多~强空）、顶部多级别共振汇总；滚轮缩放/拖动平移/双击复位/⤢放大；全浏览器端计算，无 LLM 调用 |
| 通知中心 `notify.html` | 两个隐藏 iframe 跑 index.html + fut_live.html，复用各自扫描逻辑 | 心跳 10s / 日志 3s | 一个标签页同时收股票+期货系统通知：单一总开关+分市场勾选；`mb_hub` 心跳让其它页不再重复弹；`mb_log` 滚动记录最近 40 条；⚠️ 必须保持本页开着（浏览器限制），隐藏久了 Chrome 会限频到 ~1 分钟 |

## 通知规则

- 顶部 `🔔` 按钮是总开关：已授权后点一下 = 关（变 `🔕 通知已关`），再点一下 = 开，不需刷新。
- 异动类型勾选框同时控制「弹窗」和「盘中异动列表显示」（全不选 = 不弹也不显示）；指数/板块/自选提醒不受类型勾选影响，但受总开关控制。
- 总开关关闭后，页面内 toast 也不弹（列表照常刷）。
- 浏览器弹窗依赖 **Notification API**：只在页面打开（含后台标签页）时能弹，页面关闭后不会推。
- 默认弹：涨停、跌停、火箭发射、高台跳水、加速下跌；幅度阈值（默认 3%）在 ⚙ 设置里改。
- 指数异动：上证/创业板 3 分钟变动 ≥0.6% 弹。
- 板块异动：新进入资金流入前 6 且涨幅 ≥1.5% 弹。
- 自选异动：|涨跌| ≥ 阈值（默认 7%）弹，每只每天一次。
- 去重记录存 localStorage（`mb_seen`），刷新页面不会重复弹旧异动。

## 本地调试

```bash
cd market-board
python -m http.server 8000
# 打开 http://localhost:8000/
```

`python scripts/build_data.py` 生成本地 `data/*.json`（纯标准库，无需 pip install）。
投资日历单独生成：`python scripts/build_calendar.py`（产出 `data/calendar.json`）。
收盘复盘生成：`python scripts/build_review.py [YYYYMMDD]`（产出 `data/review_YYYYMMDD.json` + `review_index.json` + `review_latest.json`）。

## 数据源容错

- 东财 `push2delay` 有间歇性 WAF（连续请求会断），前端失败时自动降级到 `data/slow.json`（显示"快照"）。
- Actions 里东财失败会自动切换新浪备胎（行情 `hs_a` 分页 + `bkzj` 板块资金）。
- 新浪接口无 CORS 头，只能由 Actions 侧抓取。

## 投资日历宏观值回填（2026-12-23 补）

- `hydrate_macro()`：东财值表回填公布值 `a` / 前值 `p`。海外用 `RPT_ECONOMICVALUE_<国别>`，中国用 `RPT_ECONOMY_*` 分表。
  - 日历指标名与值表指标名常不一致（如「美国:年化实际GDP:终值」vs 值表「美国:GDP:2017价:季调:环比」），季度指标期间写法也不同（`2026年09月` vs `2026第3季度`）→ 由 `OVERSEA_ALIAS` + `_quarter_variants()` 做别名/季度归一。
- `hydrate_from_cls()`：东财美国值表只有 24 个指标（CPI/PPI/ISM/非农/失业率/耐用品/零售/GDP…），**没有 PCE 系列、也不给预期值** → 用财联社电报回填（只填 a 为空、名含 PCE、带 tm、近 4 天的条目，窗口 [tm-2min, tm+25min]），同时补出预期 `f` 与前值 `p`。
  - 正则口径：`核心PCE?/PCE(?:价格指数|物价指数)?(同比|环比)+(上涨|增长|下降|回落|持平)+数值`；预期/前值 认「预期|预估|前值(为)」；持平=0。
  - 局限：只能补近几天（财联社倒页有上限）、只能补财联社确实发了数字的指标（如「符合市场预期」这种无数值句补不到 f）。
- 构建时点的注意：Actions 是每天 07:00 跑，所以美国晚 21:30 的数据要到**次日 07:00 那次构建**才会被回填；盘后想立刻看到需手动跑一次 build_calendar。


## 异动提醒页（alert.html）— v2 口径对齐开盘啦（2026-12-22）

- 数据：`data/alert.json`（前端）+ `data/alert_pool.json`（持久池：名单 / 日线缓存 / 事件记录，跨日滚动）
- 脚本：`scripts/build_alert.py`（纯标准库；每轮最多补 15 只日线，腾讯前复权优先、新浪兜底；盘中只拼实时价不补日线）
- 口径：
  - 涨幅偏离值 =（现价 / 窗口内最低收盘 - 1）-（基准指数同期涨幅），窗口 N 日 = N+1 根收盘（含今日）
  - 基准指数：沪主板→上证指数 / 科创板→科创50 / 深主板→深证综指 / 创业板→创业板综 / 北交所→北证50
  - 阈值：10 日 100%、30 日 200%（跌幅方向 10 日 -50%、30 日 -70%）
  - 偏离值空间 =（1+阈值+指数涨幅）/（1+偏离值+指数涨幅）- 1；触发价 = 现价 ×（1+空间）
  - 监管期 = 严重异动次一交易日起 10 个交易日（停牌核查的从复牌日起算；节假日未顺延，页面标「推算」）
- 页面：标签页（严重异动 / 热门股偏离值 / 重点监控）；严重异动含「明日涨幅至涨停可触发」「今日触发」「近期严重异动」三块
- 池子：种子 + 近 45 天事件股 + 涨幅榜 Top60 + 当日涨停池；上限 110 只，按热度/事件/最近出现淘汰
