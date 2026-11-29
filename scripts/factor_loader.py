# -*- coding: utf-8 -*-
"""
千离眼因子数据加载器 —— 核心脚本
================================================
架构借鉴 iLampard/WindAdapter（MIT，35★）与 fuchen/pdwind（MIT）：
  1. 因子字典驱动：因子名 -> 字段映射，用户无需记底层字段代码
  2. 统一入口：factor_load / get_live / get_universe / factor_help
  3. 双格式输出：MultiIndex(index=[date,secID]) 或 PivotTable(index=date,col=secID)

数据源：腾讯公开行情 HTTP 接口（免费、无需 Wind 终端 / 账号）
  - 实时快照  : https://qt.gtimg.cn/q=<codes>
  - 历史日K   : https://web.ifzq.gtimg.cn/appstock/app/fqkline/get

与 WindAdapter 的区别：原版底层调用 WindPy(w.wsd/w.wss/w.wsi/w.wsq)，
本版替换为腾讯行情，因此覆盖范围收敛到「价量 + 估值 + 实时」类因子；
财务/资金流/板块类因子走 NeoData MCP（见 references/datasource-map.md）。
"""
import csv
import json
import os
import urllib.request

import pandas as pd

# ---------------------------------------------------------------------------
# 因子字典：factor_name -> {desc, type, source, field}
# source: snapshot=实时快照 / kline=历史K线
# ---------------------------------------------------------------------------
DATA_DICT = {
    # ---- 实时快照类（腾讯 qt.gtimg.cn）----
    "close":     {"desc": "收盘价/最新价",      "type": "行情", "source": "snapshot", "field": "close"},
    "open":      {"desc": "开盘价",              "type": "行情", "source": "snapshot", "field": "open"},
    "high":      {"desc": "最高价",              "type": "行情", "source": "snapshot", "field": "high"},
    "low":       {"desc": "最低价",              "type": "行情", "source": "snapshot", "field": "low"},
    "return":    {"desc": "涨跌幅(%)",           "type": "行情", "source": "snapshot", "field": "pct_chg"},
    "stdq":      {"desc": "换手率(%)",           "type": "流动性", "source": "snapshot", "field": "turnover"},
    "vol_ratio": {"desc": "量比",                "type": "流动性", "source": "snapshot", "field": "vol_ratio"},
    "amount":    {"desc": "成交额(亿元)",        "type": "行情", "source": "snapshot", "field": "amount"},
    "pe_ttm":    {"desc": "市盈率PE(TTM)",       "type": "估值", "source": "snapshot", "field": "pe_ttm"},
    "pb":        {"desc": "市净率PB",            "type": "估值", "source": "snapshot", "field": "pb"},
    "mv":        {"desc": "总市值(亿元)",        "type": "规模", "source": "snapshot", "field": "mv"},
    "circ_mv":   {"desc": "流通市值(亿元)",      "type": "规模", "source": "snapshot", "field": "circ_mv"},
    "amplitude": {"desc": "振幅(%)",             "type": "行情", "source": "snapshot", "field": "amplitude"},

    # ---- 历史日K类（腾讯 fqkline）----
    "close_his": {"desc": "收盘价(历史序列)",    "type": "行情", "source": "kline", "field": "close"},
    "open_his":  {"desc": "开盘价(历史序列)",    "type": "行情", "source": "kline", "field": "open"},
    "high_his":  {"desc": "最高价(历史序列)",    "type": "行情", "source": "kline", "field": "high"},
    "low_his":   {"desc": "最低价(历史序列)",    "type": "行情", "source": "kline", "field": "low"},
    "volume_his":{"desc": "成交量(历史序列,手)", "type": "行情", "source": "kline", "field": "volume"},
    "ohlcv_day": {"desc": "开高低收量(日频,多列)","type": "行情", "source": "kline", "field": "ohlcv"},
}

_HEADERS = {"User-Agent": "Mozilla/5.0"}


