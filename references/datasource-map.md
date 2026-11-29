# 数据源映射表

本文档记录「Wind 指标 / WindAdapter 因子」与「腾讯免费接口 / NeoData MCP / 东方财富 MCP」的完整映射关系，用于在替换数据源时对齐口径。

## 一、本技能已覆盖（腾讯免费接口）

| WindAdapter 因子 | Wind 指标 | 腾讯快照字段(f[i]) | 说明 | 单位 |
|---|---|---|---|---|
| close | close | f[3] | 最新价/收盘价 | 元 |
| open | open | f[5] | 开盘价 | 元 |
| high | high | f[33] | 最高价 | 元 |
| low | low | f[34] | 最低价 | 元 |
| return | pct_chg | f[32] | 涨跌幅 | % |
| stdq | turnover | f[38] | 换手率 | % |
| vol_ratio | vol_ratio | f[49] | 量比 | 倍 |
| amount | amount | f[37] | 成交额(÷1e4) | 亿元 |
| pe_ttm | pe_ttm | f[39] | 市盈率(TTM) | 倍 |
| pb | pb | f[46] | 市净率 | 倍 |
| mv | mkt_cap | f[45] | 总市值 | 亿元 |
| circ_mv | float_mkt_cap | f[44] | 流通市值 | 亿元 |
| amplitude | amplitude | f[43] | 振幅 | % |
| OHLCV_DAY | open,high,low,close,volume | 历史日K接口 | 腾讯 fqkline | 手 |

### 腾讯历史日K接口

```
https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=<code>,day,<start>,<end>,320,<qfq|hfq>
返回 data[code].qfqday = [[date, open, close, high, low, volume], ...]
注意：行内顺序是 open, close, high, low, volume（不是 OHLC！）
```

### 全市场股票池（新浪 hs_a 接口）

```
http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData
    ?page=N&num=100&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=init
返回 JSON 数组，symbol 形如 sh600584 / sz000001 / bj920000
```

## 二、NeoData MCP 通道（已补全，由 scripts/neo_loader.py 解析）

这些是 WindAdapter 原版字典里有、但腾讯免费接口拿不到、需走 NeoData 的因子。**已补全**，Agent 调用 MCP 拿 result 后传给 `neo_loader` 解析函数即可。

