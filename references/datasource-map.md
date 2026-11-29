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

### 决策先锋 GS / 紫柱复刻（scripts/decision_indicators.py）

- **紫柱（机构活跃度）**：活跃度 = RSI(3) − WR(3)（同花顺指标平台「机构123」口径）。
  校准阈值（2025-2026 六只样本 1902 个交易日分布）：紫柱 >0（约 48%）/ 强势线 ≥30（约 33%）/ 大牛线 ≥68（约 12%）。
- **GS 趋势信号**：G = 收盘>MA20 且 MA20 上升；S = 收盘<MA20 且 MA20 下降。
  回测（东财前复权，5 日持有）：G 后超额 +0.59%、S 后 −0.79%，G−S 差 +1.37%。
  备选三指标投票（C>MA10、K≥D、MACD>0）回测 G−S 差仅 −0.14%，无区分度，仅供状态描述。
- **数据源**：优先腾讯 fqkline，失败自动切东方财富 push2his（前复权、区间更长，约 461 行/两年）。
- 分票结论：成长股（长电/华工/宁德）GS 有效，蓝筹（茅台/平安）偏弱；均为**民间复刻**，非官方内核。

## 三、逆向结论摘要（供参考）

**WindAdapter（iLampard，35★，MIT，v0.4.0）**
- 定位：WindPy 的因子字典封装层，把「因子名 → wsd/wss/wsi/wsq 调用 + 参数字典」预先定义在 `data_dict.csv`，用户只需 `factor_load(起止, 'PB')` 即可批量取数
- 依赖：`WindPy`（必须装 Wind 终端）、`xutils`（日历/周期）、`toolz`、`argcheck`、`logbook`、`decouple`
- 代码年代：Python 2.7/3.5/3.6 时代，含 `params.iteritems()`、`ret.append()` 等已被 pandas 移除的 API
- **结论：本机无 Wind 终端、无 WindPy，不能直接运行；架构（因子字典+统一入口+双格式输出）值得迁移**

**pdwind（fuchen，0★，MIT，v0.0.7）**
- 定位：WindPy 的薄 pandas 封装，把 `w.wsd/w.wss/w.wsi/w.wst/w.wset/tdays` 返回的 `ret.Data/ret.Times/ret.Codes/ret.Fields` 结构整理成 MultiIndex DataFrame
- 同样硬依赖 `WindPy`，无 Wind 终端无法运行
- **结论：接口设计（wsd 序列化 + wss 截面化 + 异常转 WindError）值得借鉴，已吸收进本技能的 factor_load 统一入口**

## 四、口径对齐注意事项

1. 腾讯 `fqkline` 返回行序是 `[date, open, close, high, low, volume]`，与常见 OHLC 顺序不同，本脚本已正确映射。
2. 腾讯市值单位原生为亿元、成交额原生为万元（脚本已 ÷1e4 转亿）。
3. 腾讯实时快照的 PE/PB 为 TTM/最新口径，与 Wind 的 `pe_lyr`(LYR 口径) 不同，混用会出错。
4. 历史 K 线复权：默认 `qfq`（前复权），做跨期收益计算时需统一复权口径。
5. 腾讯数据为「免费参考源」，权威数据请用 NeoData/东方财富 MCP 交叉核验，尤其是财务类因子。
