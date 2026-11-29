---
name: qianliyan-factor-loader
display_name: 千离眼因子数据加载器
description: 千离眼因子数据加载器。当用户要求「加载因子」「读取行情因子」「批量取数」「拉全市场快照」「读历史K线因子」，或需要按统一因子名（close/open/high/low/return/stdq换手率/vol_ratio量比/amount成交额/pe_ttm/pb/mv市值/振幅/历史OHLCV）对一批A股批量取数、输出MultiIndex或PivotTable格式的pandas DataFrame时使用。底层用腾讯免费行情接口，无需Wind终端或账号。架构借鉴GitHub开源项目WindAdapter(iLampard,35★,MIT)与pdwind(fuchen,MIT)的「因子字典驱动+统一入口+双格式输出」，数据源从WindPy替换为腾讯公开行情。This skill loads A-share factor data in batch via a factor-dict-driven unified interface, returning MultiIndex/PivotTable pandas DataFrames, using free Tencent quote APIs instead of WindPy.
agent_created: true
---

# 千离眼因子数据加载器

## 概述

本技能是 A 股「因子数据加载器」，把 GitHub 开源项目 **WindAdapter**（iLampard，35★，MIT）与 **pdwind**（fuchen，MIT）的核心架构逆向落地为可独立运行的技能：

- **因子字典驱动**：因子名 → 底层字段映射，用户/Agent 无需记腾讯或 Wind 的字段代码
- **统一入口**：`factor_load` / `get_live` / `get_kline` / `get_universe` / `factor_help`
- **双格式输出**：MultiIndex（`index=[date, secID]`）或 PivotTable（`index=date, col=secID`）

与原版的区别（逆向结论）：原版底层调用 WindPy（`w.wsd/w.wss/w.wsi/w.wsq`），**必须装 Wind 终端并付费登录**，本机无此条件；本版把数据源替换为**腾讯公开行情 HTTP 接口**（免费、无需账号），并把原版依赖的 `xutils/toolz/argcheck/logbook/decouple` 全部去掉，仅保留 `pandas + numpy + 标准库`，Python 3.11 可直接运行。

## 何时使用

- 用户要求「加载某因子」「批量取数」「拉全市场快照」「读历史 K 线因子」
- 需要给一批 A 股统一取「收盘价/涨跌幅/换手率/量比/成交额/PE/PB/市值/振幅」等因子
- 需要按 MultiIndex 或 PivotTable 格式输出，供后续打分、回测、选股使用
- 需要全市场 A 股代码列表或某几只票的实时/历史数据

## 数据覆盖范围（重要边界）

本技能基于腾讯免费行情，**覆盖「价量 + 估值 + 实时」类因子**：

| 类别 | 因子 | 数据源 |
|---|---|---|
| 行情 | close / open / high / low / return / amount / amplitude | 腾讯实时快照 |
| 流动性 | stdq(换手率) / vol_ratio(量比) | 腾讯实时快照 |
| 估值 | pe_ttm / pb | 腾讯实时快照 |
| 规模 | mv(总市值) / circ_mv(流通市值) | 腾讯实时快照 |
| 历史 | open_his / high_his / low_his / close_his / volume_his / ohlcv_day | 腾讯历史日 K |

### 财务 / 行业 / 资金流通道（NeoData MCP，已补全）

腾讯免费接口给不了的因子，走已连接的 **NeoData MCP**，由 `scripts/neo_loader.py` 的解析函数统一整理成和价量因子一致的 DataFrame。取数流程：Agent 调用 MCP 工具拿 result → 传给 `neo_loader` 解析函数。

