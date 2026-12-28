<div align="center">

# US Cross-Asset Market Monitor

**Track US dollar liquidity, options, credit, index valuations and positioning on one local dashboard.**

[简体中文](README.zh-CN.md) · [Downloads](#desktop-downloads) · [Quick start](#quick-start) · [Gallery](docs/gallery.md) · [Data sources](docs/installation.md#data-configuration) · [Methods](docs/methodology.md) · [API](docs/api.md) · [MCP](docs/mcp.md)

[![v0.2.1](https://img.shields.io/badge/version-v0.2.1-087f8c)](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.1)
[![CI](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-208778)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3572a5)
![Node.js 22](https://img.shields.io/badge/Node.js-22-417e38)

</div>

When a stock’s put skew rises, did its five-year credit spread also widen? Start in **Overview** to check the observation dates and coverage. Open **Cross-Asset** to compare the series, then inspect the quotes behind each local volatility estimate in **Options**.

Run the dashboard in a browser, on Windows x64 or on an Apple Silicon Mac. The interface supports English and Simplified Chinese, with light and dark themes.

## Desktop downloads

| Platform | Download | Verify | Installation |
|---|---|---|---|
| Windows x64 | **[Portable ZIP](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/USCrossAssetMarketMonitor-v0.2.1-windows-x64.zip)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/SHA256.txt) | Extract the entire folder and run `USCrossAssetMarketMonitor.exe`. Requires Microsoft Edge WebView2. |
| macOS 15+ · Apple Silicon | **[DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/USCrossAssetMarketMonitor-v0.2.1-macos-arm64.dmg)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/SHA256-macos-arm64.txt) | Open the image and drag `USCrossAssetMarketMonitor.app` to Applications. |

Both packages include the runtime. Verify the checksum before opening the download. The Windows app is unsigned. The Mac app uses an ad-hoc signature without Apple notarization, so Gatekeeper may block it.

[v0.2.1 release notes](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.2.1) · [Desktop build source](https://github.com/imba-zzc/us-cross-asset-market-monitor/tree/v0.2.1) · [Windows verification](docs/installation.md#windows-desktop) · [Mac installation](docs/macos.md#install-and-run) · [Mac verification report](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.2.1/verification-macos-arm64.json)

Before upgrading, close the app and [back up your database and settings](docs/replay.md#备份与恢复). In v0.2.1, choose **EN → Overview → Try the cross-asset case** to explore the new tools offline without credentials.

## Preview

| A fictional issuer under stress | Two dated snapshots |
|:---:|:---:|
| [![Offline lesson overview](docs/assets/lesson-home-en.png)](docs/assets/lesson-home-en.png) | [![Compare a measured zero with missing data](docs/assets/lesson-compare-en.png)](docs/assets/lesson-compare-en.png) |

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测** · [Bilingual gallery](docs/gallery.md)

## Quick start

To run from source, use **Python 3.13**, **Node.js 22** and npm. The first installation downloads dependencies. Both demos work without a market account, keys or an `.env` file.

```sh
git clone https://github.com/imba-zzc/us-cross-asset-market-monitor.git
cd us-cross-asset-market-monitor
```

**1. Start the API** from the repository root with the commands for your platform.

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

**2. Start the dashboard** in a second terminal from the same repository root.

```sh
cd frontend
npm ci
npm run dev
```

**3. Open [Overview](http://127.0.0.1:3000/) and select Try the cross-asset case.** Follow the six numbered steps or [start directly](http://127.0.0.1:3000/?demo=case). Keep the defaults for offline use. Stop both terminals with Ctrl+C.

### A one-minute investigation

Why did LAB-X credit widen while its put IV stayed closer to its own average? Compare the standardized pressures in **Scan**, inspect both **Option wings**, then check the **Credit** baseline. Compare A and B. Open liquidity, valuation and positioning from the table. A zero one-day spread change is valid. Missing YM leaves the four-contract total and its difference unavailable. **Gaps** explains both outcomes.

**Exit demo** returns to local observations. The [fixed lesson](docs/methodology.md#cross-asset-lesson-v1) uses the existing analytical functions offline. Its static bundle has no market API reads, exports, alerts, saved evaluations or sync actions. The original [in-memory options radar](http://127.0.0.1:3000/options?demo=1) uses the local API. **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates.

Choose **Set up my data** to check each feed, history needs, latest dates and failure diagnostics before any manual refresh. If the dashboard cannot connect, check [API health](http://127.0.0.1:8000/api/health). See the [one-minute script, verification path and contributor roadmap in Chinese](docs/first-run.zh-CN.md).

## Find a market or a calculation

| View | What you can check |
|---|---|
| Overview `/` | Review daily moves, 14 dated readings, the next 14 days of events and gaps in each feed. |
| Liquidity `/liquidity` | Trace funding pressure to individual indicators from the Fed, the New York Fed and FRED. |
| Options `/options` | Compare skew and IV ranks, inspect strikes and bid/ask pairs, or expand the strategy sandbox. |
| Credit `/cds` | Compare five-year CDS spreads across issuers and against CDX benchmarks. |
| Valuation `/valuation` | Inspect constituent contributions and compare filings available at the time with later restatements. |
| Positioning `/positioning` | Compare modeled CTA exposure with reported CFTC leveraged-fund positions. |
| Cross-Asset `/analytics` | Compare equity and credit, sector breadth, correlations and dispersion. Open **Extended Tools** for backtests and portfolio risk. |

Use **Ctrl+K** or **⌘K** to switch views. Check [data health](http://127.0.0.1:3000/analytics?tab=health) for missing dates before comparing markets.

### Build a cross-asset chart

Open [Cross-Asset → Custom charts](http://127.0.0.1:3000/analytics?tab=charts). Start with ORCL 5Y CDS and local 25Δ put IV, Fed net liquidity and the SPX weekly close, or US equity CTA and CFTC leveraged funds. **Clear** lets you start with any supported series. Search both languages by module, symbol, metric or unit. Click a series to move it first. A and B supply the correlation and lag analysis. Drag a range or enter dates, then inspect the sample count in **Window audit**.

Name a template and save it locally. Reopen it from Overview or search its name with **Ctrl+K** or **⌘K**. A relative range moves with the research date. Fixed dates keep the window unchanged. Templates hold parameters only. For a record of the displayed vintage, export CSV and PNG. Replay snapshots have limited historical coverage. IV and skew charts use the tenor method of the latest valid option row in the selected range, even on days without a CDS print. See [cross-chart-v1](docs/methodology.md#cross-chart-v1) and the [chart API](docs/api.md#custom-charts).

### Compare two EOD volatility slices

In **Options → ticker details → Volatility research**, choose A and B. **Fixed DTE** holds remaining calendar days constant. **Same listed expiry** shows the effect of rolling toward the same expiry. The heatmap shows 100 × (IV B − IV A) in volatility points at matching spot Delta or forward ATM. Select any cell to see each day's strikes, observed bid/ask, local IV, time weights or reason for N/A. Gray zero is a valid comparison.

The [slice study](docs/methodology.md#eod-slices-v1) also shows B's smiles, ATM, 25Δ skew, forward IV and the historical relationship between saved ATM IV and HV20. The [read-only API](docs/api.md#volatility-research) needs local chain archives for quote evidence. The in-memory demo has no archive. **THETADATA FREE EOD · 1-DAY DELAYED** applies to the quotes. IV and Delta are local BSM estimates.

### Replay a date and compare two snapshots

Select today or an earlier date in the **Research date** calendar (Eastern time) to open read-only historical dashboards. Clear the date to return to the latest view. Compare a date or frozen snapshot under **Compare B**. Only compatible readings give a signed B − A. Existing `replay=strict` links and strict snapshots remain available.

History prefers documented macro vintages and uses estimated release schedules for selected unversioned series. Known late CDS disclosures withhold the affected daily aggregate. Later revisions, backfills and current constituents can still bias results. Successful writes for the current delayed options session automatically freeze the five dashboards as available at capture time. Identical automatic captures are deduplicated. Set `AUTO_EOD_SNAPSHOT=false` to disable this. **Save local snapshot A** always creates a separate copy.

Review the [five-market availability table](docs/methodology.md#historical-research-clock), [local A/B walkthrough](docs/replay.md) and [backup procedure](docs/api.md#upgrading-a-local-database) before upgrading. Historical reads never start provider jobs. **THETADATA FREE EOD · 1-DAY DELAYED** applies throughout. IV and Delta are local BSM estimates.

### Compare changes since a saved observation

Open **Overview** and expand a sparkline for dated observations, method and sample count. The five-domain view adds valuation and positioning to the three-pillar liquidity, options and credit analysis. Confidence describes data quality. **Save full baseline** records all eligible tests locally, including those outside the visible page and those that missed their threshold. After the next data update, compare new, ongoing and resolved moves. A missing baseline, an expired input or an incompatible method gives **Insufficient data**. Opening the overview never saves an evaluation. See [history and comparisons](docs/methodology.md#overview-history-and-saved-comparisons).

Select a confirmation or divergence to open the [scanner](docs/api.md#scanner-evidence). Filter by theme, sector, watchlist, minimum coverage or absolute gap. Click a cell or focus it and press Enter. Inspect the two dated series, rolling Z difference, change correlation, historical percentile and excluded dates. Escape returns to the matrix. The EOD price axis uses negative prices for relative pressure and displays the observed USD mark. ETF proxies are labeled separately. These comparisons leave the existing alert rules unchanged.

### Study what followed a signal

On **Equity vs. credit**, select a directional scanner cell and choose **Study this event**. **Study this alert** below the matrix carries the original put-IV alert rule, including the independent 5D widening branch. Its CDS baseline can predate the first option mark and stays the same when you change return horizons. Both open **Extended Tools → Historical statistics & backtests → Event study**. You can also open `/analytics?tab=backtest&mode=events` for high skew with high IV Rank or a 30D/90D inversion.

Choose a ticker or watchlist and inspect 5, 10, 20 and 60 session outcomes. The chart centers on the signal close. Returns start at the next eligible close and are gross unless you set costs or slippage. Review the out-of-sample counts, skipped windows and overlap clusters before interpreting a mean. **Save report for CSV** freezes parameters, rule versions, evidence and results locally. [Study methods](docs/methodology.md#event-study-v1) and [API](docs/api.md#event-study) explain timing, export and limits. **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. Current revisions and membership cannot establish historical tradability.

### Check a credit alert

Open **Settings → Custom Rules** and select a scope, metric and target. A named issuer can only match itself. Choose **All issuers** to cover companies and exclude CDX benchmarks. **Evaluate Now** shows a result for each enabled rule, including missing observations, stale data and failed queries. Only hits enter the history. See [alert scopes](docs/api.md#custom-alerts).

Credit, Cross-Asset and the options overlay use [cds-change-v2](docs/methodology.md#cds-change-v2). Read the two print dates and actual calendar gap next to the change. The 1D baseline is the preceding US bond session. The 5D and 30D targets allow sparse trading. Open the issuer audit to compare changed legacy results. Existing SQLite files need no migration.

### Trace a 25Δ put skew

In the in-memory options demo, switch to **2D Matrix**, filter to **Mag 7** and open **NVDA**. Expand **View Bracketing Quotes** for both wings to see the strikes used to interpolate each local IV.

In the [illustrated example](docs/assets/audit.png), the 25Δ put IV is 46.2% and the 25Δ call IV is 39.4%. Subtracting call IV from put IV gives **0.068 in decimal units, or 6.8 volatility points**. A rolling rank compares a symbol with its own history. A cross-sectional percentile compares eligible symbols on the same date and averages tied ranks. [Review the calculation methods](docs/methodology.md).

## Review an equity–credit alert

Open [Equity vs. credit](frontend/src/components/analytics/CrossAssetPanel.tsx) from the overview or visit `/analytics?tab=cross-asset&symbol=ORCL&lookback=120` to match the daily brief. ΔZ is **Z(CDS) − Z(25Δ Put IV)**, a difference of z-scores. A 5D CDS move and low IV Rank can independently trigger relative credit stress even at ΔZ = 0. The chart selector changes the plotted metric. The alert always uses the put sample. Check each sample count, last match and expiry before comparing.

[Metric IDs and compatibility](docs/api.md#metric-catalog) cover the overview and equity–credit fields. Expand the Merton audit to compare the credit snapshot with the expanding matched-sample estimate. Both subtract model spread from actual CDS. [Thresholds and model inputs](docs/methodology.md#equity-credit-z-difference) are documented alongside the formulas. Environment overrides take effect after restarting the API.

## Connect your data

Copy [`.env.example`](.env.example) to `.env` locally if you have no existing configuration. [Set up the feeds you use](docs/installation.md#data-configuration), restart the API and refresh each market separately. Automatic sync on open is off by default. Keep the unauthenticated API on `127.0.0.1`.

- **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed ThetaData Free option quotes. IV and Delta are local Black–Scholes–Merton estimates with carry inferred from put-call parity. The model approximates American exercise.
- **N/A** means a value is missing, rejected or cannot be computed. A measured zero remains zero. Each market has its own [coverage and freshness rules](docs/methodology.md#five-domain-market-status).
- Backtests enter at the next session’s close and exclude costs, slippage and borrowing. Reconstructing history with current constituents can introduce survivorship bias. See [backtest assumptions](docs/methodology.md#6-backtest-execution-and-return-accounting).

## Audit an equity–credit alert

The [local MCP guide](docs/mcp.md#research-example) walks through an alert, conflicting evidence, dated readings, snapshot differences and historical events. The [similarity measure](docs/methodology.md#joint-regime-distance-v1) compares disjoint windows using standardized CDS and equity pressure. It uses no forward returns. Event previews report incomplete exits and uncertainty separately. Run `python mcp_server/smoke.py` with the [test dependencies](docs/mcp.md#offline-verification) for a synthetic example without a user database.

## Desktop, integrations and development

| Task | Guide |
|---|---|
| Build a desktop app | [Windows x64 with WebView2](docs/installation.md#build-from-source) · [Apple Silicon macOS](docs/macos.md#build-and-verify) |
| Query local snapshots | [Interactive API](http://127.0.0.1:8000/docs) · [Requests and responses](docs/api.md) · [16 read-only MCP tools](docs/mcp.md) |
| Check research settings | [IV Rank](docs/methodology.md#ticker-iv-rank-and-historical-replay) · [Constant maturity](docs/methodology.md#optional-constant-maturity-at-fixed-delta) · [Portfolio marks](docs/methodology.md#portfolio-valuation-and-missing-observations) |
| Develop and test | [Architecture](docs/architecture.md) · [Offline tests](CONTRIBUTING.md) · [Privacy](SECURITY.md) |

The [MIT license](LICENSE) covers the code. Market data remains subject to each provider’s terms. The repository contains no account credentials or market history.
