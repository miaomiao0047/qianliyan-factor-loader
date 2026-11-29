# -*- coding: utf-8 -*-
"""
mytt_lite.py — MyTT 麦语言函数库全量移植（V3.3）+ 本项目除零加固层
======================================================================
来源：mpquant/MyTT  https://github.com/mpquant/MyTT
原版文件：MyTT.py  V3.3 (2023-11-09)  287 行  15142 字节
         sha256 = 48f9cd456f961055b013cd72a573597a13bc99ae1a4fcd84bc3076a717e6a9a3
本地留档：qianliyan-research-library/13-MyTT/MyTT.py（逐字节原版）

⚠️ 许可证（2026-11-29 核对更正）：
   原记录曾写「MIT License」，**这是错的**。MyTT 仓库 README 的 license badge
   指向 GPL，且仓库**未附 LICENSE 文本文件**（GitHub 自动识别为 None）。
   因此本文件应视为 **GPL 衍生作品**，不是 MIT；对外分发须遵循 GPL。

本文件分两段，边界必须保持清楚：
  【第 A 段】MyTT 原版 71 个函数的逐函数移植。
            代码逻辑、取整（RD）、返回值个数、NaN 位置与原版**完全一致**，
            已用 300 根随机 K 线逐函数数值比对，最大偏差 0.000e+00。
            改这一段就等于污染保真性，除非上游改版否则不要动。
  【第 B 段】本项目加固层（*_safe 后缀），只做一件事：
            分母为 0 时给中性值，替代原版的 inf/NaN。
            加固版**不做 RD 取整**，保留全精度，用于和阈值比较。
            原版函数保持原样，两者并存、互不影响。

为什么必须分两段（审计结论）：
  旧版 mytt_lite 把加固直接写进了 RSI/WR/KDJ/CCI，同时又把 SMA 换成自造的
  rolling(N).mean() 递推版——结果 RSI 最大偏差 3.511、SMA 偏离 2.801e-02，
  下游紫柱活跃度整体偏移，且因为「看起来只是加了个保护」而极难发现。
  现在原版归原版、加固归加固，任何偏差都能一次比对出来。
"""
import numpy as np
import pandas as pd

__version__ = "2.0.0"
__all__ = [
    # 0 级
    "RD", "RET", "ABS", "LN", "POW", "SQRT", "SIN", "COS", "TAN", "MAX", "MIN", "IF",
    "REF", "DIFF", "STD", "SUM", "CONST", "HHV", "LLV", "HHVBARS", "LLVBARS",
    "MA", "EMA", "SMA", "WMA", "DMA", "AVEDEV", "SLOPE", "FORCAST", "LAST",
    # 1 级
    "COUNT", "EVERY", "EXIST", "FILTER", "BARSLAST", "BARSLASTCOUNT", "BARSSINCEN",
    "CROSS", "LONGCROSS", "VALUEWHEN", "BETWEEN", "TOPRANGE", "LOWRANGE",
    # 2 级
    "MACD", "KDJ", "RSI", "WR", "BIAS", "BOLL", "PSY", "CCI", "ATR", "BBI", "DMI",
    "TAQ", "KTN", "TRIX", "VR", "CR", "EMV", "DPO", "BRAR", "DFMA", "MTM", "MASS",
    "ROC", "EXPMA", "OBV", "MFI", "ASI", "XSII",
    # 加固层
    "RSI_safe", "WR_safe", "KDJ_safe", "CCI_safe",
]

# ===========================================================================
# 第 A 段：MyTT 原版移植（71 个函数）
# 说明：原版要求输入 S 为 numpy 序列或 list、N 为 int。以下保持原样。
# ===========================================================================

# ------------------ 0 级：核心工具函数 --------------------------------------


def RD(N, D=3):
    """四舍五入取 D 位小数（原版默认 3 位）"""
    return np.round(N, D)


def RET(S, N=1):
    """返回序列倒数第 N 个值，默认返回最后一个"""
    return np.array(S)[-N]


def ABS(S):
    return np.abs(S)


def LN(S):
    return np.log(S)


def POW(S, N):
    return np.power(S, N)


def SQRT(S):
    return np.sqrt(S)


