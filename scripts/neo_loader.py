# -*- coding: utf-8 -*-
"""
千离眼因子数据加载器 · NeoData 数据源补全模块
================================================
补全 factor_loader.py 里「腾讯免费接口给不了」的因子，数据走 NeoData MCP：
  - 财务类：ROE / 毛利率 / 净利率 / EPS / 营收同比 / 归母净利同比 / 扣非同比 / 资产负债率等
  - 行业类：指数成分股及权重 / 指数申万行业分布
  - 资金流：主力净流入
  - 估值历史：PE(TTM/LYR) / PB 时序 + 分位
  - 日历：交易日历

架构说明：NeoData 是 MCP 工具，只能由 Agent 在对话里调用（DeferExecuteTool -> mcp__neodata__*）。
本模块提供「解析函数」，把 MCP 返回的 result JSON 数组整理成与 factor_loader.py 一致的
MultiIndex / PivotTable DataFrame，从而让财务/行业/资金流因子与价量因子共用同一套输出规范。

用法（Agent 侧）：
  1. 调用 mcp__neodata__financial_indicators 等工具拿到 result（list[dict]）
  2. 传给本模块的 parse_* 函数，得到标准 DataFrame
"""
import pandas as pd


# ---------------------------------------------------------------------------
# 财务因子字典：factor_name -> 字段名（来自 mcp__neodata__financial_indicators）
# ---------------------------------------------------------------------------
FIN_DICT = {
    "roe":           {"field": "roe_weighted",      "desc": "加权净资产收益率(%)"},
    "roe_avg":       {"field": "roe_average",       "desc": "平均净资产收益率(%)"},
    "roic":          {"field": "roic",              "desc": "投入资本回报率(%)"},
    "gross_margin":  {"field": "gross_profit_margin", "desc": "销售毛利率(%)"},
    "net_margin":    {"field": "net_profit_margin", "desc": "销售净利率(%)"},
    "eps":           {"field": "basic_eps",         "desc": "基本每股收益(元)"},
    "revenue_yoy":   {"field": "operating_revenue_yoy", "desc": "营业收入同比增长(%)"},
    "net_profit_yoy":{"field": "parent_net_profit_yoy", "desc": "归母净利润同比增长(%)"},
    "net_profit_ex_yoy": {"field": "parent_net_profit_ex_yoy", "desc": "扣非归母净利润同比增长(%)"},
    "debt_ratio":    {"field": "debt_to_assets_ratio", "desc": "资产负债率(%)"},
    "current_ratio": {"field": "current_ratio",     "desc": "流动比率"},
    "bps":           {"field": "net_assets_per_share", "desc": "每股净资产(元)"},
    "ocfps":         {"field": "operating_cashflow_per_share", "desc": "每股经营现金流(元)"},
    "np_cash_content":{"field": "net_profit_cash_content", "desc": "净利润现金含量(%)"},
    "rev_3y_cagr":   {"field": "revenue_3y_cagr",   "desc": "营收3年复合增速(%)"},
    "np_3y_cagr":    {"field": "parent_net_profit_3y_cagr", "desc": "归母净利3年复合增速(%)"},
}


def fin_help():
    """列出可用的财务因子"""
    return pd.DataFrame(
        [(k, v["desc"], v["field"]) for k, v in FIN_DICT.items()],
        columns=["因子名", "说明", "NeoData字段"],
    )


