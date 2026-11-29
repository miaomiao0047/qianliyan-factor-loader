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
    RSV = (CLOSE - LLV(LOW, N)) / (HHV(HIGH, N) - LLV(LOW, N)) * 100
    K = EMA(RSV, (M1 * 2 - 1))
    D = EMA(K, (M2 * 2 - 1))
    J = K * 3 - D * 2
    return K, D, J


def RSI(CLOSE, N=24):
    DIF = CLOSE - REF(CLOSE, 1)
    return SMA(MAX(DIF, 0), N) / SMA(ABS(DIF), N) * 100


def WR(CLOSE, HIGH, LOW, N=10):
    """威廉指标 W&R（0-100，越小越强）"""
    return (HHV(HIGH, N) - CLOSE) / (HHV(HIGH, N) - LLV(LOW, N)) * 100


def CCI(CLOSE, HIGH, LOW, N=14):
    TP = (HIGH + LOW + CLOSE) / 3
    return (TP - MA(TP, N)) / (0.015 * AVEDEV(TP, N))
