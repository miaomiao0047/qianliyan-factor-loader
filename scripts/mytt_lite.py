# -*- coding: utf-8 -*-
"""
mytt_lite.py — 决策先锋复刻所需的麦语言函数子集
=================================================
来源：精简自开源库 MyTT (https://github.com/mpquant/MyTT)。
MyTT 把通达信/同花顺/麦语言指标公式最简移植到 Python，官方称与同花顺结果
一致到小数点后 2 位。本文件只保留决策先锋复刻用到的函数，保持与原实现一致。

⚠️ 许可证（2026-11-29 核对更正）：
   原记录曾写「MIT License」，**这是错的**。MyTT 仓库 README 的 license badge
   指向 GPL，且仓库**未附 LICENSE 文本文件**（GitHub 自动识别为 None）。
   因此本文件应视为 **GPL 衍生作品**，不是 MIT；对外分发须遵循 GPL，
   不得标注为 MIT。参考：https://github.com/mpquant/MyTT

注意：SMA 为中国式递归 SMA（与通达信/同花顺一致），非普通移动平均。
"""
import numpy as np
import pandas as pd


def RD(N, D=3):
    return np.round(N, D)


def ABS(S):
    return np.abs(S)


def MAX(S1, S2):
    return np.maximum(S1, S2)


def MIN(S1, S2):
    return np.minimum(S1, S2)


def MA(S, N):
    """N 日简单移动平均"""
    return pd.Series(S).rolling(N).mean().values


def REF(S, N=1):
    """序列下移 N（取 N 日前的值，产生 NaN）"""
    return pd.Series(S).shift(N).values


def IF(S_BOOL, S_TRUE, S_FALSE):
    return np.where(S_BOOL, S_TRUE, S_FALSE)


def SUM(S, N):
    return pd.Series(S).rolling(N).sum().values


def HHV(S, N):
    return pd.Series(S).rolling(N).max().values


def LLV(S, N):
    return pd.Series(S).rolling(N).min().values


def EMA(S, N):
    return pd.Series(S).ewm(span=N, adjust=False).mean().values


def SMA(S, N, M=1):
    """中国式 SMA：Y[i] = (M*X[i] + (N-M)*Y[i-1]) / N（与通达信/同花顺一致）"""
    S = np.asarray(S, dtype=float)
    K = pd.Series(S).rolling(N).mean().values.copy()
    for i in range(N + 1, len(S)):
        K[i] = (M * S[i] + (N - M) * K[i - 1]) / N
    return K


def AVEDEV(S, N):
    return pd.Series(S).rolling(N).apply(lambda x: np.abs(x - x.mean()).mean()).values


def COUNT(S_BOOL, N):
    return SUM(np.asarray(S_BOOL, dtype=float), N)


def CROSS(S1, S2):
    CROSS_BOOL = IF(np.asarray(S1) > np.asarray(S2), True, False)
    return COUNT(CROSS_BOOL, 2) == 1


# ---------------------- 具体指标 ----------------------
def MACD(CLOSE, SHORT=12, LONG=26, M=9):
    DIF = EMA(CLOSE, SHORT) - EMA(CLOSE, LONG)
    DEA = EMA(DIF, M)
    MACD = (DIF - DEA) * 2
    return DIF, DEA, MACD


def KDJ(CLOSE, HIGH, LOW, N=9, M1=3, M2=3):
    rng = HHV(HIGH, N) - LLV(LOW, N)
    RSV = np.where(rng == 0, 50.0, (CLOSE - LLV(LOW, N)) / rng * 100)
    K = EMA(RSV, (M1 * 2 - 1))
    D = EMA(K, (M2 * 2 - 1))
    J = K * 3 - D * 2
    return K, D, J


# ---------------------------------------------------------------------------
# 除零防护（本项目修复，原版 MyTT 无此保护）
# ---------------------------------------------------------------------------
# 原版 MyTT 的 RSI/WR/KDJ/CCI 直接相除，未处理分母为 0 的情形。
# 触发场景：一字板连板、长期停牌复牌前后、超低流动性个股的窗口内价格完全不动，
# 此时 HHV(HIGH,N)==LLV(LOW,N)，WR 分母为 0 → 除零 → inf/NaN。
# 后果：活跃度 = RSI - WR 变 NaN → 紫柱/强势/大牛三档全部失效（NaN 参与比较恒为 False），
# 信号静默丢失，且只在特定标的上出现，很难排查。
# 处理：分母为 0 时返回**中性值 50**，使 活跃度 = 50 - 50 = 0，不产生紫柱——
# 语义正确（价格完全不动 = 无活跃度），且不污染正常样本（正常时分母非 0，结果不变）。

def RSI(CLOSE, N=24):
    DIF = CLOSE - REF(CLOSE, 1)
    up, dn = np.asarray(SMA(MAX(DIF, 0), N), float), np.asarray(SMA(ABS(DIF), N), float)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = up / dn * 100
    return pd.Series(np.where(dn == 0, 50.0, val),
                     index=CLOSE.index if hasattr(CLOSE, "index") else None)


def WR(CLOSE, HIGH, LOW, N=10):
    """威廉指标 W&R（0-100，越小越强）。分母为 0 时返回 50（中性）。"""
    hh = np.asarray(HHV(HIGH, N), float)
    rng = hh - np.asarray(LLV(LOW, N), float)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = (hh - np.asarray(CLOSE, float)) / rng * 100
    return pd.Series(np.where(rng == 0, 50.0, val),
                     index=CLOSE.index if hasattr(CLOSE, "index") else None)


def CCI(CLOSE, HIGH, LOW, N=14):
    TP = (HIGH + LOW + CLOSE) / 3
    md = np.asarray(AVEDEV(TP, N), float)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = (np.asarray(TP, float) - np.asarray(MA(TP, N), float)) / (0.015 * md)
    return pd.Series(np.where(md == 0, 0.0, val),
                     index=CLOSE.index if hasattr(CLOSE, "index") else None)
