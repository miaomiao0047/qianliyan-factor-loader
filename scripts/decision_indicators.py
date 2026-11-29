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
    分级阈值按 2025-01~2026-11 六只样本 2724 个交易日全分布校准：
    紫柱>0 ≈48.6% / 强势线>=30 ≈33.8% / 大牛线>=68 ≈12.4%。
    原作只给 0 与 68 两条线，**30 是本项目回测自定的，非同花顺口径**。
  * GS：产品页定义为「G=趋势启动，S=趋势可能结束，G区间/S区间」。本模块用
    **趋势方向法**：G=收盘>MA20且MA20上升，S=收盘<MA20且MA20下降。
    另保留 mode='vote'（三指标投票），回测无区分度，仅作状态描述。
  * 数据源：腾讯免费日 K / 东财 push2his 日 K，前复权。

回测校准结论（2025-01-01~2026-11-28，6 只样本：茅台/长电/华工/宁德/平安银行/中国平安，
东财前复权 461 根/只，5 日持有，超额=减该票全样本 5 日均值）：
  - 紫柱：三档占比 48.6% / 33.8% / 12.4%，递减合理。
    前瞻 5 日超额 +0.09% / +0.13% / +0.47%，方向单调但幅度很小；
    拆子区间看，递增性只在 2026 年像样（+0.14/+0.42/+0.96），2025 年三档都≈0
    （-0.01/-0.16/-0.01）。
    → **弱信号**，只能当筛子里的一个加分项，不能单指标决策。
  - GS(trend)：完整区间 G-S 差 +0.82%（G +0.31% / S -0.52%），
    子区间 +0.40%~+0.93%，且「空档」超额 +0.21% 不低于 G 组 → **弱区分度**。
    原文档写的 +1.34% 已收回：那个数来自腾讯**被截断的 313 根短窗口**
    （同一时段在截断样本上 G-S 会虚高到 +2.82%）。
  - GS(vote)：G 与 S 超额几乎相同，无预测力，已降级为可选。

⚠️ 2026-11-29 审计修正（三处，详见资料库 00-patches/）：
  1. mytt_lite 的 SMA 曾是自造实现 → 活跃度单日最大偏 9.96（中位 0.00、
     均值 0.03，属零星日而非系统性偏移；三档占比几乎不变）。
     已恢复原版 ewm(alpha=M/N)，并把「加固层」与「原版层」物理隔离。
  2. WR 少了 N1 参数、只返回单值（原版返回 WR/WR1 双值）→ 已补齐并适配调用。
  3. 腾讯日 K 单次上限 320 根且**静默截断**：请求 2025-01-01 起实际只给到
     2025-08-04 起（少 7 个月），会把回测结论整体带偏。
     已在 _load_ohlcv 加覆盖校验，长区间改走东财。

用法：
    import decision_indicators as di
    pb = di.purple_bar('600584.SH', '2025-01-01', '2026-11-28')   # 紫柱
    gs = di.gs_signal('600584.SH', '2025-01-01', '2026-11-28')     # GS 信号（趋势方向法）
    st = di.latest_state('600584.SH')                              # 最新状态摘要