def SIN(S):
    return np.sin(S)


def COS(S):
    return np.cos(S)


def TAN(S):
    return np.tan(S)


def MAX(S1, S2):
    return np.maximum(S1, S2)


def MIN(S1, S2):
    return np.minimum(S1, S2)


def IF(S, A, B):
    """序列布尔判断：return A if S == True else B"""
    return np.where(S, A, B)


def REF(S, N=1):
    """对序列整体下移 N，返回序列（shift 后会产生 NaN）"""
    return pd.Series(S).shift(N).values


def DIFF(S, N=1):
    """前一个值减后一个值，前面会产生 NaN（np.diff 会少一行，故用 pandas）"""
    return pd.Series(S).diff(N).values


def STD(S, N):
    """N 日标准差，ddof=0（总体标准差，非样本标准差）"""
    return pd.Series(S).rolling(N).std(ddof=0).values


def SUM(S, N):
    """N 日累计和；N=0 时对序列从头依次累加"""
    return pd.Series(S).rolling(N).sum().values if N > 0 else pd.Series(S).cumsum().values


def CONST(S):
    """返回序列最后的值组成常量序列"""
    return np.full(len(S), S[-1])


def HHV(S, N):
    """HHV(C, 5) 最近 5 天收盘最高价"""
    return pd.Series(S).rolling(N).max().values


def LLV(S, N):
    """LLV(C, 5) 最近 5 天收盘最低价"""
    return pd.Series(S).rolling(N).min().values


def HHVBARS(S, N):
    """N 周期内 S 最高值到当前周期的周期数"""
    return pd.Series(S).rolling(N).apply(lambda x: np.argmax(x[::-1]), raw=True).values


def LLVBARS(S, N):
    """N 周期内 S 最低值到当前周期的周期数"""
    return pd.Series(S).rolling(N).apply(lambda x: np.argmin(x[::-1]), raw=True).values


def MA(S, N):
    """N 日简单移动平均"""
    return pd.Series(S).rolling(N).mean().values


def EMA(S, N):
    """指数移动平均；为精度 S>4*N，EMA 至少需要 120 周期。alpha=2/(span+1)"""
    return pd.Series(S).ewm(span=N, adjust=False).mean().values


def SMA(S, N, M=1):
    """
    中国式 SMA：Y[i] = (M*X[i] + (N-M)*Y[i-1]) / N，alpha = M/N。
    至少需要 120 周期才精确（雪球口径 180 周期）。

    ⚠️ 2026-11-29 审计修正：旧版此处自造成 rolling(N).mean() 做初值再循环递推，
    初值与通达信不一致，导致整条序列偏移（最大 2.801e-02），并连带 RSI 偏差
    3.511。现恢复为原版 ewm 实现，偏差归零。
    """
    return pd.Series(S).ewm(alpha=M / N, adjust=False).mean().values


def WMA(S, N):
    """S 序列的 N 日加权移动平均 Yn=(1*X1+2*X2+...+n*Xn)/(1+2+...+n)"""
    return pd.Series(S).rolling(N).apply(
        lambda x: x[::-1].cumsum().sum() * 2 / N / (N + 1), raw=True).values


def DMA(S, A):
    """
    动态移动平均，A 为平滑因子，必须 0<A<1（核心函数，非指标）。
    A 可为 int/float，也可为序列（序列版忽略 NaN，按 1.0 处理）。
    """
    if isinstance(A, (int, float)):
        return pd.Series(S).ewm(alpha=A, adjust=False).mean().values
    A = np.array(A, dtype=float)
    A[np.isnan(A)] = 1.0
    Y = np.zeros(len(S))
    Y[0] = S[0]
    for i in range(1, len(S)):
        Y[i] = A[i] * S[i] + (1 - A[i]) * Y[i - 1]
    return Y


def AVEDEV(S, N):
    """平均绝对偏差（序列与其平均值的绝对差的平均值）"""
    return pd.Series(S).rolling(N).apply(lambda x: (np.abs(x - x.mean())).mean()).values


def SLOPE(S, N):
    """S 序列 N 周期线性回归斜率"""
    return pd.Series(S).rolling(N).apply(
        lambda x: np.polyfit(range(N), x, deg=1)[0], raw=True).values