def _http_get(url, timeout=15):
    req = urllib.request.Request(url, headers=_HEADERS)
    return urllib.request.urlopen(req, timeout=timeout).read()


def _norm_code(code):
    """把 600584 / sh600584 / 600584.SH 归一为腾讯格式 sh600584"""
    code = str(code).strip().lower()
    if "." in code:
        num, mkt = code.split(".")
        return ("sh" if mkt in ("sh", "ss") else "sz") + num
    if code.startswith(("sh", "sz")):
        return code
    if code.startswith(("6", "9", "5")):
        return "sh" + code
    return "sz" + code


def factor_help():
    """列出可用的因子"""
    rows = [(k, v["type"], v["desc"], v["source"]) for k, v in DATA_DICT.items()]
    df = pd.DataFrame(rows, columns=["因子名", "类型", "说明", "数据源"])
    return df


# ---------------------------------------------------------------------------
# 实时快照
# ---------------------------------------------------------------------------
def _parse_snapshot(raw_text):
    """解析 qt.gtimg.cn 返回的 ~ 分隔字符串"""
    records = {}
    for line in raw_text.decode("gbk", "ignore").strip().split(";"):
        if "=" not in line:
            continue
        _, payload = line.split("=", 1)
        f = payload.strip('"\n').split("~")
        if len(f) < 50:
            continue
        records[f[2]] = {
            "name": f[1],
            "close": float(f[3]) if f[3] else None,
            "open": float(f[5]) if f[5] else None,
            "high": float(f[33]) if f[33] else None,
            "low": float(f[34]) if f[34] else None,
            "pct_chg": float(f[32]) if f[32] else None,
            "turnover": float(f[38]) if f[38] else None,
            "vol_ratio": float(f[49]) if len(f) > 49 and f[49] else None,
            "amount": float(f[37]) / 1e4 if f[37] else None,       # 万 -> 亿
            "pe_ttm": float(f[39]) if f[39] else None,
            "pb": float(f[46]) if len(f) > 46 and f[46] else None,
            "mv": float(f[45]) if len(f) > 45 and f[45] else None,       # 亿元(腾讯原生单位)
            "circ_mv": float(f[44]) if len(f) > 44 and f[44] else None,  # 亿元(腾讯原生单位)
            "amplitude": float(f[43]) if len(f) > 43 and f[43] else None,
        }
    return records


def get_live(sec_id, block_size=50):
    """
    读取实时快照
    :param sec_id: str/list, 股票代码（支持全市场 'ashare'）
    :param block_size: 单次请求证券数
    :return: pd.DataFrame, index=code, columns=snapshot fields
    """
    codes = _resolve_universe(sec_id) if isinstance(sec_id, str) else list(sec_id)
    codes = [_norm_code(c) for c in codes]
    out = {}
    for i in range(0, len(codes), block_size):
        batch = codes[i:i + block_size]
        url = "https://qt.gtimg.cn/q=" + ",".join(batch)
        out.update(_parse_snapshot(_http_get(url)))
    df = pd.DataFrame(out).T
    df.index.name = "code"
    return df


# ---------------------------------------------------------------------------
# 历史日K
# ---------------------------------------------------------------------------
def _fetch_kline(code, start, end, adjust="qfq"):
    c = _norm_code(code)
    url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="
           f"{c},day,{start},{end},320,{adjust}")
    d = json.loads(_http_get(url).decode("utf-8", "ignore"))
    node = d["data"][c]
    k = node.get("qfqday") or node.get("day") or []
    # 每行: [date, open, close, high, low, volume]
    # 注意：除权除息日行尾会多带一个 dict（分红信息，如 {'FHcontent':'10派...'}），
    # 导致该行有 7 个元素，这里统一只取前 6 项，避免列数不匹配。
    rows = [r[:6] for r in k if isinstance(r, (list, tuple)) and len(r) >= 6]
    return pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume"])


