# Changelog

## [v0.2.1](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.1) · 2026-12-28

### Historical dashboards

- Pick today or an earlier date in the Eastern research calendar to review all five dashboards. Filter the skew and IV gauges, open the matrix or compare A and B. Clear the date to return to the latest view.
- Successful updates for the current delayed options session now save a local snapshot of the available dashboards. Identical automatic captures are deduplicated. Set `AUTO_EOD_SNAPSHOT=false` to opt out. Earlier snapshots and explicit strict replay links still work.
- History now prefers documented macro vintages, estimates release times for selected unversioned series and withholds CDS aggregates with known late disclosures. CFTC overlays respect verified releases. Revisions and current constituents can still bias results. See the [methodology](docs/methodology.md#historical-research-clock).

### 中文更新说明

- 在「研究日 ET」日历选择今天或过去的日期，即可回看五个模块的图表。支持期权雷达筛选、二维矩阵和双日期对比。清空日期即可回到最新。
- 最新延迟期权日终数据成功入库后，自动保存当时可读取的看板，相同内容自动去重。可通过 `AUTO_EOD_SNAPSHOT=false` 关闭。旧快照和严格回放链接仍可用。
- 宏观数据优先使用可核实版本，部分缺少证据的序列按公布日程估算。过滤已知披露过晚的 CDS 日汇总，CTA 图上的 CFTC 持仓按核实发布时间对齐。回看仍可能受到事后修订和当前成分股偏差影响。升级前请退出应用并[备份数据库和设置](docs/replay.md#备份与恢复)。

**THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. IV 和 Delta 均为本地 BSM 估算。

## [v0.2.0](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.0) · 2026-12-27

### Research and replay

- Try the six-step offline LAB-X case from Overview. All example inputs are clearly marked synthetic and stay separate from market history.
- Replay a research date using documented releases or current revisions. Save local snapshots and compare dates, coverage, units and methods.
- Scan equity and credit pressures, trace 25Δ quotes across expirations, and save custom charts. Study historical events with explicit entry times, missing observations and sample counts.
- Review changes since a saved radar baseline and narrow alerts to an issuer or watchlist. Six new read-only [MCP tools](docs/mcp.md) bring the total to 16.

### Corrections and upgrade

- The CDS widening alert retains eligible comparison dates independently of the selected return horizon. Snapshot charts keep different option tenor methods separate, including on days without a CDS trade.
- Close the app and [back up local data](docs/replay.md#备份与恢复) before upgrading. Earlier databases cannot reconstruct unrecorded release times. Missing evidence remains **N/A**.
- **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. Windows x64 requires WebView2 and is unsigned. The macOS 15+ Apple Silicon build uses an ad-hoc signature without notarization.

### 中文更新说明

- 在「数据总览」打开离线跨资产案例，跟随虚构发行人 LAB-X 核对股债信号、期权报价和数据缺口。
- 新增历史回放、双日期快照对比、股债扫描、自定义图表、波动率研究和事件研究。只读 MCP 工具增至 16 个。
- 修复短收益窗口遗漏 CDS 基准、快照图表混用期权期限口径的问题。升级前请先退出应用，备份本地数据库和设置。

## [v0.1.0](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0) · 2026-12-24

**US Cross-Asset Market Monitor** brings US dollar liquidity, options, credit, index valuations and positioning together in a local dashboard. The web app, desktop clients, API and read-only MCP adapter share version `0.1.0`.

### Dashboard

- Review dated market readings, daily moves, the event calendar and source coverage in Overview.
- Compare option volatility and five-year CDS spreads, explore sector breadth and peer groups, and inspect correlations and dispersion.
- Open Extended Tools for historical backtests and portfolio risk. Inspect individual quotes and model assumptions in the Options strategy sandbox.
- Switch between English and Simplified Chinese, with light and dark themes.

### Data and calculations

- Inspect both sides of the 25Δ put skew calculation. **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed ThetaData Free quotes. IV and Delta are local Black–Scholes–Merton estimates.
- Compare each symbol with its own historical range or use a same-day cross-sectional percentile with average ranks for ties. Optional constant-maturity calculations interpolate total variance at fixed delta.
- Track source dates for funding indicators, match equity and credit observations by date, and check coverage for weekly CFTC reports. Missing or invalid values remain **N/A**.
- Compare point-in-time filings with restated financials. Use the [methodology](docs/methodology.md) to review model assumptions, data gaps and backtest limitations.

### Installation and tools

- [Download the Windows x64 ZIP or Apple Silicon DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0) with SHA-256 checksums. Windows requires WebView2. The macOS build requires macOS 15 or later and uses an ad-hoc signature without notarization.
- Try the in-memory options demo without credentials. Demo quotes stay separate from stored market history.
- Query local snapshots through the [API](docs/api.md) or [ten read-only MCP tools](docs/mcp.md).

[Setup](docs/installation.md) · [Gallery](docs/gallery.md) · [Offline tests](CONTRIBUTING.md)