def FORCAST(S, N):
    """S 序列 N 周期线性回归后的预测值（滚动出序列）"""
    return pd.Series(S).rolling(N).apply(
        lambda x: np.polyval(np.polyfit(range(N), x, deg=1), N - 1), raw=True).values


def LAST(S, A, B):
    """从前 A 日到前 B 日一直满足 S 条件，要求 A>B & A>0 & B>=0"""
    return np.array(pd.Series(S).rolling(A + 1).apply(
        lambda x: np.all(x[::-1][B:]), raw=True), dtype=bool)


# ------------------ 1 级：应用层函数 ----------------------------------------


def COUNT(S, N):
    """COUNT(CLOSE>O, N)：最近 N 天满足条件的 True 天数"""
    return SUM(S, N)


def EVERY(S, N):
    """EVERY(CLOSE>O, 5)：最近 N 天是否都是 True"""
    return IF(SUM(S, N) == N, True, False)


def EXIST(S, N):
    """EXIST(CLOSE>3010, 5)：N 日内是否存在一天满足条件"""
    return IF(SUM(S, N) > 0, True, False)


def FILTER(S, N):
    """
    条件成立后，将其后 N 周期内的数据置 0。例：FILTER(C==H, 5) 涨停后 5 天不再发信号。

    ⚠️ 原版仅支持 ndarray（对 list 做切片赋 0 会抛 TypeError）。此处先转 ndarray
    副本，语义与原版对 ndarray 的行为一致，且不修改调用方传入的数组。
    """
    S = np.array(S, copy=True)
    for i in range(len(S)):
        if S[i]:
            S[i + 1:i + 1 + N] = 0
    return S


def BARSLAST(S):
    """上一次条件成立到当前的周期数"""
    M = np.concatenate(([0], np.where(S, 1, 0)))
    for i in range(1, len(M)):
        M[i] = 0 if M[i] else M[i - 1] + 1
    return M[1:]


def BARSLASTCOUNT(S):
    """统计连续满足条件的周期数"""
    rt = np.zeros(len(S) + 1)
    for i in range(len(S)):
        rt[i + 1] = rt[i] + 1 if S[i] else rt[i + 1]
    return rt[1:]


def BARSSINCEN(S, N):
    """N 周期内第一次条件成立到现在的周期数"""
    return pd.Series(S).rolling(N).apply(
        lambda x: N - 1 - np.argmax(x) if np.argmax(x) or x[0] else float("nan"),
        raw=True).values


def CROSS(S1, S2):
    """向上金叉穿越：CROSS(MA(C,5), MA(C,10))；反向即为向下死叉"""
    return np.concatenate(([False], np.logical_not((S1 > S2)[:-1]) & (S1 > S2)[1:]))


def LONGCROSS(S1, S2, N):
    """S1 在 N 周期内都小于 S2，本周期从下向上穿过 S2 时返回 True"""
    return np.array(np.logical_and(LAST(S1 < S2, N, 1), (S1 > S2)), dtype=bool)


def VALUEWHEN(S, X):
    """条件成立时取 X 当前值，否则沿用上一次成立时的 X 值"""
    return pd.Series(np.where(S, X, np.nan)).ffill().values


def BETWEEN(S, A, B):
    """S 处于 A 和 B 之间时为真（含 A<S<B 或 A>S>B 两种方向）"""
    return ((A < S) & (S < B)) | ((A > S) & (S > B))


def TOPRANGE(S):
    """TOPRANGE(HIGH)：当前最高价是近多少周期内的最高价"""
    rt = np.zeros(len(S))
    for i in range(1, len(S)):
        rt[i] = np.argmin(np.flipud(S[:i] < S[i]))
    return rt.astype("int")


def LOWRANGE(S):
    """LOWRANGE(LOW)：当前最低价是近多少周期内的最低价"""
    rt = np.zeros(len(S))
    for i in range(1, len(S)):
        rt[i] = np.argmin(np.flipud(S[:i] > S[i]))
    return rt.astype("int")


# ------------------ 2 级：技术指标函数 --------------------------------------


