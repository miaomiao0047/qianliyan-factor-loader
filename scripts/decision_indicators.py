# -*- coding: utf-8 -*-
"""
decision_indicators.py — 决策先锋两项硬缺口的民间复刻（已回测校准）
=====================================================================
补上「千离眼决策先锋股池筛选器」里最后两个拿不到原版的指标：
  - 机构活跃度紫柱（维度2 AI/机构活跃度）
  - GS 趋势信号（维度1 趋势信号）

⚠️ 口径声明（务必阅读）：
  * 本模块**不是**同花顺官方内核，是基于全网公开公式/逆向分析的**民间复刻**。
  * 紫柱：同花顺指标平台「机构123」口径，活跃度 = RSI(3) - WR(3)（均值≈0）。
    分级阈值按 2025-2026 六只样本全分布校准：紫柱>0(~48%) / 强势线>=30(~33%) / 大牛线>=68(~13%)。
  * GS：产品页定义为「G=趋势启动，S=趋势可能结束，G区间/S区间」。本模块用
    **趋势方向法**（回测 G-S 超额差 +1.34%，区分度最佳）：G=收盘>MA20且MA20上升，
    S=收盘<MA20且MA20下降。另保留 mode='vote'（三指标投票），但回测显示其
    G-S 超额差仅 -0.14%（无区分度），仅作状态描述，勿当买卖信号。
  * 数据源：腾讯免费日 K（复用 factor_loader._fetch_kline），前复权。

回测校准结论（2025-01-01~2026-11-28，6 只样本，5 日持有）：
  - 紫柱：tdx 口径占比合理（约一半时间活跃），三档递减（48%→33%→13%）。
  - GS(trend,MA20)：G 后 5 日超额 +0.59%，S 后超额 -0.75%，G-S 差 +1.34%，有区分度。
  - GS(vote)：G 与 S 超额几乎相同，无预测力，已降级为可选。

用法：
    import decision_indicators as di
    pb = di.purple_bar('600584.SH', '2025-01-01', '2026-11-28')   # 紫柱
    gs = di.gs_signal('600584.SH', '2025-01-01', '2026-11-28')     # GS 信号（趋势方向法）
    st = di.latest_state('600584.SH')                              # 最新状态摘要
"""
import json
import urllib.request

import numpy as np
import pandas as pd

import factor_loader as fl
from mytt_lite import MA, REF, MAX, ABS, RSI, WR, MACD, KDJ, CCI

_EM_FIELDS2 = "f51,f52,f53,f54,f55,f56,f57"


def _em_secid(code):
    """转东方财富 secid：沪市 1.xxxxxx / 深市 0.xxxxxx"""
    c = fl._norm_code(code)
    return ("1." if c.startswith("sh") else "0.") + c[2:]


def _fetch_eastmoney(code, start, end, adjust="qfq"):
    """东方财富日 K（默认前复权），返回原始列 DataFrame（date/open/close/high/low/volume/amount）。"""
    fqt = {"": 0, "qfq": 1, "hfq": 2}.get(adjust, 1)
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
           f"secid={_em_secid(code)}&fields1=f1,f2,f3,f4,f5,f6"
           f"&fields2={_EM_FIELDS2}&klt=101&fqt={fqt}"
           f"&beg={str(start).replace('-', '')}&end={str(end).replace('-', '')}")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"})
    d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore"))
    klines = (d.get("data") or {}).get("klines") or []
    rows = [ln.split(",") for ln in klines]
    return pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume", "amount"])


def _load_ohlcv(code, start, end, adjust="qfq", source="auto"):
    """
    取日 K，返回 index=date、列 open/high/low/close/volume 的 float DataFrame。
    source: 'auto'（默认，腾讯优先、失败自动切东财）/ 'tencent' / 'eastmoney'。
    说明：腾讯 fqkline 单次上限约 320 根；东财可返回更长区间且支持前/后复权。
    """
    df = None
    if source in ("auto", "tencent"):
        try:
            df = fl._fetch_kline(code, start, end, adjust)
        except Exception:
            df = None
    if (df is None or df.empty) and source in ("auto", "eastmoney"):
        try:
            df = _fetch_eastmoney(code, start, end, adjust)
        except Exception:
            df = None
    if df is None or df.empty:
        return pd.DataFrame()
    df["date"] = pd.to_datetime(df["date"])
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date").sort_index()


# ---------------------------------------------------------------------------
# 机构活跃度 / 紫柱
# ---------------------------------------------------------------------------
# 校准后的分级阈值（基于 2025-2026 六只样本 1902 个交易日的活跃度分布）
THR_PURPLE = 0.0    # 紫柱：机构开始活跃   ~48%
THR_RED = 30.0      # 强势线：机构强势参与 ~33%
THR_BULL = 68.0     # 大牛线：机构高度参与 ~13%


