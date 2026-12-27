"""Validate public replay evidence. No market arithmetic, calendars or signal classification here."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from . import inputs as i
from .analytics import Divergence, Invalid
from .errors import require
from .schemas import Range, Record, result

OPTIONS = "THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Delta estimates"
TAPE = "DTCC SEC/CFTC daily tape"
JOINT = TAPE + " × " + OPTIONS
Unit = Literal[*i.UNITS]
Method = Literal[
    "atm-bsm-v1",
    "basket-v1",
    "benchmark-close-v1",
    "breadth-v1",
    "cds-change-v2",
    "cds-put-z-diff-v1",
    "cds-v2",
    "cftc-v1",
    "cta-v1",
    "eod-mark-v1",
    "fed-net-v1",
    "iv-range-v1",
    "joint-session-gap-v1",
    "liquidity-v1",
    "merton-paired-v1",
    "merton-snapshot-v1",
    "move-v1",
    "pit2",
    "put25-bsm-v1",
    "put25-minus-call25-v1",
    "term-v1",
    "vrp-v1",
]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Count = Annotated[int, Field(ge=0)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Term = Literal["single_expiry", "constant_maturity_total_variance"]
ScanReason = (
    Invalid
    | Literal[
        "missing_put_25d_iv_pct",
        "missing_atm_iv_pct",
        "missing_raw_skew_vol",
        "missing_spot",
        "closed_bond_session",
        "beyond_cutoff",
        "different_term_method",
    ]
)
Missing = (
    ScanReason
    | Literal[
        "missing_or_rejected",
        "missing_observation_date",
        "unit_mismatch",
        "different_method",
        "publication_or_vintage_missing",
        "constituents_prices_fx_not_versioned",
        "tape_and_rate_vintages_missing",
        "quote_release_and_vintage_missing",
        "futures_and_report_vintages_missing",
        "joint_vintages_missing",
        "report_publication_unverified",
        "missing_prior_bond_session",
        "no_baseline_in_window",
        "no_observation",
        "not_in_projection",
        "vintage_unavailable",
        "no_pair",
        "missing_scanner_archive",
        "incomplete_target_window",
        "low_coverage",
        "inconsistent_target",
        "insufficient_disjoint_windows",
    ]
)
TIME = "Eastern research cutoff. Observation, documented publication and UTC archive time are distinct."
REVISED = (
    "Current revisions and membership. Public release history is incomplete. Assumed timing is unverified."
)
STRICT = "Only documented eligible vintages. Missing publication evidence cannot establish absence of stress."
DESCRIPTIVE = "Relative pressure is descriptive. It cannot establish causation or predictive power."


def match(condition):
    require(condition, "SOURCE_MISMATCH")


def _timestamp(value):
    require(datetime.fromisoformat(value).tzinfo is not None)
    return value


Stamp = Annotated[
    str,
    Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,6})?(Z|[+-]\d\d:\d\d)$"),
    AfterValidator(_timestamp),
]


class Clock(Record):
    version: Literal["research-close-v1"]
    as_of_date: i.ResearchDay
    cutoff: Stamp
    option_cutoff: i.Day
    bond_cutoff: i.Day
    lookback_days: i.Lookback
    mode: i.ResearchMode
    snapshot_id: i.SnapshotId | None
    saved_at: Stamp | None
    fingerprint: Fingerprint | None
    option_source: Literal[OPTIONS]
    vintage: Literal["current_revisions", "eligible_releases_only"]


def check_clock(clock, q, ref=None):
    day = clock.as_of_date
    match(clock.cutoff[:10] == day and clock.option_cutoff < day and clock.bond_cutoff <= day)
    match((clock.mode == "strict") == (clock.vintage == "eligible_releases_only"))
    match(bool(clock.saved_at) == bool(clock.snapshot_id))
    if ref:
        if len(ref) == 32:
            match(clock.snapshot_id == ref)
            return
        match(clock.snapshot_id is None and day == ref)
    else:
        match(q.snapshot_id == clock.snapshot_id and (not q.as_of_date or q.as_of_date == day))
    if not clock.snapshot_id or q.mode:
        default = "strict" if isinstance(q, i.Provenance) else "revised"
        match(clock.mode == (q.mode or default))
    if not clock.snapshot_id or q.lookback_days:
        match(clock.lookback_days == (q.lookback_days or (730 if isinstance(q, i.Similar) else 180)))


def limits(clock):
    messages = [STRICT if clock.mode == "strict" else REVISED]
    if clock.snapshot_id:
        messages.append(
            "Frozen replay. Save time does not prove publication or availability on the research date."
        )
    return messages


Source = Literal[
    OPTIONS,
    TAPE,
    JOINT,
    "CFTC futures-only and matched closes",
    "FRED / H.4.1",
    "FRED / NY Fed / OFR and market data",
    "ICE BofA / Yahoo Finance",
    "Model from futures closes",
    "SEC filings and weekly equity closes · ex-financials cash flows",
    "Yahoo Finance · weekly benchmark close",
]


class Definition(Record):
    id: i.MetricId
    unit: Unit
    method_version: Method
    source: Source
    frequency: Literal["daily", "weekly"]
    available_at: Literal[
        "completed equity week",
        "completed week and filings available by the close",
        "daily close",
        "latest available releases",
        "latest eligible CDS and latest delayed option snapshot, dates may differ",
        "prior US equity session",
        "public tape date",
        "published weekly report",
        "same-day eligible print and delayed option close",
        "weekly release with reverse repo data",
    ]


class Reading(Record):
    module: Literal["liquidity", "valuation", "positioning", "options", "credit", "analytics"]
    symbol: i.CreditSymbol | None
    metric_id: i.MetricId
    observation_date: i.Day | None
    baseline_date: i.Day | None
    source: Source
    knowledge: Literal["verified_publication", "day_vintage", "timestamp_unavailable"]
    sample_reason: Literal["count_not_retained"] | None
    known_at: Stamp | None
    vintage_date: i.Day | None
    method_version: Method
    unit: Unit
    value: float | None
    reason: Missing | None
    quality: Literal["available", "stale", "unavailable"]
    kind: Literal["unknown", "fact", "model_estimate", "statistical_inference"]
    samples: Count | None
    coverage: Fraction | None
    term_method: Term | None
    rank_source: Range | None


def check_reading(row, clock, q):
    match(not q.metric_id or q.metric_id == row.metric_id)
    match(not q.symbol or q.symbol == row.symbol)
    match(row.unit == i.METRIC_UNIT[row.metric_id])
    day = row.observation_date
    bound = {
        "options": clock.option_cutoff,
        "credit": clock.bond_cutoff,
        "analytics": min(clock.option_cutoff, clock.bond_cutoff),
    }.get(row.module, clock.as_of_date)
    match(not day or day <= bound)
    match(not row.baseline_date or day and row.baseline_date < day)
    match(not row.known_at or datetime.fromisoformat(row.known_at) <= datetime.fromisoformat(clock.cutoff))
    match((row.known_at is not None) == (row.knowledge == "verified_publication"))
    match((row.samples is None) == bool(row.sample_reason))
    match(not row.vintage_date or row.vintage_date <= clock.as_of_date)
    match(
        (row.value is None) == bool(row.reason) == (row.quality == "unavailable") == (row.kind == "unknown")
    )
    if row.value is not None:
        match(day and (clock.mode == "revised" or row.module == "liquidity"))


class ProvenanceData(Record):
    clock: Clock
    definition: Definition
    reading: Reading | None
    reason: Missing | None


def provenance(q, r):
    data = ProvenanceData.model_validate(r.body)
    clock, definition, row = data.clock, data.definition, data.reading
    check_clock(clock, q)
    match(definition.id == q.metric_id and definition.unit == i.METRIC_UNIT[q.metric_id])
    if row:
        check_reading(row, clock, q)
        match(
            row.source == definition.source
            and row.method_version == definition.method_version
            and row.symbol == q.symbol
            and row.reason == data.reason
        )
    else:
        require(data.reason)
    return result(
        q,
        r,
        data,
        time=TIME,
        dates=dict(research=clock.as_of_date, observation=row.observation_date if row else None),
        source=definition.source,
        option_dependent=OPTIONS in definition.source,
        version=definition.method_version,
        units={q.metric_id: definition.unit},
        coverage=dict(samples=row.samples if row else None, coverage=row.coverage if row else None),
        warnings=limits(clock),
        count=int(row is not None),
        status="no_data" if data.reason else "partial" if row.quality == "stale" else "ok",
    )


class Difference(Record):
    a: Reading | None
    b: Reading | None
    delta: float | None
    delta_unit: Unit | Literal["percentage points"]
    reason: (
        Literal[
            "different_mode",
            "different_method",
            "different_config",
            "missing_method",
            "missing_roster",
            "missing_value",
            "unit_mismatch",
        ]
        | None
    )


class ComparisonData(Record):
    a: Clock
    b: Clock
    version: Literal["research-difference-v1"]
    rows: list[Difference]
    total: Count
    reason: Literal["not_in_projection"] | None


def compare(q, r):
    data = ComparisonData.model_validate(r.body)
    check_clock(data.a, q, q.a)
    check_clock(data.b, q, q.b)
    match(len(data.rows) == min(q.limit, data.total))
    dates = dict(a=data.a.as_of_date, b=data.b.as_of_date)
    units = {}
    sources = set()
    valid = 0
    for n, pair in enumerate(data.rows):
        row = pair.a or pair.b
        require(row)
        for key in ("a", "b"):
            item = getattr(pair, key)
            if item:
                check_reading(item, getattr(data, key), q)
                sources.add(item.source)
                match((item.module, item.symbol, item.metric_id) == (row.module, row.symbol, row.metric_id))
                dates[f"{key}.{n}"] = item.observation_date
        match(pair.delta_unit == ("percentage points" if row.unit == "percent" else row.unit))
        units[row.metric_id] = row.unit
        match((pair.delta is None) == bool(pair.reason))
        if pair.delta is not None:
            match(
                pair.a
                and pair.b
                and pair.a.value is not None
                and pair.b.value is not None
                and pair.a.method_version == pair.b.method_version
                and data.a.mode == data.b.mode
            )
            valid += 1
    return result(
        q,
        r,
        data,
        time=TIME,
        dates=dates,
        version=data.version,
        units=units,
        source=" + ".join(sorted(sources)) or "Public replay readings",
        option_dependent=any(OPTIONS in source for source in sources),
        coverage=dict(comparable=valid, displayed=len(data.rows)),
        count=len(data.rows),
        total=data.total,
        warnings=list(dict.fromkeys(limits(data.a) + limits(data.b))),
        status="ok"
        if valid and valid == len(data.rows)
        else "partial"
        if any(item and item.value is not None for pair in data.rows for item in (pair.a, pair.b))
        else "no_data",
    )


class ScanConfig(Record):
    window: int = Field(ge=2, le=252)
    minimum: int = Field(ge=2)
    threshold: float = Field(gt=0)


class Cell(Record):
    option_symbol: i.Symbol
    cds_symbol: i.CreditSymbol
    mapping: Literal["issuer", "etf_proxy"]
    latest_option_date: i.Day | None
    latest_cds_date: i.Day | None
    assumed_known_at: Stamp | None
    expires_on: i.Day | None
    term_method: Term | None
    metric_id: Literal[*i.AXES.values()]
    method_version: Literal["joint-session-gap-v1"]
    state: Literal["credit", "equity", "both_high", "both_low", "neutral"] | None
    current_gap: float | None
    reason: ScanReason | None
    last_date: i.Day | None
    count: Count
    sessions: Count
    coverage: Fraction | None
    samples: Count
    cds_z: float | None
    pressure_z: float | None
    cds_bps: float | None
    axis: float | None
    correlation: float | None
    change_count: Count | None
    percentile: i.Score | None
    percentile_samples: Count
    exclusions: dict[ScanReason, Count]


class Interpretation(Record):
    facts: list[str]
    model_estimates: list[str]
    statistical_inference: list[str]
    unknown: list[str]


class ScanData(Record):
    clock: Clock
    definition: Definition
    axis: Definition
    credit: Definition
    config: ScanConfig | None
    cells: list[Cell]
    total: Count
    reason: Missing | None
    interpretation: Interpretation


class Rule(Record):
    rule: Literal["z_credit", "z_options", "critical_abs_z", "cds_5d_and_iv_rank"]
    metric_id: Literal["divergence_z", "cds_change_5d_bps", "iv_rank"]
    unit: Unit
    operator: Literal[">=", "<=", "abs>=", "<"]
    actual: float | None
    threshold: float
    triggered: bool | None
    stance: Literal["support", "counter", "not_triggered", "unknown"]
    reason: Invalid | Literal["missing_input"] | None


class Audit(Record):
    replay: Literal["/api/replay", "/api/replay/snapshots/{snapshot_id}"]
    issuer: i.CreditSymbol | None
    option_symbol: i.Symbol | None
    option_date: i.Day | None
    cds_date: i.Day | None
    decision: Literal["cross.pairs[].divergence"] = "cross.pairs[].divergence"
    ledger: Literal["cross.scan_archive[issuer].cells.put_25d_iv_pct.points"] = (
        "cross.scan_archive[issuer].cells.put_25d_iv_pct.points"
    )
    history_tool: Literal["run_event_study"] = "run_event_study"
    basis: Literal["alert"] = "alert"


class Explanation(ScanData):
    decision: Divergence | None
    rules: list[Rule]
    audit: Audit


class Window(Record):
    start: i.Day
    end: i.Day
    assumed_known_at: Stamp
    samples: Count
    coverage: Fraction
    cds_bps: float
    axis: float
    cds_z: float
    pressure_z: float
    gap: float


class Contributions(Record):
    cds_z: float = Field(ge=0)
    pressure_z: float = Field(ge=0)


class Neighbour(Window):
    contributions: Contributions
    distance: float = Field(ge=0)


class Matches(Record):
    method_version: Literal["joint-regime-distance-v1"]
    min_coverage: Fraction
    min_windows: int = Field(ge=2)
    target: Window | None
    neighbours: list[Neighbour]
    eligible: Count
    disjoint: Count
    exclusions: dict[
        Literal[
            "invalid_endpoint",
            "insufficient_pairs",
            "low_coverage",
            "zero_variance",
            "not_available_yet",
            "overlap",
        ],
        Count,
    ]
    reason: Missing | None


class SimilarData(ScanData):
    matches: Matches | None


def _check_explanation(data):
    d = data.decision
    if not d:
        require(not data.cells and not data.rules and data.reason)
        return
    clock, cell = data.clock, data.cells[0]
    match(
        d.evaluated_on == clock.as_of_date
        and d.lookback_days == clock.lookback_days
        and d.reason == data.reason
        and d.evidence.end_date == cell.latest_cds_date
    )
    match((d.sample_count == 0) == (d.last_pair_date is None))
    if d.last_pair_date:
        match(
            cell.latest_option_date
            and cell.latest_cds_date
            and d.last_pair_date <= min(cell.latest_option_date, cell.latest_cds_date)
        )
    if d.evidence.baseline_date:
        match(d.evidence.end_date and d.evidence.baseline_date < d.evidence.end_date)
    if d.severity:
        match(
            not d.reason
            and d.expires_on
            and d.evaluated_on < d.expires_on
            and d.last_pair_date == cell.latest_cds_date == cell.latest_option_date
        )
    require(len(data.rules) == 5)
    for rule in data.rules:
        match(
            rule.unit == i.METRIC_UNIT[rule.metric_id] and rule.actual == getattr(d.evidence, rule.metric_id)
        )
        match((rule.triggered is None) == bool(rule.reason))
        if rule.triggered is not None:
            match(rule.triggered == (rule.rule in d.triggers))


def _check_matches(data, limit):
    m = data.matches
    if not m:
        require(not data.cells and data.reason)
        return
    match(m.reason == data.reason and m.disjoint <= m.eligible)
    if m.reason:
        require(not m.neighbours)
    else:
        require(m.target and m.disjoint >= m.min_windows and len(m.neighbours) == min(m.disjoint, limit))
    if not m.target:
        return
    match(m.target.end == data.cells[0].last_date and m.target.gap == data.cells[0].current_gap)
    checked = []
    for window in [m.target, *m.neighbours]:
        match(
            window.start <= window.end <= m.target.end
            and window.samples >= data.config.minimum
            and window.coverage >= m.min_coverage
            and window.end < window.assumed_known_at[:10]
            and datetime.fromisoformat(window.assumed_known_at) <= datetime.fromisoformat(data.clock.cutoff)
        )
        match(all(window.end < prev.start or window.start > prev.end for prev in checked))
        checked.append(window)


def scanner(q, r):
    model = SimilarData if isinstance(q, i.Similar) else Explanation if isinstance(q, i.Explain) else ScanData
    axis = getattr(q, "metric", "put_25d_iv_pct")
    kinds = Interpretation(
        facts=["latest_option_date", "latest_cds_date", "samples", "coverage", "cds_bps"],
        model_estimates=["axis"] if axis != "spot" else [],
        statistical_inference=["cds_z", "pressure_z", "current_gap", "correlation", "percentile"],
        unknown=["actual_publication_time", "historical_revisions", "predictive_power"],
    )
    if axis == "spot":
        kinds.facts.append("axis")
    if model is SimilarData:
        kinds.statistical_inference.append("matches.distance")
    payload = {**r.body, "interpretation": kinds}
    if model is Explanation:
        cell = Cell.model_validate(payload["cells"][0]) if payload["cells"] else None
        payload["audit"] = Audit(
            replay="/api/replay/snapshots/{snapshot_id}" if q.snapshot_id else "/api/replay",
            issuer=cell.cds_symbol if cell else None,
            option_symbol=cell.option_symbol if cell else None,
            option_date=cell.latest_option_date if cell else None,
            cds_date=cell.latest_cds_date if cell else None,
        )
    data = model.model_validate(payload)
    clock = data.clock
    check_clock(clock, q)
    for definition, key, source in (
        (data.axis, axis, OPTIONS),
        (data.credit, "cds_5y_bps", TAPE),
        (data.definition, i.AXES[axis], JOINT),
    ):
        match(definition.id == key and definition.unit == i.METRIC_UNIT[key] and definition.source == source)
    match(data.definition.method_version == "joint-session-gap-v1")
    if not data.cells:
        require(data.reason)
    match(len(data.cells) == min(q.limit if model is ScanData else 1, data.total))
    dates = dict(research=clock.as_of_date, option_cutoff=clock.option_cutoff, bond_cutoff=clock.bond_cutoff)
    for c in data.cells:
        match(clock.mode == "revised" and data.config and c.metric_id == data.definition.id)
        match(not q.symbol or q.symbol in (c.option_symbol, c.cds_symbol))
        match(not c.latest_option_date or c.latest_option_date <= clock.option_cutoff)
        match(not c.latest_cds_date or c.latest_cds_date <= clock.bond_cutoff)
        match(c.samples <= c.count <= c.sessions and (c.count == 0) == (c.last_date is None))
        if c.last_date:
            match(
                c.latest_option_date
                and c.latest_cds_date
                and c.last_date <= min(c.latest_option_date, c.latest_cds_date)
                and c.assumed_known_at
                and c.last_date < c.assumed_known_at[:10] <= clock.as_of_date
            )
        match((c.current_gap is None) == bool(c.reason) == (c.state is None))
        if c.current_gap is not None:
            match(
                c.last_date
                and c.last_date == c.latest_option_date == c.latest_cds_date
                and c.expires_on
                and clock.as_of_date < c.expires_on
                and c.samples >= data.config.minimum
            )
        dates["pair." + c.cds_symbol] = c.last_date
    version = data.definition.method_version
    warnings = limits(clock) + [DESCRIPTIVE]
    count, total = len(data.cells), data.total
    valid = sum(c.current_gap is not None for c in data.cells)
    coverage = dict(usable_cells=valid)
    units = dict(
        cds_bps="bps",
        axis=data.axis.unit,
        current_gap=data.definition.unit,
        coverage="0-1",
        cds_z="z-score",
        pressure_z="z-score",
        percentile="percent",
        correlation="coefficient",
    )
    status = "ok" if valid and valid == count else "partial" if valid else "no_data"
    if model is Explanation:
        _check_explanation(data)
        version = "cds-put-z-diff-v1"
        d = data.decision
        units.update(divergence_z="difference of z-scores", cds_change_5d_bps="bps", iv_rank="0-100")
        coverage["pairs"] = d.sample_count if d else 0
        status = (
            "no_data" if not d or d.reason else "partial" if any(rule.reason for rule in data.rules) else "ok"
        )
        warnings.append(
            "Rules describe the original alert. The rolling scanner is independent. Widening plus Rank takes precedence."
        )
    if model is SimilarData:
        _check_matches(data, q.limit)
        version = "joint-regime-distance-v1"
        m = data.matches
        count = len(m.neighbours) if m else 0
        total = m.disjoint if m and not m.reason else 0
        coverage.update(eligible=m.eligible if m else 0, disjoint=m.disjoint if m else 0)
        units.update(distance="Euclidean z-score distance", contributions="squared z-score difference")
        status = "ok" if count else "no_data"
        warnings.append(
            "Same pair and tenor where applicable. Disjoint windows may still be dependent. No outcome filtering."
        )
    return result(
        q,
        r,
        data,
        time=TIME,
        dates=dates,
        source=" + DTCC 5Y CDS",
        units=units,
        version=version,
        warnings=warnings,
        coverage=coverage,
        count=count,
        total=total,
        status=status,
    )