| 类别 | 因子 | NeoData 工具 | 解析函数 |
|---|---|---|---|
| 财务 | roe / roe_avg / roic / gross_margin / net_margin / eps / revenue_yoy / net_profit_yoy / net_profit_ex_yoy / debt_ratio / current_ratio / bps / ocfps / np_cash_content / rev_3y_cagr / np_3y_cagr | `financial_indicators` | `parse_financial_indicators` |
| 估值历史 | PE(TTM/LYR) / PB 时序 + 分位 | `valuation` | `parse_valuation_series(raw, field)` / `parse_valuation_snapshot(raw)` |
| 资金流 | 主力净流入 / 超大单 / 大单 | `fund_flow` | `parse_fund_flow(raw, field)` |
| 明盘代理 | 主动主力流入/流出（≈同花顺明盘） | `fund_flow` | `parse_ming_pan(raw)` |
| 暗盘代理 | 大宗交易：机构专用席位/折溢价（≈同花顺暗盘） | `block_trade` | `parse_block_trade(raw)` 明细 / `parse_block_trade(raw,'summary')` 概览 |
| 行业 | 指数成分股及权重 / 申万行业分布 | `index_stocks` / `index_industry_alloc` | `parse_index_stocks` / `parse_index_industry_alloc` |
| 日历 | 交易日历 | `trade_calendar` | `parse_trade_calendar` |

> **明盘/暗盘口径说明**：同花顺决策先锋的「明盘/暗盘」是自研资金拆分口径，公开数据无原版。本技能用「主动主力资金」代理明盘、「大宗交易（机构协议转让）」代理暗盘，**口径不完全等同，报告中须标注为代理**。`proxy_help()` 可查看对照表。

### 决策先锋专有指标复刻（GS / 紫柱，民间复刻，已回测校准）

决策先锋的「GS 信号」「机构活跃度紫柱」同花顺无公开算法。本技能用 `scripts/decision_indicators.py`（依赖 `scripts/mytt_lite.py`，后者精简自 MyTT, MIT）基于腾讯/东财日 K 复刻：

| 指标 | 复刻口径 | 函数 |
|---|---|---|
| 机构活跃度紫柱 | 活跃度 = RSI(3) − WR(3)；紫柱>0 / 强势线≥30 / 大牛线≥68 | `purple_bar(code, start, end)` |
| GS 趋势信号 | G=收盘>MA20 且 MA20 上升；S=收盘<MA20 且 MA20 下降 | `gs_signal(code, start, end)` |
| 最新状态摘要 | 一次返回当日紫柱+GS 状态，供打分直接消费 | `latest_state(code)` |

**回测校准结论**（2025-01~2026-11，6 只样本，5 日持有，东财前复权）：

- 紫柱三档占比 **48% / 33.5% / 12%**，逐级递减，与「活跃→强势→大牛」语义匹配。
- GS 趋势法：G 后 5 日超额 **+0.59%**、S 后 **−0.79%**，G−S 差 **+1.37%**，有区分度；**但成长股（长电/华工/宁德）有效，蓝筹（茅台/平安）失效**，须按标的类型使用。
- 备选 `gs_signal(..., mode='vote')`（三指标投票）回测 G−S 差仅 −0.14%，**无区分度，仅供状态描述，勿当买卖信号**。

⚠️ 以上均为**民间复刻，非官方内核**，参数可能与付费版有差异，决策先锋报告中须标注「复刻口径」。

## 快速上手

