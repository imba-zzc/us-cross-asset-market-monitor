# API and data operations

[Home](../README.md) · [Setup](installation.md) · [Methods](methodology.md)

Start the backend and open [interactive API documentation](http://127.0.0.1:8000/docs). The server publishes machine-readable [OpenAPI](http://127.0.0.1:8000/openapi.json) from the actual routes. Keep this single-user application on loopback. The API includes local writes and actions that contact external services.

## Read-only MCP integration

See [setup and tool schemas](mcp.md). Health adds `application` and, on the embedded server, `desktop_instance`. An `X-UQT-Research: 1` header omits calendar enrichment for dashboard and ticker reads and skips repair state for dashboard and data health. This flag only reduces auxiliary reads. It grants no permissions. Strategy responses add the selected snapshot’s `provider`. Cross-asset responses add `evaluated_on` and `option_cutoff`, distinct from the latest available `as_of_date`. Health reports `cds.latest_valid_entities` on the latest valid date. CTA cards expose finite sample counts for the same 252/756 observations used by their existing percentile calculations.

## Offline lesson and feed setup

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测**

`/?demo=case` is a frontend URL. The [lesson](architecture.md#offline-lesson) reads one bundled teaching file. It has no FastAPI endpoint, export, database rows, saved snapshots, alert evaluations, notifications, provider calls or MCP tools. The production overview, history and default MCP reads have no path to these values.

**Set up my data** fetches `GET /api/overview/setup` on demand without arguments. This read returns configuration flags and process-local job states. It never probes a provider or opens a database session. Combine it with the existing `data_freshness` in [Overview](#data-overview) for dates, coverage and staleness.

| Field | Meaning |
|---|---|
| `options` | `mock`, `configured` or `unconfigured`. Configuration alone cannot establish connectivity or access. |
| `sec_default_contact` | True when a local SEC contact still needs to be set. |
| `history` | `option_rank_samples`, `breadth_prior`, `scan_sessions`, `scan_pairs`, `valuation_weeks` and `cta_warmup` describe analysis windows or minimums. `liquidity_days` and `positioning_years` are configured lookbacks for planning. |
| `jobs` | One state for each of `options`, `credit`, `liquidity`, `valuation` and `positioning`. Values are `idle`, `running`, `completed`, `error` or `null` for an unknown state. No raw errors, contact details or credentials are returned. |

On ordinary startup the UI checks `GET /api/health` and sends `POST /api/refresh/on-open` only when `auto_sync.on_open` is enabled. Both explicit demo URLs skip this opening check. The setup panel makes no changes to sync policy or running jobs.

## Inspect a synthetic option chain

From a local shell with the backend running, try these read-only requests.

```sh
curl "http://127.0.0.1:8000/api/dashboard?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA/term-structure?force_mock=true"
```

Look for `DEMO DATA`, `put_contract_details.source_contracts` and `call_contract_details.source_contracts`. The demo never writes synthetic chains into the market history. The default dashboard reads cached observations. No stored observations means an empty list and an explanation.

The original `/options?demo=1` radar still uses the separate in-memory provider. Its refresh reads the mock dashboard. `GET /api/watchlists?read_only=true` avoids seeding or migrating groups on a read. Explicit watchlist edits still update the user's symbol groups. For demo responses only, `GET /api/dashboard/export?force_mock=true` suggests a `DEMO_` filename and appends a bilingual `demo_notice` to each CSV row. The notice travels with the rows even if the desktop save dialog uses another name. The real CSV schema is unchanged.

For actual options, the provider metadata identifies **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are estimated locally. Use the valuation date recorded with each observation. A missing value appears as JSON `null`, an empty CSV field or N/A in the UI. A numeric zero remains a measurement.

<a id="command-center"></a>

## Data overview

`GET /api/overview/command-center` is a local, read-only aggregate for `/`. The options UI at `/options` continues to use `GET /api/dashboard` and `GET /api/dashboard/export`. The MCP route allowlist is unchanged.

```sh
curl "http://127.0.0.1:8000/api/overview/command-center?pillar=credit&severity=warning&lookback_days=180&limit=18"
```

| Optional parameter | Values and scope |
|---|---|
| `pillar` | `liquidity`, `options`, `credit`, `valuation`, `positioning`. Omit for all. Equity–credit pairs appear under credit. |
| `severity` | `critical`, `warning` or `info`. Filters apply before truncation and only affect signals. |
| `limit` | 1–100, default 18. |
| `lookback_days` | 1–730 calendar days for equity–credit divergence and scanner comparisons, default 180. The UI offers 90, 180 and 365 days. |

The response includes `evaluated_on` (Eastern date), `pillars`, `valid_pillar_count`, `missing_pillars`, `stale_pillars`, `stressed_pillars`, `overall_coverage` (0–1), `confidence` and `regime_clock` with a regime code, bilingual labels and summaries. Each pillar has a state, date, coverage, metrics and dated indicators. Check each indicator's `age_sessions/max_sessions` or `age_days/max_days` when dates differ. `data_freshness` lists each module's latest date, coverage, state and expiry flag. A module may have newer partial observations than the latest assessable composite. For example, an individual CTA contract can update before the US equity composite. The [clock and ranking rules](methodology.md#five-domain-market-status) describe partial observations.

Each `signals[]` row includes `id`, `pillar`, `symbol`, `signal_type`, `severity`, `title_zh`, `title_en`, `metric_label`, `metric_value`, `reference_note`, `as_of_date`, `source_label`, `deviation` and `href`. Links include `/options?inspect=NVDA`, `/analytics?tab=cross-asset&symbol=NVDA`, `/liquidity?indicator=move_index`, `/valuation` and `/positioning`. Options are **THETADATA FREE EOD · 1-DAY DELAYED** with locally estimated BSM IV and Delta.

`market_pulse` and `market_pulse_dates` pair each reading with its observation date. Suffixes indicate percentage points, volatility points, basis points, USD billions or USD trillions. For compatibility, the API still returns `portfolio_summary`. The dashboard presents portfolio analysis only under **Cross-Asset → Extended Tools**. The field includes priced and total position counts, strict USD totals, warning codes and a warning count including CDS alerts. `upcoming_catalysts` spans today through day 14, including stored earnings for the universe and watchlists. Scheduled local macro dates can appear before any market sync. An empty database returns regime `unavailable`, zero valid pillars, an empty signal list, null market metrics and zero positions.

### Overview comparisons

The existing `signals` array remains the ranked, current-only view. `radar.items` includes comparison results, including prior hits that can no longer be evaluated. Pass `change=new|ongoing|resolved|insufficient_data` and zero-based `offset` (default 0) for this page. `pillar`, `severity` and `limit` apply to both views. `radar.counts` follows domain and severity filters before change selection and pagination. `total` is the selected count before slicing. `eligible` counts comparable current tests across all domains. `saved_on` is the most recent included save date, or null.

Each row adds `business_key`, `active`, `change`, `comparison_reason`, `previous_evaluation`, `previous_date`, `previous_value`, `previous_metric_label`, `previous_signal_type` and `gap_days`. Use the per-row dates, since domains advance independently. An inactive row's title, severity and reference describe its prior trigger. Its current value and date are null if unavailable. Codes include `no_baseline`, `expired`, `missing_observation`, `date_mismatch`, `missing_or_stale`, `method_changed` and `revision_or_backfill`. See [comparison rules](methodology.md#overview-history-and-saved-comparisons).

`POST /api/overview/evaluations?lookback_days=180` explicitly saves all eligible local evaluations. Use 1–730 days, default 180, with no request body. Returns `evaluated_on`, `lookback_days` and number of new records `saved`. Repeating the same assessment writes zero entries. The action neither fetches market data nor sends notifications. The additive `radar_evaluations_v1` table starts empty on upgrade. No existing alert or market table is rewritten. There is no automatic baseline backfill.

Each `pillars.*.trend` includes the representative `metric_id`, `method_version`, `term_method`, `rank_method`, `date`, window `start/end`, `samples`, `minimum`, `percentile`, `reason` and the latest `points[{date,value}]`. `scan_summary` reports available and total cells with counts and examples under `divergent` and `confirmed`.

### Scanner evidence

Use `GET /api/analytics/cross-asset?symbol=ORCL&lookback_days=180`. This retains the original alert and chart fields. `scan_config` supplies the rolling session window, minimum samples and band. Each pair adds `mapping` (`issuer` or `etf_proxy`), `sector`, `term_method` and `scan` by right axis.

| Right axis | Metric ID | Input |
|---|---|---|
| `put_25d_iv_pct` | `scan_cds_put_z` | Put IV in percent |
| `atm_iv_pct` | `scan_cds_atm_z` | ATM IV in percent |
| `raw_skew_vol` | `scan_cds_skew_z` | Raw skew in volatility points |
| `spot` | `scan_cds_inverse_spot_z` | Negative EOD price for comparison, original USD for display |

Cells contain `metric_id`, `method_version`, `count`, `sessions`, fractional `coverage`, `last_date`, `current_gap`, `state` and `reason`. Valid states are `credit`, `equity`, `both_high`, `both_low` and `neutral`. Only `current_gap` and `state` describe the current comparison. See [formulas and calendars](methodology.md#rolling-cross-asset-scanner).

The selected pair has `scan_detail.expires_on` and `scan_detail.cells[axis]` for all four axes. An unknown explicit symbol has no detail. Inspect `last` for the last actual pair, Z inputs, rolling gap and change correlation. `percentile_samples` counts finite historical gaps. `exclusions` aggregates daily rejection reasons. In `points`, a null `exclusion` identifies a genuine pair. Each row includes the source date, CDS and right-axis values, rolling counts and statistics, and `difference_reason` when an eligible level lacks a valid predecessor. The spot series includes `price_source` when recorded. Both `scan_detail.option_terms` and each saved `scan_archive[issuer].option_terms` map valid option dates to their tenor methods, including dates without an eligible CDS print.

The scanner requests `include_watchlists=true` to read local groups without creating a default group. The default response omits them. The research header suppresses watchlists and scanner calculations, keeping the MCP projection unchanged. The UI accepts `/analytics?tab=cross-asset&symbol=ORCL&metric=spot&lookback=90`. Option audit links pass `date=YYYY-MM-DD`, and CDS links preserve `lookback`. These parameters work with desktop static routes.

## Common requests

| Goal | Method and path |
|---|---|
| Check provider status and public settings | `GET /api/health` · `GET /api/config` |
| Load a saved trading date | `GET /api/dates` · `GET /api/dashboard?valuation_date=YYYY-MM-DD` |
| Review data quality or export | `GET /api/analytics/data-health` · `GET /api/dashboard/export` |
| Estimate an option structure | `POST /api/ticker/{symbol}/strategy/evaluate` |
| Compare equity and credit | `GET /api/analytics/cross-asset` · `GET /api/cds/entity/{symbol}/history` |
| Inspect macro series | `GET /api/liquidity/indicator/{indicator_id}/history` |
| Audit index constituents | `GET /api/valuation/index/{index_id}/constituents` |
| Compare systematic positioning and filings | `GET /api/positioning/cta/{symbol}/history` · `GET /api/positioning/cftc/{symbol}/history` |
| Examine historical outcomes | `GET /api/analytics/backtest` · `GET /api/analytics/backtest/custom` |
| Study a signal | [Event study](#event-study) · `POST /api/analytics/event-study` |
| Inspect local positions | `GET /api/portfolio/risk?hedge_benchmark=SPY` |
| Export a research brief | `GET /api/reports/tearsheet?format=markdown` |

For backtests, `as_of_date` is inclusive. Use `horizons=5,10,20` for the regime study and `horizon=10&direction=long` for the custom study. Inspect sample counts, missing-entry counts, missing paths, the entry lag and the score method alongside returns. [Session and return accounting](methodology.md#6-backtest-execution-and-return-accounting) explains how gaps affect each statistic.

## Event study

Open `/analytics?tab=backtest&mode=events`. For a focused review, open the equity–credit scanner, select a **Credit higher** or **Equity higher** cell and choose **Study this event**. For the directional alert beneath the scanner, choose **Study this alert**. The link carries the symbol, direction, axis, lookback, rule metadata, source date and Eastern cutoff. The browser flags mismatched thresholds or a missing hit. From a revised replay, **Study with revised data** opens a separate reconstruction. An archived cell passes its snapshot ID for an evidence comparison. Strict replay has no eligible option series.

The following paths are relative to `/api/analytics/event-study`. These local requests never refresh the market cache, send notifications or create a watchlist. Responses use `Cache-Control: no-store`.

| Request | Result |
|---|---|
| `GET /options` | Tickers, read-only groups, Eastern today, method version, default seed, date limit and local saved report summaries. |
| `POST` at the base path | Read-only preview. Supply the JSON specification below. |
| `POST /reports?fingerprint={preview.fingerprint}` | Send the same specification. The server recomputes it and checks the fingerprint. Returns 201 and a new local ID. Changed evidence returns 409 with no write. |
| `GET /reports/{id}` | Frozen report, UTC save time and ID. Unknown IDs return 404. |
| `GET /export?id={id}` | UTF-8 CSV from the frozen report. One row per event and horizon, including skipped windows. Empty cells indicate unavailable values. The CSV includes assumptions, versions, timing, prices, evidence, gross and reported returns, benchmark, drawdown, gap and exclusion fields. |

Example preview request body

```json
{
  "event": "credit", "symbol": "ORCL", "basis": "scanner", "metric": "put_25d_iv_pct",
  "start": "2024-04-01", "end": "2025-04-01", "lookback_days": 180,
  "occurrence": "persistent", "cooldown": 0, "benchmark": "SPY", "horizons": [5, 10, 20, 60],
  "cost_bps": 0, "slippage_bps": 0, "train_pct": 70, "folds": 3, "seed": 42
}
```

- Require `event` in `credit`, `options`, `joint` or `inversion`. Supply exactly one uppercase ticker or replace `symbol` with `watchlist` containing the exact local group ID. Empty, missing and unreadable groups return 422. Equity–credit aliases resolve before deduplication.
- Require an inclusive signal `start` and research date `end` from 1900 through Eastern today. The range includes at most `EVENT_MAX_DAYS` calendar days (3653 by default). Research dates differ from the legacy observation cutoff. Delayed prices stop strictly before `end`. An optional API field `release_floors` maps observation dates to offset-aware timestamps, for example `{"2025-01-17":"2025-01-21T16:01:00-05:00"}`. This supplies a conservative lower bound for batch availability.
- Pressure events default to `basis=scanner` with `put_25d_iv_pct`. Other scanner axes are `atm_iv_pct`, `raw_skew_vol` and `spot`. The `alert` basis requires the put axis. `lookback_days` is 0–730 calendar days with 0 for all earlier history. Optional `source_snapshot` must identify a revised scanner snapshot matching cutoff, lookback, ticker, axis and direction. Mismatches return 422.
- Choose `first` or `persistent` and 0–252 sessions of spacing. Select a nonempty unique subset of the four horizons. Both friction settings are per side, 0–1000 bp each. Training uses 10–90% of sessions, with 2–10 rolling folds. The seed is an unsigned 32-bit integer. Extra fields or invalid combinations return 422.

Check `rule`, `parameters`, `symbols`, `issuers`, `sampling`, `warnings` and `exclusions` alongside the window counts. `option_cutoff` follows the replay clock. `price_cutoff` also accounts for late batches. `path` uses offsets from T. `events[].outcomes` keys are session counts such as `"5"`. Each entry has a planned exit date, endpoint return or reason, first missing path date, benchmark and excess. `windows` and `validation.{train,test,rolling}` use the [same reported-return method](methodology.md#event-study-v1). The main sample includes completed windows crossing internal splits. Validation purges those crossings. Insufficient independent intervals give a null CI with `insufficient_clusters`.

**THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. Only revised data can support these rules. The report distinguishes assumed knowledge from verified publication and UTC save time. A saved report preserves its evidence even if later repairs change a fresh study. The additive `event_reports_v1` table is created at startup. The [offline upgrade](#upgrading-a-local-database) includes it in `missing_replay_tables` and the backup check.

## Custom alerts

`GET /api/alerts/rules` returns the existing `items` plus `options` with allowed `metrics` by scope, configured symbol and issuer lists, readable watchlist IDs and bilingual indicator names. `POST /api/alerts/rules` validates the scope, target and finite thresholds. Invalid combinations receive HTTP 422. The optional secondary condition requires all three secondary fields, uses the same scope and must pass on the same record. Liquidity supports one condition.

| Scope | Metrics | Target, including empty behavior |
|---|---|---|
| `symbol` | Option metrics from `options.metrics.symbol` | One configured ticker required. |
| `universe` | Same option metrics | Empty only. All eligible non-demo option records. |
| `watchlist` | Same option metrics | Exact group ID, case sensitive. Empty combines all groups. An empty group has no candidates. A deleted group cannot fall back to other groups. |
| `cds` | `cds_5y_bps`, `cds_change_{1d,5d,30d}_bps`, `slope_1s5s_bps`, `spread_vs_ig_bps`, `merton_residual_bps` | One configured CDS code, including an explicitly named benchmark. Select `*` for all non-benchmark issuers. An empty target preserves this all-company mode for compatibility. |
| `liquidity` | `composite_stress` or `indicator_value` | The composite accepts empty or `composite_stress`. An indicator requires its exact configured ID. Missing indicators never select the composite. |

Empty means omitted, JSON null or the empty string. A whitespace-only submission is rejected. Creation normalizes stock and CDS codes to uppercase and indicator IDs to lowercase. Re-evaluation checks saved rules without rewriting them. Old incompatible rules, including CDS metrics in an options scope, cannot trigger. Recreate them under the matching scope. A stale options snapshot, expired liquidity indicator or composite with an expired scored contributor cannot trigger. Numeric zero can satisfy a condition.

`POST /api/alerts/evaluate?persist=false` returns `count`, `hits` and a separate `diagnostics` entry per enabled rule. Entries include `rule_id`, `scope`, `target`, `status`, `reason` and hit `count`. The route never dispatches a notification. Default `persist=true` records only matches, retaining the existing cap of 30 history rows per evaluation. `GET /api/alerts/history` keeps the original schema. For new CDS change hits, `metric_summary` contains the version, both dates and the calendar interval. `valuation_date` is the issuer print date. Earlier history stays untouched.

| Status | Meaning |
|---|---|
| `triggered` | At least one scoped candidate passed. |
| `not_triggered` | No hits and at least one eligible comparison missed the threshold. |
| `stale` | No usable comparison and at least one expired observation. |
| `no_data` | No usable input. Check reasons such as `unknown_target`, `missing_metric`, `low_confidence` and `no_baseline_in_window`. |
| `query_failed` | A required source or group could not be read. A failed rule-list read returns one diagnostic with null rule ID. |

`GET /api/notifications/brief` separates `rule_diagnostics` from `custom_rule_hits`. Non-hit diagnostics remain local and are omitted from outgoing webhooks and optional model prompts. Automatic dispatch stays silent when custom rules are enabled and neither custom nor independent alerts fired. Scheduled briefs without custom rules and explicit test deliveries retain their previous behavior. In the [offline regression](../backend/tests/test_alert_scope.py), only MSFT breaches the 100 bp threshold. A missing, stale or misspelled ORCL rule previously matched MSFT. Each now produces zero hits, zero new history rows and zero calls to the two fake senders.

## Metric catalog

`GET /api/analytics/metrics` returns an array of [typed definitions](../backend/app/models/metrics.py). `GET /api/analytics/metrics/{metric_id}` returns one definition or 404. Both are read-only and independent of database state. Each definition includes `id`, `name_zh`, `name_en`, `unit`, public `source`, `frequency`, `available_at`, `missing_policy`, `method_version` and supported `analyses`. Availability describes a cutoff or release convention. Actual ISO dates accompany the observations. There are no provider settings, credential flags or connection details in the catalog. The overview and cross-asset routes include a keyed subset in `metric_definitions`.

### Legacy fields and stable metric IDs

| Existing field or response path | Catalog ID | Canonical value and compatibility |
|---|---|---|
| `market_pulse.*`, `pillars.*.metrics.*` | Same key, e.g. `spy_atm_iv_pct`, `qqq_vrp_vol`, `cdx_ig_bps`, `spx_pe` | Retain the existing suffix units and dates. Covers all 14 readings and five pillar cards. |
| Entity `par_spread_bps`, pair `cds_5y_bps`, series `cds_bps` | `cds_5y_bps` | bp. Series `cds_aligned_bps` may include carry and is excluded. |
| Entity `change_{1,5,30}d_bps`, existing `cds_change_*d_bps` and `cds_changes[period].change_bps` | `cds_change_1d_bps`, `cds_change_5d_bps`, `cds_change_30d_bps` | bp. Keep [versioned date and baseline evidence](#cds-comparison-fields). |
| `put_25d_iv`, `put_25d_iv_pct` | `put_25d_iv_pct` | Percent. Multiply decimal ticker IV by 100 once. |
| `atm_iv`, `options_atm_iv`, `atm_iv_pct` | `atm_iv_pct` | Percent. The first two fields stay decimal. |
| `raw_put_skew`, `raw_put_skew_vol_points`, `options_raw_skew_vol`, `raw_skew_vol` | `raw_skew_vol` | Volatility points. Only the first field is decimal. |
| `iv_rank`, `options_iv_rank` | `iv_rank` | 0–100. See `divergence.evidence.iv_rank_source`. |
| `divergence_z`, `divergence_signal` | `divergence_z` | Difference of z-scores. Same value formula and legacy enum strings. Read `divergence` for causes and current validity. |
| Pair `merton_residual_bps` | `merton_residual_bps` | Actual minus fair in bp, `merton-paired-v1`. |
| Credit entity and saved CDS rule `merton_residual_bps` | `credit_merton_residual_bps` | Actual minus fair in bp, `merton-snapshot-v1`. Keep the existing rule name and payload key. |

These fields are read-time additions. No migration, refetch, rule rewrite or changes to saved history are required. Old clients may ignore unknown fields. Use `null` for unavailable values and preserve numeric zero. Real options are **THETADATA FREE EOD · 1-DAY DELAYED** with local BSM IV and Delta estimates.

### Equity–credit evidence

Compare `GET /api/analytics/cross-asset?symbol=ORCL&lookback_days=120` with `GET /api/overview/command-center?pillar=credit&lookback_days=120` and `GET /api/notifications/brief` on the same evaluation date. The cross-asset response separates `evaluated_on`, `option_cutoff`, `as_of_date` and the last actual pair. The chart's `lookback` query preserves the requested window.

- `pairs[]` and `focus_pair` carry `paired_samples[put_25d_iv_pct|atm_iv_pct|raw_skew_vol]` with `count` and `last_date`. The old `aligned_points` and `atm_aligned_points` continue to count put and ATM pairs.
- `divergence` supplies `metric_id`, `unit`, `method_version`, `lookback_days`, `evaluated_on`, `sample_count`, `last_pair_date`, exclusive `expires_on`, `thresholds` and `evidence`. The latter includes both Z values, their difference, Rank and its source, change, version and both comparison dates. `z_reason` explains a null gap even if the independent rule fires. `reason` explains an unavailable decision, including rejected updates, mismatched dates or expiry.
- `z_band` describes only the historical difference. `direction` is the classification after precedence. `triggers` may contain `z_credit`, `z_options`, `cds_5d_and_iv_rank` and `critical_abs_z`. `critical_direction` records the side of a severe difference. `severity` is `warning`, `critical` or null. A lone widening and Rank trigger uses `primary_metric=cds_change_5d_bps` even when ΔZ is finite. The radar signal and brief divergence carry the same decision. Legacy `*_leading_stress` names encode relative pressure only.
- `merton` on credit entities and cross-asset pairs identifies the [specific model](methodology.md#structural-cds-benchmarks). `window_start` is null for all history. `window_end` is the view boundary. `sample_start`, `sample_end`, `sample_count` and `option_date` report actual coverage. Reference and current IV, rates, recovery and leverage are decimals. Spot is USD. `merton_implied_leverage` retains calibrated L*. Repricing uses `merton.effective_leverage`. Inspect `reason`, `alert_blocked_by`, `expires_on`, `color_band` and `color_threshold_bps`. Cross pairs add `merton_alert` and `merton_alert_threshold_bps`. Supplemental `merton_alerts` in the brief do not independently initiate notification delivery.
- `GET /api/analytics/tri-pillar` adds `lead_lag_min_pairs`. See [formulas and configurable thresholds](methodology.md#equity-credit-z-difference).

## CDS comparison fields

`GET /api/cds/dashboard` and `GET /api/cds/entity/{symbol}/history` keep `change_1d_bps`, `change_5d_bps` and `change_30d_bps` on the entity. `alert_reasons` lists current built-in triggers (`5d`, `30d`, `inverted`). `GET /api/analytics/cross-asset`, the option dashboard and ticker details keep `cds_change_5d_bps` and `cds_change_30d_bps`. These numeric fields now use [cds-change-v2](methodology.md#cds-change-v2). An unknown explicit cross-asset symbol leaves `focus_pair` null and `series` empty. The complete `pairs` list remains available.

Read `cds_changes["1d"|"5d"|"30d"]` on each entity, pair or linked option record. Each entry gives `version`, `target_days`, `baseline_date`, `end_date`, `actual_days`, `change_bps`, `status` (`exact`, `within_window`, `unavailable`), `reason` and `legacy`. The latter holds differing `credit-v1` and `cross-v1` comparisons by version. Dates are ISO calendar dates. A holiday-spanning prior bond session counts as exact. An unavailable result has a null number and diagnostic reason.

`GET /api/cds/export` and `GET /api/dashboard/export` append `change_{period}_*` audit columns for the exported periods, including legacy JSON when different. Missing numbers are blank. The brief, Markdown and printable HTML reports include actual date ranges. No SQLite migration or market refresh is required.

## Volatility research

`GET /api/ticker/{symbol}/volatility-research?as_of_date=2025-04-02&date_a=2025-04-01&date_b=2025-04-02` is an example with observation dates. The required `as_of_date` caps the archive index and both dates. B defaults to the cap and A defaults to the last archived session strictly before B, possibly several sessions earlier. With no prior archive A stays null. Explicit dates are never substituted. Equal and reverse dates are allowed. Invalid dates, symbols and dates beyond the cap return 422. The route has no provider, refresh or demo path.

Under [eod-slices-v1](methodology.md#eod-slices-v1), `data_label` is **THETADATA FREE EOD · 1-DAY DELAYED**. Both `iv_method` and `delta_method` are `local_bsm`. The response contains the following fields.

| Field | Meaning |
|---|---|
| `archive_dates`, `date_a`, `date_b` | Descending non-demo equity sessions for the symbol with a non-null chain blob, then the requested endpoints. Only the selected days are decoded. The index does not guarantee usable quotes. |
| `axis`, `fixed_dte[]`, `same_expiry[]` | Signed spot Delta targets with null denoting ATM. Each grid row has a numeric day count or ISO expiry as `target`, plus `legs_a` and `legs_b` with real expiration, DTE and time weight. |
| `cells.P25` and peers | `iv_a` and `iv_b` in decimals, `change_vol` in volatility points, and `diagnostic_a` / `diagnostic_b`. A top-level `diagnostic` vetoes comparisons across providers or snapshot term methods. |
| `days[date].slices[]` | Match each leg by expiration and DTE within its own date. The parent carries provider, spot, rate source and snapshot method. The slice includes F (`forward`), q (`carry`), rate, parity pair count, quality, warnings and verified quote count when available. `skew_vol` is in points. `forward_vol_pct` is annualized percent for the interval ending here. |
| `points.P25` and peers | Decimal IV, method, strike coordinate, diagnostic and only the contributing `quotes` with strike, option type, bid, ask, mid, local IV, signed Delta and IV weight. A model strike is never a market quote. |
| `snapshot_legs` | When the original ATM summary is reproducible, these legs lead to `points.snapshot_atm` at the nearest listed strike. The history panel reads `GET /api/ticker/{symbol}/history?as_of_date=...` for saved scalars and loads older evidence on demand by requesting A = B. |

Missing data yields 200 with null results and reasons such as `missing_chain_archive`, `missing_expiration`, `missing_delta_bracket`, `maturity_extrapolation`, `convexity_failed` or `calendar_variance_inversion`. A measured zero survives. Neither grid contains the full compressed chain. Existing endpoints and database schema are unchanged.

## Strategy and volatility responses

`POST /api/ticker/{symbol}/strategy/evaluate` accepts `valuation_date`, `days_elapsed`, `force_mock` and `template_id` (default `put_spread`). The other templates are `put_backspread`, `risk_reversal`, `short_strangle`, `iron_condor` and `calendar_spread`. Omit `legs` for strict mode. A demo request can use the following body.

```json
{"valuation_date":"2025-04-01","force_mock":true,"template_id":"short_strangle","days_elapsed":7}
```

Success keeps the original USD totals, per-share prices, signed quantities, Greeks, payoff and matrix fields. `mode` is `strict` or `user_scenario`. `data_label` identifies demo or delayed EOD data. Each verified leg carries `expiration`, `dte`, `rate`, `carry`, `forward`, `target_delta` (null for ATM), `actual_delta`, `greeks.delta`, `bid`, `ask`, `price_source=quote_midpoint`, `model_price`, `iv_source=local_bsm`, `mark_method=market_quote`, `quote_quality` and `warnings`. Preserve fractional cents and full IV precision. A recovered calendar leg warns `term_from_verified_chain`.

Supplying a nonempty `legs` list requests an explicit scenario. For example, this demo models a free entry.

```json
{"valuation_date":"2025-04-01","force_mock":true,"legs":[{"option_type":"put","strike":165,"quantity":1,"dte":29,"iv":0.46,"entry_price":0}]}
```

Use `put` or `call`, positive finite strike, decimal IV within configured solver bounds, positive integral DTE and a nonzero signed integer quantity. A finite nonnegative entry has `price_source=user_scenario`. Omitted or null entry gives `theoretical_bsm`. Bid and ask remain null and `iv_source` is `user_scenario`.

A missing snapshot returns 404. Unpriceable templates return 422 with structured `detail` and no premium or payoff. Codes include `missing_term_structure`, `invalid_expiration`, `no_common_strike`, `no_valid_quote`, `delta_too_far`, `invalid_strike_order`, `inconsistent_chain`, `missing_pricing_inputs`, `snapshot_mismatch`, `unknown_template` and `invalid_scenario`. Inspect leg, dates, window, field or distance where applicable. A partial example follows.

```json
{"detail":{"code":"missing_term_structure","leg":"far","option_type":"put","template_id":"calendar_spread","front_expiration":"2025-04-30","valuation_date":"2025-04-01","window":[60,120]}}
```

- `GET /api/analytics/compare` returns `latest[].vrp_vol` and `series[].{symbol}__vrp_vol`. Compare the observation date to ticker `vrp_vol_points` or three-pillar `spy_vrp_vol`. Gaps restart the window. A null VRP fails either bound of an active backtest VRP filter.
- `GET /api/ticker/{symbol}` reports `tail_probs` from verified inputs. Tail fields are percentages. Chart `density` is a probability fraction per 1% return bin. When `valid=false`, probabilities are null, the chart is empty and `diagnostic` identifies `invalid_input`, `insufficient_strikes`, `invalid_smile`, `invalid_probability_mass` or `non_convex_smile`.
- `GET /api/analytics/dispersion` adds `implied_correlation_raw` (decimal), `correlation_status` (valid, infeasible, insufficient_data or invalid_input), `correlation_reason`, `correlation_lower_bound` and `corr_valid_count` per basket. `constituent_count` counts eligible members. A valid `implied_correlation` has four decimals and `implied_correlation_pct` one. Invalid estimates and their current `corr_percentile` are null. Series use basket prefixes with `__corr_pct`, `__corr_raw`, `__corr_status`, `__constituent_count` and `__disp_vol`.

See [calculation details](methodology.md#strategy-sandbox-and-explicit-scenarios). From `frontend`, run `npm ci` and `npm run test:review` for the offline React component checks.

### Pricing evidence and payoff coordinates

- Calendar legs include `forward_sample_count`. A rejected leg returns HTTP 422. Read `detail.code` (including `missing_term_structure`, `missing_pricing_inputs` and `no_valid_quote`), `leg` and optional `reason`. Examples include `missing_call_put_pair_for_forward`, `forward_estimation_failed`, `carry_calculation_error`, `carry_clamped_fallback` and `inconsistent_forward`. A failed far observation may appear as `term:<expiration>:<reason>` in snapshot warnings. A new front without usable parity has status `missing_carry`.
- `payoff_curve[].spot` is a numerical USD coordinate. Point count and spacing vary. Match spot by price instead of array position. `breakevens` keeps all in-range roots and zero-interval boundaries rounded to cents. `breakevens_exact` retains the corresponding unrounded prices, including numerical approximations for mixed expirations. `zero_intervals` lists [low, high] pairs. `max_profit_grid_usd` and `max_loss_grid_usd` are the highest and lowest signed expiry P&L in the displayed range. Neither bounds risk beyond the chart.

### Liquidity and positioning diagnostics

- `GET /api/liquidity/indicator/srf_usage/history` exposes `source_series`, `source_date` and `fallback` under each point's `meta` and the card's `latest_meta`. The FRED fallback is RPONTSYD. Source selection is per observation date.
- `GET /api/positioning/dashboard` returns `cftc_equity_aggregate[]` with `report_mode`, `report_date`, `lev_missing`, `asset_mgr_missing` and `dealer_missing`. An empty array means 4/4. A missing NQ for leveraged funds gives `lev_missing=["NQ"]` and `lev_funds_net_notional_b=null`. The diagnosis includes `equity_lev_missing`. Incomplete equity summaries have nullable `cftc_crowded_count` and dependent statistics.
- CFTC cards on the dashboard and single-contract history include `stat_unit` (`pct_oi`, `contracts` or null), `samples_1y` and `samples_3y`. `GET /api/positioning/export?scope=cftc` includes these columns and a report-date section with each group's total and missing symbols. Absent numeric values are blank in CSV.

### Cache handling for existing snapshots

No table migration is required. The compressed `chains_v2` payload accepts optional per-expiry `forward_sample_count`, `forward_warnings` and `dte`. Old chains are rechecked in memory when pricing calendars. Compatible fragments are combined before direct quotes or smiles are selected. Existing raw macro and positioning rows feed the new projections on read. The strategy payoff is calculated per request. None of these reads update SQLite.

A complete set of retained quotes can support contract marks, smile nodes and parity checks. Stored research scalars and historical volume retain the write-time selection. Explicitly reprocess affected symbol-dates from original normalized observations to replace these values. If quotes were discarded or only aggregates remain, obtain the original EOD chain again. A rank-only replay cannot recreate quote inputs. The surface repair plan also detects unsupported old far chains and can replace them on explicit apply. It preserves valid 30D anchors. Back up first and review [maintenance commands](#refresh-and-maintenance).

## Refresh and maintenance

Manual updates contact the configured providers. Options use `POST /api/refresh` and `GET /api/refresh/status`. Credit, liquidity, valuation and positioning each have their own dashboard, refresh, status and export routes under `/api/{module}`. Check the [on-open settings](installation.md#optional-updates-when-the-dashboard-opens) before enabling scheduled work.

Run commands in the activated Python environment from `backend/`. Make a backup before repairs, rescoring or maintenance.

| Command | Effect |
|---|---|
| `python -m app.scripts.repair_options` | Plan missing sessions and surface repairs |
| `python -m app.scripts.repair_options --audit` | Audit local coverage and database integrity |
| `python -m app.scripts.maintain_db --dry-run` | Preview cleanup without applying it |
| `python -m app.scripts.backfill_skew --rescore-only` | Optionally refresh diagnostic ranks, bounds, labels and scoring warnings. Ordinary reads already calculate scores from raw observations. |
| `python -m app.scripts.test_thetadata NVDA` | Check one symbol against the configured Free EOD account. The diagnostic stops on missing rates or carry instead of inventing inputs |
| `python -m app.scripts.backfill_cds --days 365` | Update DTCC trade history |
| `python -m app.scripts.backfill_liquidity --help` | List macro data options |
| `python -m app.scripts.backfill_valuation --years 5` | Update index fundamentals and prices |
| `python -m app.scripts.backfill_positioning --years 5` | Update CFTC, futures and fund data |

Read the [recovery guide](methodology.md#eod-coverage-and-recovery) before using `--apply`. The database, download caches and repair journals stay under the local data directory.

## Research response fields

| Request | Interpretation |
|---|---|
| `GET /api/valuation/dashboard?mode=point_in_time` | Default. The alternative `mode=restated` uses the separate retrospective basis. Both include `metadata.mode`, `method_version` and `survivorship_bias`. CSV export accepts the same mode. The latest constituent audit is point-in-time only and includes `filing_audit`. |
| `GET /api/cds/entity/ORCL/history` | Each day includes `mode=causal`, `direct_anchor_bps`, `anchor_date`, `anchor_age_days`, `anchor_bps`, `directions`, confidence, status and warnings. An expired anchor has a date but no usable value. |
| `GET /api/analytics/cross-asset?symbol=ORCL&as_of_date=2025-05-02` | Optional evaluation date in Eastern time. Options stop at the prior session. `aligned_points` counts exact CDS/put pairs. `atm_aligned_points` counts separate CDS/ATM pairs. `cds_filled` labels display carry. |
| `GET /api/analytics/breadth?as_of_date=2025-05-02` | Inclusive observation cutoff. Each daily row and sector has coverage counts and exclusion reasons. `metrics` splits denominators for skew, IV, term, Z and robust Z. Percentages can be null. Legacy sector median field names refer to historical percentiles in this endpoint. |
| `GET /api/analytics/tri-pillar?as_of_date=2025-05-02` | Evaluation date in Eastern time. Delayed options stop at the prior session. Inspect `pillars`, indicator ages, `overall_coverage` (fraction), `valid_pillar_count`, `missing_pillars`, `stale_pillars`, `confidence` and `regime_clock`. Lag rows include `samples`. |
| `GET /api/portfolio/risk?strict=true` | Disables the ATM proxy. Each position includes `mark_method`, `iv_used` (local BSM, decimal), date, confidence, warnings and available rate, carry, forward and expiry inputs. Only `market_quote` has a target bid/ask. `quote_quality` distinguishes a filtered chain, original legacy quotes and single-contract legacy wings. For cross-expiry interpolation, `source_qualities` follows `source_expirations` in order. Null dependent totals indicate incomplete coverage. |
| `GET /api/dashboard?valuation_date=2025-04-01` | `iv_rank`, `iv_52w_low`, `iv_52w_high`, `range_source`, `iv_classification` and `regime_key` reflect the selected day. IV Rank uses the [inclusive rolling window](methodology.md#ticker-iv-rank-and-historical-replay). CSV bounds use percentages and JSON bounds use decimals. |
| `GET /api/analytics/data-health` | `storage.methods`, `legacy_excluded`, `legacy_quality` and `option_rows_without_chain` describe migration and refetch needs. |

## Upgrading a local database

Close other writers. From `backend` with the intended app root and SQLite URL configured, run the following before first launch for a verified timestamped backup. Both commands also accept an explicit `--db PATH`.

```powershell
python -m app.scripts.upgrade_integrity --dry-run
python -m app.scripts.upgrade_integrity --apply
```

After backing up the database and stopping writers, optionally run `python -m app.scripts.repair_dispersion --dry-run` from backend. Substitute `--apply` to clear only zero dispersion on `missing_carry` rows. Use `--db PATH` to select a local file. Repeated runs are safe. No startup repair runs. Later IV or wing failures may have valid zero dispersion and are preserved.

The default plan opens an existing file read-only. Apply uses the SQLite backup API before upgrading an old schema and verifies integrity. It keeps the original unversioned tables. The application also supports additive startup migration without the CLI backup. No routine reads use legacy aggregate spreads or valuation multiples. Restore a backup to a separate path with writers stopped and point the application at that path to inspect it.

For old aggregate-only databases, repopulate from source. Match the desired historical window. Include extra early CDS days for the anchor horizon. Valid raw DTCC archives may be reused. SEC caches that discarded old revisions cannot be used. The following source refreshes may contact their respective providers.

```powershell
python -m app.scripts.backfill_valuation --years 10 --no-force-prices
python -m app.scripts.backfill_cds --days 379 --force
python -m app.scripts.repair_options --surfaces-only
python -m app.scripts.repair_options --surfaces-only --apply --resume
```

For archived v2 inputs use offline replay after schema upgrade. The share filter in `filings-v2.1` requires rerunning valuation on any earlier `filings-v2` preview database. The underlying disclosure archive format is unchanged. The CLI uses the configured SQLite path. Dry run reports available inputs. Apply processes the most recent archived valuation bundle and each stored issuer tape with its recorded rate. Resume skips completed batches matching the input and settings signature. Omit resume to force the replay. A failed unit can be run again. Old option repair journals lacking the surface version are ignored. Portfolio and breadth are projections and need no stored score rewrite.

```powershell
python -m app.scripts.rebuild_integrity --dry-run
python -m app.scripts.rebuild_integrity --apply --resume
```

Keep an independent backup before replay or a source refresh. Legacy aggregate-only inputs cannot be recovered by this offline command. Missing source disclosures, absent trade files, rejected quotes and unobserved IV wings remain unavailable.

### Constant maturity upgrade

The additive SQLite upgrade supplies `term_method` (legacy default `single_expiry`) and nullable `term_inputs_json`. The integrity upgrade plan lists `missing_term_columns`. Use `--apply` before startup for a verified backup. Startup adds columns without repricing snapshots. A refresh still replaces the same symbol/date. Preserve a separate database if comparing both runs side by side.

Dashboard and ticker details expose `term_method` and `term_inputs`. Each entry includes expiration, DTE, weight, r, F, q, sample count and dispersion, ATM and wing IVs, raw skew, status, warnings and both bracket summaries with original quotes. The aggregate wing summaries reference the same inputs and use `selection_method=total_variance`. With `constant_maturity_total_variance`, top-level DTE describes the target. Actual pricing inputs reside on each leg. History identifies the method. A mixed-method window returns null historical ranks and `mixed_term_methods`.

### Failure diagnostics

See the [exception audit](exception-audit.md) for the reviewed handlers. Earnings job failures report null scanned and saved counts. Invalid positioning anchors return HTTP 422 for history and null stale flags for unreadable dates. Corrupt watchlist groups carry null symbols and a diagnostic. A failed Treasury lookup during CDS processing leaves rate-dependent estimates unavailable. Independent direct spreads remain usable.

## Historical research API

Use the dedicated `/api/replay` routes for a [consistent research date](methodology.md#historical-research-clock). Existing dashboard, valuation, backtest and analytics parameters retain their original meanings. Unknown or invalid snapshots never fall back to current data.

| Request | Contract |
|---|---|
| `GET /api/replay?as_of_date=2025-04-02&mode=strict` | Required Eastern study date, earliest 1900-01-01 through Eastern today. Choose `strict` (default) or `revised`. The scanner uses `lookback_days` from 1 to 730, default 180. |
| `POST /api/replay/snapshots?as_of_date=2025-04-02&mode=revised` | Same query parameters. Pass the preview's `fingerprint` to reject changed inputs with HTTP 409. The server builds the payload and appends a distinct local ID. HTTP 201 returns `id`, `as_of_date`, `mode`, `saved_at`. |
| `GET /api/replay/snapshots` | Metadata only, newest save first. Multiple captures per date are allowed. |
| `GET /api/replay/snapshots/{id}` | Stored projection with `snapshot_id` and UTC `saved_at`. Unknown ID returns HTTP 404. |
| `GET /api/replay/compare?a=2025-04-01&b=2025-04-02&mode=revised` | Each side accepts a date or 32-character stored ID. Mode and lookback apply only to date inputs. Each row contains the two readings, signed `delta` and `reason`. Mixed modes are shown side by side without subtraction. |

Responses use `Cache-Control: no-store`. Inspect `cutoff` with its offset, `equity_cutoff`, `option_cutoff`, `bond_cutoff`, `version`, `coverage`, `config` and `warnings`. The `overview` contains five pillars and signals. `cross.scan_archive` holds scanner evidence by issuer when eligible. `readings` keys have the form `module/symbol/metric_id`. For example, `options//spy_atm_iv_pct` is an overview value, `options/SPY/atm_iv_pct` is the symbol row. Expand source and method in the table for dates and available release evidence. A null carries a reason. Zero is a measurement. Fingerprints cover the projected content except the moving intraday clock, including configuration, research day, market cutoffs, mode and coverage.

**Browser URLs.** `/liquidity?as_of_date=2025-04-02&replay=strict` and `/analytics?as_of_date=2025-04-02&replay=revised&tab=cross-asset&symbol=ORCL&metric=spot&lookback=180` use the same services. Use `replay=snapshot&snapshot={id}` for local storage. The optional `compare` parameter accepts a date or ID. A mismatched snapshot date fails closed. See [local review and recovery](replay.md).

The browser defaults to `replay=revised` for a selected date, including today. Omitting `mode` on the HTTP API still selects `strict`. Explicit strict URLs and stored IDs keep their original semantics. New revised projections and snapshots include `panels` for options, credit, liquidity, valuation and positioning. They contain read-only chart data and are covered by the fingerprint. Old snapshots without panels stay on their original evidence view. No missing chart is filled from current feeds.

For revised macro inputs, `published_at` and `vintage_date` are retained evidence. `estimated_release` is a schedule estimate only. See [release selection](methodology.md#macro-release-selection). The warnings `release_schedule` and `dated_tape` describe remaining limitations. Different release rules or credit filters prevent affected A/B deltas.

After a successful non-demo options write for the current delayed session, the application also captures the same revised projection with the default scan window. Set `AUTO_EOD_SNAPSHOT=false` to opt out. Identical automatic projections reuse their content identity. A failed capture adds `eod_snapshot_failed` to refresh warnings and leaves committed market data intact. Reads never initiate a capture.

### Optional release evidence

Run the [upgrade](#upgrading-a-local-database) before the first import. An older v2 file with missing replay tables also gets a verified backup under `--apply`. `missing_replay_tables` reports missing additions. Stop writers, preserve the original database and sidecars, restore the verified backup under a fresh name without old WAL/SHM files, and point `DATABASE_URL` at that copy. Run a dry check before opening it. A backup predating the new tables has no later snapshots.

ALFRED import is optional. From `backend`, select a configured internal series in [the provider mapping](../backend/app/providers/macro_liquidity.py). For offline use supply a full all-vintages JSON export from the series observations API with an `observations` array of `date`, `value`, `realtime_start` and optional `realtime_end`. Verify the series identity yourself when naming an export. The ordinary single-vintage FRED response can place a query date in the vintage field and is unsuitable.

```sh
python -m app.scripts.import_alfred fred_sofr --file /path/to/full-vintages.json
```

Only an explicit `python -m app.scripts.import_alfred fred_sofr --fetch` with `ALFRED_API_KEY` in the process environment starts an ALFRED request. Keep the credential out of commands, project files and screenshots. Both input modes append to the ledger without altering the last-value cache. Repeated identical imports add zero rows. A period without eligible releases remains unavailable.

For revised positioning, configure `CFTC_PUBLICATIONS` as a JSON object in the local environment. Map each ISO report date to a verified ISO publication timestamp with an explicit UTC offset, applicable to the futures-only reports being compared. Default `{}` excludes unverified reports. Naive, invalid, future and pre-report timestamps fail the eligibility test. This calendar cannot supply missing report revisions for strict mode.

## Custom charts

`GET /api/analytics/charts/catalog` expands the [metric catalog](#metric-catalog) into the supported `items` with module, symbol, calendar and stable `key`. It returns three ordered `presets`, `defaults` and `limits`. The index price IDs refer to existing weekly valuation history. Only listed keys are accepted. These GETs use local reads and `Cache-Control: no-store`.

```sh
curl 'http://127.0.0.1:8000/api/analytics/charts?series=cds_5y_bps:ORCL&series=put_25d_iv_pct:ORCL&window=20&basis=difference&lag=5&days=365'
```

| Query parameter | Contract |
|---|---|
| `series` | Repeat 1–6 distinct catalog keys, in order. The first two supply X and Y. |
| `version`, `transform`, `basis` | Parameter schema `v1`. Display `raw` (default), `base`, `z` or `percentile`. Pair `level` (default), `difference` or `return`. |
| `window`, `lag`, `events` | 2–252 grid slots (20), symmetric lag 0–26 (5), include eligible markers (true). |
| `days` or `start` and `end` | 1–3653 calendar days (365) ending at the research date, or a fixed inclusive ISO date range up to the same length. The range must end by the research date. |
| `mode`, `as_of_date`, `snapshot_id` | `latest` omits both identifiers. `strict` or `revised` requires the Eastern research date. `snapshot` requires the matching date and saved 32-character hex ID. |

The [cross-chart-v1](methodology.md#cross-chart-v1) response supplies the effective clock, threshold, range, parameters, source and method for each series. Points contain `date`, `raw`, `value`, optional sample count and missing reason. `pair` is null for a single selection. Otherwise `rolling` gives window dates, X and Y dates, inputs, reasons, r and n. `lags` gives r and n for each signed lag. Events use `planned`, `published` or `annotation`. Missing observations give null with diagnostics. Invalid parameters, unknown keys and mismatched snapshots give 422.

### Local chart templates

`GET /api/workspace/charts` returns `items`, favorites first. `POST /api/workspace/charts` creates a new ID (201). Copy by posting a second named set of parameters. `PUT /api/workspace/charts/{id}` replaces a template, including its name and favorite flag. `DELETE /api/workspace/charts/{id}` removes only that template. Missing targets return 404. The write body uses the same parameter contract with an ordered JSON array for series.

```json
{"name":"Liquidity and SPX","favorite":true,"params":{"version":"v1","series":["fed_net_liquidity_t:WALCL","spx_index_price:SPX"],"days":1095,"window":20}}
```

The additive `chart_templates_v1` table holds only the local ID, name, favorite flag and validated parameters. Unknown fields, expressions and arbitrary SQL are unsupported. The reader supplies missing optional defaults for compatible unversioned rows in memory. Invalid rows, unsupported versions and unavailable keys give `params: null` without exposing the original payload or rewriting storage. The UI can delete such a template explicitly. Local CSV exports include UTF-8 metadata, observations, statistics, dates and event labels in the selected language. PNG renders the same plotted curves locally. Neither export queries another feed or stores an image in SQLite.

## Public research queries

These fixed GET paths under `/api/analytics/research` return compact public fields with `Cache-Control: no-store`. The [MCP tool map and bilingual walkthrough](mcp.md#research-example) use the same parameters. The existing cross-asset header behavior is unchanged. There is no generic URL, path, SQL, portfolio, group, sync, export or write parameter.

| Path | Selection and returned evidence |
|---|---|
| `/compare` | Required `a` and `b`, each a date or lowercase 32-hex snapshot ID. Dates use strict mode and 180 days by default. Optional catalog `metric_id`, `symbol` and `limit` (1–20, default 10). Returns two clocks and [replay differences](methodology.md#snapshot-differences) for catalog readings. Comparable rows come first, then one-sided data, then missing rows in stable replay key order. Check `total` before interpreting the subset. |
| `/provenance` | Required catalog `metric_id`, optional exact `symbol`. Defaults to strict. View the public definition even when the selected reading is missing. Uses the overview row without a symbol, the symbol key for options or CDS, the issuer key for a scanner metric and the paired decision for `divergence_z`. Some catalog definitions have no stored replay reading. |
| `/scan` | Optional `symbol`, scanner `metric` and `limit` (1–20, default 10). Defaults to revised. Cells sorted by descending absolute current gap and issuer. Last exact inputs and sample counts remain distinct from current validity. |
| `/explain` | Required `symbol`. Original decision with five rule inputs, trigger status, stance and missing reasons. The put scanner cell provides separate context. Defaults to revised. |
| `/similar` | Required `symbol`, optional scanner `metric` and `limit` (1–10, default 5). Defaults to revised and 730 days. Reports [standardization, coverage, distance contributions and selection losses](methodology.md#joint-regime-distance-v1). |

Except for comparison, supply `as_of_date` or `snapshot_id`. Use dates from 1900-01-01 through Eastern today, `mode=strict|revised` and `lookback_days=1..730` (default 180 unless specified). If supplied alongside an ID, all three must match the stored view. For comparisons only, mode and lookback apply solely to date references. Unknown IDs return 404. Invalid combinations or unknown fields return 422. There is no latest fallback. The [scanner axes](#scanner-evidence) default to `put_25d_iv_pct`.

Read `clock.as_of_date`, offset-aware `cutoff`, delayed `option_cutoff`, `bond_cutoff`, `vintage` and, for archives, `saved_at` together. Date-based scanner reads run inside the bounded replay session. Their fingerprint is null without a full projection. A strict MOVE release or verified CFTC publication can supply `known_at`. Otherwise check `knowledge` and `vintage_date`. A release convention or estimated `assumed_known_at` cannot establish actual publication. A raw single-date reading counts one observation, a CDS change counts its endpoints, and scanner counts refer to eligible pairs. A missing sample count carries `count_not_retained`. Preserve numeric zero. Incompatible units suppress deltas.

For event work the only additional MCP POST is the existing [event preview](#event-study), restricted to one ticker and a bounded date range. No options, group, report creation or export route is exposed. The adapter validates every outcome through `price_cutoff` before limiting the displayed event list. `fingerprint` refers to the full preview. The local API retains its complete path and chronological validation tables.