| WindAdapter 因子 | Wind 指标 | NeoData 工具 | neo_loader 解析函数 | NeoData 实测字段 |
|---|---|---|---|---|
| ROE | roe_avg | `financial_indicators` | `parse_financial_indicators(raw,'roe')` | `roe_weighted`(加权)/`roe_average`(平均) |
| GrossProfit | grossmargin | `financial_indicators` | `parse_financial_indicators(raw,'gross_margin')` | `gross_profit_margin` |
| ProfitGrowth_Qr_YoY | qfa_yoyprofit | `financial_indicators` | `parse_financial_indicators(raw,'net_profit_yoy')` | `parent_net_profit_yoy` |
| EquityGrowth_YoY | yoy_equity | `financial_indicators` | 字段 `bps`(每股净资产) | `net_assets_per_share` |
| EP | deductedprofit_ttm | `financial_indicators` | 字段 `net_profit_ex_yoy`(扣非同比) | `parent_net_profit_ex_yoy` |
| EPS_YOY | wgsd_yoyeps_basic | `financial_indicators` | 字段 `eps` | `basic_eps` |
| 净利率/流动比/资产负债 | — | `financial_indicators` | `net_margin`/`current_ratio`/`debt_ratio` | `net_profit_margin`/`current_ratio`/`debt_to_assets_ratio` |
| PE_LYR / PE_TTM / PB | pe_lyr/pe_ttm/pb | `valuation` | `parse_valuation_series(raw, field)` | `pe_ttm`(滚动PE)/`pe_lyr`(静态PE)/`pb_lf`(PB-LF)/`pe_ttm_deducted`(扣非PE)/`peg`/`ps_ttm`/`pcf_ttm`/`dividend_yield_ttm`/`pe_percentile_5y`/`pb_percentile_5y` |
| 主力资金流 | 主力净流入 | `fund_flow` | `parse_fund_flow(raw, field)` | `main_net_inflow`/`super_large_net_inflow`/`large_net_inflow`/`retail_net_inflow`/`main_net_inflow_5d`/`net_buy_5d` |
| 明盘（代理） | 主动成交资金 | `fund_flow` | `parse_ming_pan(raw)` | `active_main_inflow`/`active_main_outflow`（净额=流入-流出） |
| 暗盘（代理） | 非竞价/机构协议转让 | `block_trade` | `parse_block_trade(raw)` | `detail_list[].buy_sales_department`/`sell_sales_department`/`turnover_value`/`close_discount_rate`；概览 `block_trade_cnt60d`/`block_trade_value60d`/`avg_discount_rate60d` |
| 指数成分股 | IndexConstituent | `index_stocks` | `parse_index_stocks` | `stock_code`/`weight`/`weight_rank` |
| INDUSTRY_WEIGHT | wset | `index_industry_alloc` | `parse_index_industry_alloc` | 申万一~三级行业 + 市值/权重占比 |
| 交易日历 | tdays | `trade_calendar` | `parse_trade_calendar` | `trading_date`/`market_state` |
| 融资融券 | mrg_long_bal / mrg_buy_amt | `margin` | `parse_margin(raw[, field])` | `finance_value`/`finance_buy_value`/`finance_refund_value`/`security_volume`/`security_value`/`net_finance_buy`/`diff_margin_trading`/`fina_in_total_ratio`/`secu_in_total_ratio` |
| 龙虎榜 | `w.wset("blocktrade")` 等 | `top_traders` | `parse_top_traders(raw)` / `(raw,'branch')` | 榜单 `reason`/`total_buy`/`total_sell`/`net_buy`/`pct_change`/`turnover_rate`；席位 `branch_name`/`buy_amt`/`sell_amt`/`rank_type`/`hot_money_tags`/`m3_success_rate` |
| 股东结构 | `w.wss("top10holders")` | `shareholder` | `parse_shareholder(raw, 'top10'\|'float10'\|'equity'\|'inst'\|'exec')` | `shareholder_name`/`shares_held`/`pct_of_shares`/`shareholder_count`/`avg_holding_per_sh`/`top10_holder_pct`/`total_hold_sum`/`sh_type` |
| 分红送转 | `w.wss("dividend")` | `dividend` | `parse_dividend(raw,'detail'\|'summary')` | 明细 `dividend_plan`/`cash_dividend_rmb_per10`/`ex_dividend_date`；汇总 `cumulative_cash_dividend`/`cumulative_capital_raised`/`cash_dividend_to_capital_ratio`/`sector_rank_by_cash_capital_ratio` |
| 中国宏观 | EDB 指标 | `macro_cn` | `parse_macro_cn(raw[, indicator])` | `indicator_name`/`info_source`/`publish_date`/`end_date`/`value`/`unit` |
| 全球宏观 | EDB 指标 | `macro_global` | `parse_macro_global(raw[, indicator])` | 同上（美国 CPI/PCE/PMI/失业率/GDP、欧元 CPI、美元汇率） |

> 说明：财务因子 `roe` 等返回的是「报告期截面」而非逐日序列（财报季度披露），与腾讯价量因子的「日频」口径不同，混用时需注意日期对齐（对齐到 `end_date`/`fiscal_period`）。

### 财务指标字段实测（2025-FY，供参考）

- 华工科技 000988.SZ：roe_weighted 13.97、gross_margin 21.22、eps 1.47、net_profit_yoy 20.48
- 长电科技 600584.SH：roe_weighted 5.56、gross_margin 14.15、eps 0.87、net_profit_yoy -2.75

### 估值 / 资金流实测口径（600584.SH，2026-11-29）

- **valuation 结构**：`result[0]` 顶层是实时快照（`realtime_pe_ttm`/`realtime_pb`/`pe_percentile_5y` 为 0-100 百分比），
  `result[0].history` 是逐日时序数组（`date`+各估值字段，其中 `pe_percentile_5y`/`pb_percentile_5y` 为 0-1 小数）。
  两者分位口径不同，别混用；`parse_valuation_series` 只解析 history，快照用 `parse_valuation_snapshot`。