def parse_financial_indicators(raw, factor_name=None, output_format="pivot"):
    """
    把 mcp__neodata__financial_indicators 返回的 result（list[dict]）整理成 DataFrame。
    :param raw: list[dict]，MCP 工具 result 数组
    :param factor_name: 单因子名（见 fin_help）或 None（返回全字段宽表）
    :param output_format: 'pivot' -> index=period, col=stock_code；'multi' -> MultiIndex
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        period = item.get("fiscal_period") or item.get("end_date")
        code = item.get("stock_code")
        if factor_name:
            spec = FIN_DICT.get(factor_name.lower())
            if not spec:
                raise ValueError(f"未知财务因子 {factor_name}，用 fin_help() 查看")
            rows.append({"code": code, "period": period,
                         "factor": item.get(spec["field"])})
        else:
            rec = {"code": code, "period": period}
            for fname, spec in FIN_DICT.items():
                rec[fname] = item.get(spec["field"])
            rows.append(rec)

    df = pd.DataFrame(rows)
    if factor_name:
        if output_format == "pivot":
            return df.pivot(index="period", columns="code", values="factor")
        out = df.set_index(["code", "period"])["factor"]
        out.index.names = ["secID", "date"]
        return out
    # 全字段宽表：行=因子名，列=股票代码（多期时列=MultiIndex(period, code)）
    wide = df.drop(columns=["period"]).groupby("code", as_index=False).first() \
        if df["period"].nunique() == 1 else df
    long = wide.melt(id_vars="code", var_name="factor", value_name="value")
    if long["factor"].nunique() > 0:
        out = long.pivot(index="factor", columns="code", values="value")
        return out
    return long


# ---------------------------------------------------------------------------
# 指数成分股及权重（mcp__neodata__index_stocks）
# ---------------------------------------------------------------------------
def parse_index_stocks(raw, output_format="pivot"):
    """
    解析指数成分股清单。raw 为 mcp__neodata__index_stocks 的 result（list[dict]）。
    返回 DataFrame，含 stock_code/stock_abbr/weight/weight_rank。
    """
    if not raw:
        return pd.DataFrame()
    df = pd.DataFrame(raw)
    keep = [c for c in ["index_code", "index_abbr", "end_date", "stock_code",
                        "stock_abbr", "weight", "weight_rank"] if c in df.columns]
    return df[keep]


# ---------------------------------------------------------------------------
# 指数行业分布（mcp__neodata__index_industry_alloc）
# ---------------------------------------------------------------------------
def parse_index_industry_alloc(raw):
    """解析指数申万行业分布。raw 为 index_industry_alloc 的 result。"""
    if not raw:
        return pd.DataFrame()
    return pd.DataFrame(raw)


# ---------------------------------------------------------------------------
# 估值历史时序（mcp__neodata__valuation）
# ---------------------------------------------------------------------------
def parse_valuation_series(raw, field=None, output_format="pivot"):
    """
    解析 mcp__neodata__valuation 返回的历史估值时序（history 嵌套数组）。

    NeoData 返回结构（实测）：
      result = [{
        "code", "name", "target_type", "realtime_date",
        "realtime_pe_ttm", "realtime_pb", "pe_percentile_5y"(快照%, 0-100), ...
        "history": [{ "date", "pe_ttm", "pe_lyr", "pb_lf", "pe_ttm_deducted",
                      "peg", "ps_ttm", "pcf_ttm", "dividend_yield_ttm",
                      "pe_percentile_5y"(0-1), "pb_percentile_5y"(0-1), ... }, ...]
      }]

    :param raw: result 数组（list[dict]）
    :param field: 指定单个估值字段（如 pe_ttm / pe_lyr / pb_lf / pe_percentile_5y / pb_percentile_5y）
    :param output_format: 'pivot' -> index=date, columns=code；'multi' -> MultiIndex(secID, date)
    返回：
      field 指定 -> DataFrame(pivot) 或 Series(multi)
      field None  -> 长表 DataFrame(code, date, 各估值字段)
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        code = item.get("code")
        hist = item.get("history") or []
        for h in hist:
            rec = {"code": code, "date": h.get("date")}
            for k, v in h.items():
                if k != "date":
                    rec[k] = v
            rows.append(rec)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if field:
        if field not in df.columns:
            raise ValueError(f"估值字段 {field} 不存在，可用: {list(df.columns)}")
        if output_format == "pivot":
            return df.pivot(index="date", columns="code", values=field)
        out = df.set_index(["code", "date"])[field]
        out.index.names = ["secID", "date"]
        return out
    return df


def parse_valuation_snapshot(raw):
    """
    解析 mcp__neodata__valuation 返回的顶层实时估值快照（非历史时序）。
    返回 DataFrame：index=code，列=各实时快照字段（realtime_pe_ttm / realtime_pb /
    pe_percentile_5y(%) / total_market_cap / valuation_vs_industry_tag 等）。
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        rec = {}
        for k, v in item.items():
            if k == "history":
                continue
            rec[k] = v
        rows.append(rec)
    df = pd.DataFrame(rows)
    if "code" in df.columns:
        df = df.set_index("code")
    return df


# ---------------------------------------------------------------------------
# 交易日历（mcp__neodata__trade_calendar）
# ---------------------------------------------------------------------------
def parse_trade_calendar(raw):
    """
    解析 trade_calendar 返回结果，返回交易日 list（datetime.date）。
    raw 为 result 数组，每条含 trading_date + market_state。
    """
    if not raw:
        return []
    days = []
    for item in raw:
        d = item.get("trading_date")
        if d and item.get("market_state") == "开市":
            days.append(pd.to_datetime(str(d)).date())
    return sorted(days)


# ---------------------------------------------------------------------------
# 资金流（mcp__neodata__fund_flow）
# ---------------------------------------------------------------------------
def parse_fund_flow(raw, field=None, output_format="pivot"):
    """
    解析 mcp__neodata__fund_flow 返回的资金流向数据（data 嵌套数组）。

    NeoData 返回结构（实测）：
      result = [{
        "code", "name",
        "data": [{ "trading_date", "main_net_inflow", "main_inflow", "main_outflow",
                   "super_large_net_inflow", "large_net_inflow", "retail_net_inflow",
                   "main_net_inflow_5d", "net_buy_5d", ... }, ...]
      }]

    :param raw: result 数组（list[dict]）
    :param field: 指定单个资金字段（如 main_net_inflow / super_large_net_inflow / main_net_inflow_5d）
    :param output_format: 'pivot' -> index=date, columns=code；'multi' -> MultiIndex(secID, date)
    返回：
      field 指定 -> DataFrame(pivot) 或 Series(multi)
      field None  -> 长表 DataFrame(code, date, 各资金字段)
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        code = item.get("code") or item.get("stock_code")
        data = item.get("data")
        if data and isinstance(data, list):
            for d in data:
                rec = {"code": code, "date": d.get("trading_date") or d.get("date")}
                for k, v in d.items():
                    if k not in ("trading_date", "date"):
                        rec[k] = v
                rows.append(rec)
        else:
            # 兼容扁平结构（无 data 嵌套时）
            rec = {"code": code, "date": item.get("trading_date") or item.get("date")}
            for k, v in item.items():
                if k not in ("code", "stock_code", "name", "stock_name", "data",
                             "trading_date", "date"):
                    rec[k] = v
            rows.append(rec)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if field:
        if field not in df.columns:
            raise ValueError(f"资金字段 {field} 不存在，可用: {list(df.columns)}")
        if output_format == "pivot":
            return df.pivot(index="date", columns="code", values=field)
        out = df.set_index(["code", "date"])[field]
        out.index.names = ["secID", "date"]
        return out
    return df


if __name__ == "__main__":
    print("可用财务因子：")
    print(fin_help().to_string(index=False))
