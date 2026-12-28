<div align="center">

# US Cross-Asset Market Monitor

**美股跨资产数据看板 · 在本地跟踪美元流动性、期权、信用利差、指数估值与市场仓位**

[English](README.md) · [客户端下载](#桌面客户端下载) · [快速启动](#快速启动) · [界面图集](docs/gallery.md) · [数据源配置](docs/installation.md#data-configuration) · [计算方法](docs/methodology.md) · [API](docs/api.md) · [MCP](docs/mcp.md)

[![v0.2.1](https://img.shields.io/badge/version-v0.2.1-087f8c)](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.1)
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
| Windows x64 | **[便携版 ZIP](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/USCrossAssetMarketMonitor-v0.2.1-windows-x64.zip)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/SHA256.txt) | 完整解压后运行 `USCrossAssetMarketMonitor.exe`，需要 Microsoft Edge WebView2。 |
| macOS 15 及以上 · Apple Silicon | **[安装镜像 DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/USCrossAssetMarketMonitor-v0.2.1-macos-arm64.dmg)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/SHA256-macos-arm64.txt) | 打开镜像，将 `USCrossAssetMarketMonitor.app` 拖入「应用程序」。 |

两款客户端均内置运行环境。打开下载文件前请先核对校验值。Windows 版未签名，Mac 版仅有 ad-hoc 签名，未经 Apple 公证，可能被 Gatekeeper 拦截。

[v0.2.1 发布说明](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.1) · [客户端构建源码](https://github.com/imba-zzc/us-cross-asset-market-monitor/tree/v0.2.1) · [Windows 校验步骤](docs/installation.md#windows-desktop) · [Mac 安装说明](docs/macos.md#安装和首次使用) · [Mac 验证报告](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/verification-macos-arm64.json)

升级前请关闭应用并[备份数据库和设置](docs/replay.md#备份与恢复)。在 v0.2.1 中选择 **数据总览 → 体验跨资产案例**，无需行情账号或密钥即可离线体验。

## 界面预览

| 从虚构发行人发现风险 | 核对同日股债配对 |
|:---:|:---:|
| [![跨资产教学首页](docs/assets/lesson-home-zh.png)](docs/assets/lesson-home-zh.png) | [![跨资产扫描器中的缺口](docs/assets/lesson-scan-zh.png)](docs/assets/lesson-scan-zh.png) |

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测** · [双语图集](docs/gallery.md)

## 快速启动

从源码启动需要 **Python 3.13、Node.js 22 和 npm**。首次安装需要联网下载依赖。两个演示均无需行情账户、密钥或 `.env` 文件。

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

**第三步，打开[数据总览](http://127.0.0.1:3000/)，点击「体验跨资产案例」**，也可[直接进入](http://127.0.0.1:3000/?demo=case)。保持默认设置即可离线体验。结束时在两个终端分别按 Ctrl+C。

### 一分钟走完跨资产研究

虚构发行人 LAB-X 的信用利差扩大，看跌期权也同样紧张吗？按 **发现风险 → 股债扫描 → 期权两翼 → 信用依据 → 对比快照 → 数据缺口** 逐步核对。点击对比表中的流动性、估值和仓位查看各自观测日。信用单日变化为 0，代表利差持平。仓位缺 YM 时，合计和差值都为 N/A。

**退出 Demo** 回到本机总览。[案例](docs/methodology.md#cross-asset-lesson-v1)由现有分析函数离线计算，教学页面不查询行情 API，不导出、不写评估、不发通知或启动同步。原[期权内存 Demo](http://127.0.0.1:3000/options?demo=1)仍使用本机后端。真实期权口径为 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 和 Delta 均为本地 BSM 估算。

选择 **配置自己的数据**，先看五个模块的来源、历史需求、最近观测和失败诊断，再决定手动刷新哪些模块。连接失败可检查[后端状态](http://127.0.0.1:8000/api/health)。详见[中文复核路径、演示脚本、路线图与新贡献者任务草案](docs/first-run.zh-CN.md)。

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

### 自定义跨资产图表

打开[跨资产对比 → 自定义图表](http://127.0.0.1:3000/analytics?tab=charts)。可以选择 ORCL 五年期 CDS 与本地 25Δ 看跌 IV、美联储净流动性与 SPX 周收盘、美股 CTA 与 CFTC 杠杆基金三组预设，也可点「清空」，按模块、代码、中英文名称或单位添加序列。点击序列置顶，A 和 B 用于滚动相关和领先滞后分析。拖动选区或输入起止日期，在「逐窗复核」中检查实际日期与样本数。

命名保存后，在首页或 **Ctrl+K / ⌘K** 搜索模板名重开。模板仅存本机参数，相对天数随研究日移动，固定日期保留选区。回放快照只含已留存的观测。IV 与偏度图按选区内最新有效期权记录的期限口径筛选，缺少同日 CDS 成交时也遵循这一规则。要保留当前结果，可导出 CSV 和 PNG。详见[计算方法](docs/methodology.md#cross-chart-v1)和[接口](docs/api.md#custom-charts)。

### 复核双日 IV 变化

进入 **期权 → 标的详情 → 波动率研究**，选择 A、B 两日。「固定剩余期限」对齐自然日天数，「相同真实到期日」保留两日 DTE 的变化。热图按相同现货 Delta 或远期平值对齐，显示 100 × (B 日 IV − A 日 IV)，单位为波动率点。点击格子可逐日查看原始买卖价、行权价、反推 IV、插值权重及缺失原因。灰色零值表示两日相等。

同一视图可查看 B 日多期限微笑、ATM、25Δ 偏度、区间远期波动率，以及快照 ATM IV 与 HV20 历史。报价回查依赖本机存档，内存演示不提供历史链。行情标识为 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 均为本地 BSM 估算。详见[研究方法](docs/methodology.md#eod-slices-v1)和[只读接口](docs/api.md#volatility-research)。

### 历史回放与双日期对比

在顶栏的「研究日 ET」日历中选择今天或过去的日期，直接进入只读历史看板。清空日期或点击「回到最新」可退出。选择日期或本机快照作为 B，可对比同口径读数。原有 `replay=strict` 链接及严格快照仍可打开。

历史回看优先使用可核实的宏观版本，部分缺少发布时间的输入按日程估算。截止后披露的已知信用成交会使相关日汇总暂不可用。历史结果仍可能包含后续修订、补录和当前成分股偏差。成功写入当前延迟期权日终数据后，自动保存当时可读取的五模块看板，可用 `AUTO_EOD_SNAPSHOT=false` 关闭。相同内容的自动快照去重，「保存本机快照 A」每次单独留存。

升级前先看[备份与恢复](docs/replay.md#备份与恢复)。另见[五模块支持表和复核步骤](docs/replay.md)及[回放接口](docs/api.md#historical-research-api)。期权沿用 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 和 Delta 均为本地 BSM 估算。

### 复核信用告警

在 **设置 → 自定义告警规则** 选择范围、指标和目标。指定发行人只检查该发行人。选择“所有公司”时排除 CDX 基准。“立即评估所有规则”分别显示命中、未触发、无数据、过期和查询失败，只有命中写入历史。详见[告警范围和空目标语义](docs/api.md#custom-alerts)。

信用页、跨资产页和期权联动使用 [cds-change-v2](docs/methodology.md#cds-change-v2)。变化值旁显示两次真实成交的日期与实际间隔。1D 严格取上一美国债券交易日，5D 和 30D 允许稀疏成交。点击发行人打开审计抽屉，可比较有差异的旧口径。无需迁移旧 SQLite 数据库。

### 复核一次 25Δ 看跌偏度

在期权内存 Demo 中切换到「二维矩阵」，筛选「科技七巨头」，打开 **NVDA**。在 25Δ 两翼合约明细中分别展开看跌和看涨报价，就能核对两侧插值用的行权价和本地估算的 IV。

[演示截图](docs/assets/audit.png)中，25Δ 看跌 IV 为 46.2%，25Δ 看涨 IV 为 39.4%。看跌 IV 减去看涨 IV，得到 **0.068，即 6.8 个波动率点**。滚动排名将标的与自身历史比较，截面百分位则比较同一天的有效标的，并列时取平均名次。[查看公式与排名规则](docs/methodology.md)。

## 对照上次有效观测

首页五支柱沿用流动性、期权和信用的三支柱判断，并加入估值和仓位。置信度只表示数据质量。展开各卡走势，核对代表指标的日期、数值、计算口径和分位样本数。

点击「保存全部对照」，将当前所有合格评估保存在本地，包括未命中、筛选掉和未排到首页的项目。后续数据更新后查看新增、持续、已解除及数据不足，逐条核对日期和间隔。首次打开不会自动保存。缺历史、过期、同日修订或口径变化都不能证明风险已经解除。股债评估按回看期单独保存。[查看对照方法](docs/methodology.md#overview-history-and-saved-comparisons)。

从首页确认或背离示例进入[跨资产扫描器](docs/api.md#scanner-evidence)，按专题、行业、自选组、覆盖率和绝对分差筛选。点击单元格或聚焦后按 Enter，查看双序列、滚动标准分差、差分相关、历史分位和每日配对明细。按 Esc 返回矩阵。股价按反向压力计算，图中展示实际美元日终价。ETF 代理另行标注。下方保留原有股债告警和 Merton 证据。

## 从预警进入事件研究

在股债扫描器中点选「信用偏高」或「权益偏高」的单元格，点击「研究此事件」。矩阵下方的「研究此告警」沿用原有看跌 IV 告警，保留 CDS 5D 走阔与低 IV Rank 的独立触发分支。CDS 基准日可以早于首条期权记录，切换收益窗口不影响基准日。也可从「扩展工具 → 历史区间统计与回测 → 事件研究」或 `/analytics?tab=backtest&mode=events` 研究高偏度与高 IV Rank 同现、30 日与 90 日波动率期限倒挂。

选择单个标的或自选组，切换 5、10、20、60 个交易日窗口。走势图以信号日收盘为零点，入场收益从下一次符合可知时间要求的交易日收盘算起。默认显示毛收益，可按单边基点设置成本和滑点。先核对样本外有效数、跳过原因和不重叠时间组数，再判断均值是否可靠。点击「保存报告以导出 CSV」冻结本地参数、规则版本、明细和结果。详见[方法](docs/methodology.md#event-study-v1)与[接口](docs/api.md#event-study)。

**THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 均由本地 BSM 估算。研究使用当前修订数据与当前成员，实际发布时间和全部历史版本不可核实，不能据此证明当时可交易。

## 复核股债告警

从首页信号进入股债对比，或打开 `/analytics?tab=cross-asset&symbol=ORCL&lookback=120` 对照日报的 120 天窗口。ΔZ 是 **Z(CDS) − Z(25Δ 看跌 IV)**，表示相对压力。即使 ΔZ 为 0，CDS 走阔且 IV Rank 偏低也可能单独触发预警。切换图线时，背离仍使用看跌 IV 配对。请分别核对样本数、最近同日配对日期和告警失效日。

[只读指标目录和旧字段对照](docs/api.md#metric-catalog)覆盖首页读数和股债指标。展开 Merton 说明可对比信用页的快照模型与股债页的同日扩展窗口模型，两者均以实际 CDS 减模型值计算残差。[方法文档](docs/methodology.md#equity-credit-z-difference)列出公式、校准输入以及各阈值的用途。修改环境配置后重启后端生效。

## 接入自己的数据

如果根目录还没有 `.env`，将 [`.env.example`](.env.example) 复制为 `.env`。按需[配置数据源](docs/installation.md#data-configuration)，重启后端，再分别刷新各个市场。默认关闭启动时自动同步。本地 API 没有身份验证，请只绑定 `127.0.0.1`。

- **THETADATA FREE EOD · 1-DAY DELAYED** 表示 ThetaData 免费期权报价为延迟一天的日终数据。IV 和 Delta 由本地 Black–Scholes–Merton 模型估算，持有收益率由看涨看跌平价推导。模型对美式期权提前行权作了近似处理。
- **N/A** 表示数据缺失、未通过质量检查或无法计算。有效的零值保留为 0。各市场分别判断[覆盖率和时效性](docs/methodology.md#five-domain-market-status)。
- 回测按信号后下一个交易日的收盘价入场，未扣除交易费用、滑点和借券成本。用当前成分股重建指数历史可能产生幸存者偏差。[查看回测假设](docs/methodology.md#6-backtest-execution-and-return-accounting)。

## 复核一条股债异动

按[本地 MCP 示例](docs/mcp.md#research-example)核对预警的支持与反向证据、读数来源和两次快照，再查看历史同类事件。[相似环境](docs/methodology.md#joint-regime-distance-v1)按信用与权益压力的标准分寻找不重叠的历史区间，筛选不使用未来收益。事件研究单独列示未完成窗口和不确定性。安装[测试依赖](docs/mcp.md#offline-verification)后运行 `python mcp_server/smoke.py`，可用隔离合成数据复现。

## 桌面端、接口与开发

| 需求 | 文档 |
|---|---|
| 构建桌面应用 | [Windows x64 与 WebView2](docs/installation.md#build-from-source) · [Apple Silicon macOS](docs/macos.md) |
| 查询本地快照 | [交互式 API](http://127.0.0.1:8000/docs) · [请求与响应示例](docs/api.md) · [16 个只读 MCP 工具](docs/mcp.md) |
| 核对计算口径 | [IV 排名](docs/methodology.md#ticker-iv-rank-and-historical-replay) · [恒定期限](docs/methodology.md#optional-constant-maturity-at-fixed-delta) · [组合估值](docs/methodology.md#portfolio-valuation-and-missing-observations) |
| 开发与测试 | [系统架构](docs/architecture.md) · [离线测试](CONTRIBUTING.md) · [隐私与安全](SECURITY.md) |

代码采用 [MIT 许可证](LICENSE)。行情和第三方数据受各自的使用条款约束，仓库不附带个人凭据或历史行情。