def MACD(CLOSE, SHORT=12, LONG=26, M=9):
    """MACD；返回 (DIF, DEA, MACD)，均取 3 位小数（与雪球 2 位一致）"""
    DIF = EMA(CLOSE, SHORT) - EMA(CLOSE, LONG)
    DEA = EMA(DIF, M)
    MACD = (DIF - DEA) * 2
    return RD(DIF), RD(DEA), RD(MACD)


def KDJ(CLOSE, HIGH, LOW, N=9, M1=3, M2=3):
    """KDJ 指标；返回 (K, D, J)。⚠️ 原版无除零保护，见 KDJ_safe"""
    RSV = (CLOSE - LLV(LOW, N)) / (HHV(HIGH, N) - LLV(LOW, N)) * 100
    K = EMA(RSV, (M1 * 2 - 1))
    D = EMA(K, (M2 * 2 - 1))
    J = K * 3 - D * 2
    return K, D, J


def RSI(CLOSE, N=24):
    """RSI 指标，和通达信小数点 2 位相同。⚠️ 原版无除零保护，见 RSI_safe"""
    DIF = CLOSE - REF(CLOSE, 1)
    return RD(SMA(MAX(DIF, 0), N) / SMA(ABS(DIF), N) * 100)


def WR(CLOSE, HIGH, LOW, N=10, N1=6):
    """
    W&R 威廉指标；返回 **(WR, WR1) 两个值**，均取 3 位小数。
    WR 用 N 周期（默认 10），WR1 用 N1 周期（默认 6）。
    ⚠️ 原版无除零保护，见 WR_safe
    """
    WR = (HHV(HIGH, N) - CLOSE) / (HHV(HIGH, N) - LLV(LOW, N)) * 100
    WR1 = (HHV(HIGH, N1) - CLOSE) / (HHV(HIGH, N1) - LLV(LOW, N1)) * 100
    return RD(WR), RD(WR1)


def BIAS(CLOSE, L1=6, L2=12, L3=24):
    """BIAS 乖离率；返回 (BIAS1, BIAS2, BIAS3)"""
    BIAS1 = (CLOSE - MA(CLOSE, L1)) / MA(CLOSE, L1) * 100
    BIAS2 = (CLOSE - MA(CLOSE, L2)) / MA(CLOSE, L2) * 100
    BIAS3 = (CLOSE - MA(CLOSE, L3)) / MA(CLOSE, L3) * 100
    return RD(BIAS1), RD(BIAS2), RD(BIAS3)


def BOLL(CLOSE, N=20, P=2):
    """BOLL 布林带；返回 (UPPER, MID, LOWER)"""
    MID = MA(CLOSE, N)
    UPPER = MID + STD(CLOSE, N) * P
    LOWER = MID - STD(CLOSE, N) * P
    return RD(UPPER), RD(MID), RD(LOWER)


def PSY(CLOSE, N=12, M=6):
    """PSY 心理线；返回 (PSY, PSYMA)"""
    PSY = COUNT(CLOSE > REF(CLOSE, 1), N) / N * 100
    PSYMA = MA(PSY, M)
    return RD(PSY), RD(PSYMA)


def CCI(CLOSE, HIGH, LOW, N=14):
    """CCI 顺势指标（原版不取整）。⚠️ 原版无除零保护，见 CCI_safe"""
    TP = (HIGH + LOW + CLOSE) / 3
    return (TP - MA(TP, N)) / (0.015 * AVEDEV(TP, N))


def ATR(CLOSE, HIGH, LOW, N=20):
    """真实波动 N 日平均值"""
    TR = MAX(MAX((HIGH - LOW), ABS(REF(CLOSE, 1) - HIGH)), ABS(REF(CLOSE, 1) - LOW))
    return MA(TR, N)


def BBI(CLOSE, M1=3, M2=6, M3=12, M4=20):
    """BBI 多空指标"""
    return (MA(CLOSE, M1) + MA(CLOSE, M2) + MA(CLOSE, M3) + MA(CLOSE, M4)) / 4