```python
import sys
sys.path.insert(0, r"C:\Users\50592\.workbuddy\skills\qianliyan-factor-loader\scripts")
import factor_loader as fl
import neo_loader as nl

# 1. 查看可用因子
fl.factor_help()
nl.fin_help()   # 财务因子清单

# 2. 实时快照（单只或多只）
fl.get_live(['600584.SH', '000988.SZ'])   # DataFrame, index=code

# 3. 历史 K 线因子（MultiIndex 或 PivotTable）
fl.factor_load('2026-11-20', '2026-11-27', 'close_his', ['600584.SH', '000988.SZ'], output_format='multi')

# 4. 全市场股票池
fl.get_universe('ashare')   # 返回 5000+ 只 A 股代码 list

# 5. 财务 / 估值 / 资金流（NeoData MCP，Agent 先调 MCP 拿 result 再解析）
# fin_result = <mcp__neodata__financial_indicators 的 result>
# nl.parse_financial_indicators(fin_result, 'roe', 'pivot')        # 单因子 pivot
# val_result = <mcp__neodata__valuation 的 result>
# nl.parse_valuation_series(val_result, 'pe_ttm')                   # PE(TTM) 时序 pivot
# nl.parse_valuation_snapshot(val_result)                           # 实时 PE/PB 快照
# ff_result = <mcp__neodata__fund_flow 的 result>
# nl.parse_fund_flow(ff_result, 'main_net_inflow')                  # 主力净流入 pivot
# nl.parse_ming_pan(ff_result)                                      # 明盘代理=主动主力资金
# bt_result = <mcp__neodata__block_trade 的 result>
# nl.parse_block_trade(bt_result)                                   # 暗盘代理=大宗交易明细
# nl.parse_block_trade(bt_result, 'summary')                        # 暗盘代理=60日概览

# 6. 决策先锋专有指标（GS / 紫柱，民间复刻，已回测校准）
import decision_indicators as di
# di.purple_bar('600584.SH', '2025-01-01', '2026-11-28')            # 紫柱/强势/大牛
# di.gs_signal('600584.SH', '2025-01-01', '2026-11-28')             # GS 趋势信号
# di.latest_state('600584.SH')                                      # 最新状态摘要 dict
```

## 统一因子接口

### `factor_load(start, end, factor_name, sec_id, output_format='multi', **kwargs)`
- `factor_name`：见 `factor_help()`，不区分大小写
- `output_format`：`'multi'` → MultiIndex（`[date, secID]`）；`'pivot'` → PivotTable（行=date，列=secID）
- 实时类因子（snapshot）无历史序列，返回单个日期截面

### `get_live(sec_id, block_size=50)`
- `sec_id`：股票代码 list，或 `'ashare'`（全市场）。内部按 50 只一批调腾讯接口，避免超长 URL
- 返回 DataFrame：`index=code`，列含 name/close/open/high/low/pct_chg/turnover/vol_ratio/amount/pe_ttm/pb/mv/circ_mv/amplitude

### `get_kline(sec_id, start, end, field='close', adjust='qfq', output_format='pivot')`
- `field`：`close/open/high/low/volume/ohlcv`
- `adjust`：`qfq`（前复权）/ `hfq`（后复权）/ 空（不复权）

### `get_universe(sec_id='ashare')`
- `'ashare'`/`'fulla'`/`'全a'` → 全市场 A 股代码 list（新浪 hs_a 接口，含沪深+北交所，约 5200 只）

## 与「千离眼决策先锋股池筛选器」的衔接

决策先锋技能打分需要的基础因子（收盘、涨跌幅、换手、量比、市值、PE/PB）可直接用本技能批量取；
财务/资金流/板块因子仍走 NeoData MCP。两技能配合：**本技能管「价量估值快取」，决策先锋管「五维打分分级」**。

## 硬约束

- 数据源为腾讯免费接口，**仅供研究参考，非权威金融数据源**；关键决策数据建议用 NeoData/东方财富 MCP 交叉核验
- 实时快照单位：`amount` 为亿元、`mv`/`circ_mv` 为亿元、`turnover`/`pct_chg`/`amplitude` 为百分比
- 历史 K 线成交量单位为「手」
- 输出含具体买卖/仓位建议时，必须附免责声明

## 免责声明

本技能输出的行情数据来自腾讯公开接口，仅供参考，不构成投资建议。数据可能存在延迟、缺失或误差，市场有风险，投资需谨慎。

## Resources

- `scripts/factor_loader.py`：核心加载脚本（因子字典 + 统一接口 + 腾讯数据源）
- `scripts/neo_loader.py`：NeoData 补全脚本（财务/估值/资金流/行业/日历的 MCP 结果解析函数）
- `scripts/decision_indicators.py`：决策先锋专有指标复刻（GS 趋势信号 / 机构活跃度紫柱，已回测校准）
- `scripts/mytt_lite.py`：麦语言函数子集（精简自 MyTT, MIT），供 decision_indicators 使用
- `references/datasource-map.md`：Wind 指标 ↔ 腾讯字段 ↔ NeoData/东方财富 MCP 的完整映射表
