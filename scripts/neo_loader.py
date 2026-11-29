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
import json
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


# ---------------------------------------------------------------------------
# 明盘 / 暗盘代理（同花顺决策先锋专有口径 → 公开数据代理）
# ---------------------------------------------------------------------------
# 同花顺决策先锋的「明盘/暗盘」是自研资金拆分口径，公开数据无原版：
#   明盘 ≈ 主动成交资金     -> fund_flow 的 active_main_inflow / active_main_outflow
#   暗盘 ≈ 非竞价/机构转让 -> block_trade 大宗交易（机构专用席位、折溢价）
# 注意：以下均为「代理」，口径与同花顺不完全一致，报告中须标注。

def _parse_cn_amount(s):
    """解析带中文单位的金额/数量字符串：'11.24万'->112400.0、'1.49亿'->1.49e8。已是数值则原样返回。"""
    if s is None:
        return float("nan")
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip().replace(",", "")
    mult = 1.0
    if s.endswith("亿"):
        mult, s = 1e8, s[:-1]
    elif s.endswith("万"):
        mult, s = 1e4, s[:-1]
    elif s.endswith("千"):
        mult, s = 1e3, s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return float("nan")


def parse_ming_pan(raw):
    """
    从 fund_flow 结果提取「明盘」代理：主动主力流入/流出。
    :param raw: mcp__neodata__fund_flow 的 result 数组
    返回长表 DataFrame(code, date, active_main_inflow, active_main_outflow, active_main_net)
    """
    df = parse_fund_flow(raw)
    if df.empty:
        return df
    keep = [c for c in ["code", "date", "active_main_inflow", "active_main_outflow"] if c in df.columns]
    out = df[keep].copy()
    if "active_main_inflow" in out.columns and "active_main_outflow" in out.columns:
        out["active_main_net"] = out["active_main_inflow"].fillna(0) - out["active_main_outflow"].fillna(0)
    return out


def parse_block_trade(raw, output_format="detail"):
    """
    解析 mcp__neodata__block_trade 的大宗交易数据（同花顺「暗盘」的公开数据代理）。

    NeoData 返回结构（实测）：
      result = [{
        "stock_code", "stock_name", "trading_date": 20261128,
        "block_trade_cnt60d", "block_trade_volume60d": "11.24万"(字符串带单位),
        "block_trade_value60d": "1.49亿"(字符串带单位),
        "block_trade_discount_cnt60d", "block_trade_premium_cnt60d",
        "avg_discount_rate60d", "avg_premium_rate60d", "start_trading_date",
        "detail_list": [{ "trading_date", "serial_number"(协议交易), "buy_sales_department",
                          "sell_sales_department", "turnover_price", "turnover_value",
                          "turnover_volume", "close_discount_rate", "close_premium_rate" }, ...]
      }]

    :param raw: result 数组（list[dict]）
    :param output_format: 'detail'  -> 逐笔明细长表（买卖营业部、成交价、折溢价率）
                          'summary' -> 每只标的 60 日概览（笔数/总量/总额/折溢价笔数/均折溢价率）
    返回 DataFrame。空数据（近期无大宗）返回空表或含 NaN 的概览行。
    """
    if not raw:
        return pd.DataFrame()
    if output_format == "summary":
        rows = []
        for item in raw:
            rows.append({
                "code": item.get("stock_code"),
                "name": item.get("stock_name"),
                "date": item.get("trading_date"),
                "cnt60d": item.get("block_trade_cnt60d"),
                "volume60d": _parse_cn_amount(item.get("block_trade_volume60d")),
                "value60d": _parse_cn_amount(item.get("block_trade_value60d")),
                "discount_cnt60d": item.get("block_trade_discount_cnt60d"),
                "premium_cnt60d": item.get("block_trade_premium_cnt60d"),
                "avg_discount_rate60d": item.get("avg_discount_rate60d"),
                "avg_premium_rate60d": item.get("avg_premium_rate60d"),
            })
        return pd.DataFrame(rows)
    rows = []
    for item in raw:
        code = item.get("stock_code")
        name = item.get("stock_name")
        for d in item.get("detail_list") or []:
            rows.append({
                "code": code,
                "name": name,
                "date": d.get("trading_date"),
                "trade_type": d.get("serial_number"),
                "buy_dept": d.get("buy_sales_department"),
                "sell_dept": d.get("sell_sales_department"),
                "price": d.get("turnover_price"),
                "value": d.get("turnover_value"),
                "volume": d.get("turnover_volume"),
                "close_discount_rate": d.get("close_discount_rate"),
                "close_premium_rate": d.get("close_premium_rate"),
            })
    return pd.DataFrame(rows)