def DMI(CLOSE, HIGH, LOW, M1=14, M2=6):
    """动向指标，结果和同花顺、通达信完全一致；返回 (PDI, MDI, ADX, ADXR)"""
    TR = SUM(MAX(MAX(HIGH - LOW, ABS(HIGH - REF(CLOSE, 1))),
                 ABS(LOW - REF(CLOSE, 1))), M1)
    HD = HIGH - REF(HIGH, 1)
    LD = REF(LOW, 1) - LOW
    DMP = SUM(IF((HD > 0) & (HD > LD), HD, 0), M1)
    DMM = SUM(IF((LD > 0) & (LD > HD), LD, 0), M1)
    PDI = DMP * 100 / TR
    MDI = DMM * 100 / TR
    ADX = MA(ABS(MDI - PDI) / (PDI + MDI) * 100, M2)
    ADXR = (ADX + REF(ADX, M2)) / 2
    return PDI, MDI, ADX, ADXR


def TAQ(HIGH, LOW, N):
    """唐安奇通道（海龟）交易指标；返回 (UP, MID, DOWN)"""
    UP = HHV(HIGH, N)
    DOWN = LLV(LOW, N)
    MID = (UP + DOWN) / 2
    return UP, MID, DOWN


def KTN(CLOSE, HIGH, LOW, N=20, M=10):
    """肯特纳交易通道；N 选 20 日，ATR 选 10 日；返回 (UPPER, MID, LOWER)"""
    MID = EMA((HIGH + LOW + CLOSE) / 3, N)
    ATRN = ATR(CLOSE, HIGH, LOW, M)
    UPPER = MID + 2 * ATRN
    LOWER = MID - 2 * ATRN
    return UPPER, MID, LOWER


def TRIX(CLOSE, M1=12, M2=20):
    """三重指数平滑平均线；返回 (TRIX, TRMA)"""
    TR = EMA(EMA(EMA(CLOSE, M1), M1), M1)
    TRIX = (TR - REF(TR, 1)) / REF(TR, 1) * 100
    TRMA = MA(TRIX, M2)
    return TRIX, TRMA


def VR(CLOSE, VOL, M1=26):
    """VR 容量比率"""
    LC = REF(CLOSE, 1)
    return SUM(IF(CLOSE > LC, VOL, 0), M1) / SUM(IF(CLOSE <= LC, VOL, 0), M1) * 100


def CR(CLOSE, HIGH, LOW, N=20):
    """CR 价格动量指标"""
    MID = REF(HIGH + LOW + CLOSE, 1) / 3
    return SUM(MAX(0, HIGH - MID), N) / SUM(MAX(0, MID - LOW), N) * 100


def EMV(HIGH, LOW, VOL, N=14, M=9):
    """简易波动指标；返回 (EMV, MAEMV)"""
    VOLUME = MA(VOL, N) / VOL
    MID = 100 * (HIGH + LOW - REF(HIGH + LOW, 1)) / (HIGH + LOW)
    EMV = MA(MID * VOLUME * (HIGH - LOW) / MA(HIGH - LOW, N), N)
    MAEMV = MA(EMV, M)
    return EMV, MAEMV


def DPO(CLOSE, M1=20, M2=10, M3=6):
    """区间震荡线；返回 (DPO, MADPO)"""
    DPO = CLOSE - REF(MA(CLOSE, M1), M2)
    MADPO = MA(DPO, M3)
    return DPO, MADPO


def BRAR(OPEN, CLOSE, HIGH, LOW, M1=26):
    """BRAR-ARBR 情绪指标；返回 (AR, BR)"""
    AR = SUM(HIGH - OPEN, M1) / SUM(OPEN - LOW, M1) * 100
    BR = SUM(MAX(0, HIGH - REF(CLOSE, 1)), M1) / SUM(MAX(0, REF(CLOSE, 1) - LOW), M1) * 100
    return AR, BR


def DFMA(CLOSE, N1=10, N2=50, M=10):
    """平行线差指标（通达信叫 DMA，同花顺叫新 DMA）；返回 (DIF, DIFMA)"""
    DIF = MA(CLOSE, N1) - MA(CLOSE, N2)
    DIFMA = MA(DIF, M)
    return DIF, DIFMA


