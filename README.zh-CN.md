<div align="center">

# US Cross-Asset Market Monitor

**美股跨资产数据看板 · 在本地跟踪美元流动性、期权、信用利差、指数估值与市场仓位**

[English](README.md) · [客户端下载](#桌面客户端下载) · [快速启动](#快速启动) · [界面图集](docs/gallery.md) · [数据源配置](docs/installation.md#data-configuration) · [计算方法](docs/methodology.md) · [API](docs/api.md) · [MCP](docs/mcp.md)

[![v0.1.0](https://img.shields.io/badge/version-v0.1.0-087f8c)](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0)
[![CI](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-208778)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3572a5)
![Node.js 22](https://img.shields.io/badge/Node.js-22-417e38)

</div>

当一只股票的看跌期权偏度上升时，这家公司的五年期信用利差是否也在走阔？先在「数据总览」核对两组数据的观测日和覆盖率，再到「跨资产对比」查看走势。想复核偏度时，可以从「期权」详情一路查到用于插值的行权价和买卖报价。

看板支持浏览器、Windows x64 和 Apple Silicon Mac，可切换中英文与深浅色主题。

## 桌面客户端下载

| 平台 | 下载 | 校验 | 安装方法 |
|---|---|---|---|
| Windows x64 | **[便携版 ZIP](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-windows-x64.zip)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256.txt) | 完整解压后运行 `USQuantTerminal.exe`，需要 Microsoft Edge WebView2。 |
| macOS 15 及以上 · Apple Silicon | **[安装镜像 DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-macos-arm64.dmg)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256-macos-arm64.txt) | 打开镜像，将 `USQuantTerminal.app` 拖入「应用程序」。 |

两款客户端均内置运行环境。打开下载文件前请先核对校验值。Windows 版未签名，Mac 版仅有 ad-hoc 签名，未经 Apple 公证，可能被 Gatekeeper 拦截。

[v0.1.0 发布说明](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0) · [Windows 校验步骤](docs/installation.md#windows-desktop) · [Mac 安装说明](docs/macos.md#安装和首次使用) · [Mac 验证报告](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/verification-macos-arm64.json)

首次使用可在「数据总览」点击 **体验期权内存 Demo**，无需行情账号或密钥。

## 界面预览

| 期权偏度雷达 | 流动性、波动率与信用利差对比 |
|:---:|:---:|
| [![期权演示，IV 和 Delta 均为本地估算](docs/assets/radar-zh.png)](docs/assets/radar-zh.png) | [![使用合成测试数据的三支柱联动总览](docs/assets/synthesis.png)](docs/assets/synthesis.png) |

*[图集中的 12 张截图](docs/gallery.md)沿用更名前的界面，全部使用合成数据。内置演示仅提供期权数据。*

## 快速启动

从源码启动需要 **Python 3.13、Node.js 22 和 npm**。首次安装需要联网下载依赖。体验期权演示无需行情账户、密钥或 `.env` 文件。

```sh
git clone https://github.com/imba-zzc/us-cross-asset-market-monitor.git
cd us-cross-asset-market-monitor
```

**第一步，在项目根目录启动后端。** 根据系统选择一组命令。

**macOS / Linux**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**第二步，另开一个终端，从同一项目根目录启动前端。**

```sh
cd frontend
npm ci
npm run dev
```

**第三步，打开[期权演示](http://127.0.0.1:3000/options?demo=1)**，确认页面有 **DEMO DATA** 标识。演示报价只保存在内存中，不会写入历史库或参与[数据总览](http://127.0.0.1:3000/)的计算。若连接失败，可先检查[后端状态](http://127.0.0.1:8000/api/health)。结束时在两个终端分别按 Ctrl+C。

## 各模块能查什么

| 页面 | 可查内容 |
|---|---|
| 数据总览 `/` | 查看当日异动、14 项指标各自的观测日、未来 14 天的宏观与财报日历，以及各数据源的覆盖情况。 |
| 美元流动性 `/liquidity` | 从综合压力指标下钻，查看美联储、纽约联储和 FRED 的各项数据。 |
| 期权 `/options` | 对照偏度与 IV 排名，核验报价和行权价，在详情中展开策略损益沙盒。 |
| 信用 `/cds` | 比较各发行人的五年期 CDS 利差，并对照 CDX 基准。 |
| 指数估值 `/valuation` | 查看成分股对估值的贡献，对照当时已披露的财报与事后重述数据。 |
| 仓位 `/positioning` | 将 CTA 趋势模型估算的敞口与 CFTC 披露的杠杆基金仓位进行比较。 |
| 跨资产对比 `/analytics` | 查看股债背离、板块广度、相关性与离散度。在「扩展工具」中进行回测和组合风险测算。 |

按 **Ctrl+K** 或 **⌘K** 可以跳转页面。跨市场比较前，先到[数据健康](http://127.0.0.1:3000/analytics?tab=health)检查各市场缺失的交易日。

### 复核一次 25Δ 看跌偏度

在演示中切换到「二维矩阵」，筛选「科技七巨头」，打开 **NVDA**。在 25Δ 两翼合约明细中分别展开看跌和看涨报价，就能核对两侧插值用的行权价和本地估算的 IV。

[演示截图](docs/assets/audit.png)中，25Δ 看跌 IV 为 46.2%，25Δ 看涨 IV 为 39.4%。看跌 IV 减去看涨 IV，得到 **0.068，即 6.8 个波动率点**。滚动排名将标的与自身历史比较，截面百分位则比较同一天的有效标的，并列时取平均名次。[查看公式与排名规则](docs/methodology.md)。

## 接入自己的数据

如果根目录还没有 `.env`，将 [`.env.example`](.env.example) 复制为 `.env`。按需[配置数据源](docs/installation.md#data-configuration)，重启后端，再分别刷新各个市场。默认关闭启动时自动同步。本地 API 没有身份验证，请只绑定 `127.0.0.1`。

- **THETADATA FREE EOD · 1-DAY DELAYED** 表示 ThetaData 免费期权报价为延迟一天的日终数据。IV 和 Delta 由本地 Black–Scholes–Merton 模型估算，持有收益率由看涨看跌平价推导。模型对美式期权提前行权作了近似处理。
- **N/A** 表示数据缺失、未通过质量检查或无法计算。有效的零值保留为 0。各市场分别判断[覆盖率和时效性](docs/methodology.md#five-domain-market-status)。
- 回测按信号后下一个交易日的收盘价入场，未扣除交易费用、滑点和借券成本。用当前成分股重建指数历史可能产生幸存者偏差。[查看回测假设](docs/methodology.md#6-backtest-execution-and-return-accounting)。

## 桌面端、接口与开发

| 需求 | 文档 |
|---|---|
| 构建桌面应用 | [Windows x64 与 WebView2](docs/installation.md#build-from-source) · [Apple Silicon macOS](docs/macos.md) |
| 查询本地快照 | [交互式 API](http://127.0.0.1:8000/docs) · [请求与响应示例](docs/api.md) · [10 个只读 MCP 工具](docs/mcp.md) |
| 核对计算口径 | [IV 排名](docs/methodology.md#ticker-iv-rank-and-historical-replay) · [恒定期限](docs/methodology.md#optional-constant-maturity-at-fixed-delta) · [组合估值](docs/methodology.md#portfolio-valuation-and-missing-observations) |
| 开发与测试 | [系统架构](docs/architecture.md) · [离线测试](CONTRIBUTING.md) · [隐私与安全](SECURITY.md) |

**版本说明**　更名后的 Market Monitor 从 [v0.1.0](CHANGELOG.md) 重新编号。桌面程序文件名和数据目录沿用 `USQuantTerminal`，方便继续使用原有配置。打开已有 SQLite 数据库前，请先备份并阅读[升级与历史重算指南](docs/api.md#upgrading-a-local-database)。

代码采用 [MIT 许可证](LICENSE)。行情和第三方数据受各自的使用条款约束，仓库不附带个人凭据或历史行情。