- **fund_flow 结构**：`result[0].data` 是逐日数组，字段 `main_net_inflow`/`super_large_net_inflow`/`large_net_inflow`
  等单位均为**元**（非万/亿），与腾讯成交额（万→亿）口径不同，计算占比时需统一单位。

### 明盘 / 暗盘代理实测（同花顺专有口径 → 公开数据代理）

- **明盘 ≈ 主动成交资金**：`fund_flow` 的 `active_main_inflow`（主动主力流入）/ `active_main_outflow`（主动主力流出），
  净额 = 流入 - 流出。实测 600584.SH 2026-11-27：流入 4.176 亿、流出 4.390 亿、净额 -0.215 亿。
- **暗盘 ≈ 大宗交易**：`block_trade` 的机构协议转让。实测 600519.SH 截至 2026-11-28：近 60 日 8 笔、总额 1.49 亿、
  折价 1 笔、平均折价率 -8.76%，明细含「机构专用」买卖席位。`block_trade_volume60d`/`block_trade_value60d`
  返回的是**带单位字符串**（如 `11.24万`/`1.49亿`），`parse_block_trade` 已用 `_parse_cn_amount` 转成数值。
- **口径警告**：同花顺的明盘/暗盘是自研资金拆分，上述仅为最接近的公开代理，**不等同原版**，报告中须标注「代理」。

### 两融 / 龙虎榜 / 股东 / 分红 / 宏观 实测（2026-11-29）

**融资融券 `margin`**（600519.SH，2026-11-23~27，5 条日频）
- 结构：`result` 为扁平数组，每条一个交易日，含 `trading_day`(字符串"20261127") + 金额/量字段 + 一句 `summary_text` 人话摘要。
- 单位：`finance_value`/`security_value`/`net_finance_buy`/`diff_margin_trading`/`trading_value` 均为**元**；`security_volume` 为**股**；`fina_in_total_ratio`/`secu_in_total_ratio` 为 **%**。
- 实测值：1127 融资余额 141.17 亿、融资买入 3.72 亿、偿还 4.88 亿、净买入 −1.17 亿；融券余量 23.04 万股 / 3.39 亿元；两融差额 137.78 亿。
- 口径：两融余额合计 = 融资余额 + 融券余量金额；两融差额 = 融资余额 − 融券余量金额；`fina_in_total_ratio` 是「占**交易所**融资余额比」，不是「占流通市值比」，别当估值指标用。

**龙虎榜 `top_traders`**（600839.SH 四川长虹，2026-11-18 涨停 / 2026-10-29 跌停）
- ⚠️ **字段名反转**：`turnover_amount` = **成交量(手)**、`turnover_volume` = **成交额(元)**。
  验算 1118：105.66 万手 ≈ 1.06 亿股 × 5.68 元 ≈ 6.0 亿 ≈ `turnover_volume` 5.895 亿 ✓。
  **NeoData 自己渲染的 markdown 表把表头也标反**（写成「成交量(股)=5.89亿 / 成交额(元)=105万」），别抄它。
- `branch_details` 是 **JSON 字符串**，需 `json.loads`；键名 `rank`/`buy_amt`/`sell_amt`(字符串数字)/`rank_type`(买入/卖出营业部排行榜)/`branch_name`/`hot_money_tags`(游资标签，常为空串)/`m3_success_rate`(近3月成功率，可能为空串)/`sell_turnover_ratio`。
- 实测赚眼球席：国泰海通长宁区江苏路买入 9993 万（该席位即知名游资席位）；卖出席含「沪股通专用」「机构专用」。
- 数据稀疏：茅台这类蓝筹常年不上榜（查 600519 返回空数组），查不到不等于接口坏。