def purple_bar(code, start, end, adjust="qfq", version="tdx",
               thr_purple=THR_PURPLE, thr_red=THR_RED, thr_bull=THR_BULL):
    """
    机构活跃度紫柱复刻。

    version:
      'tdx'（默认，同花顺指标平台「机构123」口径）：活跃度 = RSI(3) - WR(3)，均值≈0
      'fast'：活跃度 = RSI(2) - WR(2)（更灵敏，噪声略大）

    分级（默认阈值）：
      is_purple 活跃度 > 0   机构开始活跃（约 48% 时间）
      is_red    活跃度 >= 30 站上强势线（约 33%）
      is_bull   活跃度 >= 68 突破大牛线（约 13%，少数强势）

    返回 DataFrame(index=date)：active / is_purple / is_red / is_bull
    """
    df = _load_ohlcv(code, start, end, adjust)
    if df.empty:
        return df
    C = df["close"].values
    H = df["high"].values
    L = df["low"].values

    if version == "fast":
        active = RSI(C, 2) - WR(C, H, L, 2)
    else:
        active = RSI(C, 3) - WR(C, H, L, 3)

    active = np.asarray(active, dtype=float)
    out = pd.DataFrame({
        "active": active,
        "is_purple": active > thr_purple,
        "is_red": active >= thr_red,
        "is_bull": active >= thr_bull,
    }, index=df.index)
    return out


# ---------------------------------------------------------------------------
# GS 趋势信号
# ---------------------------------------------------------------------------
def gs_signal(code, start, end, adjust="qfq", mode="trend", ma_n=20, slope_n=5):
    """
    GS 趋势信号复刻。

    mode='trend'（默认，回测区分度最佳）：
        G = 收盘 > MA(ma_n) 且 MA(ma_n) 较 slope_n 日前上升  （上涨趋势）
        S = 收盘 < MA(ma_n) 且 MA(ma_n) 较 slope_n 日前下降  （下跌趋势/警惕风险）
        其余 = ''（趋势不明）
        回测：G 后 5 日超额 +0.59%，S 后 -0.75%，G-S 差 +1.34%。
    mode='vote'（三指标投票，⚠️ 回测无区分度，仅状态描述）：
        score = (C>MA10) + (K>=D) + (MACD>0)；3->G，2->S

    返回 DataFrame(index=date)：
      trend 模式：signal / c_gt_ma / ma_up / ma
      vote  模式：score / signal / c_gt_ma / k_ge_d / macd_gt_0 / cci
    """
    df = _load_ohlcv(code, start, end, adjust)
    if df.empty:
        return df
    C = df["close"].values
    H = df["high"].values
    L = df["low"].values

    if mode == "vote":
        ma = np.asarray(MA(C, 10), dtype=float)
        _, _, macd = MACD(C)
        k, d, _ = KDJ(C, H, L)
        cci = np.asarray(CCI(C, H, L, 14), dtype=float)
        c1 = np.nan_to_num(C, nan=0.0) > np.nan_to_num(ma, nan=np.inf)
        c2 = np.nan_to_num(np.asarray(k), nan=-1e9) >= np.nan_to_num(np.asarray(d), nan=1e9)
        c3 = np.nan_to_num(np.asarray(macd), nan=0.0) > 0
        score = c1.astype(int) + c2.astype(int) + c3.astype(int)
        sig = np.where(score == 3, "G", np.where(score == 2, "S", ""))
        return pd.DataFrame({
            "score": score, "signal": sig,
            "c_gt_ma": c1, "k_ge_d": c2, "macd_gt_0": c3, "cci": cci,
        }, index=df.index)

    # trend 模式（默认）
    ma = np.asarray(MA(C, ma_n), dtype=float)
    ma_prev = np.asarray(REF(MA(C, ma_n), slope_n), dtype=float)
    c_gt = np.nan_to_num(C, nan=0.0) > np.nan_to_num(ma, nan=np.inf)
    c_lt = np.nan_to_num(C, nan=0.0) < np.nan_to_num(ma, nan=-np.inf)
    ma_up = np.nan_to_num(ma, nan=0.0) > np.nan_to_num(ma_prev, nan=0.0)
    ma_dn = np.nan_to_num(ma, nan=0.0) < np.nan_to_num(ma_prev, nan=0.0)
    g = c_gt & ma_up
    s = c_lt & ma_dn
    sig = np.where(g, "G", np.where(s, "S", ""))
    return pd.DataFrame({
        "signal": sig, "c_gt_ma": c_gt, "ma_up": ma_up, "ma": ma,
    }, index=df.index)


# ---------------------------------------------------------------------------
# 便捷：最新状态摘要（供决策先锋打分直接消费）
# ---------------------------------------------------------------------------
def latest_state(code, start=None, end=None, adjust="qfq", gs_mode="trend"):
    """返回最新交易日的紫柱 + GS 状态摘要 dict。"""
    if end is None:
        end = pd.Timestamp.today().strftime("%Y-%m-%d")
    if start is None:
        start = (pd.Timestamp(end) - pd.Timedelta(days=500)).strftime("%Y-%m-%d")
    pb = purple_bar(code, start, end, adjust)
    gs = gs_signal(code, start, end, adjust, mode=gs_mode)
    if pb.empty or gs.empty:
        return {}
    last = pb.index[-1]
    p = pb.loc[last]
    g = gs.loc[last]
    return {
        "date": str(last.date()),
        "active": round(float(p["active"]), 2),
        "is_purple": bool(p["is_purple"]),
        "is_red": bool(p["is_red"]),
        "is_bull": bool(p["is_bull"]),
        "gs_signal": str(g["signal"]) if "signal" in g else "",
        "c_gt_ma": bool(g["c_gt_ma"]) if "c_gt_ma" in g else None,
        "gs_mode": gs_mode,
    }


if __name__ == "__main__":
    import sys
    code = sys.argv[1] if len(sys.argv) > 1 else "600584.SH"
    print("latest_state:", latest_state(code))
