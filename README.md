<div align="center">

# US Cross-Asset Market Monitor

**Track US dollar liquidity, options, credit, index valuations and positioning on one local dashboard.**

[简体中文](README.zh-CN.md) · [Downloads](#desktop-downloads) · [Quick start](#quick-start) · [Gallery](docs/gallery.md) · [Data sources](docs/installation.md#data-configuration) · [Methods](docs/methodology.md) · [API](docs/api.md) · [MCP](docs/mcp.md)

[![v0.1.0](https://img.shields.io/badge/version-v0.1.0-087f8c)](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0)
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
| Windows x64 | **[Portable ZIP](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-windows-x64.zip)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256.txt) | Extract the entire folder and run `USQuantTerminal.exe`. Requires Microsoft Edge WebView2. |
| macOS 15+ · Apple Silicon | **[DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-macos-arm64.dmg)** | [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256-macos-arm64.txt) | Open the image and drag `USQuantTerminal.app` to Applications. |

Both packages include the runtime. Verify the checksum before opening the download. The Windows app is unsigned. The Mac app uses an ad-hoc signature without Apple notarization, so Gatekeeper may block it.

[v0.1.0 release notes](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0) · [Windows verification](docs/installation.md#windows-desktop) · [Mac installation](docs/macos.md#install-and-run) · [Mac verification report](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/verification-macos-arm64.json)

To try the app without credentials, select **EN → Overview → Try in-memory options demo**.

## Preview

| Options · skew radar | Cross-Asset · liquidity, volatility and credit |
|:---:|:---:|
| [![Options demo with local IV and Delta estimates](docs/assets/radar.png)](docs/assets/radar.png) | [![Three market indicators on synthetic test data](docs/assets/synthesis.png)](docs/assets/synthesis.png) |

*The [12 screenshots](docs/gallery.md) use synthetic inputs and show the earlier interface. The built-in demo populates Options only.*

## Quick start

To run from source, use **Python 3.13**, **Node.js 22** and npm. The first installation downloads dependencies. The options demo needs no market account, keys or `.env` file.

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

**3. Open the [options demo](http://127.0.0.1:3000/options?demo=1)** and look for **DEMO DATA**. Its quotes stay in memory and never enter [Overview](http://127.0.0.1:3000/) or market history. If the page cannot connect, check [API health](http://127.0.0.1:8000/api/health). Use Ctrl+C in each terminal to stop.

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

### Trace a 25Δ put skew

In the demo, switch to **2D Matrix**, filter to **Mag 7** and open **NVDA**. Expand **View Bracketing Quotes** for both wings to see the strikes used to interpolate each local IV.

In the [illustrated example](docs/assets/audit.png), the 25Δ put IV is 46.2% and the 25Δ call IV is 39.4%. Subtracting call IV from put IV gives **0.068 in decimal units, or 6.8 volatility points**. A rolling rank compares a symbol with its own history. A cross-sectional percentile compares eligible symbols on the same date and averages tied ranks. [Review the calculation methods](docs/methodology.md).

## Connect your data

Copy [`.env.example`](.env.example) to `.env` locally if you have no existing configuration. [Set up the feeds you use](docs/installation.md#data-configuration), restart the API and refresh each market separately. Automatic sync on open is off by default. Keep the unauthenticated API on `127.0.0.1`.

- **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed ThetaData Free option quotes. IV and Delta are local Black–Scholes–Merton estimates with carry inferred from put-call parity. The model approximates American exercise.
- **N/A** means a value is missing, rejected or cannot be computed. A measured zero remains zero. Each market has its own [coverage and freshness rules](docs/methodology.md#five-domain-market-status).
- Backtests enter at the next session’s close and exclude costs, slippage and borrowing. Reconstructing history with current constituents can introduce survivorship bias. See [backtest assumptions](docs/methodology.md#6-backtest-execution-and-return-accounting).

## Desktop, integrations and development

| Task | Guide |
|---|---|
| Build a desktop app | [Windows x64 with WebView2](docs/installation.md#build-from-source) · [Apple Silicon macOS](docs/macos.md#build-and-verify) |
| Query local snapshots | [Interactive API](http://127.0.0.1:8000/docs) · [Requests and responses](docs/api.md) · [Ten read-only MCP tools](docs/mcp.md) |
| Check research settings | [IV Rank](docs/methodology.md#ticker-iv-rank-and-historical-replay) · [Constant maturity](docs/methodology.md#optional-constant-maturity-at-fixed-delta) · [Portfolio marks](docs/methodology.md#portfolio-valuation-and-missing-observations) |
| Develop and test | [Architecture](docs/architecture.md) · [Offline tests](CONTRIBUTING.md) · [Privacy](SECURITY.md) |

**Version history.** [v0.1.0](CHANGELOG.md) starts a new release series under the Market Monitor name. The existing `USQuantTerminal` desktop filenames and data paths remain compatible. Back up any previous SQLite database before following the [upgrade and replay guide](docs/api.md#upgrading-a-local-database).

The [MIT license](LICENSE) covers the code. Market data remains subject to each provider’s terms. The repository contains no account credentials or market history.