**股东结构 `shareholder`**（600519.SH，2026 Q3）
- 五大子列表：`top10_shareholder_list` / `top10_float_shareholder_list` / `shareholder_equity_list` / `leader_list` / `institutional_holding_list`，另有 `executive_share_change_list`（高管增减持）。
- 实测：茅台集团持股 6.81 亿股 / 54.5%；总股本 12.50 亿股；股东户数 27.84 万户（环比 −6.09%）；户均持股 4490.82 股；十大股东合计 67.74%；保险公司持仓 512.87 万股 / 64.55 亿元。
- `shareholder_equity_list` 是**时序**（含 `end_date`），可拉多期算户数变化趋势；`parse_shareholder(raw,'equity')` 已按 end_date 倒序。

**分红送转 `dividend`**（600519.SH，2024-01~2026-11）
- ⚠️ **一个数组里混两种结构**：分红实施记录（含 `dividend_implement_date`）与累计汇总（含 `cumulative_cash_dividend`）。直接 `pd.DataFrame(raw)` 会得到一堆 NaN 列。
- 实测：2026-11-28 预案 10 派 256 元（第 54 次）、2026-06-22 实施 10 派 280.242 元（除权除息 06-26）、「不分配不转增」也会作为一条记录返回且无 `cash_dividend_rmb_per10`。
- 汇总：累计派现 4011.45 亿元、累计募资 22.44 亿元（全为 IPO，无增发配股）、派现募资比 17873.29%（约 178.73 倍）、白酒Ⅱ行业第 1。

**宏观 `macro_cn` / `macro_global`**
- ⚠️ `names` 是**模糊匹配**，返回的是长官方名，可能完全不是你要的分项：传 `"CPI"` 实际返回 `"CPI:租赁房房租类:累计同比:月"`（房租分项）。必须先看 `indicator_name` 再用 `indicator=` 精确筛。
- ⚠️ 结果里有**完全重复行**（同一指标同一截止日出现两次），`_parse_macro` 已按 `(indicator, date)` 去重。
- 日期格式：中国宏观 `publish_date`/`end_date` 是 **14 位带时分秒**（`20261109093000`），全球是 8 位（`20261110`），预测类（如费城联储 CPI 预测）`publish_date` 为 **None**。`_norm_date` 已统一成 `YYYY-MM-DD`，None 原样保留。
- 实测：M2(初值) 2026-10 = 3,590,600 亿元；美国失业率 2026-10 = 4.1%；美国 CPI 中值(CPIM) 2026-10 = 2.7992。
- 全球可用指标是白名单（美国 GDP/PMI/CPI/PCE/美元汇率/失业率/货币供给、欧元 CPI），写「美国CPI」会被解析到 CPIM 或预测值，务必核对 `info_source`。

### 决策先锋 GS / 紫柱复刻（scripts/decision_indicators.py）

> 出处与口径已在 2026-11-29 逐条回查，完整取证见资料库
> <https://github.com/miaomiao0047/qianliyan-research-library>（编号 06/07/08/09/11/12）。

- **紫柱（机构活跃度）**：活跃度 = RSI(3) − WR(3)，出自同花顺指标平台「机构123」
  （poi.10jqka.com.cn/indexid/75220，一手源码）；紫柱的紫色来自 `STICKLINE(活跃度>0,...),COLORFF00FF`。
  **阈值来历必须分清**：原作只有 **0（紫柱）** 与 **68** 两条线；
  **30（强势线）是本项目回测校准自定的，不是同花顺给的**，对外不得称「同花顺三条线」。
  校准后的分布（2025-01~2026-11，六只样本 2724 个交易日，2026-11-29 复核）：
  >0 约 **48.6%** / ≥30 约 **33.8%** / ≥68 约 **12.4%**。
- **已否决的错误版本**：好股网 goodguchi.com 的 `RSI(2) − WR(2)/10`（WR 除以 10 导致量纲失衡、
  均值≈45、紫柱占比 83~91% 天天触发）。看到「周期 2 + 除 10」的写法直接排除。
- **另一套同名算法（别混用）**：gspt.com「AI·机构探测器 V1.3」用
  `MAX(上影线+下影线, 涨幅, 阳线高度+下影线, ...)×1.2`，阈值 1.56 / 3 / 6（生命线/强势线/大牛线）；
  掘金与 CSDN 的逆向文章讲的也是这套。与本技能的 RSI−WR 是两个不同指标，不可互换阈值。
