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

## 二、本技能未覆盖（需 NeoData MCP，已连接）

这些是 WindAdapter 原版字典里有、但腾讯免费接口拿不到、需走 NeoData 的因子：

| WindAdapter 因子 | Wind 指标 | NeoData 工具 | 说明 |
|---|---|---|---|
| ROE | roe_avg | `financial_indicators` | 净资产收益率(平均) |
| GrossProfit | grossmargin | `financial_indicators` / `income_statement` | 毛利率 |
| EquityGrowth_YoY | yoy_equity | `financial_indicators` | 净资产同比增长率 |
| ProfitGrowth_Qr_YoY | qfa_yoyprofit | `income_statement` | 单季净利同比增长率 |
| EP | deductedprofit_ttm | `income_statement` | 扣非净利润(TTM) |
| SP | gr_ttm | `income_statement` | 营业总收入(TTM) |
| EPS_YOY | wgsd_yoyeps_basic | `financial_indicators` | 基本每股收益同比 |
| PE_LYR | pe_lyr | `valuation` | 市盈率(LYR) |
| SW_C1/C2 | indexcode_sw | `business_segments` / `industry_indicators` | 申万行业代码 |
| INDUSTRY_WEIGHT | wset | `index_industry_alloc` / `index_stocks` | 指数行业权重 |
| 资金流 | 主力净流入 | `fund_flow` | 主力/超大单/大单净流入 |
| 成分股 | IndexConstituent | `index_stocks` | 指数成分股及权重 |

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
