# Changelog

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
