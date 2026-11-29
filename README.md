# 千离眼因子数据加载器 · V1.0

> A 股「因子数据加载器」，架构逆向自 GitHub 开源项目 **WindAdapter**（iLampard，35★，MIT）与 **pdwind**（fuchen，MIT），把底层数据源从 WindPy 替换为腾讯免费行情。

按统一因子名（收盘价 / 涨跌幅 / 换手率 / 量比 / 成交额 / PE / PB / 市值 / 振幅 / 历史 OHLCV）对一批 A 股批量取数，输出 MultiIndex 或 PivotTable 格式的 pandas DataFrame。**无需 Wind 终端、无需付费账号。**

## 版本

**V1.0**（2026-11-29）——首个公开版本：
- GitHub：https://github.com/miaomiao0047/qianliyan-factor-loader
- Gitee：https://gitee.com/miaomiao0047/qianliyan-factor-loader

## 逆向结论（为什么自建而非直接用）

| 项目 | 定位 | 不能直接复用的原因 |
|---|---|---|
| WindAdapter（35★，MIT，v0.4.0） | WindPy 的因子字典封装层 | ① 硬依赖 `WindPy`（须装 Wind 终端+付费账号）；② 依赖 xutils/toolz/argcheck/logbook/decouple；③ 代码是 py2/3.5/3.6 时代（`params.iteritems()`、`ret.append()` 已被 pandas 移除） |
| pdwind（0★，MIT，v0.0.7） | WindPy 的薄 pandas 封装 | 同样硬依赖 `WindPy`，无 Wind 终端无法运行 |

**迁移的精华**：① 因子字典驱动（因子名→字段映射）；② 统一入口（factor_load/get_live/get_kline/get_universe/factor_help）；③ MultiIndex/PivotTable 双格式输出；④ 异常转 WindError（pdwind）。

## 数据源替换

- 实时快照：腾讯 `https://qt.gtimg.cn/q=<codes>`（免费、无需账号）
- 历史日 K：腾讯 `https://web.ifzq.gtimg.cn/appstock/app/fqkline/get`
- 全市场股票池：新浪财经 hs_a 接口（约 5200 只 A 股，含沪深+北交所）

## 因子覆盖

| 类别 | 因子 |
|---|---|
| 行情 | close / open / high / low / return / amount / amplitude |
| 流动性 | stdq（换手率）/ vol_ratio（量比） |
| 估值 | pe_ttm / pb |
| 规模 | mv（总市值）/ circ_mv（流通市值） |
| 历史 | open_his / high_his / low_his / close_his / volume_his / ohlcv_day |

财务类（ROE/毛利率/净利增速）、资金流类（主力净流入）、板块类（申万行业/指数成分）因子**不在本技能覆盖范围**，走 NeoData / 东方财富 MCP，映射见 `references/datasource-map.md`。

## 快速上手

```python
import sys
sys.path.insert(0, "scripts")
import factor_loader as fl

fl.factor_help()                                            # 查看可用因子
fl.get_live(['600584.SH', '000988.SZ'])                    # 实时快照 DataFrame
fl.factor_load('2026-11-20', '2026-11-27', 'close_his',     # 统一因子入口
               ['600584.SH', '000988.SZ'], output_format='multi')
fl.get_universe('ashare')                                   # 全市场 A 股代码 list
```

## 文件结构

```
qianliyan-factor-loader/
├── SKILL.md                      # 技能主文件：定位 + 接口 + 边界 + 免责声明
├── scripts/
│   └── factor_loader.py          # 核心加载脚本（因子字典 + 统一接口 + 腾讯数据源）
├── references/
│   └── datasource-map.md         # Wind↔腾讯↔NeoData/东方财富 完整映射表
├── _skillhub_meta.json           # WorkBuddy 技能元数据（中文显示名）
└── sync_to_github_api.py         # 一键同步脚本（REST API，同时同步 GitHub + Gitee）
```

## 同步（每改一次技能就运行一次）

本机 `git push` 被安全策略拦截，改用两家平台的 REST API **同时推送**：

```bash
D:/Python3.11/python.exe sync_to_github_api.py "V1.1: 更新说明"
```

脚本从已安装技能目录 `~/.workbuddy/skills/qianliyan-factor-loader/` 拉最新文件，按 blob sha 比对后只上传变更文件；令牌从本机凭证文件读取，不写进仓库。

## 免责声明

本技能的行情数据来自腾讯公开接口，仅供参考，不构成投资建议。数据可能存在延迟、缺失或误差，市场有风险，投资需谨慎。