def MTM(CLOSE, N=12, M=6):
    """动量指标；返回 (MTM, MTMMA)"""
    MTM = CLOSE - REF(CLOSE, N)
    MTMMA = MA(MTM, M)
    return MTM, MTMMA


def MASS(HIGH, LOW, N1=9, N2=25, M=6):
    """梅斯线；返回 (MASS, MA_MASS)"""
    MASS = SUM(MA(HIGH - LOW, N1) / MA(MA(HIGH - LOW, N1), N1), N2)
    MA_MASS = MA(MASS, M)
    return MASS, MA_MASS


def ROC(CLOSE, N=12, M=6):
    """变动率指标；返回 (ROC, MAROC)"""
    ROC = 100 * (CLOSE - REF(CLOSE, N)) / REF(CLOSE, N)
    MAROC = MA(ROC, M)
    return ROC, MAROC


def EXPMA(CLOSE, N1=12, N2=50):
    """EMA 指数平均数指标；返回 (EMA(N1), EMA(N2))"""
    return EMA(CLOSE, N1), EMA(CLOSE, N2)


def OBV(CLOSE, VOL):
    """能量潮指标"""
    return SUM(IF(CLOSE > REF(CLOSE, 1), VOL,
                  IF(CLOSE < REF(CLOSE, 1), -VOL, 0)), 0) / 10000


def MFI(CLOSE, HIGH, LOW, VOL, N=14):
    """MFI 指标（成交量的 RSI）"""
    TYP = (HIGH + LOW + CLOSE) / 3
    V1 = (SUM(IF(TYP > REF(TYP, 1), TYP * VOL, 0), N) /
          SUM(IF(TYP < REF(TYP, 1), TYP * VOL, 0), N))
    return 100 - (100 / (1 + V1))


def ASI(OPEN, CLOSE, HIGH, LOW, M1=26, M2=10):
    """振动升降指标；返回 (ASI, ASIT)"""
    LC = REF(CLOSE, 1)
    AA = ABS(HIGH - LC)
    BB = ABS(LOW - LC)
    CC = ABS(HIGH - REF(LOW, 1))
    DD = ABS(LC - REF(OPEN, 1))
    R = IF((AA > BB) & (AA > CC), AA + BB / 2 + DD / 4,
           IF((BB > CC) & (BB > AA), BB + AA / 2 + DD / 4, CC + DD / 4))
    X = (CLOSE - LC + (CLOSE - OPEN) / 2 + LC - REF(OPEN, 1))
    SI = 16 * X / R * MAX(AA, BB)
    ASI = SUM(SI, M1)
    ASIT = MA(ASI, M2)
    return ASI, ASIT


def XSII(CLOSE, HIGH, LOW, N=102, M=7):
    """薛斯通道 II；返回 (TD1, TD2, TD3, TD4)"""
    AA = MA((2 * CLOSE + HIGH + LOW) / 4, 5)
    TD1 = AA * N / 100
    TD2 = AA * (200 - N) / 100
    CC = ABS((2 * CLOSE + HIGH + LOW) / 4 - MA(CLOSE, 20)) / MA(CLOSE, 20)
    DD = DMA(CLOSE, CC)
    TD3 = (1 + M / 100) * DD
    TD4 = (1 - M / 100) * DD
    return TD1, TD2, TD3, TD4