"""
import json
import urllib.request
import warnings

import numpy as np
import pandas as pd

import factor_loader as fl
# 这里一律用 *_safe 加固版：原版 RSI/WR 在「价格完全不动」时分母为 0 → NaN，
# 会让活跃度整条失效。*_safe 只在分母恰为 0 时给中性值，其余位置与原版一致
# （差异仅 RD 取整级 <=5e-4），详见 mytt_lite.py 第 B 段说明。
from mytt_lite import MA, REF, MACD, RSI_safe, WR_safe, KDJ_safe, CCI_safe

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


_COVER_TOL_DAYS = 20   # 判定「取数是否覆盖到请求起点」的容差（跨长假最多约 9 天）


def _normalize_kline(df):
    """统一成 index=date、列 open/high/low/close/volume 的 float DataFrame"""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date").sort_index()


def _load_ohlcv(code, start, end, adjust="qfq", source="auto"):
    """
    取日 K，返回 index=date、列 open/high/low/close/volume 的 float DataFrame。

    source: 'auto'（默认）/ 'tencent' / 'eastmoney'。

    ⚠️ 2026-11-29 审计修正 —— 腾讯接口单次上限约 320 根，**且会静默截断**：
       请求 2025-01-01~2026-11-28（约 461 个交易日）实际只返回 2025-08-04 起的
       320 根，比请求少 7 个月，调用方毫无察觉（早期版本默认走腾讯，就是这个坑）。
       现在的规则：
         1) 请求跨度 > 400 自然日 → 直接用东财（能覆盖长区间，已验证 461 根）；
         2) 否则腾讯优先，但**必须校验覆盖**：若返回首日比请求起点晚 20 天以上，
            自动改取东财；两家都覆盖不到时，保留起得最早的那份并置 truncated。
       结果 DataFrame 的 .attrs 里带 source / requested_start / actual_start /
       truncated，调用方可据此判断，不要假设「请求多久就拿到多久」。
    """
    fetchers = {
        "tencent": lambda: fl._fetch_kline(code, start, end, adjust),
        "eastmoney": lambda: _fetch_eastmoney(code, start, end, adjust),
    }
    if source == "auto":
        span = (pd.Timestamp(end) - pd.Timestamp(start)).days
        order = ["eastmoney", "tencent"] if span > 400 else ["tencent", "eastmoney"]
    elif source in fetchers:
        order = [source]
    else:
        raise ValueError(f"source 只能是 auto/tencent/eastmoney，收到 {source!r}")

    want = pd.Timestamp(start)
    best = None   # (df, name)
    for name in order:
        try:
            df = fetchers[name]()
        except Exception:
            df = None
        if df is None or df.empty:
            continue
        df = _normalize_kline(df)
        if best is None or df.index[0] < best[0].index[0]:
            best = (df, name)
        if df.index[0] <= want + pd.Timedelta(days=_COVER_TOL_DAYS):
            break          # 已覆盖到请求起点，不必再换源

    if best is None:
        return pd.DataFrame()

    df, used = best
    truncated = df.index[0] > want + pd.Timedelta(days=_COVER_TOL_DAYS)
    if truncated:
        warnings.warn(
            f"{code} 请求起点 {want.date()}，但 {used} 最早只到 {df.index[0].date()}"
            f"（{len(df)} 根），区间实际被截短", RuntimeWarning, stacklevel=2)
    df.attrs.update(source=used, requested_start=str(want.date()),
                    actual_start=str(df.index[0].date()), truncated=bool(truncated))
    return df


# ---------------------------------------------------------------------------
# 机构活跃度 / 紫柱
# ---------------------------------------------------------------------------
# 校准后的分级阈值（基于 2025-01~2026-11 六只样本 2724 个交易日的活跃度分布，
# 2026-11-29 用修正后的 RSI/WR + 东财完整数据重跑复核：48.6% / 33.8% / 12.4%）
THR_PURPLE = 0.0    # 紫柱：机构开始活跃   ~48.6%
THR_RED = 30.0      # 强势线：机构强势参与 ~33.8%
THR_BULL = 68.0     # 大牛线：机构高度参与 ~12.4%


def _active_series(df, version="tdx"):
    """由 OHLCV 直接算活跃度（纯计算，不发请求）。供 purple_bar / latest_state 复用。"""
    C = df["close"].values
    H = df["high"].values
    L = df["low"].values
    # WR_safe 与原版 WR 一样返回 (WR, WR1) 两个值，取第一个
    if version == "fast":
        return np.asarray(RSI_safe(C, 2) - WR_safe(C, H, L, 2)[0], dtype=float)
    return np.asarray(RSI_safe(C, 3) - WR_safe(C, H, L, 3)[0], dtype=float)


def _purple_frame(df, version="tdx", thr_purple=THR_PURPLE,
                  thr_red=THR_RED, thr_bull=THR_BULL):
    """由 OHLCV 组装紫柱 DataFrame（纯计算）"""
    active = _active_series(df, version)
    out = pd.DataFrame({
        "active": active,
        "is_purple": active > thr_purple,
        "is_red": active >= thr_red,
        "is_bull": active >= thr_bull,
    }, index=df.index)
    out.attrs.update(df.attrs)
    return out


def purple_bar(code, start, end, adjust="qfq", version="tdx",
               thr_purple=THR_PURPLE, thr_red=THR_RED, thr_bull=THR_BULL,
               source="auto"):
    """
    机构活跃度紫柱复刻。

    version:
      'tdx'（默认，同花顺指标平台「机构123」口径）：活跃度 = RSI(3) - WR(3)，均值≈0
      'fast'：活跃度 = RSI(2) - WR(2)（更灵敏，噪声略大）
    source:
      'auto'（默认）/ 'tencent' / 'eastmoney'，长区间建议直接给 'eastmoney'，
      原因见 _load_ohlcv 的说明（腾讯单次上限约 320 根且会静默截断）。

    分级（默认阈值）：
      is_purple 活跃度 > 0   机构开始活跃（约 48.6% 时间）
      is_red    活跃度 >= 30 站上强势线（约 33.8%）
      is_bull   活跃度 >= 68 突破大牛线（约 12.4%，少数强势）

    返回 DataFrame(index=date)：active / is_purple / is_red / is_bull
    （.attrs 透传数据源与区间覆盖信息，见 _load_ohlcv）
    """
    df = _load_ohlcv(code, start, end, adjust, source=source)
    if df.empty:
        return df
    return _purple_frame(df, version, thr_purple, thr_red, thr_bull)


# ---------------------------------------------------------------------------
# GS 趋势信号
# ---------------------------------------------------------------------------
def gs_signal(code, start, end, adjust="qfq", mode="trend", ma_n=20, slope_n=5,
              source="auto"):
    """
    GS 趋势信号复刻。

    mode='trend'（默认）：
        G = 收盘 > MA(ma_n) 且 MA(ma_n) 较 slope_n 日前上升  （上涨趋势）
        S = 收盘 < MA(ma_n) 且 MA(ma_n) 较 slope_n 日前下降  （下跌趋势/警惕风险）
        其余 = ''（趋势不明）

        ⚠️ 区分度口径更正（2026-11-29 重跑，替换原先写的「G-S 差 +1.34%」）：
           6 只样本、东财前复权、5 日持有，完整区间 G-S 差 **+0.82%**
           （G +0.31% / S -0.52%）；子区间 +0.40% ~ +0.93%；
           「空档」（趋势不明）超额 +0.21%，并不低于 G 组。
           结论：**弱区分度**，只能当趋势状态描述，不能单独当买入信号。
           原 +1.34% 已收回——那个数来自腾讯被截断的 313 根短窗口，
           同一时段在截断样本上 G-S 会虚高到 +2.82%。
    mode='vote'（三指标投票，⚠️ 回测无区分度，仅状态描述）：
        score = (C>MA10) + (K>=D) + (MACD>0)；3->G，2->S

    返回 DataFrame(index=date)：
      trend 模式：signal / c_gt_ma / ma_up / ma
      vote  模式：score / signal / c_gt_ma / k_ge_d / macd_gt_0 / cci
    """
    df = _load_ohlcv(code, start, end, adjust, source=source)
    if df.empty:
        return df
    return _gs_frame(df, mode=mode, ma_n=ma_n, slope_n=slope_n)


def _gs_frame(df, mode="trend", ma_n=20, slope_n=5):
    """由 OHLCV 算 GS 信号（纯计算，不发请求）"""
    C = df["close"].values
    H = df["high"].values
    L = df["low"].values

    if mode == "vote":
        ma = np.asarray(MA(C, 10), dtype=float)
        _, _, macd = MACD(C)
        k, d, _ = KDJ_safe(C, H, L)
        cci = np.asarray(CCI_safe(C, H, L, 14), dtype=float)
        c1 = np.nan_to_num(C, nan=0.0) > np.nan_to_num(ma, nan=np.inf)
        c2 = np.nan_to_num(np.asarray(k), nan=-1e9) >= np.nan_to_num(np.asarray(d), nan=1e9)
        c3 = np.nan_to_num(np.asarray(macd), nan=0.0) > 0
        score = c1.astype(int) + c2.astype(int) + c3.astype(int)
        sig = np.where(score == 3, "G", np.where(score == 2, "S", ""))
        out = pd.DataFrame({
            "score": score, "signal": sig,
            "c_gt_ma": c1, "k_ge_d": c2, "macd_gt_0": c3, "cci": cci,
        }, index=df.index)
        out.attrs.update(df.attrs)
        return out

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
    out = pd.DataFrame({
        "signal": sig, "c_gt_ma": c_gt, "ma_up": ma_up, "ma": ma,
    }, index=df.index)
    out.attrs.update(df.attrs)
    return out


# ---------------------------------------------------------------------------
# 便捷：最新状态摘要（供决策先锋打分直接消费）
# ---------------------------------------------------------------------------
def latest_state(code, start=None, end=None, adjust="qfq", gs_mode="trend",
                 source="auto"):
    """
    返回最新交易日的紫柱 + GS 状态摘要 dict。

    只发一次取数请求（紫柱与 GS 共用同一份 OHLCV），且摘要里带 data_source /
    range_ok，方便判断是否拿到了完整区间（见 _load_ohlcv 的截断说明）。
    """
    if end is None:
        end = pd.Timestamp.today().strftime("%Y-%m-%d")
    if start is None:
        start = (pd.Timestamp(end) - pd.Timedelta(days=500)).strftime("%Y-%m-%d")
    df = _load_ohlcv(code, start, end, adjust, source=source)
    if df.empty:
        return {}
    pb = _purple_frame(df)
    gs = _gs_frame(df, mode=gs_mode)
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
        "data_source": df.attrs.get("source"),
        "actual_start": df.attrs.get("actual_start"),
        "range_ok": not df.attrs.get("truncated", False),
    }


if __name__ == "__main__":
    import sys
    code = sys.argv[1] if len(sys.argv) > 1 else "600584.SH"
    print("latest_state:", latest_state(code))