def proxy_help():
    """列出明盘/暗盘等「专有口径 → 公开数据代理」的对照关系。"""
    return pd.DataFrame([
        ("明盘", "主动成交资金", "fund_flow", "parse_ming_pan(raw) 或 parse_fund_flow(raw,'active_main_inflow')"),
        ("暗盘", "大宗交易(机构协议转让)", "block_trade", "parse_block_trade(raw) 明细 / parse_block_trade(raw,'summary') 概览"),
    ], columns=["代理项", "同花顺口径", "NeoData工具", "neo_loader函数"])


# ---------------------------------------------------------------------------
# 融资融券（mcp__neodata__margin）
# ---------------------------------------------------------------------------
def parse_margin(raw, field=None, output_format="pivot"):
    """
    解析 mcp__neodata__margin 返回的两融数据。

    NeoData 返回结构（实测）：result = [{
      "stock_code", "stock_name", "trading_day"(如 20261128),
      "finance_value"(融资余额,元), "finance_buy_value"(融资买入额), "finance_refund_value"(融资偿还额),
      "security_volume"(融券余量), "security_value"(融券余额),
      "net_finance_buy"(融资净买额), "diff_margin_trading"(融资融券差额),
      "fina_in_total_ratio"(融资余额/流通市值%), "secu_in_total_ratio"(融券余额/流通市值%),
      "summary_text"
    }]

    :param field: 单字段名（如 finance_value / net_finance_buy / fina_in_total_ratio），None 返回长表
    :param output_format: 'pivot' -> index=trading_day, columns=code；'multi' -> MultiIndex(secID, date)
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        rec = {
            "code": item.get("stock_code"),
            "name": item.get("stock_name"),
            "date": str(item.get("trading_day")) if item.get("trading_day") is not None else None,
        }
        for k, v in item.items():
            if k in ("stock_code", "stock_name", "trading_day", "summary_text"):
                continue
            rec[k] = v
        rows.append(rec)
    df = pd.DataFrame(rows)
    if field:
        if field not in df.columns:
            raise ValueError(f"两融字段 {field} 不存在，可用: {list(df.columns)}")
        if output_format == "pivot":
            return df.pivot(index="date", columns="code", values=field)
        out = df.set_index(["code", "date"])[field]
        out.index.names = ["secID", "date"]
        return out
    return df


# ---------------------------------------------------------------------------
# 龙虎榜（mcp__neodata__top_traders）
# ---------------------------------------------------------------------------
def parse_top_traders(raw, output_format="list"):
    """
    解析 mcp__neodata__top_traders 龙虎榜数据。

    NeoData 返回结构（实测）：result = [{
      "stock_code", "stock_name", "trading_date", "reason"(上榜原因),
      "total_buy", "total_sell", "net_buy", "close_price", "pct_change",
      "turnover_rate", "branch_details"(JSON 字符串)
    }]

    ⚠️ 已实测的两个坑（务必注意，别按字面意思理解）：
       1) 字段名反转：
            "turnover_amount" 实际是 **成交量(手)**
            "turnover_volume" 实际是 **成交额(元)**
          本函数已交换回正常语义，输出列名为 volume(手) / amount(元)。
          验算：四川长虹 20261118 turnover_amount=1056633 手 ≈ 1.06亿股，
          乘收盘 5.68 元 ≈ 6.0 亿，与 turnover_volume=5.895e8 吻合。
       2) NeoData 自己渲染的 markdown 表**把这两列的表头也标反了**
          （它会写「成交量(股)=5.89亿 / 成交额(元)=105万」），以本函数的列名为准。

    branch_details 是 **JSON 字符串**，需 json.loads。实测内部键名：
       rank / buy_amt / sell_amt / rank_type("买入营业部排行榜"|"卖出营业部排行榜") /
       branch_name / hot_money_tags(游资标签) / m3_success_rate(近3月成功率) /
       sell_turnover_ratio(卖出成交比)

    :param output_format: 'list'    -> 每只标的每次上榜一行（含上榜原因、买卖额、净买额）
                          'branch'  -> 展开 branch_details 营业部明细（席位级）
    返回 DataFrame。
    """
    if not raw:
        return pd.DataFrame()
    if output_format == "branch":
        rows = []
        for item in raw:
            bd = item.get("branch_details")
            if isinstance(bd, str):
                try:
                    bd = json.loads(bd)
                except (ValueError, TypeError):
                    bd = []
            for b in bd or []:
                rows.append({
                    "code": item.get("stock_code"),
                    "name": item.get("stock_name"),
                    "date": item.get("trading_date"),
                    "reason": item.get("reason"),
                    "direction": b.get("rank_type"),
                    "rank": b.get("rank") or b.get("order"),
                    "branch_name": (b.get("branch_name") or b.get("department")
                                    or b.get("sales_department") or b.get("name")),
                    "buy": b.get("buy_amt") if b.get("buy_amt") is not None
                           else (b.get("buy_amount") or b.get("buy_value")),
                    "sell": b.get("sell_amt") if b.get("sell_amt") is not None
                            else (b.get("sell_amount") or b.get("sell_value")),
                    "hot_money_tags": b.get("hot_money_tags"),
                    "m3_success_rate": b.get("m3_success_rate"),
                    "sell_turnover_ratio": b.get("sell_turnover_ratio"),
                })
        return pd.DataFrame(rows)
    rows = []
    for item in raw:
        rec = {
            "code": item.get("stock_code"),
            "name": item.get("stock_name"),
            "date": item.get("trading_date"),
            "reason": item.get("reason"),
            "total_buy": item.get("total_buy"),
            "total_sell": item.get("total_sell"),
            "net_buy": item.get("net_buy"),
            "close": item.get("close_price"),
            "pct_change": item.get("pct_change"),
            "turnover_rate": item.get("turnover_rate"),
            # 命名反转修正：amount=量(手)，volume=额(元)
            "volume": item.get("turnover_amount"),
            "amount": item.get("turnover_volume"),
        }
        rows.append(rec)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 股东结构（mcp__neodata__shareholder）
# ---------------------------------------------------------------------------
def parse_shareholder(raw, output_format="top10"):
    """
    解析 mcp__neodata__shareholder 股东数据。

    NeoData 返回结构（实测）：result = [{
      "stock_code", "name", "market",
      "top10_shareholder_list": [...], "top10_float_shareholder_list": [...],
      "shareholder_equity_list": [{ "total_shares", "shareholder_count",
                                   "shareholder_count_chg_pct", "avg_holding_per_sh",
                                   "top10_holder_pct", "top10_float_holder_pct" }],
      "leader_list": [...], "institutional_holding_list": [{ "sh_type",
                                   "total_hold_sum", "total_market_value",
                                   "total_pct_float_chg", "shareholder_cnt" }]
    }]

    :param output_format:
        'top10'   -> 十大股东明细（含流通/非流通标记）
        'float10' -> 十大流通股东明细
        'equity'  -> 股东户数/户均持股/集中度时序
        'inst'    -> 机构持仓分类汇总（保险公司/基金/QFII 等）
        'exec'    -> 高管股份变动（增减持，含成交均价/变动原因）
    """
    if not raw:
        return pd.DataFrame()
    if output_format in ("top10", "float10"):
        key = "top10_shareholder_list" if output_format == "top10" else "top10_float_shareholder_list"
        rows = []
        for item in raw:
            for h in item.get(key) or []:
                rec = {"code": item.get("stock_code"), "name": item.get("name")}
                rec.update({k: v for k, v in h.items()})
                rows.append(rec)
        return pd.DataFrame(rows)
    if output_format == "equity":
        rows = []
        for item in raw:
            for h in item.get("shareholder_equity_list") or []:
                rec = {"code": item.get("stock_code"), "name": item.get("name")}
                rec.update({k: v for k, v in h.items()})
                rows.append(rec)
        df = pd.DataFrame(rows)
        if not df.empty and "end_date" in df.columns:
            df = df.sort_values(["code", "end_date"], ascending=[True, False])
        return df
    if output_format == "inst":
        rows = []
        for item in raw:
            for h in item.get("institutional_holding_list") or []:
                rec = {"code": item.get("stock_code"), "name": item.get("name")}
                rec.update({k: v for k, v in h.items()})
                rows.append(rec)
        return pd.DataFrame(rows)
    if output_format == "exec":
        rows = []
        for item in raw:
            for h in item.get("executive_share_change_list") or []:
                rec = {"code": item.get("stock_code"), "name": item.get("name")}
                rec.update({k: v for k, v in h.items()})
                rows.append(rec)
        return pd.DataFrame(rows)
    raise ValueError("output_format 只支持 top10 / float10 / equity / inst / exec")


# ---------------------------------------------------------------------------
# 分红送转（mcp__neodata__dividend）
# ---------------------------------------------------------------------------
def parse_dividend(raw, output_format="detail"):
    """
    解析 mcp__neodata__dividend 分红数据。

    ⚠️ NeoData 返回是**两种结构混在同一个数组里**（实测）：
       A. 分红实施记录：divimplement_date / reg_date / ex_dividend_date /
          dividend_plan / cash_dividend_rmb_per10 / dividend_total_count /
          is_dividend_continuous
       B. 累计汇总（每只标的至多一条）：industry_name / cumulative_cash_dividend /
          cumulative_capital_raised / cash_dividend_to_capital_ratio /
          sector_rank_by_cash_capital_ratio
    本函数按是否含 dividend_implement_date 自动分流，不要直接 pd.DataFrame(raw)。

    :param output_format: 'detail'  -> 逐次分红实施明细
                          'summary' -> 累计分红/累计融资/分红融资比/行业排名
    """
    if not raw:
        return pd.DataFrame()
    detail_keys = ("dividend_implement_date", "reg_date", "ex_dividend_date",
                   "dividend_plan", "cash_dividend_rmb_per10")
    if output_format == "summary":
        rows = []
        for item in raw:
            if any(k in item for k in detail_keys):
                continue
            rec = {k: v for k, v in item.items()}
            rows.append(rec)
        return pd.DataFrame(rows)
    rows = []
    for item in raw:
        if not any(k in item for k in detail_keys):
            continue
        rec = {k: v for k, v in item.items()}
        rows.append(rec)
    df = pd.DataFrame(rows)
    if not df.empty and "dividend_implement_date" in df.columns:
        df = df.sort_values("dividend_implement_date", ascending=False)
    return df


# ---------------------------------------------------------------------------
# 宏观（mcp__neodata__macro_cn / macro_global）
# ---------------------------------------------------------------------------
def _norm_date(s):
    """把 NeoData 的日期统一成 'YYYY-MM-DD'。
    实测三种形态：'20261031'(全球)、'20261031000000'(中国宏观/带时分秒)、None(预测值无发布日)。"""
    if s is None:
        return None
    s = str(s).strip()
    if len(s) >= 8 and s[:8].isdigit():
        ymd = s[:8]
        return f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
    return s


def _parse_macro(raw, indicator=None, output_format="pivot"):
    """macro_cn / macro_global 共用解析：result=[{indicator_name, info_source,
    publish_date, end_date, value, unit}]

    ⚠️ 已实测的坑：
      1) names 参数是**模糊匹配**，返回的 indicator_name 是长官方名，常与输入不符。
         例：传 "CPI" 实际返回 "CPI:租赁房房租类:累计同比:月"（房租分项，不是 CPI 总指数）。
         所以一定要先看 indicator_name，再用 indicator 参数精确筛选。
      2) 结果里存在**完全重复行**（同一指标同一截止日出现两次），本函数已按
         (indicator, date) 去重。
      3) 中国宏观 publish_date/end_date 带 14 位时分秒，全球是 8 位，统一归一为 YYYY-MM-DD；
         预测类指标的 publish_date 可能为 None。
    """
    if not raw:
        return pd.DataFrame()
    rows = []
    for item in raw:
        rows.append({
            "indicator": item.get("indicator_name"),
            "source": item.get("info_source"),
            "publish_date": _norm_date(item.get("publish_date")),
            "date": _norm_date(item.get("end_date")),
            "value": item.get("value"),
            "unit": item.get("unit"),
        })
    df = pd.DataFrame(rows)
    df = df.drop_duplicates(subset=["indicator", "date"], keep="first")
    if indicator:
        sub = df[df["indicator"].astype(str).str.contains(str(indicator), na=False)]
        if sub.empty:
            raise ValueError(f"未找到指标 {indicator}，可用: {sorted(df['indicator'].dropna().unique())}")
        df = sub
    if output_format == "pivot":
        if df.empty:
            return df
        return df.pivot_table(index="date", columns="indicator", values="value", aggfunc="first")
    return df.reset_index(drop=True)


def parse_macro_cn(raw, indicator=None, output_format="pivot"):
    """解析 mcp__neodata__macro_cn 中国宏观指标。indicator 支持模糊匹配（如 'CPI'、'M2'）。"""
    return _parse_macro(raw, indicator, output_format)


def parse_macro_global(raw, indicator=None, output_format="pivot"):
    """解析 mcp__neodata__macro_global 全球宏观指标。"""
    return _parse_macro(raw, indicator, output_format)


# ---------------------------------------------------------------------------
# 扩展通道总览
# ---------------------------------------------------------------------------
def ext_help():
    """列出 NeoData 扩展通道（两融/龙虎榜/股东/分红/宏观）的调用方式。"""
    return pd.DataFrame([
        ("融资融券", "margin", "parse_margin(raw[, field])",
         "融资余额/买入额/净买额/融券余量/两融占流通市值比", "T+1 逐日"),
        ("龙虎榜", "top_traders", "parse_top_traders(raw[, 'branch'])",
         "上榜原因/买卖总额/净买额/营业部席位", "T 日日终"),
        ("股东结构", "shareholder", "parse_shareholder(raw, 'top10'|'float10'|'equity'|'inst'|'exec')",
         "十大股东/十大流通股东/股东户数/机构持仓/高管增减持", "季报"),
        ("分红送转", "dividend", "parse_dividend(raw, 'detail'|'summary')",
         "分红方案/每股现金/累计分红/分红融资比", "公告"),
        ("中国宏观", "macro_cn", "parse_macro_cn(raw[, indicator])",
         "CPI/PPI/M2/社融/GDP/工业增加值", "月度"),
        ("全球宏观", "macro_global", "parse_macro_global(raw[, indicator])",
         "美欧日利率/CPI/PMI/失业率", "月度"),
    ], columns=["能力", "NeoData工具", "neo_loader函数", "主要字段", "频率"])


if __name__ == "__main__":
    print("可用财务因子：")
    print(fin_help().to_string(index=False))
    print("\n明盘/暗盘代理：")
    print(proxy_help().to_string(index=False))
    print("\nNeoData 扩展通道：")
    print(ext_help().to_string(index=False))