def get_kline(sec_id, start, end, field="close", adjust="qfq",
              output_format="pivot"):
    """
    读取历史日K
    :param sec_id: str/list
    :param field: close/open/high/low/volume/ohlcv
    :param output_format: 'pivot' | 'multi'
    """
    codes = _resolve_universe(sec_id) if isinstance(sec_id, str) else list(sec_id)
    frames = {}
    for c in codes:
        df = _fetch_kline(c, start, end, adjust)
        if df.empty:
            continue
        df["date"] = pd.to_datetime(df["date"])
        if field == "ohlcv":
            frames[_norm_code(c)] = df.set_index("date")[
                ["open", "high", "low", "close", "volume"]].astype(float)
        else:
            frames[_norm_code(c)] = df.set_index("date")[field].astype(float)
    if not frames:
        return pd.DataFrame()
    if output_format == "multi":
        if field == "ohlcv":
            out = pd.concat(frames, names=["secID", "date"], axis=1)
            out = out.stack(level="secID").swaplevel("secID", "date").sort_index()
            return out
        out = pd.concat(frames, names=["secID", "date"])
        out.name = field
        return out
    if field == "ohlcv":
        return pd.concat(frames, names=["secID", "field"], axis=1)
    return pd.DataFrame(frames)


# ---------------------------------------------------------------------------
# 统一因子加载入口（对齐 WindAdapter.factor_load）
# ---------------------------------------------------------------------------
def factor_load(start, end, factor_name, sec_id, output_format="multi", **kwargs):
    """
    统一因子加载入口
    :param start: str, 开始日期 YYYY-MM-DD
    :param end: str, 结束日期 YYYY-MM-DD
    :param factor_name: str, 因子名（见 factor_help）
    :param sec_id: str/list, 股票代码
    :param output_format: 'multi' -> MultiIndex(index=[date,secID])
                          'pivot' -> DataFrame(index=date, col=secID)
    """
    fname = factor_name.lower()
    if fname not in DATA_DICT:
        raise ValueError(f"未知因子 {factor_name}，用 factor_help() 查看可用因子")
    spec = DATA_DICT[fname]
    if spec["source"] == "snapshot":
        df = get_live(sec_id)
        col = spec["field"]
        if col not in df.columns:
            raise ValueError(f"因子 {factor_name} 无字段 {col}")
        s = df[col]
        s.index.name = "secID"
        if output_format == "pivot":
            return pd.DataFrame({pd.Timestamp(end).strftime("%Y-%m-%d"): s}).T
        return pd.concat({pd.Timestamp(end).strftime("%Y-%m-%d"): s},
                         names=["date", "secID"])
    # kline
    return get_kline(sec_id, start, end, field=spec["field"],
                     output_format=output_format)


# ---------------------------------------------------------------------------
# 股票池
# ---------------------------------------------------------------------------
def _resolve_universe(sec_id):
    """ashare/fulla -> 全市场A股代码列表（用腾讯接口拉沪深京成分）"""
    key = str(sec_id).lower()
    if key in ("ashare", "fulla", "全a", "全部a股"):
        return _all_a_codes()
    return [sec_id]


def _all_a_codes():
    """通过新浪财经 hs_a 接口拉全市场A股代码列表（沪深+北交所）"""
    codes = []
    page, per_page = 1, 100
    while True:
        url = ("http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               f"Market_Center.getHQNodeData?page={page}&num={per_page}"
               "&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=init")
        try:
            raw = _http_get(url).decode("gbk", "ignore")
            batch = json.loads(raw)
        except Exception:
            break
        if not batch:
            break
        for item in batch:
            sym = item.get("symbol", "")
            if sym.startswith("sh") or sym.startswith("sz"):
                codes.append(sym[2:])
        if len(batch) < per_page:
            break
        page += 1
    return sorted(set(codes))


if __name__ == "__main__":
    import sys
    # 简单自测：python factor_loader.py
    print("可用因子：")
    print(factor_help().to_string(index=False))
    print("\n实时快照自测（长电科技 600584）：")
    print(get_live(["600584.SH"]).T.to_string())
