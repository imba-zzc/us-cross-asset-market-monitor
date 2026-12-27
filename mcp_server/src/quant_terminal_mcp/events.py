"""One-symbol projection of the existing read-only event preview. Never read groups or saved reports."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from . import inputs as i
from .errors import require
from .research import (
    OPTIONS,
    REVISED,
    TIME,
    Count,
    Fingerprint,
    Interpretation,
    ScanConfig,
    ScanReason,
    Stamp,
    Term,
    match,
)
from .schemas import Method, Range, Record, result

Skipped = Literal["entry_after_cutoff", "exit_after_cutoff", "missing_entry", "missing_exit"]
BenchmarkGap = Literal["missing_benchmark_entry", "missing_benchmark_exit"]
Interval = Annotated[list[float], Field(min_length=2, max_length=2)]
Excluded = (
    ScanReason
    | Literal[
        "unmapped_issuer", "invalid_term", "missing_rank", "no_hit", "continuing", "unknown_prior", "cooldown"
    ]
)


class Rule(Record):
    version: Literal["event-study-v1"]
    event: Literal["credit", "options", "joint", "inversion"]
    method: Literal["cds-put-z-diff-v1", "joint-session-gap-v1", "joint-high-high-v1", "term-v1"]
    metric_id: Literal["divergence_z", *i.AXES.values()] | None = None
    minimum: int | None = None
    threshold: float | None = None
    critical: float | None = None
    widening_bps: float | None = None
    rank_below: float | None = None
    window: int | None = None
    credit_expiry: int | None = None
    option_expiry: int | None = None
    stale_days: int | None = None
    change_method: Literal["cds-change-v2"] | None = None
    skew_method: Method | None = None
    skew_min: float | None = None
    iv_min: float | None = None
    iv_method: Literal["iv-range-v1"] | None = None
    term_min: int | None = None
    term_max: int | None = None
    expression: Literal["valid 30D - 90D > 0 vol"] | None = None


class Reference(Record):
    snapshot_id: i.SnapshotId
    saved_at: Stamp
    issuer: i.CreditSymbol
    signal_date: i.Day
    gap: float
    method: Literal["joint-session-gap-v1"]
    config: ScanConfig


class Sampling(Record):
    method: Literal["overlap-cluster-bootstrap-v1"]
    seed: Count
    draws: Count
    min_clusters: Count
    confidence: Literal[0.95]


class Summary(Record):
    horizon: Literal[5, 10, 20, 60]
    events: Count
    samples: Count
    skipped: dict[Skipped, Count]
    diagnostics: dict[BenchmarkGap | Literal["path_gap"], Count]
    mean_pct: float | None
    median_pct: float | None
    down_pct: i.Score | None
    drawdown_samples: Count
    mean_drawdown_pct: float | None
    excess_samples: Count
    mean_excess_pct: float | None
    clusters: Count
    mean_ci95: Interval | None
    ci_reason: Literal["insufficient_clusters"] | None
    excess_clusters: Count
    excess_ci95: Interval | None
    excess_ci_reason: Literal["insufficient_clusters"] | None


class Outcome(Record):
    exit_date: i.Day
    exit_price: float | None
    reason: Skipped | None
    gap_date: i.Day | None
    gross_pct: float | None
    return_pct: float | None
    drawdown_pct: float | None
    benchmark_pct: float | None
    benchmark_entry: float | None
    benchmark_exit: float | None
    excess_pct: float | None
    benchmark_reason: BenchmarkGap | None


class Evidence(Record):
    issuer: i.CreditSymbol | None = None
    window_start: i.Day | None = None
    cds_bps: float | None = None
    axis: float | None = None
    pairs: Count | None = None
    cds_z: float | None = None
    pressure_z: float | None = None
    gap: float | None = None
    triggers: list[Literal["z_credit", "z_options", "critical_abs_z", "cds_5d_and_iv_rank"]] | None = None
    change_bps: float | None = None
    baseline: i.Day | None = None
    iv_rank: i.Score | None = None
    iv_source: Range | None = None
    skew_score: i.Score | None = None
    skew_source: Range | Literal["cross_sectional_percentile"] | None = None
    raw_skew_vol: float | None = None
    atm_iv: float | None = None
    iv_90d: float | None = None
    slope_vol: float | None = None
    term_expiration: i.Day | None = None


class Event(Record):
    symbol: i.Symbol
    signal_date: i.Day
    first_known_at: Stamp
    entry_date: i.Day
    entry_at: Stamp
    term_method: Term
    signal_price: float | None
    entry_price: float | None
    evidence: Evidence
    outcomes: dict[Literal["5", "10", "20", "60"], Outcome]


class Report(Record):
    option_source: Literal[OPTIONS]
    clock_version: Literal["research-close-v1"]
    mode: Literal["revised"]
    cutoff: Stamp
    option_cutoff: i.Day
    price_cutoff: i.Day | None
    availability_basis: Literal["next_calendar_close_with_release_floors"]
    actual_publication_verified: Literal[False]
    fingerprint: Fingerprint
    symbol: i.CreditSymbol
    issuer: i.CreditSymbol | None
    exclusions: dict[Excluded, Count]
    rule: Rule
    source: Reference | None
    returns: Literal["gross", "net"]
    round_trip_pct: float
    events: list[Event]
    sampling: Sampling
    windows: list[Summary]
    interpretation: Interpretation


def _check_event(event, q, data):
    day = event.signal_date
    through = data.price_cutoff
    match(event.symbol == data.symbol and through and q.start <= day <= through)
    match(
        day < event.first_known_at[:10]
        and event.entry_at[:10] == event.entry_date
        and datetime.fromisoformat(event.first_known_at) <= datetime.fromisoformat(data.cutoff)
        and datetime.fromisoformat(event.entry_at) >= datetime.fromisoformat(event.first_known_at)
    )
    evidence = event.evidence
    if q.event in ("credit", "options"):
        match(
            data.issuer
            and evidence.issuer == data.issuer
            and evidence.window_start
            and evidence.window_start <= day
            and (not evidence.baseline or evidence.baseline < day)
        )
        require(evidence.pairs and evidence.cds_bps is not None and evidence.axis is not None)
    if event.entry_date > through:
        match(event.entry_price is None)
    match(set(event.outcomes) == {str(h) for h in q.horizons})
    for out in event.outcomes.values():
        match(event.entry_date < out.exit_date)
        if out.gap_date:
            match(event.entry_date <= out.gap_date <= min(through, out.exit_date))
        if out.exit_date > through:
            match(
                out.exit_price is None
                and out.reason in ("entry_after_cutoff", "missing_entry", "exit_after_cutoff")
            )
        match((event.entry_date > through) == (out.reason == "entry_after_cutoff"))
        if out.reason:
            match(
                all(
                    v is None
                    for v in (
                        out.gross_pct,
                        out.return_pct,
                        out.drawdown_pct,
                        out.benchmark_pct,
                        out.benchmark_entry,
                        out.benchmark_exit,
                        out.excess_pct,
                    )
                )
            )
        else:
            match(
                out.exit_price is not None
                and event.entry_price is not None
                and out.return_pct is not None
                and out.gross_pct is not None
            )
            match((out.excess_pct is None) == bool(out.benchmark_reason) == (out.benchmark_pct is None))


def preview(q: i.EventStudy, r):
    raw = r.body
    params = raw["parameters"]
    match(
        not params.get("watchlist")
        and not params.get("release_floors")
        and params.get("source_snapshot") == q.source_snapshot
    )
    for key, value in q.model_dump(exclude={"limit"}).items():
        match(params[key] == value and type(params[key]) is type(value))
    (symbol,) = raw["symbols"]
    issuer = raw["issuers"][symbol]
    match(q.symbol in (symbol, issuer))
    data = Report.model_validate(
        {
            **raw,
            "symbol": symbol,
            "issuer": issuer,
            "exclusions": raw["exclusions"][symbol],
            "interpretation": Interpretation(
                facts=["signal_date", "entry_price", "exit_price", "samples"],
                model_estimates=["local_iv", "assumed_first_known_at"],
                statistical_inference=["windows", "mean_ci95", "excess_ci95"],
                unknown=["actual_publication_time", "earlier_revisions", "predictive_power"],
            ),
        }
    )
    match(
        data.cutoff[:10] == q.end
        and data.option_cutoff < q.end
        and (not data.price_cutoff or data.price_cutoff <= data.option_cutoff)
    )
    match(data.rule.event == q.event and data.sampling.seed == params["seed"])
    if q.event in ("credit", "options"):
        expected = "divergence_z" if q.basis == "alert" else i.AXES[q.metric]
        match(
            data.rule.metric_id == expected
            and data.rule.method == ("cds-put-z-diff-v1" if q.basis == "alert" else "joint-session-gap-v1")
        )
        require(data.rule.threshold is not None and data.rule.minimum)
    else:
        match(data.rule.method == ("term-v1" if q.event == "inversion" else "joint-high-high-v1"))
    match((data.source.snapshot_id if data.source else None) == q.source_snapshot)
    if data.source:
        match(data.source.signal_date <= data.option_cutoff and data.source.issuer == issuer)
    total = len(data.events)
    for event in data.events:
        _check_event(event, q, data)
    match([w.horizon for w in data.windows] == q.horizons)
    coverage = {}
    for w in data.windows:
        match(w.events == total and w.samples + sum(w.skipped.values()) == total)
        outcomes = [e.outcomes[str(w.horizon)] for e in data.events]
        match(w.samples == sum(o.reason is None for o in outcomes))
        match(w.excess_samples == sum(o.excess_pct is not None for o in outcomes))
        match(w.drawdown_samples == sum(o.drawdown_pct is not None for o in outcomes))
        match((w.samples == 0) == (w.mean_pct is None) == (w.median_pct is None) == (w.down_pct is None))
        match((w.mean_ci95 is None) == bool(w.ci_reason) == (w.clusters < data.sampling.min_clusters))
        match(
            (w.excess_samples == 0) == (w.mean_excess_pct is None)
            and (w.excess_ci95 is None)
            == bool(w.excess_ci_reason)
            == (w.excess_clusters < data.sampling.min_clusters)
        )
        coverage[f"samples_{w.horizon}"] = w.samples
    dates = dict(
        start=q.start,
        research=q.end,
        option_cutoff=data.option_cutoff,
        price_cutoff=data.price_cutoff,
        first_signal=data.events[0].signal_date if total else None,
        last_signal=data.events[-1].signal_date if total else None,
    )
    data.events = list(reversed(data.events[-q.limit :]))
    warnings = [
        REVISED,
        "Hypothetical long underlying returns. Calendar clusters can remain dependent. "
        "Pointwise intervals exclude multiple-testing adjustment. Scheduled dates are not observed prices.",
    ]
    if not total:
        warnings.append("No eligible hits. Check exclusions and coverage before interpreting absence.")
    gaps = any(w.skipped or w.diagnostics or w.ci_reason or w.excess_ci_reason for w in data.windows)
    return result(
        q,
        r,
        data,
        time=TIME,
        dates=dates,
        version=data.rule.version,
        coverage=coverage,
        source=" + DTCC 5Y CDS" if q.event in ("credit", "options") else "",
        units=dict(
            prices="USD",
            returns_drawdown="percent",
            excess="percentage points",
            cost_slippage="bps per side",
            horizon="equity sessions",
            axis=i.METRIC_UNIT[q.metric],
            cds_change="bps",
            gap="difference of z-scores",
            scores="0-100",
            iv="decimal",
            skew_slope="volatility points",
        ),
        warnings=warnings,
        count=len(data.events),
        total=total,
        status="no_data" if not total else "partial" if gaps else "ok",
    )
