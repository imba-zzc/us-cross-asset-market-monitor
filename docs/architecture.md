# US Cross-Asset Market Monitor architecture

[Home](../README.md) · [Methods](methodology.md) · [API](api.md)

```mermaid
flowchart LR
    A[Free EOD quotes] --> B[Provider adapters]
    C[Public filings and macro series] --> B
    B --> D[Normalized observations]
    D --> E[Quality checks and analytics]
    E --> F[(Local SQLite)]
    F --> G[FastAPI services]
    M[Synthetic demo inputs] --> N[In-memory option snapshot]
    N --> G
    K[Fixed fictional inputs] --> L[Offline analytics run]
    L --> P[Static case.json]
    P --> Q[Read-only lesson UI]
    G --> H[Next.js dashboard]
    G --> I[Windows WebView2]
    G --> J[macOS Cocoa / WKWebView]
```

The original options demo runs the option analytics on synthetic inputs. Production refreshes preserve quote inputs and rejection reasons. The read path can recompute historical rankings without retrieving a new chain.

## Offline lesson

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测**

The [generator](../backend/app/scripts/build_teaching_case.py) uses a private mock universe, a fresh refresh service and the [existing analytical functions](methodology.md#cross-asset-lesson-v1). Its CLI starts with a temporary application root, allowlisted repository configuration and an in-memory database URL. It imports application settings only after isolating the environment. There is no runtime generation or market database read.

Run `python -m app.scripts.build_teaching_case --check` from `backend` to verify reproducibility. Omitting `--check` regenerates only [case.json](../frontend/src/components/lesson/case.json). Review its diff and run offline tests before rebuilding the frontend.

The [lesson](../frontend/src/components/lesson/Lesson.tsx) loads in a separate chunk. TerminalNav selects it before mounting normal pages, replay, settings or command tools. The shared refresh provider skips opening requests on direct demo loads and pauses status polling. The case reuses Overview’s scan summary and the scanner timeline. Its links stay inside the lesson and avoid background route prefetching.

| Browser URL | Teaching view |
|---|---|
| `/?demo=case` | Risk discovery for the fictional issuer LAB-X |
| `/analytics?demo=case` | Scanner at B. Optional `metric` selects `put_25d_iv_pct`, `atm_iv_pct`, `raw_skew_vol` or `spot`. |
| `/analytics?demo=case&step=compare` or `&step=gaps` | Fixed comparison and missing-data explanations |
| `/options`, `/cds`, `/liquidity`, `/valuation`, `/positioning` with `?demo=case` | Evidence for B by default. Add `&sample=a` or `&sample=b` to choose a snapshot. |

All routes already exist in the desktop static export. The URL carries the complete lesson state. Exit replaces the current URL with `/` and unmounts the lesson. Reopening a teaching URL in browser history restores its notice. Language and theme remain user preferences. No teaching state enters local storage, API caches, history tables, exports, MCP, alerts, notifications or sync queues. Existing background jobs remain independent. See the [manual acceptance path](first-run.zh-CN.md).

## Overview and navigation

The root layout mounts [TerminalNav](../frontend/src/components/TerminalNav.tsx) once for all seven routes. The command palette, language and theme controls, daily brief and data settings are shared. The [data overview](../frontend/src/app/page.tsx) at `/` summarizes five markets, daily movers and extremes, 14 dated readings, a 14-day calendar and coverage. The detail routes are `/options`, `/cds`, `/liquidity`, `/valuation` and `/positioning`.

[Cross-Asset](../frontend/src/app/analytics/page.tsx) and the command palette share [tab definitions](../frontend/src/lib/analyticsTabs.ts). The `tab` query selects one view. The default is `tri-pillar`. The other comparisons are `cross-asset`, `charts`, `breadth`, `compare` and `dispersion`. Data operations use `calendar` and `health`. **Extended Tools** keeps `backtest` and `portfolio` directly addressable while the menu is closed. The strategy sandbox remains a collapsed control in the [Options detail drawer](../frontend/src/components/DetailDrawer.tsx).

[GET /api/overview/command-center](api.md#data-overview) calls the [overview service](../backend/app/services/overview_service.py). It reuses the three-pillar assessment, reads point-in-time valuations and futures-only positioning, and passes normalized inputs to the [five-pillar clock](../backend/app/analytics/command_center.py) and [signal ranking](../backend/app/analytics/overview_signals.py). The API retains strict portfolio marks in `portfolio_summary` for compatibility. The overview does not display positions or risk estimates. Calendar and watchlist reads suppress writes. The aggregate performs no refresh, provider calls or demo generation. The existing open-sync policy runs separately at application startup.

The browser consumes old `/?inspect=NVDA` and `/?symbol=NVDA` bookmarks via client-side replacement. Query actions run inside Suspense boundaries. With `NEXT_OUTPUT_EXPORT=true`, Next emits `out/index.html` and `out/options/index.html` plus the other module directories. [PAGES](../desktop/exports.py) supplies the desktop navigation allowlist and smoke probes. Query strings need no per-symbol HTML files.

The [radar comparison](../backend/app/analytics/radar_changes.py) matches the full assessment with the latest eligible saved records per business key in [one read](../backend/app/db/radar_repository.py). Only the explicit evaluation POST appends local records. An additive table is registered during normal startup. The [scanner](../backend/app/analytics/scanner.py) consumes the normalized option and credit batches already loaded by the analytics service. Summary cells share database reads. The focus pair includes all four timelines so changing axes is local. Historical Merton replay is needed only for the selected chart.

The [scanner panel](../frontend/src/components/analytics/DivergenceScanner.tsx) takes inspiration from [os-bloom's click-through charts](https://github.com/cleyfe/os-bloom#every-row-opens-a-chart). Select a matrix cell to focus two synchronized time axes and the actual pair ledger. Escape returns to the selected cell. No external feed, third-party chart service or recession classification is added.

## Metric definitions and decision ownership

The [catalog](../backend/app/models/metrics.py) exposes only typed public metadata. It follows the separation in [OpenBB’s Fetcher interface](https://github.com/OpenBB-finance/OpenBB/blob/develop/openbb_platform/core/openbb_core/provider/abstract/fetcher.py). Provider adapters own requests, credentials and normalization. The local catalog describes normalized outputs and never instantiates a feed. There is no OpenBB runtime dependency.

[Equity–credit decisions](../backend/app/analytics/equity_credit.py) consume matched statistics and [CDS comparisons](../backend/app/analytics/cds_changes.py). The [Merton audit](../backend/app/analytics/merton.py) shares the pricing functions while preserving two calibration windows. The overview, brief, frontend and read-only MCP projection receive thresholds and decisions from the analytics service. Storage and historical pricing remain unchanged.

## Local research clients

A [separately installed MCP process](mcp.md) speaks stdio to one client. It validates inputs and reads only a fixed set of routes from an existing loopback FastAPI instance. Only strict template pricing and the single-symbol event preview use POST. Neither can save a result. The adapter does not import the application, open SQLite, call providers or start jobs. The desktop advertises its loopback port through a private, short-lived instance record after readiness.

The [public research routes](../backend/app/api/research.py) return bounded projections of the replay, saved scanner or session-limited cross-asset service. [Research evidence](../backend/app/services/research_service.py) uses catalog units, the original decision and replay comparison. The [neighbour search](../backend/app/analytics/similar_regimes.py) consumes the scanner ledger alone. The adapter checks identity, dates and the public wire units against typed schemas before returning results. The event adapter reads only the preview and projects selected fields, omitting score configuration, groups, private notes and path exports.

## Trace a skew reading

1. [Provider adapters](../backend/app/providers/) normalize the option chain, stock mark and interest rate. The [ThetaData adapter](../backend/app/providers/thetadata.py) handles limits, caching and retries for **THETADATA FREE EOD · 1-DAY DELAYED**.
2. [Selection](../backend/app/analytics/option_selection.py) validates bid and ask prices, spreads and time to expiry. [Forward estimation](../backend/app/analytics/forward.py) uses near-ATM put/call pairs to estimate carry.
3. [IV inversion](../backend/app/analytics/implied_vol.py) and [Delta](../backend/app/analytics/delta.py) produce local BSM estimates. Each wing retains the chosen contracts and interpolation method.
4. [Skew](../backend/app/analytics/skew.py) subtracts 25Δ call IV from 25Δ put IV. [Score projection](../backend/app/db/score_projection.py) separates the historical range rank from the same-day cross-sectional percentile.
5. The [audit drawer](../frontend/src/components/DetailDrawer.tsx) shows the original bid, ask, strike, IV and Delta for each bracket. [Backtest tests](../backend/tests/test_backtest_sessions.py) document session alignment and missing marks.

## Where to change things

| Area | Start here |
|---|---|
| Market feed integration | [Providers](../backend/app/providers/) and [normalized models](../backend/app/models/) |
| Formulas and validation | [Analytics](../backend/app/analytics/) and [offline tests](../backend/tests/) |
| Storage and data recovery | [Repositories](../backend/app/db/) and [maintenance scripts](../backend/app/scripts/) |
| Application orchestration | [Services](../backend/app/services/) and [routes](../backend/app/api/) |
| Browser and desktop views | [Pages](../frontend/src/app/), [components](../frontend/src/components/) and [desktop entry point](../desktop_app.py) |

For development the Next.js server proxies requests to FastAPI. The desktop build exports static frontend assets and serves them alongside the local API. A static export alone does not run the analytics backend.

## Versioned research data

The [filings ledger](../backend/app/analytics/filings.py) processes normalized releases in event order. The provider downloads daily bars, retains completed weekly benchmark closes and uses a separate `pit2` cache. [Valuation storage](../backend/app/db/valuation_repository.py) saves the current normalized input bundle as compressed JSON chunks and writes the two basis namespaces plus constituent audits in one transaction. Only the most recent successful bundle is archived. A new sync may change the roster or supplier revisions. Retain database backups for older vintages.

The [credit provider](../backend/app/providers/dtcc_cds.py) serializes matched daily tapes and resolves signs without future anchors. The repository stores direct medians, daily spreads and decision audits separately. A backfilled tape replays affected later stored trades. The offline replayer uses stored dates and rates, with checkpoints by issuer and valuation batch.

The [breadth calculation](../backend/app/analytics/breadth.py) projects raw snapshot rows at read time, separately from ticker score projection. [Pillar assessment](../backend/app/analytics/pillars.py) supplies one decision and coverage model for the API, reports and AI prompt. Macro observations use the available database vintage.

The [volatility surface](../backend/app/analytics/volatility_surface.py) consumes normalized slices. Refresh and repair reuse chains fetched for selection, including term candidates. Each non-demo symbol/date has one optional zlib-compressed JSON blob `chains_v2` in SQLite. The parent supplies date, symbol, spot and feed. Each slice stores expiry, risk-free rate, forward, carry, quality and solved contracts with strike, side, bid, ask, mid, local IV and Delta. Invalid unsolved contracts are excluded. The full blob stays out of frontend payloads. Portfolio valuation exposes the chosen inputs. Previously archived compatible slices survive partial updates.

The [research drawer](../frontend/src/components/volatility/VolatilityResearch.tsx) requests a [read-only study](api.md#volatility-research) on expansion. The [archive reader](../backend/app/db/surface_repository.py) scans date keys with a blob for one symbol through the drawer date, then decodes at most two distinct observations. [Slice analysis](../backend/app/analytics/surface_research.py) verifies each actual expiry once and returns the two alignments referencing shared, dated evidence. The client switches grids locally and clears old evidence on a date change. The existing history endpoint supplies scalars. A separate same-day read can verify an older ATM snapshot. No provider access, database migration or new desktop route is required.

Unversioned `cds_spread_records`, `index_valuation_series` and `index_constituent_snapshots` are retained. Active tables use the suffix `_v2`. The application only creates new tables and adds nullable columns during startup. [Migration and replay](api.md#upgrading-a-local-database) explain the explicit backup step and recovery boundary.

## macOS desktop lifecycle

[The macOS client](macos.md) and Windows use the same FastAPI app, static routes and calculation services. The launcher reserves a loopback socket before starting Uvicorn. It checks the version, random instance ID and home page before advertising the port. The backend owns one lifespan. Closing the window removes its own discovery record, stops Uvicorn, stops scheduling, disposes the SQLAlchemy pool and releases the user lock.

`desktop/macos.py` installs the Cocoa navigation and save-panel policy on the main thread. WebKit uses an ephemeral store. A main-frame handler accepts two preference enums from this instance and restores them before React mounts. [Origins include the port](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Same-origin_policy), so the user override file holds these preferences across launches. Watchlists remain in SQLite. The Windows adapter retains the existing mutex, title bar, Edge profile and packaged entry point.

Mac uses the bundled public defaults and writable per-user files. API updates save changed settings and sector overrides without copying untouched defaults. A customized ticker list replaces the default universe. No schema or analytical formula changes are needed for Mac.

## Read-only research projections

[TerminalNav](../frontend/src/components/TerminalNav.tsx) switches the seven existing routes to a single [historical workspace](../frontend/src/components/ReplayWorkspace.tsx) before mounting any latest-only page. A direct historical bookmark skips the on-open POST. The URL owns the research date, mode, snapshot, comparison, and selected scanner cell. Changes of research identity remount the reader and abort stale requests. The static export needs no new route.

The [replay API](../backend/app/api/replay.py) projects [one bounded SQLAlchemy session](../backend/app/db/replay.py) on a consistent SQLite read transaction. Session-local criteria also constrain score projection, breadth, enrichment and the scanner. The macro ledger supplies normalized inputs before derivation. The valuation and positioning services receive bounded dates. [Overview assembly](../backend/app/services/overview_service.py) is shared with the current command center and separated from baseline writes, alerts and private workspace reads. An archived scanner uses the existing batch to retain all pairs, without rerunning a focused chart at read time.

The only replay write is an explicit snapshot POST. It recomputes the projection, checks the optional preview fingerprint, then appends compressed JSON in `research_snapshots_v1`. Reads by ID deserialize that payload without consulting the current market tables. The independent `macro_versions_v1` ledger is populated by migration, ordinary macro sync and the optional [ALFRED import](../backend/app/scripts/import_alfred.py). No refresh hook calls the optional provider. See [clock rules](methodology.md#historical-research-clock) and [recovery](replay.md).

## Event research

The [third backtest mode](../frontend/src/components/analytics/EventStudyPanel.tsx) accepts directional scanner cells and original equity–credit alerts on the existing static analytics route. The [service](../backend/app/services/event_study_service.py) uses the revised research clock and bounded database session, resolves group membership, reads normalized prices and credit in batches and requests the dated score projection only for rules needing ranks. A frozen scanner can supply a reference cell. Its values stay separate from the newly reconstructed series.

[Signal reconstruction](../backend/app/analytics/event_signals.py) fixes each event and its timing before [outcome accounting](../backend/app/analytics/event_study.py) reads any future price. The latter also supplies inference and chronological validation. The [event API](api.md#event-study) reuses the snapshot encoding and fingerprint check. Explicit saves append compressed reports to `event_reports_v1`. Loading and exporting a saved report read only that row. The desktop download allowlist accepts a local report ID. No existing dashboard, pricing, backtest or replay response requires an additional field.

## Custom chart workbench

[ChartWorkbench](../frontend/src/components/analytics/ChartWorkbench.tsx) runs on the existing analytics route in both the ordinary page and the historical workspace. The header supplies the research clock. A temporary React ref preserves the selection across clock changes. The client aborts superseded reads and shows only the response for the active query. Opening a chart directly suppresses the on-open refresh. The page and command palette read local template names and parameters from the [workspace routes](api.md#custom-charts).

The [chart service](../backend/app/services/chart_service.py) expands supported metric IDs into allowlisted series and reads local observations under the replay clock. The [engine](../backend/app/analytics/charts.py) consumes only normalized values and calendars. The current calendar service runs with read-only scheduling and shares the annotation reader with the annotations API. Archived reads use the saved replay payload alone for observations. No pricing, alert, scanner or portfolio writes occur.

The existing startup schema registration adds an independent SQLite table for templates. It survives ephemeral WebView sessions and loopback port changes. CSV and PNG come from the displayed result. On macOS the main-frame bridge restricts chart transfers to bounded chart CSV and PNG bodies with fixed filenames. The existing native save sheet selects the destination. No new file paths, navigation origins or desktop routes are permitted.
