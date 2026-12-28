# Market data and calculation methods

[Home](../README.md) · [Source map](architecture.md) · [API and operations](api.md)

**THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates. Demo values use synthetic inputs.

## cross-asset-lesson-v1

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测**

This version identifies a [fixed teaching sample](../backend/app/scripts/build_teaching_case.py) and its fictional LAB basket. Pricing, quality checks, raw skew, percentile tie handling and production thresholds are unchanged. The two ET research dates are A (2025-06-09) and B (2025-06-16). The prior equity sessions are June 6 and June 13. Each input keeps its own date. These snapshots illustrate date alignment without claiming actual historical publication or availability.

1. **Quotes.** Number the 34 joint sessions from April 28 through June 13 starting at i = 0. Give the private LAB-X mock provider spot `175 + (3i mod 11)`, base IV `0.32 + (7i mod 13) / 1000` and smile slope `0.04 + (5i mod 7) / 1000`. The slope shapes synthetic premiums. The analytical result comes from `RefreshService.process_symbol` using the existing single-expiry path, quote midpoints, put–call parity, BSM inversion and Delta interpolation. At B the local 25Δ put and call IVs are about 34.7259% and 31.0384%. Raw skew = 25Δ put IV − 25Δ call IV ≈ 0.036874, or 3.6874 vol points. Use full precision before rounding.
2. **Credit and scanner.** Supply spreads in bp of `70 + (3i mod 9)` before June 12 and 108 thereafter. Omit June 4. At B, `compare_cds` gives 0 bp for 1D and +35 bp for the 5D target (73 to 108 over seven calendar days). The existing `scan_pair` routine sees 33 pairs and retains the gap. The final 30-session window holds 29 pairs. For the put axis, Z(CDS) − Z(put IV) = 3.50 − 1.19 = 2.31. The gauge ranks the latest gap among 24 valid rolling gaps (P95.7). All window lengths, minimums and bands come from the generator’s configuration.
3. **Liquidity.** For June 4 and 11, `compute_derived_series_map` calculates net liquidity in USD trillions as `(WALCL − WTREGEN − 1000 × RRPONTSYD) / 1000000` with the first two inputs in millions and RRP in billions. Both observations yield 6.22 T. The second RRP is zero.
4. **Valuation.** `lab_pe` takes supplied fictional weekly trailing P/E multiples [18, 20, 21, 20, 20] ending June 13. A sees four observations and B sees five. The existing `compute_metric_summary_stats` historical percentile is `100 × (count below + 0.5 × count equal) / n`. Both yield P50. This is a short time series. It supplies no constituent coverage or market-wide valuation signal.
5. **Positioning.** `build_equity_aggregate_cftc_series` requires ES, NQ, RTY and YM for the same futures-only week. On June 3 the fictional leveraged fund net is 4 − 2 − 1 − 1 = 0 USD billion. June 10 lacks YM. The total stays null.
6. **Comparison.** The existing `research-difference-v1` comparison subtracts A from B in like units. Changes in IV percentages are percentage points. The P/E and net liquidity changes are zero. The positioning change is null with reason `missing_value`. Only the final teaching JSON normalizes floats to ten decimal places for reproducible builds.