- **GS 趋势信号**：G = 收盘>MA20 且 MA20 上升；S = 收盘<MA20 且 MA20 下降。
  回测（东财前复权、461 根/只、5 日持有）：**G +0.31% / S −0.52%，G−S = +0.82%**；
  子区间 +0.40%~+0.93%；「空档」超额 +0.21% 不低于 G 组 → **弱区分度**。
  ⚠️ 旧记录的「G−S 差 +1.37%」**已收回**——那是在腾讯**被截断的 313 根窗口**上算的，
  同段在截断样本上会虚高到 +2.82%。凡引用旧数字处以本行为准。
  备选三指标投票（`G10G+KDG+MACDG=3`，出自 70822「GS趋势策略」）回测 G−S 差仅 −0.14%，
  无区分度，仅供状态描述。
- **GS 官方只有语义没有公式**：同花顺官方产品页只给「G=趋势启动、G区间=上涨趋势良好、
  S=趋势可能结束、S区间=警惕下跌风险」与「三指标共振上涨概率 73.13%（官方历史回测）」，
  未公开任何计算式——所以任何 GS「公式」都是民间复刻。
- **数据源**：腾讯 fqkline 与东财 push2his（前复权、约 461 根/两年）互补。
  ⚠️ **腾讯单次上限约 320 根且静默截断**：请求 2025-01-01 起实际只给 2025-08-04 起，
  少 7 个月且不报错。`_load_ohlcv` 已改为「跨度 >400 自然日直接走东财，否则腾讯优先但校验首日，
  覆盖不到自动切源」，并在 `attrs` 标注 `source/actual_start/truncated`。
  做任何跨年回测前，先看 `df.attrs`，不要假设「请求多久就拿到多久」。
- 分票结论：成长股（长电/华工/宁德）GS 有效，蓝筹（茅台/平安）偏弱；均为**民间复刻**，非官方内核。

## 三、逆向结论摘要（供参考）

**WindAdapter（iLampard，35★，MIT，v0.4.0）**
- 定位：WindPy 的因子字典封装层，把「因子名 → wsd/wss/wsi/wsq 调用 + 参数字典」预先定义在 `data_dict.csv`，用户只需 `factor_load(起止, 'PB')` 即可批量取数
- 依赖：`WindPy`（必须装 Wind 终端）、`xutils`（日历/周期）、`toolz`、`argcheck`、`logbook`、`decouple`
- 代码年代：Python 2.7/3.5/3.6 时代，含 `params.iteritems()`、`ret.append()` 等已被 pandas 移除的 API
- **结论：本机无 Wind 终端、无 WindPy，不能直接运行；架构（因子字典+统一入口+双格式输出）值得迁移**

**pdwind（fuchen，0★，仓库未附 LICENSE 文件，v0.0.7）**
- 定位：WindPy 的薄 pandas 封装，把 `w.wsd/w.wss/w.wsi/w.wst/w.wset/tdays` 返回的 `ret.Data/ret.Times/ret.Codes/ret.Fields` 结构整理成 MultiIndex DataFrame
- 同样硬依赖 `WindPy`，无 Wind 终端无法运行
- **结论：接口设计（wsd 序列化 + wss 截面化 + 异常转 WindError）值得借鉴，已吸收进本技能的 factor_load 统一入口**

## 四、口径对齐注意事项

1. 腾讯 `fqkline` 返回行序是 `[date, open, close, high, low, volume]`，与常见 OHLC 顺序不同，本脚本已正确映射。
2. 腾讯市值单位原生为亿元、成交额原生为万元（脚本已 ÷1e4 转亿）。
3. 腾讯实时快照的 PE/PB 为 TTM/最新口径，与 Wind 的 `pe_lyr`(LYR 口径) 不同，混用会出错。
4. 历史 K 线复权：默认 `qfq`（前复权），做跨期收益计算时需统一复权口径。
5. 腾讯数据为「免费参考源」，权威数据请用 NeoData/东方财富 MCP 交叉核验，尤其是财务类因子。