# ===========================================================================
# 第 B 段：本项目除零加固层（原版无，2026-11-29 新增）
# ===========================================================================
# 触发场景：一字板连板、长期停牌复牌前后、超低流动性个股，窗口内价格完全不动，
#   此时 HHV(HIGH,N) - LLV(LOW,N) == 0 → 原版 RSI/WR/KDJ 分母为 0 → inf/NaN。
# 后果：活跃度 = RSI - WR 变 NaN → 紫柱/强势/大牛三档全部失效（NaN 参与比较恒为
#   False），信号静默丢失，且只在特定标的上出现，极难排查。
# 实测：完全横盘 60 根 K 线，原版 RSI/WR 60/60 全 NaN。
# 处理：分母为 0 时返回中性值，使 活跃度 = 50 - 50 = 0，不产生紫柱——
#   语义正确（价格完全不动 = 无活跃度），且不污染正常样本（分母非 0 时结果不变）。
# 与第 A 段的差异：**仅**在这些分母为 0 的位置不同；且加固版不做 RD 取整，
#   保留全精度以便与阈值比较（RD 取整只影响展示，不影响判定）。
#
# ⚠️ 一个必须守住的边界（2026-11-29 审计踩过）：
#   替换条件只能是「分母 == 0」，**绝不能**写成「结果非有限就替换」。
#   因为序列开头因历史不足产生的 NaN 不是缺陷，是正常语义（前 N-1 根还算不出）。
#   把开头 NaN 也换成中性值会让 EMA 的种子值改变，整条序列跟着偏移——
#   实测 KDJ 会偏 8.4，比原版 bug 还有害。NaN==0 恒为 False，所以
#   `np.where(den == 0, ...)` 天然只命中真正的除零位，开头 NaN 保持原样。
# ===========================================================================

NEUTRAL_RSI = 50.0   # 分母（跌幅度）为 0 → 无涨也无跌 → 中性
NEUTRAL_WR = 50.0    # 窗口振幅为 0 → 中性
NEUTRAL_KDJ = 50.0   # 窗口振幅为 0 → RSV 中性
NEUTRAL_CCI = 0.0    # 平均绝对偏差为 0 → CCI 归 0


def RSI_safe(CLOSE, N=24):
    """RSI 的除零安全版（不取整）。分母为 0 时返回 NEUTRAL_RSI。"""
    C = np.asarray(CLOSE, dtype=float)
    DIF = C - REF(C, 1)
    up = np.asarray(SMA(MAX(DIF, 0), N), dtype=float)
    dn = np.asarray(SMA(ABS(DIF), N), dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = up / dn * 100
    return np.where(dn == 0, NEUTRAL_RSI, val)


def WR_safe(CLOSE, HIGH, LOW, N=10, N1=6):
    """
    WR 的除零安全版（不取整）。返回 **(WR, WR1)**，与原版返回个数一致。
    窗口振幅为 0 时该值返回 NEUTRAL_WR。
    """
    C = np.asarray(CLOSE, dtype=float)
    H = np.asarray(HIGH, dtype=float)
    L = np.asarray(LOW, dtype=float)

    def _wr(n):
        hh = np.asarray(HHV(H, n), dtype=float)
        ll = np.asarray(LLV(L, n), dtype=float)
        rng = hh - ll
        with np.errstate(divide="ignore", invalid="ignore"):
            v = (hh - C) / rng * 100
        return np.where(rng == 0, NEUTRAL_WR, v)

    return _wr(N), _wr(N1)


def KDJ_safe(CLOSE, HIGH, LOW, N=9, M1=3, M2=3):
    """KDJ 的除零安全版；返回 (K, D, J)。窗口振幅为 0 时 RSV 取 NEUTRAL_KDJ。"""
    C = np.asarray(CLOSE, dtype=float)
    H = np.asarray(HIGH, dtype=float)
    L = np.asarray(LOW, dtype=float)
    hh = np.asarray(HHV(H, N), dtype=float)
    ll = np.asarray(LLV(L, N), dtype=float)
    rng = hh - ll
    with np.errstate(divide="ignore", invalid="ignore"):
        rsv = (C - ll) / rng * 100
    RSV = np.where(rng == 0, NEUTRAL_KDJ, rsv)
    K = EMA(RSV, (M1 * 2 - 1))
    D = EMA(K, (M2 * 2 - 1))
    J = K * 3 - D * 2
    return K, D, J


def CCI_safe(CLOSE, HIGH, LOW, N=14):
    """CCI 的除零安全版；返回 ndarray。平均绝对偏差为 0 时返回 NEUTRAL_CCI。"""
    C = np.asarray(CLOSE, dtype=float)
    H = np.asarray(HIGH, dtype=float)
    L = np.asarray(LOW, dtype=float)
    TP = (H + L + C) / 3
    md = np.asarray(AVEDEV(TP, N), dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = (TP - np.asarray(MA(TP, N), dtype=float)) / (0.015 * md)
    return np.where(md == 0, NEUTRAL_CCI, val)