See [offline regeneration](architecture.md#offline-lesson) and the [illustrated walkthrough](gallery.md).

## 1. Data Normalization & Quote Filtering
The real feed uses **THETADATA FREE EOD · 1-DAY DELAYED**. Default filters follow.
- **Option Midpoint**: $\text{Mid} = \frac{\text{Bid} + \text{Ask}}{2}$ (strictly enforced $\text{Bid} \le \text{Mid} \le \text{Ask}$. Stale `close` is never substituted when `Bid = 0`).
- **Quote Quality Filter**: $\text{Ask} > 0$, $\text{Bid} \ge 0$, $\text{Ask} \ge \text{Bid}$, $\text{Mid} \ge \$0.10$, and relative spread $\frac{\text{Ask} - \text{Bid}}{\text{Mid}} \le 0.50$.

### Duplicate observations and historical chains

Within a symbol, valuation date and expiry, group quotes by strike and option side after identity, DTE, finite price, midpoint and spread checks. A lower relative spread wins. Break ties by actual bid/ask midpoint, local IV when available, bid and ask. Identical raw markets use the recorded research mid, then the higher reported volume and source identifiers. Count volume once per contract. A missing side has unavailable volume and an observed zero is retained.

Parity uses one candidate per side before the local IV exists. If a duplicate cannot be inverted under the provisional carry, remove that candidate and estimate again. The IV pass tries eligible candidates in order and retains a solvable quote. The research path keeps the original normalized mid and its precision. Strategy entries and direct portfolio marks use the full bid/ask midpoint. ATM uses the lower strike at equal forward distance and averages call and put IVs when both exist. A single valid side remains eligible. Research wings retain delta-space interpolation.

Merge compatible same-expiry fragments before selecting each direct quote. Conflicting pricing inputs make the slice unusable. The smile uses those winners and prefers the OTM side at each strike. A read can resolve contracts from retained quotes, but cannot recover discarded candidates or replace the original scalar ATM IV, 25Δ IVs, skew, IV90 or slope. See [cache handling](api.md#cache-handling-for-existing-snapshots).

## 2. Expiration Selection
For valuation date $t_0$, computes $\text{DTE} = T_{\text{exp}} - t_0$:

$$
\text{Expiration} = \arg\min_{21 \le \text{DTE} \le 45} |\text{DTE} - 30|
$$

For daily-expiration ETFs (such as `SPY` and `QQQ`), standard Friday weekly/monthly expirations are prioritized when fetching chains so Monday valuation dates do not stall on unlisted mid-week daily expirations. Optional 90D term structure selects $60 \le \text{DTE} \le 120$ closest to 90D.

## 3. Forward & Carry Estimation
For up to $N = 5$ near-ATM paired Call/Put strikes ($|K_i / S - 1| \le 15\%$):

$$
F_i = K_i + e^{rT}(C_i - P_i)
$$


$$
\text{Implied Forward } F = \text{median}(F_1, \dots, F_N), \quad q = r - \frac{\ln(F / S)}{T}
$$

Risk-free rate $r$ is sourced from official U.S. Treasury 1M Par Yields (divided unconditionally by 100 from percentage CSV values, with cross-year early-January walkback). Extreme carry above `FORWARD_CARRY_FALLBACK` in absolute value retains the warning `carry_clamped_fallback`. The snapshot is marked `missing_carry` and IV and Delta are N/A.

## 4. Numerical IV Inversion & 25Δ Selection
Solves $\text{BSM}(S, K, T, r, q, \sigma) = \text{Option Mid}$ via `scipy.optimize.brentq` after strict no-arbitrage bound verification (never returning synthetic `iv_min` at intrinsic boundaries).

$$
\Delta_{\text{Call}} = e^{-qT} N(d_1), \quad \Delta_{\text{Put}} = e^{-qT} [N(d_1) - 1]
$$

Bracketing strikes around $-0.25$ (Put) and $+0.25$ (Call) are linearly interpolated in delta space when bracket width $\Delta_2 - \Delta_1 \le 0.25$ (`MAX_DELTA_BRACKET_WIDTH`). Otherwise the nearest strike within $|\Delta - \Delta_{\text{target}}| \le 0.08$ (`MAX_DELTA_DISTANCE`) is used.

The parity settings are shared by refresh and cache verification. The defaults for `FORWARD_MAX_PAIRS`, `FORWARD_MAX_MONEYNESS`, `FORWARD_CARRY_WARNING` and `FORWARD_CARRY_FALLBACK` are 5, 0.15, 0.35 and 0.50 respectively. The last two apply to absolute annual carry. Failed parity returns null forward, carry and dispersion with zero samples. A single pair has null dispersion. Two or more pairs use population standard deviation. A fresh front without evidence is marked `missing_carry`. A failed far candidate is skipped within `TERM_MAX_CANDIDATES` and its warning is scoped to that date. If none qualifies, IV90 and the slope remain unavailable.

### Strategy sandbox and explicit scenarios

The six templates require individual, verifiable quotes. Each leg uses the snapshot symbol and date, the actual expiration, and its own validated chain rate, carry and forward. The same filters as the portfolio's direct quote path apply, including the restricted legacy sources described below. Original bid and ask determine entry even when the stored mid was rounded. The price solver, price bounds and calendar-days/365 convention are unchanged. Research 25Δ interpolation still supplies skew and scoring.

- Resolve duplicate quotes at a strike and side by relative spread, then mid, local IV and quote values. Recompute unrounded local BSM Delta. Choose minimum absolute distance to the configured target, then smaller relative spread and lower strike. `MAX_DELTA_DISTANCE` applies independently of research interpolation width. The condor uses `TARGET_PUT_WING_DELTA` and `TARGET_CALL_WING_DELTA` (defaults −0.10 and +0.10). ATM selection minimizes distance to the front forward.
- A put spread buys the ATM put and sells the lower-strike put. A backspread sells one ATM put and buys two lower-strike puts. The reversal sells the lower put and buys the higher call. A short strangle sells both. A condor adds two long outer wings and requires four increasing strikes.
- A calendar sells a front put and buys a later put at the same strike. The recorded dates must agree with any stated DTEs and the configured front and far windows. Among eligible pairs choose the common strike nearest the front forward, then the closest far target maturity, combined spread, strike and expiry. Each expiry requires a positive spot and forward, finite rate and carry, at least one eligible same-strike call/put pair, and |q + ln(F/S)/T − r| ≤ `CARRY_RATE_TOLERANCE`. Zero carry qualifies with evidence. Check both sides before selecting the puts. Reconstruct parity from original quotes, including for legacy chains without a stored count. Check unrounded mids and, for older cent-rounded research inputs, their recorded cent rounding. A verified far chain can establish missing summary data. An ATM IV summary alone cannot price the leg. These additional pair checks apply to strict calendars. A valid individual historical contract or one-sided put spread can still use its independent pricing inputs.
- Explicit user scenarios supply their own IV, strike, side, DTE and signed contract count. They use the snapshot spot, rate and carry. An explicit zero entry is valid. An omitted price uses the local BSM theoretical value. Missing template data never invokes this mode.
- Entry per share is the sum of signed quantity times entry. Debit is positive. Multiply by the contract multiplier for USD. Full-precision Greeks are aggregated before display rounding. Scenario and payoff prices use each leg's remaining days, local IV and carry. At the first expiry, a surviving calendar leg retains time value. A midpoint is a reference price and does not guarantee execution.

#### Payoff range and numerical limits

At the first expiry use the original 81 prices across ±35% of spot (grid floor $0.01), plus spot, both boundaries, in-range strikes, roots and detected extrema. Keep unrounded price coordinates. For a single expiry, with multiplier M, signed quantity n, premium p per share and e equal to +1 for calls or −1 for puts, P(S) = M × Σ n × [max(e × (S − K), 0) − p]. Between consecutive endpoints a and b the root is a − P(a) × (b − a) / (P(b) − P(a)), equivalently anchored at the nearer endpoint. Include exact endpoint and kink zeros. Report a continuous zero interval once by its boundaries, including a fully offset strategy.

With different expirations, surviving legs retain BSM value at their remaining calendar days / 365, rate, carry and IV. Split at strikes and grid points, refine intervals for midpoint deviation over $0.01 or a turning Delta, up to ten levels, and bracket stationary points and sign changes with Brent's method (absolute price tolerance 1e−10). Treat |P| ≤ 1e−8 USD as numerical zero. This bounded approximation can miss extremely narrow or multiple stationary points between samples. The extrema apply only to this displayed range. Losses outside the range can be larger or unlimited. The holding-day curve, shock matrix and current Greeks retain their own horizons.

### Session volatility and VRP

Dashboard, ticker history, backtests, peer comparison and SPY in the three pillars share the same US equity calendar. For each ticker keep the final observation per date through D. Ignore closed days. Missing sessions or missing, nonfinite or nonpositive prices restart the price window. A failed option chain retains a valid price for later returns and cannot supply that day's IV signal. Warm-up rows stay outside the visible window and cannot create trades. The three pillars stop at the session before the evaluation date. The next-session entry convention below is unchanged.

HV20 uses 15–20 consecutive daily log returns and HV30 uses 22–30. Both use sample standard deviation times √252, rounded to six decimals. With positive ATM IV and positive HV20, VRP is 100 × (ATM IV − HV20) volatility points, rounded to two decimals. IV/RV is ATM IV divided by HV20, rounded to three. Equality gives zero VRP. A zero denominator leaves both derived metrics unavailable.

### Risk-neutral tail probabilities

Use at least five distinct verified strikes from the primary expiry. Work in x = K/S and m = ln(x), with T = DTE/365. A shape-preserving cubic Hermite interpolator (PCHIP) fits local IV σ(m) at observed nodes. Its local slope enters the digital price. In each wing, extend the boundary value by the boundary slope times w tanh((m − m_edge)/w), where `TAIL_LOG_WING_EXTENSION` defaults to w = 0.08. This tapers the slope continuously. Wing extrapolation remains a model assumption.

Differentiating the normalized BSM call gives the Breeden–Litzenberger cumulative probability
`F(x) = 1 + exp(rT) d(C/S)/dx = Φ(−d₂) + φ(d₂) √T dσ/dm`, with `d₂ = ((r − q − σ²/2)T − m)/(σ√T)`.
Evaluate F at 0.80 and 0.90 and 1 − F at 1.10 and 1.20. Report percentages to two decimals. A chart bin is the probability fraction F(x + 0.005) − F(x − 0.005). The left and right outside masses are F(first) and 1 − F(last), each counted once.

The audit includes the smile knots, bin edges, target boundaries and a normalized grid. A nonpositive fitted IV, anomalous probability mass or material decrease of F produces an unavailable result with a diagnostic. Only roundoff up to `TAIL_MASS_TOLERANCE` (default 1e−8 probability mass) is corrected. This sampled check cannot prove global convexity. Flat-IV regression tests allow 0.05 percentage points versus independent normal probabilities and 0.01 points of variation across proportional price scales.

### ETF correlation proxy

For N ≥ 3 positive finite member IVs, use the selected equal-weight basket and a common pairwise correlation. Selected constituents and weights may differ from actual ETF holdings. Using decimal IVs, compute
`ρ = (N² σ_ETF² − Σσᵢ²) / ((Σσᵢ)² − Σσᵢ²)`.
The equicorrelation matrix is positive semidefinite for −1/(N−1) ≤ ρ ≤ 1. Test the raw value first, allowing 1e−12 in decimal correlation units for floating-point boundary error. Keep negative and zero estimates. Preserve a finite infeasible value for diagnostics only. Independent dispersion remains the median member IV minus ETF IV, in volatility points.

The lookback includes today. For at least five valid estimates including today, the historical percentile is 100 × count strictly below today's unrounded estimate / (valid count − 1). Equal estimates share the same lower rank. Missing and infeasible estimates leave gaps. This statistic is separate from cross-sectional skew scoring.

## 5. Raw Skew, 52W Min-Max Rank & Cross-Sectional Percentile

In decimal units, raw put skew equals 25Δ put IV minus 25Δ call IV. Multiply the difference by 100 for volatility points.


$$
\text{Raw Put Skew (vol)} = (\text{Put}_{25\Delta}\text{ IV} - \text{Call}_{25\Delta}\text{ IV}) \times 100
$$

- **52-week mode** (`SKEW_SCORE_METHOD=52w_rank`, the default) uses the ticker's min–max rank on a 0–100 scale. For each valuation date D the historical window runs from D minus 365 calendar days through D. The default minimum is 60 observations (`MIN_HISTORY_FOR_ROLLING_52W`). Absolute skew above `SKEW_HISTORY_LIMIT_VOL` (default 60 vol points) is excluded from the historical bounds. Cold starts use the configured ticker range with `SKEW_BASELINE_PADDING_VOL` (default 0.5 vol points) beyond an out-of-range observation. If both the history and baseline are unavailable, the rank is N/A.
- **Cross-sectional mode** (`SKEW_SCORE_METHOD=cross_sectional_percentile`) uses the average rank of tied observations across all valid, non-demo raw skews on D. The percentile is 100 × (average rank − 1) / (count − 1). A single observation scores 50. Symbol and sector filters apply after ranking.
- Dashboard, history, CSV, classification, trajectories, comparison and backtests derive scores from the underlying snapshots. The saved `skew_score` and classification columns are write-time diagnostics. Switching methods or thresholds requires no database rewrite, market refresh or network access. Earlier dates cannot use later observations. A 1- or 5-session change requires a score on that exact earlier session.
- `skew_score_method` selects which of `cross_sectional_percentile` and `skew_rank_52w` supplies `skew_score`. The range source is `db_rolling_52w` or `config_baseline`. The legacy `historical_percentile_1y` field only reports an empirical min–max rank. Runtime saves atomically replace `config/thresholds.local.json` before publishing the change. An explicit environment or `.env` setting takes precedence on restart.

### Ticker IV Rank and historical replay

For each symbol and valuation date D, take the final observation per date in **[D − 365 calendar days, D]**. The incoming version replaces an earlier same-day value before counting. D counts once. Only valid, finite local ATM IV values within the inclusive decimal range `IV_HISTORY_MIN` to `IV_HISTORY_MAX` (defaults 0.01 to 5.0) qualify. Missing skew does not disqualify IV. Demo snapshots are scored separately in memory. The BSM inversion bounds and the prior-only breadth window have their own rules.

- At `MIN_HISTORY_FOR_ROLLING_52W` observations (default 60), use the observed minimum L and maximum H with `range_source=db_rolling_52w`. Compute 100 × (IV − L) / (H − L), clamp to [0, 100] and round to one decimal. Equal extrema score 50. Keep full precision for the calculation and report bounds to four decimals. A valid minimum can score zero.
- Below the minimum, use the symbol's finite positive ordered range in `config/iv_ranges.json` with `range_source=config_baseline`. Outside that range, replace only the breached bound with IV times 0.95 or 1.05, rounded to four decimals (default `IV_BASELINE_PADDING=0.05`). Missing or unusable baselines give null scores and bounds with `insufficient_history_for_iv_rank`. A missing or invalid IV on an otherwise valid snapshot gives `invalid_atm_iv`. A missing score cannot establish a joint regime.
- The shared projection reads scalar inputs in a batch and advances independent windows by date. It supplies both backtests, the dashboard, ticker views, portfolio, CSV, alerts and cross-asset analytics. Each 1- or 5-session comparison uses that exact session's own window. A transition at the beginning of a short backtest can use the prior session for classification without adding earlier trades. A gap prevents the comparison. Nonfinite ATM IV and skew inputs are unavailable in JSON and CSV. The data-health table's rolling readiness count remains a skew coverage measure.
- Stored IV Rank, bounds and classifications are diagnostics. Normal reads never rewrite them. A correction on C can change the rolling inputs from C through C + 365 calendar days, including a switch to or from a baseline. Later changes and trades that rely on those scores can change too. Earlier ranks cannot use the correction. This replays the current version of observations and settings by valuation date. The database does not archive when each revision was received. No extra schema migration, download or offline rescore is needed for either options fix.

> **American Option Approximation Caveat**: US equities and ETFs have American-style exercise. European BSM with put-call parity carry is an industry-standard local approximation. 25Δ OTM wings minimize early-exercise distortion.

### Known limitations · American early exercise

Run `python -m app.scripts.diagnose_american_bias --steps 512` from backend. The default comes from `AMERICAN_BIAS_CRR_STEPS`. This offline experiment uses synthetic spot 100, continuous annual r and q, flat σ and calendar days/365. Each strike is fixed by European BSM spot Delta −0.25 or +0.25 at the known inputs. The diagnostic isolates the model mismatch at those strikes. Actual quote filters, wing reselection, dividends paid on specific dates, borrow jumps and execution costs are outside the experiment.

The Cox–Ross–Rubinstein tree uses $u=\exp(\sigma\sqrt{\Delta t})$, $d=1/u$ and $p=(\exp((r-q)\Delta t)-d)/(u-d)$. Discount continuation at r. At each American node choose the greater of intrinsic and continuation. Let A and E denote the matched American and European trees and B the analytic BSM price.

All IV errors are **vol points**, calculated as 100 times local BSM IV minus 100 times input σ. P and C denote put and call. Direct uses A at true q and includes lattice error. Exercise uses B + (A − E) at true q to isolate the premium. Inferred uses that same adjusted price with parity-estimated carry. Δq is 10,000 times estimated minus input carry, in basis points. The unchanged parity estimator receives American prices at K/S = 0.90, 0.95, 1, 1.05, 1.10. The script also prints the put and call premia per share for each strike. Failed inversions remain N/A.

| r | q | σ | DTE | Put K | Call K | Direct P | Direct C | Exercise P | Exercise C | Δq bp | Inferred P | Inferred C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0% | 20% | 30 | 96.36 | 104.11 | +0.0053 | -0.0080 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 20% | 90 | 93.98 | 107.46 | -0.0061 | +0.0005 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 50% | 30 | 91.72 | 111.29 | +0.0017 | +0.0191 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 50% | 90 | 87.23 | 121.93 | +0.0069 | -0.0232 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 5% | 0% | 20% | 30 | 96.76 | 104.54 | +0.1180 | +0.0020 | +0.1091 | +0.0000 | +37.1980 | +0.0250 | +0.0838 |
| 5% | 0% | 20% | 90 | 95.15 | 108.79 | +0.2527 | +0.0059 | +0.2456 | +0.0000 | +43.1500 | +0.0760 | +0.1684 |
| 5% | 0% | 50% | 30 | 92.10 | 111.75 | +0.1171 | +0.0057 | +0.0952 | +0.0000 | +32.6003 | +0.0216 | +0.0735 |
| 5% | 0% | 50% | 90 | 88.31 | 123.44 | +0.2395 | +0.0160 | +0.2220 | +0.0000 | +39.4272 | +0.0676 | +0.1539 |
| 2% | 8% | 20% | 30 | 95.92 | 103.57 | +0.0013 | +0.1290 | +0.0000 | +0.1341 | -47.9931 | +0.1084 | +0.0251 |
| 2% | 8% | 20% | 90 | 92.75 | 105.71 | +0.0065 | +0.2991 | +0.0000 | +0.2925 | -57.0303 | +0.2244 | +0.0657 |
| 2% | 8% | 50% | 30 | 91.34 | 110.66 | -0.0034 | +0.0793 | +0.0000 | +0.1063 | -43.5754 | +0.0985 | +0.0076 |
| 2% | 8% | 50% | 90 | 86.28 | 119.68 | +0.0112 | +0.2197 | +0.0000 | +0.2189 | -55.3488 | +0.2180 | +0.0000 |

At r = 5%, q = 0%, σ = 20% and 30 days, the put exercise premium adds 0.1091 vol points with known q. Using the biased carry (+37.1980 bp) changes the put and call errors to +0.0250 and +0.0838 vol points. The apparent skew distortion can therefore reverse sign. With r = 2%, q = 8%, σ = 20% and 90 days, inferred carry is lower by 57.0303 bp. In the twelve printed scenarios, doubling to 1,024 steps changed the rounded exercise errors by at most 0.0031 vol points and Δq by at most 0.3933 bp. The results describe these synthetic scenarios only. Production pricing uses no correction factor.

### Market Fear Breadth and the three pillars

Historical risk has its own policy. For each configured symbol and metric, take finite valid non-demo equity sessions in [D−365 days, D), requiring 60 prior observations by default. Exclude extreme skew outside `SKEW_HISTORY_LIMIT_VOL` and nonpositive IV. The empirical percentile is 100 × (number lower + half the number equal) / n. A constant history at the current value scores 50. The separate rolling min–max statistic clamps to [0,100]. Sample Z uses the prior mean and sample standard deviation. Robust Z uses the median and 1.4826 × MAD. Zero dispersion gives unavailable Z.

Market and sector percentages divide the number meeting the threshold by the eligible count for that metric, independently for skew, IV, Z, robust Z and valid 30D/90D backwardation. The default minimum coverage is 50% of the current universe or sector. An inadequate sample yields null. Medians of observed raw skew and historical percentiles remain descriptive. Current membership is held fixed per request, so changing membership can change historical results. No cold-start baseline or selected ticker score enters these measures.

The options pillar requires both historical high-skew and high-IV breadth. Credit requires the observed Big Tech median and CDX IG. Liquidity requires a composite of at least two scored dimensions, with frequency-specific expiry for inputs. A fresh breach warns independently. Normal additionally requires sufficient coverage of all required metrics. SPY, VRP, CDX HY, net liquidity and MOVE provide context only. Coverage averages the component fractions within each pillar, then the three pillars. Credit uses observed issuer coverage and index availability. Liquidity uses scored dimensions divided by configured dimensions. Stale or absent observations contribute no coverage. Confidence describes input quality, not a calibrated probability.

The macro clock evaluates on the requested date (default Eastern today). Delayed options stop at the preceding equity session. Credit and liquidity use dates no later than the evaluation date. Macro series can contain subsequent revisions and mixed publication lags. A lag correlation is descriptive and cannot establish tradeable prediction.

<a id="five-pillar-command-center"></a>

### Five-domain market status

The overview at `/` reads `GET /api/overview/command-center`. The options workspace at `/options` retains its pricing, skew and rank definitions. Liquidity, options and credit reuse the assessment just described. Two additional pillars use calendar-day ages. Defaults can be overridden in the environment using [the settings file](../.env.example).

| Required input | Freshness and coverage defaults | Stress threshold |
|---|---|---|
| SPX, NDX and DJI | Latest weekly point per index, five years, point-in-time, excluding financials. At most 10 days old. Require current trailing P/E, its rank, FCF yield, 52 P/E observations and 70% constituent coverage using the lesser of the P/E and FCF counts. | Any P/E percentile ≥90. A low reading ≤10 is informational. |
| US equity CTA | Latest daily composite, at most 5 days old. Require its model regime and same-date positions for at least 75% of ES, NQ, RTY and YM. | Absolute exposure ≥70%. |
| CFTC equity leveraged funds | Futures-only dashboard, 730-day display window, at most 12 days old. The 3Y rank uses the underlying 156-week history. Require a complete latest four-contract weekly net USD exposure and a computable rank. | Percentile ≤15 or ≥85. |

Ages use `VALUATION_STALE_DAYS`, `POSITIONING_CTA_STALE_DAYS` and `POSITIONING_CFTC_STALE_DAYS`. The limits above use `PILLAR_VALUATION_MIN_WEEKS`, `PILLAR_VALUATION_MIN_COVERAGE`, `PILLAR_PE_HIGH/LOW`, `PILLAR_CTA_MIN_COVERAGE`, `PILLAR_CTA_ABS_HIGH` and `PILLAR_CFTC_LOW/HIGH`. Incomplete CFTC weeks retain missing symbols and null aggregate exposure and rank. No previous week fills a gap. CTA contract and individual CFTC alerts supplement the radar independently of the composite clock.

Pillar states are `normal`, `stressed`, `stale`, `insufficient_data` and `unavailable`. A fresh breach can warn under thin coverage. Only normal or stressed pillars count as valid. A stressed pillar can also contain an expired input. Within each new pillar take the arithmetic mean of component coverage fractions, then average all five pillars equally. Stale and absent inputs contribute zero coverage. Incomplete inputs force low confidence. Complete assessments reach high confidence at `PILLAR_HIGH_COVERAGE`, otherwise medium. Only five complete normal pillars yield `broad_risk_on`. Breaches produce `partial_stress`, `stress` or `systemic_stress` (all five). Without a breach, incomplete inputs yield `insufficient_data` or `unavailable`.

Rank eligible signals by severity, then descending deviation and stable ID. The equity–credit window applies to same-date observations. An absolute difference of Z scores ≥2 and liquidity stress are critical by default. Merton residual magnitude ≥25 bp, high option scores, positive 30D minus 90D IV slope, absolute VRP ≥10 vol points, liquidity caution, high valuation and crowded positions generate warnings. Low option and valuation ranks and 5-day pivot proximity within 2.5% are informational. Rank distances use absolute distance from 50 divided by 50. Other distances use the magnitude relative to the relevant threshold, a 5 vol point term scale, the liquidity stress score divided by 100, or one minus relative pivot distance. These sorting values have no probability interpretation.

The market snapshot uses the latest delayed options session and the same equal-weight SPY basket proxy as the correlation and dispersion view. The 30D label denotes the target tenor under the configured expiry method. Portfolio risk in Extended Tools requires complete marks per metric in strict mode. The local macro calendar includes rule-based schedule dates that may move. Verify dates before relying on them.

### Overview history and saved comparisons

The five cards reuse the three-pillar liquidity, options and credit decisions and add valuation and positioning. Confidence describes input quality. Each card's trend is one **named reading**, with its own date. A newer observation elsewhere in the pillar cannot move its endpoint.

| Card | Representative reading | Eligible series |
|---|---|---|
| Liquidity | Composite stress | Existing scored daily history with current overrides and release expiry |
| Options | SPY ATM IV, % | Positive valid values on the delayed equity grid, same `term_method` as the current SPY observation |
| Credit | CDX IG, bp | Eligible prints on bond business days |
| Valuation | SPX trailing P/E | Weekly point-in-time series from the five-year dashboard |
| Positioning | US equity CTA, % | Equity-session values of the stored US_EQ_COMP model |

**dated-midrank-v1** keeps one finite value per observation date between Eastern today minus `OVERVIEW_HISTORY_DAYS` (90) and the reading's own endpoint. The last `OVERVIEW_TREND_POINTS` (12) observations are shown in observation order. Expand to inspect dates, values and source. The rank uses the full eligible window including the endpoint. With average rank r among n values it equals 100 × (r − 1)/(n − 1), rounded to one decimal. Constant history scores 50. A missing endpoint, expired reading or fewer than `OVERVIEW_RANK_MIN` (10) samples gives a null rank. Backfills can revise these read-time trends. The equity–credit selector has no effect on pillar ranks, skew scores or IV Rank.

**radar-change-v1** compares the complete set of built-in radar rules against explicitly saved local evaluations. Saving captures eligible misses as well as hits across all domains, regardless of filters. There is no implicit save on opening, refreshing the view or paging. A key combines domain, subject and rule family. High and low option/valuation tests are distinct. Liquidity caution and stress share a pressure key, while equity–credit direction and severity are attributes of one divergence key. Merton is separate. Credit comparisons are scoped to the exact requested number of days. Other domains share their baselines across windows.

For each key, use the latest saved valid observation. When the current reading already matches the saved evaluation for that date, use its predecessor so saving twice cannot manufacture persistence. Compare the rule version, relevant thresholds, units, rank basis and applicable maturity or calibration inputs. A changed result on the same observation date, an older observation, a different method, missing history, a rejected input or expiry blocks a transition. A sparse pair may still trigger the existing independent widening + Rank rule. To clear the combined rule, require both a computable Z comparison and usable 5D and Rank inputs. The previous evaluation date and observation date can differ. The interval is the difference between observation dates in calendar days.

| Earlier eligible rule | Current eligible rule | Change |
|---|---|---|
| Miss | Hit | `new` |
| Hit | Hit | `ongoing` |
| Hit | Miss | `resolved` |
| Hit or unavailable | Comparison blocked with at least one hit | `insufficient_data` |

Two misses are omitted. Losing a place in the visible ranking cannot clear a signal. A saved hit remains the reference through unavailable evaluations. A resolved row describes the previously triggered condition and the new measured value. Diagnostics retain the prior evidence when current inputs are unavailable. These are changes since saved observations, with no reconstruction of unobserved intervening events. The saved radar contains decision inputs and display evidence. Market series and audit drawers show the current stored vintage, which can reflect later corrections.

### Rolling cross-asset scanner

**joint-session-gap-v1** is a descriptive comparison independent of the [existing divergence alert](#equity-credit-z-difference). All option readings are **THETADATA FREE EOD · 1-DAY DELAYED** and IV and Delta are local BSM estimates. Use the existing issuer mapping, including GOOGL → GOOG. CDX IG → SPY and CDX HY → HYG are ETF proxies. Industry uses ticker metadata. Big Tech uses `category=big_tech`. The AI infrastructure filter is a transparent metadata screen for `neocloud` or a standalone AI label in the subsector. These sets may overlap. Watchlist membership can match either code.

1. Start at the cross-asset window boundary. For all history, start at the pair's first recorded input. Count joint US equity and bond sessions through the earlier of the cached end and the delayed option cutoff. Coverage equals matched dates divided by those sessions, or null with no sessions. Extra observed dates on closed days or after the cutoff are listed for diagnosis only.
2. Require an eligible same-day credit print under `cds-change-v2` and a valid non-demo option snapshot. Exclude carry, missing sessions and different option tenor methods from the latest method. Use an independent sample for each axis. X is 5Y CDS in bp. Y is positive 25Δ put IV or ATM IV in percent, finite raw skew in vol points, or −S for a positive underlying EOD price S in USD. The price comparison is independent of tenor. Its chart shows the original positive price and the ledger includes the stored source when available. The stock mark may be the NBBO midpoint or a close fallback. Zero spreads and zero skew qualify.
3. At each matched endpoint use the trailing `SCANNER_WINDOW_SESSIONS` (30) joint sessions within the view. Missing sessions consume space. On the same matched rows compute sample Z values rounded to two decimals as above, then G = round(Z(X) − Z(Y), 2). Each needs at least `CROSS_ASSET_MIN_PAIRS` (10) and non-negligible variance. The historical percentile is the average-rank percentile of the last signed G among all finite rolling gaps in the selected view including itself, with the same minimum. Earlier gaps use only observations through their own endpoint.
4. Rolling Pearson correlation uses changes ending inside that session window. Require both endpoints in the selected view, and require the exact preceding bond and equity sessions to be the same matched date. Differences are arithmetic changes in X and Y. A single-market holiday or a missing pair breaks the difference. Require the same minimum number of matched differences and nonzero dispersion. Undefined change correlation or percentile does not invalidate an independently computable gap. There is no interpolation.
5. Require fresh, identical latest dates under the existing joint expiry rule, no superseding rejection, a valid joint session and a usable current gap. Otherwise the current state and gap are null. Dated history remains visible. At |G| ≥ `SCANNER_GAP_Z` (1.25), positive denotes higher relative credit pressure and negative higher relative equity pressure. Inside that band two positive Z values confirm elevated pressure and two negative values confirm lower pressure. Other cases are neutral. The overview counts **cells** and shows up to two examples by descending |G| per group. These comparisons do not initiate alerts or predict subsequent moves.

### Equity credit Z difference

The [metric catalog](api.md#metric-catalog) names the existing statistic `cds-put-z-diff-v1`. For each issuer, start at the latest cached date allowed for either market minus the requested calendar days, inclusive. Zero days requests all available history. Options stop at the preceding US equity session, credit at the Eastern evaluation date. Use only valid, non-demo option observations, positive finite IV and [eligible credit prints](#cds-change-v2). Keep finite zero spreads and zero raw skew. Match distinct equity sessions separately for each right-axis measure. Display carry never counts. The last matched date can precede either market's latest date.

Use the same CDS and 25Δ put pairs for both Z terms. Include the latest pair in the sample. For each series x with n observations, compute the arithmetic mean and sample standard deviation s with divisor n − 1. Define

$$Z(x) = \operatorname{round}((x_n - \bar{x})/s, 2), \quad
\text{divergence\_z} = \operatorname{round}(Z(\mathrm{CDS}) - Z(\mathrm{25\Delta\ Put\ IV}), 2).$$

The unit is a **difference of z-scores**. There is no further normalization by the volatility of that difference. Positive means relatively greater standardized credit pressure. Negative means relatively greater standardized put IV pressure. Neither sign nor the legacy signal codes demonstrate prediction. Switching axes leaves this alert fixed on put IV. The scanner computes independent rolling gaps. Raw skew in vol points remains 100 × (25Δ put IV − 25Δ call IV) using decimal IV. BSM, Delta, IV Rank projection and average-rank percentile ties are unchanged.

| Setting | Default | Effect |
|---|---:|---|
| `CROSS_ASSET_MIN_PAIRS` | 10 | Minimum for each matched Z and Pearson sample. Insufficient n, Z standard deviation ≤ 1e−9 or a Pearson centered vector norm ≤ 1e−12 leaves the affected statistic null. |
| `LEAD_LAG_MIN_PAIRS` | 10 | Separate minimum per lag for the three-pillar study. |
| `DIVERGENCE_CLASS_Z` | 1.25 | Credit at ΔZ ≥ threshold, options at ΔZ ≤ negative threshold. |
| `ALERT_CDS_WIDENING_BPS` and `DIVERGENCE_IV_RANK_BELOW` | 15 bp and 45 | Independent credit classification requires the eligible target 5D change ≥ the first and same-date IV Rank strictly below the second. The widening threshold is shared with credit alerts. |
| `ALERT_DIVERGENCE_Z` | 2 | Critical when absolute ΔZ ≥ threshold, independent of classification. |
| `MERTON_COLOR_BPS` | 10 bp | Color wide/tight only when absolute residual **exceeds** the threshold on either page. |
| `ALERT_MERTON_ABS_BPS` | 25 bp | Paired-model radar warning at or above this absolute residual. Saved credit rules use their own thresholds. |

The 5D + Rank branch still requires a valid same-day put IV. It can fire with a null or in-band difference. Credit takes precedence if that branch conflicts with a negative Z breach. Preserve all triggers, the Z band and the critical direction. A classification breach normally gives a warning. A lower configured critical threshold may independently generate a critical alert inside the class band. An in-band finite difference without a classification trigger is `aligned`. An unavailable difference without an independent trigger is `unavailable`.

A current decision needs identical latest eligible dates on a US equity session. A later rejected observation blocks reactivation of an older signal. The first excluded date is the earliest of the observation plus `CDS_STALE_THRESHOLD_DAYS + 1` calendar days, the first equity session beyond `OPTIONS_MAX_SESSIONS` and the first bond session beyond `CREDIT_MAX_SESSIONS`. This applies the radar's session expiry to the panel and the brief as well. A new print can invalidate the match sooner. Dated historical statistics remain visible. The dashboard and MCP default to 180 days, the brief to 120. Match the window, evaluation date and stored vintage before comparing.

In the [synthetic offline test](../backend/tests/test_metric_contract.py), the two Z terms both round to 1.49. A 25 bp change over seven calendar days and an IV Rank of 20 trigger the 5D + Rank rule at the defaults. The radar displays the change as evidence. The difference stays zero. Setting the Rank cutoff to 20 removes the hit.

### Structural CDS benchmarks

Both 5Y benchmarks reuse the [existing Merton-style approximation](../backend/app/analytics/cds_pricing.py) and retain the original residual sign. **Residual (bp) = observed 5Y spread − model spread**, rounded to two decimals. A positive residual means credit trades wider than the model. Leverage is an effective fitted barrier ratio, with no balance-sheet debt input. The DTCC upfront-to-par conversion uses a separate discounted premium and protection leg calculation. An agreement on that calculation would not validate either structural benchmark.

| Input | Credit page · `merton-snapshot-v1` | Cross-asset · `merton-paired-v1` |
|---|---|---|
| Window and target | Median of eligible issuer prints inside the requested credit window ending on the cached tape date, default 365 days. | Expanding medians of exact same-session CDS and positive ATM IV from the start of the selected view through each point. Use the chart's two-decimal CDS and spot and unrounded IV. No warm-up or future samples. |
| Reference IV | Midpoint of the projected positive 52W bounds. `range_source` distinguishes rolling observations and a configured baseline. Fall back to the current ATM IV if bounds are missing. | Median of the paired ATM IV sample. |
| Current IV and leverage | Latest valid issuer record on the latest delayed snapshot, using calibrated L* directly. CDS and IV dates may differ. This snapshot is unsuitable for historical replay. | ATM IV on the last matched day. Multiply L* by median positive paired spot / current positive spot and clamp to [0.02, 0.97]. Absent spot leaves L* unchanged. |
| Rate and recovery | Stored rate and source on the latest eligible credit print and its recovery. A missing rate suppresses the estimate. | Configured flat `CDS_FALLBACK_RISK_FREE_RATE` and `CDS_RECOVERY_RATE`, default 0.041 and 0.40. |
| Alerts | A saved CDS residual rule requires a fresh same-day match. Dated mismatched estimates remain available for inspection. | A superseded, mismatched, rejected or expired pair cannot issue a residual warning. Never reuse a previous successful estimate after a failed calibration. |

With T = 5, decimal equity IV v, rate r, recovery R and leverage L, use a = max(0.01, v × (1 − 0.65 L)). Compute d₂ = [ln(1/L) + (r − a²/2) T] / (a √T), and p = Φ(−d₂) clipped to [1e−9, 0.999999]. Fair spread in bp is −10,000 × max(1 − R, 0.05) × ln(1 − p) / T, rounded to two decimals. Calibrate L* to the reference CDS and IV by bisection between 0.02 and 0.96, clamping out-of-range targets to the respective endpoint. The existing routine uses 42 iterations and reports four decimals for L*. Target ≤ 0.5 bp or reference IV ≤ 0.02 prevents calibration. Reprice with the current ATM IV and effective leverage. The calculation requires current IV > 0.005. A measured 0 bp CDS is valid as a print even when the model cannot calibrate.

### Daily repo source and replay

For each observation date, choose finite NY Fed SRF usage, including zero, then finite FRED RPONTSYD for that date. RRPONTSYD is a separate reverse repo series. Preserve the source date, source ID and fallback flag. Look back from each score date only within the existing frequency-specific stale limits. Both backtests and the three pillars bound macro inputs by the inclusive evaluation date before derivation and retain earlier warm-up rows. A later observation cannot change an earlier score. A correction to the same date can change it because SQLite replaces the observation keyed by series and date. Its `updated_at` records a local write. The default paths retain this current-vintage behavior. The separate [research clock](#historical-research-clock) can select releases from a version ledger. Existing CSV observations still lack public release timestamps.

## 6. Backtest execution and return accounting

- **THETADATA FREE EOD · 1-DAY DELAYED** signals dated T enter at the next US equity session's EOD underlying mark. Exit occurs exactly h trading sessions after entry. The mark uses the recorded underlying midpoint or flagged closing-price fallback. Weekends and market holidays never consume a session. A rejected option chain can still provide a usable underlying mark. It cannot generate a signal or contribute an IV or skew change.
- An entry requires an available mark on the prescribed day. A completed trade requires every mark through exit. Missing prices never roll to a later observation. Transitions require the immediately preceding session. Cooldown counts sessions between entries per ticker and, for regime studies, per regime. The decision is independent of future marks. Regime drawdowns measure declines from the running peak within each window.
- Custom trade statistics use signed simple entry-to-exit returns for complete trades. Profit factor is N/A without a gross loss. The separate portfolio index starts at 100 at first entry. Each session it compounds the equal-weight average of open lots' daily returns, including overlapping lots of the same ticker. Short exposure reverses the daily return. Cash earns zero. Unfinished trades contribute through the last available session.
- The daily Sharpe estimate uses the sample standard deviation, zero cash rate and a square-root-of-252 multiplier. It requires at least five daily returns and nonzero volatility. A missing held mark stops the curve before the gap and leaves full-period Sharpe and drawdown unavailable. The API reports the gap date and skipped counts. All returns are hypothetical, before costs, slippage and borrowing. Optional macro filters use recorded observation dates and may include subsequent revisions.

### event-study-v1

This separate [event report](api.md#event-study) follows the design of the [Alphalens event study](https://github.com/stefan-jansen/alphalens-reloaded/blob/main/src/alphalens/tears.py#L581) by separating the event-centered path from forward returns and their distribution. It runs on the local database. Neither legacy backtest changes its sample policy or output.

**Observation clock.** Use the [research-close-v1](#historical-research-clock) revised view. The study start bounds signal dates T, inclusive. The end is an Eastern research date D, capped at the current instant. Only delayed sessions strictly before D can supply signals, price labels or benchmarks. **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. There is no complete historical release ledger for these inputs.

For this daily reconstruction, the first assumed knowledge time for T is the research close on the next **calendar** day, even over a weekend. Optional offset-aware `release_floors` describe later availability of a whole dated input batch. Use the maximum of that assumed close and every floor dated through T. This conservative ordering delays dependent ranks, transitions and price labels until the entire prefix is available. Ignore subsequent floors. Truncate at the last eligible date. An observed timestamp of a local write cannot establish publication. `first_known_at` is a model assumption. Actual historical publication remains unverified.

**Daily reconstruction.** For each symbol, advance on the equity calendar. Read pre-start sessions for indicators, the preceding state and the left half of the chart. Do not include earlier hits in the sample. Exclude demo rows. A rejected chain can still provide a positive finite EOD mark. Use full stored precision before applying each existing metric's rounding.

| Event | Condition at T |
|---|---|
| Relative credit or option pressure, scanner | Use [joint-session-gap-v1](#rolling-cross-asset-scanner) on exact eligible pairs. Start with the calendar lookback ending at T, then take the last configured number of joint sessions, including holes. Match each T's own tenor method except for price. Credit requires G ≥ the scanner band. Options require G ≤ its negative. The selected right axis can also be raw skew, ATM IV or −spot. The latter measures equity price pressure. |
| Relative pressure, original alert | Apply [cds-put-z-diff-v1](#equity-credit-z-difference) and its directional classification over the full selected trailing calendar window ending at T. Always use 25Δ put IV, even if the plotted axis changed. Retain the independent 5D widening and low IV Rank branch with credit precedence, the dated baseline and triggers. The CDS baseline uses its own 5–16 calendar day window, independent of the paired lookback, option history and return horizons. Severity alone does not create a directional event. |
| High skew and high IV Rank, joint-high-high-v1 | Use the existing `high_high` regime. Require skew score ≥ `SCORE_HIGH_MIN` and IV Rank ≥ `IV_RANK_HIGH_MIN`. Reproject the [dated scores](#ticker-iv-rank-and-historical-replay) including labeled cold starts and mixed-method exclusions. Same-day average-rank percentiles use the whole eligible cross section before scope filtering. |
| Inversion, term-v1 | Require the existing valid term check, including positive IVs, expiry, configured far DTE and slope consistency. The recorded 100 × (ATM IV30 − ATM IV90) must be strictly positive in volatility points. Zero is a measured non-hit. |

The pair rules test a matched historical endpoint T using only observations through T and check joint expiry at estimated availability. A newer one-sided print may block a **current** scanner alert. The study does not replay delivery or infer an alert on a later day from a carried value. A selected snapshot fixes the source cell for comparison only. Current revisions or configuration may change the reconstructed hit.

`persistent` accepts each qualifying session. `first` requires a valid non-hit on the immediately preceding equity session, including one before the start. Unknown or missing states cannot establish onset. Require at least `cooldown` equity sessions between retained signal dates per ticker, starting with the first selected event. This decision precedes any examination of entries or exits. Zero allows adjacent sessions.

**Descriptive versus executable dates.** At offset k in [−max(h), +max(h)], compute 100 × (P[T+k]/P[T] − 1) on the equity grid. Stop each side at the first gap. Average by event at each offset with its own count. The origin requires a valid T price. This curve includes events without completed trades and never deducts costs.

For an illustrative long position, E is the first US equity close strictly after T and at or after assumed availability. Use scheduled short closes, holidays and Eastern offsets. The exit X is exactly h equity sessions after E. Neither date rolls for missing prices. Keep the planned dates in the ledger even beyond the cutoff.

- Gross return in percent is 100 × (P[X]/P[E] − 1). Reported return R subtracts 2 × (cost_bps + slippage_bps) / 100 percentage points, with both inputs per side. Zero defaults give gross returns. No dividend, financing, compounding, portfolio weighting or corporate-action correction is inferred.
- The reported sample requires both prices. Count each skipped event once, in order of entry beyond cutoff, missing entry, exit beyond cutoff and missing exit. Arithmetic mean, median and 100 × count(R < 0) / n weight events equally. Zero remains in n. Return histograms show individual R values. Empty samples yield null.
- Excess is R minus the gross benchmark price return over exactly E to X, in percentage points. Default SPY. Missing benchmark endpoints affect only the paired sample. Drawdown uses the lowest 100 × (P[j]/max(P[E..j]) − 1) across the complete gross holding path including E and X. A missing intermediate mark keeps the endpoint return but drops drawdown and records the first gap. Show separate denominators for these diagnostics.

**Out-of-sample checks.** Use the requested equity grid through the last available session, independent of hit and price counts. The first floor(N × train_pct / 100) sessions form the initial in-sample block. The remainder is the chronological holdout. Divide that holdout into consecutive non-overlapping test folds using integer boundaries. Each fold uses the immediately preceding fixed-length training block of the original size. Rules stay fixed. Earlier history can warm up an indicator. Assign events by signal date. For each horizon purge scheduled exits beyond an interior right boundary before counting any price failure. At the final cutoff report unfinished windows separately. Training sets can overlap. Do not pool rolling and holdout results. Too few sessions yields unavailable splits.

**Uncertainty.** For each mean, horizon and segment, `overlap-cluster-bootstrap-v1` sorts valid inclusive [E, X] intervals across all symbols. Merge intersecting intervals transitively, including same-day entries and shared endpoints. With K groups, draw K whole groups with replacement per replicate. Divide the resampled sum by the resampled number of events. Use NumPy's seeded default generator and linear 2.5% and 97.5% quantiles. Repeat on the benchmark-matched subset for mean excess. Defaults are `EVENT_BOOTSTRAP_SEED=42`, `EVENT_BOOTSTRAP_DRAWS=2000` and `EVENT_MIN_CLUSTERS=10`. Below the minimum the interval is null, even with many events. A long run of overlapping windows can form one group. Disjoint groups can still share exposures and serial dependence. Intervals are pointwise, without multiple-testing correction. Repeated searches, current constituents, watchlists, revisions, short samples and nonrandom missingness can bias conclusions. This analysis cannot establish historical tradability or predictive power.

**Synthetic offline check.** In [the fixture](../backend/tests/test_event_study.py), a Friday Jan 17, 2025 signal enters Tuesday Jan 21 after the MLK holiday. A move from 100 to 135 gives 35% gross. A 150 peak and 120 trough give −20% drawdown. At 3 bp cost and 2 bp slippage per side the net is 34.9%. Against 200 → 220 in the benchmark, excess is 24.9 percentage points.

### Portfolio valuation and missing observations

`GET /api/portfolio/risk?hedge_benchmark=SPY` uses the latest non-demo EOD date, including a day with no valid option chains. Stocks require a positive underlying mark. Options require an unexpired contract, a usable IV, an observed rate and a valid carry estimate. On or after expiry the model cannot infer settlement. It reports `expired` and leaves the mark unavailable. Each standard contract uses 100 shares. Quotes and local estimates share the same snapshot, interest rate, parity forward, expiry and carry.

The primary source is a nonempty matching `chains_v2` slice. A missing, empty, unreadable or other-expiry cache permits fallback for the snapshot's primary expiry only. The fallback retains the original same-side `source_contracts` in the put and call summaries. The known 10, 15, 25, 35 and 45 delta wing buckets store individual contracts at legacy display precision. They qualify only with matching option side, delta sign and usable two-sided prices. An original contract takes precedence over its rounded wing copy at the same strike and side.

A legacy `atm` point may contain the average of a call and put. Its individual quotes cannot be recovered from that average. The Call label, a narrow spread, a solvable IV or `full_chain_smile` describes the display and cannot establish a tradeable quote. ATM display points, reconstructed anchors and unknown buckets stay out of the pricing inputs, including the smile nodes used for the ticker's risk-neutral tail estimate. Independent calls and puts at the same strike remain eligible. Charts retain the original display data.

1. A filtered bid/ask pair for the exact symbol, date, expiry, strike and side supplies the midpoint. The model inverts this mid for Greeks, reusing a stored local IV only within the repricing tolerance. Reject crossed markets, invalid spreads, nonfinite values, intrinsic boundaries and prices outside discounted BSM bounds. Duplicate quotes favor tighter spreads.
2. For a missing contract, choose the OTM side at duplicate strikes, then the tighter spread. Interpolate IV linearly at log-forward moneyness `k = ln(K/F)` inside the observed strike range. Require three strikes by default. Test candidate and nearby call prices for discounted vertical bounds and convexity.
3. Between expiries, interpolate log forwards, derive target carry from that forward, and evaluate both smiles at the same k. With time weight α, interpolate total variance as `w = (1−α) σ₁²T₁ + α σ₂²T₂`. Return `sqrt(w/T)` only for nondecreasing total variance. Do not extrapolate. These local tests cannot guarantee a globally arbitrage-free surface.
4. Only `market_quote` supplies target bid and ask. Both interpolation methods are medium-confidence local estimates. If neither is supported, strict mode reports N/A with `no_verified_quote_or_surface` for an attempted valuation. Non-strict mode permits a low-confidence `local_bsm_atm_proxy` with a valid snapshot, observed rate, usable carry and positive local snapshot ATM IV. The hedge still requires an actual benchmark put and its own IV. Stock-only exposure retains ATM IV for VaR.

- Responses include per-position warnings, sample counts, valuation method, coverage counts and reasons for unavailable hedges. Any unknown component makes its dependent portfolio sum `null` (N/A). Empty exposure, an observed zero rate, offsetting positions and stock-only Gamma, Vega and Theta remain measurable zeros.
- Beta uses sample covariance with the selected SPY or QQQ benchmark divided by benchmark variance. Returns use consecutive US trading sessions and are matched by end date. Defaults are a 120-calendar-day lookback and 11 shared returns. Missing samples or zero variance prevent estimation.
- Signed delta-dollar exposure times the position IV times √(30/365) is aggregated by symbol. Multiple nonzero exposures use one common panel of standardized daily log returns for the sample correlation estimate. The 95% implied VaR is 1.6449 times portfolio standard deviation. Missing correlations leave it unavailable. No correlation estimate is needed for one nonzero exposure. This delta-normal approximation freezes IV and ignores convexity, jumps, early exercise, changing volatility, expiration within the horizon and stressed correlations.

### eod-slices-v1

**THETADATA FREE EOD · 1-DAY DELAYED**. The [two-date study](api.md#volatility-research) uses observation dates from the current local archive. IV and spot Delta are local European BSM estimates. American exercise, discrete dividends and sparse quotes can affect the estimates. The study does not alter the dashboard's ATM, raw skew, scoring or term selection. The separation of volatility slices, quality and realized context follows the [OptionWorkstation reference](https://github.com/khakhasshi/OptionWorkstation). This project reads only retained EOD evidence.

1. **Verify each day independently.** Use the symbol's archived `chains_v2` only. Merge compatible fragments by real expiry, check DTE on ACT/365, rate and parity F and q. Recheck retained call/put pairs. Apply the existing midpoint, spread, discounted price bounds, duplicate ranking and local IV repricing rules. A stored IV outside `SURFACE_REPRICE_TOLERANCE` is inverted again at (bid + ask)/2. Compute spot Delta again. Legacy display anchors cannot supply evidence.
2. **Match the horizontal coordinate.** The [versioned axis](../backend/app/config.py) is P10, P25, P40, ATM, C40, C25, C10. P25 means −0.25 and C25 means +0.25. Require `SURFACE_MIN_STRIKES` distinct strikes on the relevant side. Accept exact Delta or interpolate IV between two same-side Deltas with upper weight (Δ* − Δ₁)/(Δ₂ − Δ₁) and width at most `MAX_DELTA_BRACKET_WIDTH`. No off-target nearest fallback is allowed. For a shape check, invert Delta at this IV to obtain a model strike inside the quoted bracket. For calls use p = Δ* exp(qT), for puts add 1. Then K = S exp((r − q + σ²/2)T − Φ⁻¹(p) σ √T).
3. **Forward ATM.** Evaluate the OTM-preferred smile at K = F, or use the exact winning contract there. The upper log-strike weight is ln(F/K₁)/ln(K₂/K₁). Require `SURFACE_MIN_STRIKES` across the smile. Both this point and the Delta points use nearby BSM call slopes with discounted vertical bounds and convexity under `SURFACE_SLOPE_TOLERANCE`. Tests are local and do not establish global absence of arbitrage.
4. **Compare maturities.** Same listed expiry requires a common ISO expiration. Calendar DTE rolls and the strikes can differ at fixed Delta. Fixed DTE tests the union of retained day counts and the configured near, intermediate and far targets (defaults 30, 60 and 90). On each date use the exact expiry or nearest enclosing pair from the archived slices. Interpolate total variance with the [constant maturity formula](#optional-constant-maturity-at-fixed-delta). Time weights apply to variance, while within-expiry quote weights apply to IV. A rejected endpoint stays in the grid as a gap. There is no extrapolation, inferred tradable strike or cross-day interpolation.
5. **Check the calendar.** At each coordinate, a decrease in σ²T between adjacent stored expiries masks both affected points and any dependent interpolation on that day. Other coordinates retain their own checks. The interval ATM forward is √((σ₂²T₂ − σ₁²T₁)/(T₂ − T₁)). The existing forward estimator withholds nonpositive forward variance. The first expiry has no incoming interval. Raw skew in points is 100 × (P25 IV − C25 IV).
6. **Measure the change.** With decimal IV, change in volatility points = 100 × (IV B − IV A). Positive means B rose. Same-day valid cells give zero. Unavailable inputs, different providers, incompatible models, a snapshot term-method change or differing constant-maturity snapshot horizons yield N/A. The color range is symmetric around zero over the displayed valid cells. Selecting a cell reveals each date's real expiries and quote evidence. The optional 3D wireframe uses DTE depth with at least three expiries each having at least `SURFACE_MIN_STRIKES` usable coordinates. Lines guide the eye without filling missing points.

**Historical comparison.** The history panel uses the saved ATM definition and [trailing HV20](#session-volatility-and-vrp), through B within the drawer's loaded history. It suppresses incompatible ATM methods and constant horizons. A single-expiry snapshot can have a rolling DTE. To check a historical ATM input, match its nearest-forward strike, normalized research mid (including preserved cent rounding), local IV, Delta and pricing inputs against retained quotes. Check the recorded pair average or single side and any constant-maturity term weights and total variance against the stored summary. If the scalar survives but evidence is insufficient, the original series remains visible with N/A for verification. The study's K = F interpolation cannot verify a nearest-strike snapshot.

**Independent regression.** Following [QuantLib's European option tests](https://github.com/lballabio/QuantLib/blob/master/test-suite/europeanoption.cpp), the [offline vectors](../backend/tests/test_quantlib_reference.py) freeze ten synthetic put and call results generated with QuantLib 1.40, Actual365Fixed, continuous flat r and q, constant σ and AnalyticEuropeanEngine. The reference date is 2025-01-02. The tests compare price and signed Delta and invert the independent reference price. They cover negative rates, negative carry and short high-volatility cases. QuantLib is unnecessary for the test suite and desktop application.

### EOD coverage and recovery

`GET /api/dashboard` supplies `coverage`. `GET /api/analytics/data-health` includes per-ticker coverage, rejection reasons, missing dates and contract repricing diagnostics. Historical views stop at the selected date. Latest coverage uses the configured universe. Historical term and full smile percentages use valid non-demo records on US equity sessions. A zero denominator gives N/A. Day changes require the exact preceding session. A holiday is skipped, a missing observation is never bridged. CDS daily changes use the US bond calendar.

A 90D observation requires a positive ATM IV pair, a valid expiry with matching DTE, and a slope consistent with 100 × (IV30 − IV90) within rounding. A full smile requires distinct quoted strikes including ATM and both wings. Partial smiles and old reconstructed anchors do not count. The backtest API exposes valid and term-eligible sample counts. Repricing deviations over `QUOTE_REPRICE_TOLERANCE_USD` (default $0.01) identify the original symbol, date and contract count without changing source quotes. A separate consistency check compares the stored annual rate to q + ln(F/S) × 365/DTE. Discrepancies above `CARRY_RATE_TOLERANCE` (default 0.000001 in decimal units) prevent reuse of the carry for portfolio pricing and historical enrichment. Scalar BSM pricing and Delta now call SciPy's equivalent standard normal CDF `special.ndtr` directly to reduce batch work. The formulas, price bounds and calendar-days/365 convention are unchanged. Regression tests compare both calls with `stats.norm.cdf`.

Run these commands from `backend`. Back up the SQLite database before a large repair.

```powershell
python -m app.scripts.repair_options
python -m app.scripts.repair_options --audit
python -m app.scripts.repair_options --apply --resume
```

The first command only plans work. The second independently checks stored coverage and SQLite integrity offline. The third writes incremental observations from **THETADATA FREE EOD** · **1-DAY DELAYED** using the configured concurrency and request limits. The date range defaults to the first stored session through the earlier of the last snapshot and previous US trading day. Windows run newest first. Use `--symbols KO,IBM`, `--start YYYY-MM-DD`, `--end YYYY-MM-DD` or `--surfaces-only` to narrow it. Without `--surfaces-only`, missing sessions and earlier fetch failures are eligible. Existing valid 30D anchors are preserved. The legacy `backfill_skew` command follows `ENABLE_TERM_STRUCTURE` unless overridden by `--term-structure` or `--no-term-structure`.

The default data directory contains the progress file `option_repair.json` and per-window journal `option_repair.jsonl`. A writer lock prevents overlapping repair runs. To pause, create an empty `option_repair.stop` there. Allow in-flight windows to finish, then rename the marker before resuming. Use the same date range and window width to reuse completed windows. Failed windows remain eligible with `--resume`. Omit `--resume` to recheck unresolved gaps after new data arrives. Completion writes `option_repair_audit.json` from a fresh database scan. A completed window can contain rejected or unavailable quotes.

---

## Big Tech & Neocloud 5Y CDS Monitor (`/cds`)

Tracks daily 5-year senior unsecured USD CDS spreads across 21 configured entities (Big Tech hyperscalers, AI silicon/infrastructure leaders, Neocloud/data center operators, and `CDX.NA.IG` / `CDX.NA.HY` benchmarks).

- **Authoritative Sources**: DTCC SEC SBSDR (`SEC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`), DTCC CFTC (`CFTC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`), and U.S. Treasury 5Y Par Yield Curve.
- **CDS spread estimation**: Flat-hazard-rate inversion with quarterly IMM coupon schedule (adjusted for weekends and US SIFMA bank holidays), ACT/360 accrued, T+1 step-in, T+3 cash settlement, 40% recovery.
- The causal resolver uses the median of direct 5Y prints on the public tape date or the most recent earlier direct day within `CDS_ANCHOR_MAX_AGE_DAYS` (14 calendar days). The database stores this value separately from the final mixed median. Only new trades qualify. A known later dissemination date prevents earlier inclusion. Daily files generally lack a complete publication vintage, so the file date is the daily availability assumption.
- Unsigned upfront payments are inverted for both signs. A sole feasible solution or the unique closest candidate to a valid anchor can be used. Otherwise the ambiguous trade stays unavailable with both candidates and the reason. A day can still contain other usable trades. No issuer prior or two-sided reconstruction is used. Secondary tenors may reference the same day's resolved 5Y print.
- Incremental sync revisits recent and missing dates. Backfilled anchors replay stored affected tapes within the age limit. A full fetch uses `--force`. Rate fallback on implied spreads and off-tenor observations are low confidence. Strict studies exclude low confidence and use distinct same-date CDS/put and CDS/ATM pairs. Display-only carry expires after the configured CDS stale limit. Lead-lag offsets follow the complete equity session grid and report actual pairs at each lag.
- **Zero-Fabrication & Staleness Transparency**: Issuers without active 5Y single-name CDS liquidity (`NBIS`, `IREN`, `APLD`) are shown strictly as `N/A`. Sparse issuers with no print within `CDS_STALE_THRESHOLD_DAYS` (default 7 days) display `STALE` badges and are excluded from fresh Big Tech median calculations even if no fresh print remains.

### cds-change-v2

[One comparison function](../backend/app/analytics/cds_changes.py) handles credit, equity–credit divergence, the options overlay and their alert inputs. This read-time version is separate from the stored `cds-v2` pricing method. It changes neither spread inversion nor option pricing, skew or ranking.

Take the latest eligible observation E for that issuer within the requested view. Both endpoints must have valid status, a finite par spread and high or medium confidence. Zero is eligible. Low-confidence observations remain in the raw issuer history for audit. The credit overview, chart and counts now use the same quality filter as comparisons. The display carry in the cross-asset chart cannot supply either endpoint, a correlation pair or an alert input.

For an earlier eligible print B, let g be (E − B) in calendar days. The change in basis points is `round(spread_bps(E) − spread_bps(B), 2)`, using stored precision before subtraction. Use the [versioned windows](../backend/app/config.py) below, inclusive at both ends.

| Target | Eligible baseline | Selection and rationale |
|---|---|---|
| 1D | Exactly the previous US bond business day, with E also open | A weekend or holiday can make g greater than one. A missing session leaves the change unavailable. |
| 5D | 5 ≤ g ≤ 16 | Retain the shared sparse-tape window. Minimize the distance to five days. |
| 30D | 28 ≤ g ≤ 45 | The intersection of the two former windows avoids admitting dates either study excluded. Minimize the distance to 30 days, then choose the shorter gap. |

The caller may read 48 extra calendar days before the chart window for baselines alone. These observations cannot become the current print or enlarge the displayed series or correlation sample. The cross-asset evaluation date and the option valuation date cap their respective reads. Compare the same issuer and endpoint when checking two views. If no baseline qualifies, the change, baseline date and gap are null. The reason identifies a missing session, a window without an eligible print, a closed session or rejected observation quality.

**Historical comparison.** On the same stored inputs, `credit-v1` uses the latest valid finite spread including low confidence and the most recent baseline 5–16 or 28–45 days back. Its 1D rule uses the bond calendar. `cross-v1` excludes low confidence and takes the most recent baseline 5–16 or 25–48 days back. Both replays use the view without additional warm-up. When a date or answer differs, `legacy` retains the prior version, dates, gap, result and status. These are recomputations from the current database vintage. Previous revisions of source observations cannot be recovered.

**Offline regression example.** In the [synthetic fixture](../backend/tests/test_cds_changes.py), the end spread is 120 bp. The observations 25, 28 and 30 days earlier are 80, 90 and 100 bp. The credit and cross-asset answers used to be +30 and +40 bp. Both now report +20 bp over 30 days. A low-confidence five-day print is excluded. The eligible nine-day comparison measures exactly 0 bp.

**Freshness.** Historical comparisons describe dated observations. Current CDS alerts also require a print no later than Eastern today and at most `CDS_STALE_THRESHOLD_DAYS` old, even when the entire cache is old. The credit banner and brief use the same non-benchmark triggers, including 5D widening at `ALERT_CDS_WIDENING_BPS` (default 15 bp), 30D widening at `ALERT_CDS_WIDENING_30D_BPS` (default 25 bp) and the existing inversion flag. The options movers strip uses the configured 5D threshold. Custom rules use their saved thresholds and the [scope contract](api.md#custom-alerts).

---

## US Major Index Valuation Trends (`/valuation`)

Supports up to 10 years of weekly **PE (TTM)**, **PS (TTM)**, **PB (MRQ)**, **PCF (TTM)**, **P/FCF (TTM)**, **FCF Yield (%)**, and **Aggregate TTM FCF / OCF / CapEx ($B)** for **Nasdaq 100 (`NDX`)**, **S&P 500 (`SPX`)**, and **Dow Jones 30 (`DJI`)**.

- **Authoritative Sources**: U.S. SEC EDGAR Official XBRL CompanyFacts (`10-K`/`10-Q`/`20-F`/`40-F`, supporting both `us-gaap` and `ifrs-full` taxonomies), State Street SPDR daily holdings (`SPY`, `DIA`), BlackRock iShares daily holdings (`XQQ`), and Yahoo Finance weekly market closes, stock split events, benchmark levels (`^NDX`/`^GSPC`/`^DJI`), and FX conversion pairs (`EURUSD`/`GBPUSD`/`CADUSD`/`CNYUSD`).
- **Accounting and weighting**:
  - Seamless period-level XBRL tag stitching with exact YTD-to-TTM identity ($\text{TTM}(Q_k, \text{FY}_y) = \text{YTD}(Q_k, \text{FY}_y) + \text{Annual}(\text{FY}_{y-1}) - \text{YTD}(Q_k, \text{FY}_{y-1})$) and 4-quarter fallback.
  - Group multiple share classes by SEC CIK. Align reported shares to the price date only for effective splits. Reverse subsequent split adjustments solely to restore the nominal basis of adjusted source closes. For each disclosure day use the newest reported share period and compare with the prior split-aligned median by period. A change beyond `VALUATION_SHARE_MAX_FACTOR` (12×) needs confirmation from another filing on a later date for a later period within `VALUATION_SHARE_CONFIRM_FACTOR` (2×) of the candidate. If share tags within a filing disagree, prefer a compatible tag within the confirmation factor of the prior median. Two interim weighted-average counts alone cannot confirm a scale break. The new scale applies only from confirmation. Repeated tags and comparatives cannot confirm it. No counts are rescaled by inference. No current ETF weight or inferred ADR ratio enters historical market capitalization. Foreign and multiple-class share bases remain unverified. FX uses a prior or same-period-end quote within 45 days. Missing FX excludes the affected value.
  - The default `point_in_time` view replays releases of annual, interim, amendment and comparative facts from [SEC CompanyFacts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). With a timestamp use the Eastern [exchange close](https://www.nyse.com/markets/hours-calendars) including scheduled early closes. Later, non-session or date-only filings first enter on the next session. Missing or invalid disclosure dates are excluded. The latest version within the newest known period wins. Duration combinations require matching currency, contiguous periods and publication of every input. FCF requires OCF and CapEx from the same period, including explicit zero CapEx. Midweek partial bars are excluded from the weekly grid.
  - `restated` projects the latest financial revisions back to period end with the same share availability rules. Use this mode for retrospective accounting only. Both modes hold current constituents fixed, creating survivorship bias. Current vendor prices, corporate actions, FX and classifications are not vintage archives.
  - `NDX` & `SPX` use aggregate market-cap weighting ($\sum \text{MktCap}_i / \sum \text{Fundamental}_i$). `DJI` follows official price-weighted methodology ($\sum P_i / \sum \text{PerShareFundamental}_i$).
  - Default `Ex-Financials` cash-flow mode excludes SEC-identified banks/broker-dealers/insurers from PCF and FCF (while keeping them in PE/PS/PB), with one-click toggle to `All Constituents` mode.
  - Historical reconstructions can exhibit survivorship bias. They use current constituents with clickable SEC EDGAR CIK audit links for every constituent.

---

## CTA Positioning & CFTC Leveraged Funds Monitor (`/positioning`)

Tracks both **model-derived Systematic CTA Trend-Following Positioning** and **official weekly U.S. CFTC Leveraged Funds & Managed Money Net Positioning** across Equities, Rates, Commodities, and FX/Crypto:

- **Official U.S. CFTC Commitments of Traders (100% Regulatory Source)**:
  - Directly queries U.S. CFTC Public Reporting Socrata APIs with zero API key: **Traders in Financial Futures (TFF)** (`gpe5-46if` Futures Only & `yw9f-hn96` Combined) across 19 financial futures (`ES`, `NQ`, `RTY`, `YM`, `VX`, `ZN`, `ZT`, `ZF`, `ZB`, `UB`, `SR3`, `DXY`, `6E`, `6J`, `6B`, `6A`, `6C`, `6S`, `BTC`) for **Leveraged Funds**, **Asset Managers**, and **Dealers**. The **Disaggregated COT** (`72hh-3qpy` / `kh3c-gbw2`) across 5 commodities (`GC`, `SI`, `CL`, `HG`, `NG`) for **Managed Money (CTAs / Commodity Hedge Funds)**.
  - Computes **Net Contracts**, **WoW / 4W Changes**, **Net % of Open Interest**, **Estimated Net Notional ($B)** matched against Tuesday futures closes, **3-Year Rolling Z-Score & Deterministic Average-Rank Percentile**, **Aggregate US Equity Leveraged Funds Net Exposure ($B)**, and institutional basis-trade disclosures.
  - Group ES, NQ, RTY and YM by identical report mode and date. Keep partial weeks and per-symbol detail. Each participant total needs all four finite notionals. Asset managers and dealers independently require positive contract multipliers and matched prices. VX is excluded. Offset positions can sum to zero. Compare only with a complete report exactly seven days earlier. Missing current exposure suppresses its rank, Z, crowding and direction. Aggregate statistics use at least ten complete reports in the latest 156 weeks.
  - For individual contracts, select the most recent 52 or 156 weeks by report date before filtering. The current observation determines a single unit for both windows. Use net %OI in percentage points, recovering missing values as 100 × net contracts / positive same-week open interest. If today's percentage cannot be recovered, use net contract counts throughout both windows when the latest count is finite. Otherwise return unavailable statistics. Never borrow earlier weeks to fill gaps. Percentiles require two values and use 100 × (average rank − 1) / (n − 1). Sample Z requires ten observations and nonzero sample standard deviation.
- **Systematic CTA Positioning Model + Institutional Cross-Checks**:
  - Transparently labeled **model-derived from current and historical Yahoo Finance futures prices** across 18 global futures + **US Equity Composite CTA (`50% ES + 25% NQ + 15% RTY + 10% YM`)**.
  - Multi-horizon EMA crossovers (**Fast 10/30** 25%, **Medium 20/60** 40%, **Slow 50/200** 35%) normalized by exact analytical random-walk crossover standard deviation and mapped via $\tanh$, scaled by hybrid fast/slow realized volatility targeting ($\sigma = \max(\text{EWMA}_{20}, \text{Std}_{60})\sqrt{252}$).
  - Solves exact **5-day convergence trigger pivot prices** and simulates **1-week 5-scenario CTA flows (`-2σ`, `-1σ`, `Flat`, `+1σ`, `+2σ`)**.
  - Cross-checked directly against **Simplify Managed Futures Strategy ETF (`CTA`)** official daily EOD futures holdings workbook (`simplify.us`) and 1-year empirical daily return correlations vs `DBMF`, `KMLM`, and `CTA`.

### Rate units and observation dates

After Treasury, select the latest SOFR publication on or before valuation. Divide percent reports by 100 unconditionally, pass explicit decimal input through, and reject nonfinite or out-of-range values. DTCC SDR Fixed rate-Leg 1 is a decimal. Out-of-band coupons retain the entity standard under the SNAC guard.

### Optional constant maturity at fixed delta

`CONSTANT_MATURITY_ENABLED=false` preserves Friday-prioritized single-expiry research. When enabled, the target defaults to `TARGET_DTE`. Within the inclusive `MIN_DTE` to `MAX_DTE` window, choose the latest expiry at or below the target and the earliest at or above it. A listed target alone has weight 1. For each real expiry independently filter and deduplicate NBBO, estimate parity F and q, invert local BSM IVs, compute Delta, then apply the existing ATM and ±25Δ selection rules. A missing bracket or failed endpoint returns N/A with `constant_maturity_unavailable`. There is no single-expiry fallback.

For ATM, 25Δ put and 25Δ call separately, use calendar years on ACT/365. Let $T_1 \le T_* \le T_2$ and $w_i = \sigma_i^2 T_i$. For distinct dates,

$$\alpha = \frac{T_* - T_1}{T_2 - T_1},\quad w_* = w_1 + (w_2-w_1)\alpha,\quad \sigma_* = \sqrt{w_*/T_*}.$$

The common year divisor cancels in the implementation. The two time weights are $1-\alpha$ and $\alpha$. An inversion $w_2 < w_1$ or nonpositive target variance invalidates that metric with `calendar_variance_inversion`. Subtract the resulting call IV from the put IV for raw skew and multiply by 100 for vol points. No target strike, forward, q or tradable quote is inferred. Analyses requiring those inputs use verified actual expiries or remain unavailable.

Each symbol's inclusive 365-day window is partitioned by `term_method`. A mixed window suppresses both historical ranks with `mixed_term_methods`, preserving the existing daily cross-sectional percentile. Constant maturity requires the configured minimum same-method history and cannot use the old single-expiry configured ranges.

A thrown five-year Treasury lookup error leaves the CDS rate and rate-dependent valuations unavailable. Direct spreads do not require that rate. This changes failure handling only.

## Historical research clock

`research-close-v1` separates the period measured, the public release, local receipt and the time a result was saved. The design follows the distinction between period and evaluation time in [Qlib PIT](https://github.com/microsoft/qlib/blob/main/qlib/data/pit.py) and the release history exposed by [fredapi](https://github.com/mortada/fredapi). Both are design references. Neither is a runtime dependency.

A date D denotes the [project calendar](../backend/app/analytics/market_calendar.py) close in `America/New_York`, capped at now for the current date. The ordinary clock is 16:00 ET and the scheduled short close is 13:00. Daylight saving is applied by zone, including the UTC offset in the response. On closed days the date remains D for age and publication tests. Market observations stop at the last eligible session. Session dates are inclusive except for the delayed option cutoff. These are daily research conventions, with no intraday reconstruction of a bond tape or futures settlement.

| Module and observation | Public availability and retained evidence | As known (`strict`) | Current revisions (`revised`) |
|---|---|---|---|
| Liquidity, economic period or observation date | CSV and other ordinary feeds supply latest values. The optional ledger retains separate revisions, release evidence and receipt. | Only eligible versioned inputs, derived indicators and stress when existing coverage rules allow. No reconstructed trend across earlier knowledge dates. | Eligible versions take precedence. Apply estimated schedules to selected unversioned series and observation-date bounds to the remainder. Later revisions can remain. |
| Options, equity EOD | **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. One stored row per symbol/date, no complete release ledger. | N/A for option prices, volatility, ranks and breadth. | Through the prior equity session strictly before D. Non-demo closes, ATM/put IV, raw skew, IV Rank, skew score, breadth and overview readings use the existing scoring and term rules. |
| Credit, DTCC public file date | The causal `cds-v2` resolver excludes known later dissemination and replays affected tapes after backfill. Neither tape nor Treasury inputs have a complete public vintage. | N/A for spreads and changes. | For newly timestamped tapes retain the latest offset-aware dissemination per issuer and day. Withhold the entire closing aggregate if it includes a known later release. Older files without timestamps retain the bond-session bound. Recompute 1D, 5D and 30D via `cds-change-v2`. |
| Valuation, completed weekly close | SEC versions enter by the filing ledger. After-close, non-session and date-only filings enter next equity session. Only the most recent input bundle, current roster, prices, splits and FX are retained. | Index ratios N/A without a vintage for the full basket. | Existing `point_in_time` weekly series with ex-financials cash flows, five-year P/E ranks and FCF yields. The separate period-end `restated` view stays available on the ordinary valuation page. |
| Positioning, CTA bar or CFTC report date | Daily model rows can be replaced. A CFTC report date describes holdings. No complete version archive or actual release time is supplied by the current report table. | CTA and CFTC N/A. | Non-intraday CTA rows on the equity grid. Futures-only CFTC aggregate and contract ranks require separately verified release timestamps through the cutoff. No inferred Friday or use of today's fund holdings. |

**Local snapshot** stores exactly the selected projection across all five modules, its coverage, signal definitions, configuration, and all scanner cells and evidence available in that projection. The saved time is UTC. Saving historical D today records a reconstruction made today. Only a previously saved snapshot documents what this machine retained then. A later revision, corrected trade, configuration change or newly added constituent may change a fresh query. Current memberships introduce survivorship bias. A local snapshot preserves that limitation.

### Macro release selection

In revised history the same release check applies to any series and observation date with timestamp or vintage evidence. A future or conflicting vintage cannot fall back to the last-write cache. For unversioned observations, `REPLAY_RELEASE_RULES` maps series IDs to calendar days after observation, Eastern hour and minute. The defaults estimate [SOFR and EFFR](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates) the next business morning at 08:00 and 09:00 respectively. For [H.4.1](https://www.federalreserve.gov/releases/h41/about.htm), Wednesday observations of WALCL, WTREGEN and WRESBAL enter Thursday at 16:30, after the usual research close. For [NFCI and ANFCI](https://www.chicagofed.org/research/data/nfci/current-data-aws), Friday observations enter Wednesday at 08:30, moved to Thursday for early-week holidays. Estimates use the project bond calendar, can differ from special announcements and never qualify for strict replay. Inputs without a schedule use the observation date. Series retain their observation dates within the selected research vintage.

Automatic EOD captures freeze the projection actually available after a current delayed options update. Other market jobs can still be pending. Later corrections produce a distinct capture. Frozen charts use only their stored payload. The CTA overlay uses the first eligible close after verified CFTC release while the CFTC panel labels positions by report date.

The ordinary SQLite upsert still keeps the last supplied row per series and observation date. Before deduplication it also appends each distinct version. Identity comprises series, observation date, source, method and revision ID. Without an external ID the normalized payload excluding receipt is hashed. Identical repeat imports preserve the first receipt. This cannot distinguish a return to an identical unversioned payload. Legacy values receive an unknown release and receipt. The old local write timestamp remains only in the current cache.

Strict selection first excludes future observations. For each series and date, choose the latest eligible release by time, then derive indicators using existing formulas. UTC instants require an offset and must be at or before the cutoff. Receipt never substitutes for publication. Late collection of documented public history can improve a new strict query. Simultaneous ambiguous winners, unknown publication, expired intervals and withdrawn values do not supply a numeric input. Components may retain earlier valid dated observations under the existing age rules. Check their dates.

[ALFRED observation intervals](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) give day precision. The `alfred-day-v1` adapter preserves `realtime_start` as the vintage day and revision ID, plus the optional inclusive `realtime_end`. It leaves `published_at` null. A new vintage qualifies from the next US equity session. During the uncertain interval the affected observation is withheld. A later start supersedes an earlier open interval. An incomplete export cannot establish coverage of missing releases. Use full vintage histories. The ordinary CSV cache is unchanged by this import.

### Snapshot differences

`research-difference-v1` joins the union of module, symbol and metric identifiers. For comparable finite values in the same unit, Δ = B − A, without annualizing or dividing by A. Both actual observation dates remain visible. Valid equal readings give zero. Differences of percent levels are percentage points. Missing values, missing method evidence, different modes, sources, units, versions, term or baseline methods, relevant configurations or incompatible membership evidence yield null with a reason. Valuation also requires a matching retained roster fingerprint for the index. Coverage and observation dates can change. The calculation compares dated readings and does not claim a one-session move.

The [scanner](../backend/app/analytics/scanner.py) requires the existing common-session and quality tests. Its archive fixes the selected window. Strict mode has no verifiable joint vintage. Alert delivery, saved radar baselines, calendar entries, watchlists, portfolio marks, contract drill-downs and tools without matching histories are outside replay. Existing undated APIs, observation-date option bookmarks and legacy analytical `as_of_date` semantics remain unchanged.

## cross-chart-v1

[Custom charts](api.md#custom-charts) use the selected range inclusively. Dates denote observations. Calendar events are scheduled dates, personal annotations are labels, and actual release markers require timestamp evidence. A chart does not infer publication from a report date, the day a row was saved, or the passage of a scheduled date.

### Series and clock

| Input | Eligibility and unit |
|---|---|
| Fed net liquidity | Wednesday WALCL, WTREGEN and RRPONTSYD must all be finite on that exact date. Use the existing (WALCL − WTREGEN − 1,000 × RRPONTSYD) / 1,000,000 in USD trillions. This extra chart filter removes observations that depend on a carried component. |
| MOVE | Stored daily index points on the equity grid. |
| Options | Valid non-demo marks through the preceding equity session. Use positive underlying USD marks, positive local ATM or 25Δ put IV × 100 in percent, or stored raw 25Δ put IV minus call IV in volatility points. Volatility series use the latest valid row's tenor method in range. **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are local BSM estimates. |
| Credit | Exact US bond business day, medium or high confidence valid 5Y CDS par spread in bp. No chart carry. |
| Valuation | SPX, NDX or DJI index close in points, P/E multiple or FCF yield in percent from the completed week's last equity session. Use the point-in-time, ex-financials cash-flow namespace. No ETF substitution. |
| Positioning | Non-intraday US_EQ_COMP CTA model on equity sessions in percent. CFTC Tuesday report dates use the existing futures-only leveraged-fund aggregate in USD billions, requiring ES, NQ, RTY and YM together. |

[Historical clock rules](#historical-research-clock) apply. Latest charts use the local cache and label CFTC reports lacking verified releases. Revised replay admits only CFTC reports with verified publication by the cutoff, and may include later revisions of other series. Strict replay uses one eligible macro vintage at the selected cutoff. Earlier points show observations in that vintage, without reconstructing what was known on each earlier day. Other domains lack complete public revision histories and return N/A. Current schedules and personal annotations are unavailable in replay. Actual markers can come from timestamped strict macro releases or verified CFTC releases. Day-only vintage intervals cannot establish an actual release instant.

A frozen replay uses retained readings with matching methods and units and the saved scanner observations. It selects the latest valid option tenor in the chart range from the daily method ledger. An older archive without that ledger can verify the tenor of a scanner point only when the pair was eligible. Absent evidence stays missing, including net liquidity when the archive cannot verify all three component dates. A snapshot may contain only one observation for a metric. A template saves parameters and the clock selection. Reopening a mutable view can give different values after sync, backfill, or a configuration change.

### Transformations and pairing

Let W be the observation window and m the configured `CROSS_ASSET_MIN_PAIRS` (default 10). No warm-up before the chosen start is used. Every missing slot consumes time. The chart leaves gaps, keeps measured zeros, and never interpolates or carries values into statistics.

- Display each series on its own calendar. Raw shows x. Base change is 100 × (x / b − 1) with b the first finite in-range observation of that series. A zero base disables the transformation for the entire range.
- Rolling Z uses (x − mean) / sample standard deviation with denominator n − 1. A deviation at or below `PAIR_STD_EPSILON` gives N/A. Historical percentile is the within-series value 100 × (average rank − 1) / (n − 1) rounded to one decimal. Tied constant histories give 50. These two windows include the current point and require a finite current value, W elapsed slots and n ≥ m finite observations. They leave dashboard cross-sectional scoring and IV Rank unchanged.
- Pair the first two series X and Y independently of the display transform. Two daily series use all common open sessions. For one weekly series, sample the daily series only on the weekly observation date. A holiday or missing close leaves a gap. Two weekly series match ISO weeks, retaining both actual dates and using the later date as the window endpoint. Each side must have its designated date in range. Missing weeks remain in the grid.
- Pair inputs are levels, arithmetic differences x(t) − x(t−1), or decimal simple returns x(t) / x(t−1) − 1. Compute these before filtering missing pairs. Require the immediate previous grid period and, for two daily series, adjacency on each series' own calendar. A zero prior denominator makes the return unavailable. A measured zero difference or return is valid.
- Rolling Pearson r uses the last W grid slots. Lag k uses the full selection and pairs X(t) with Y(t+k) by grid position before excluding missing values. Positive k means X leads Y, negative k means Y leads X. The lag unit is one common session or one weekly slot. The displayed n counts only finite pairs in that window or at that lag. Rolling r requires W elapsed slots. Both correlations require n ≥ m and both centered vector norms above `PEARSON_NORM_EPSILON`. Divide the centered dot product by the product of those norms and round to three decimals. Correlation and lag comparisons are descriptive and cannot establish causation or tradable foresight.

## joint-regime-distance-v1

This descriptive comparison uses one issuer or ETF proxy and one [scanner axis](#rolling-cross-asset-scanner). Credit is eligible 5Y CDS in bp. Equity pressure is 25Δ put IV or ATM IV in percent, raw put skew in volatility points, or negative spot in USD. The ledger retains positive spot. **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed options. IV and Delta are local BSM estimates.

1. Require a valid current scanner cell at a common endpoint T, with no later rejection, stale input or conflicting date. Use the revision and tenor of the selected view. Strict replay has no joint vintage. The effective search starts at the scanner's calendar lookback boundary and ends at T. A saved view uses its stored grid, scan window and minimum. Similarity coverage and minimum disjoint windows are current research settings, returned in the result.
2. Take exactly W joint session slots ending on each endpoint, including the endpoint. W is `SCANNER_WINDOW_SESSIONS` (30 by default). Require an actual pair on that date. Excluded and missing slots stay in the denominator. Use only same-day eligible pairs, never carried prices. IV and skew must match the target tenor method. Each window needs `CROSS_ASSET_MIN_PAIRS` (10) and n / W ≥ `REGIME_MIN_COVERAGE` (0.8). The next-calendar-day research close must be at or before the research cutoff. This is an availability assumption. Revisions may have arrived later.
3. For each feature x on those n pairs, compute z = round((x_end − mean(x)) / s(x), 2) with sample standard deviation using n − 1. Reject either deviation at or below `PAIR_STD_EPSILON`. Use the scanner's existing Z calculation within each separate window. No whole-history fit, imputation, outcome or later price enters a candidate vector. This measures relative pressure, so differently scaled absolute levels may appear similar.
4. Reserve T's entire inclusive window. Candidate windows must end strictly before its start. For each feature j report c_j = (z_j(candidate) − z_j(T))². Distance = √(c_credit + c_pressure). Keep zero distances. Sort by ascending distance, then earlier endpoint. Greedily skip each interval intersecting any previously accepted interval, even at one endpoint. The order is deterministic and need not maximize the number of retained windows.
5. Require at least `REGIME_MIN_WINDOWS` (2) disjoint prior windows before applying the display limit. Otherwise return no neighbours and a diagnostic. `eligible` counts valid prior windows before thinning. `disjoint` counts the selected disjoint windows before the display limit. Shared exposures and time dependence can persist. Check exclusion counts, coverage and term method. Current membership, revised data, a short history and the choice of features all limit inference. There is no prediction or causal estimate.

### Reading an alert alongside its history

[Research projections](api.md#public-research-queries) take the original [equity–credit decision](#equity-credit-z-difference) and its recorded triggers. The 5D widening and Rank rule has two inputs and one joint trigger. An opposite Z trigger remains visible if this branch takes priority. When a validity check blocks classification, a historical Z value may still exist. Inspect both latest dates and the exclusive expiry. The scanner's shorter rolling gap is separate.

Use the same basis and lookback for [historical events](#event-study-v1). Study reconstruction tests each signal on its own date. A later one-sided update can block a current warning. Disjoint similarity windows and the overlap clusters used to estimate event uncertainty answer different questions. Neither changes pricing, historical rank, skew or cross-sectional percentile rules.
