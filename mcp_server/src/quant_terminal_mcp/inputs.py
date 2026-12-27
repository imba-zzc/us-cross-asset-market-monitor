"""All externally accepted research parameters. No connection options live here."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_serializer,
    model_validator,
)


def _date(value: str) -> str:
    date.fromisoformat(value)
    return value


def _normalize(value):
    if not isinstance(value, str) or not value.isascii() or not value.isprintable():
        raise ValueError("Invalid code")
    return value.strip().upper()


def _single(value):
    if value == "ALL":
        raise ValueError("Expected one symbol")
    return value


def _distinct(values):
    return list(dict.fromkeys(values))


Day = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_date)]
Scope = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9.\-]{0,9}$"), BeforeValidator(_normalize)]
Symbol = Annotated[Scope, AfterValidator(_single)]
CreditSymbol = Annotated[Symbol | Literal["CDX_IG", "CDX_HY"], BeforeValidator(_normalize)]
Symbols = Annotated[list[Symbol], Field(min_length=1, max_length=8), AfterValidator(_distinct)]
Score = Annotated[float, Field(ge=0, le=100)]
Bound = Annotated[float, Field(ge=-100, le=100)]
Lookback = Annotated[int, Field(ge=1, le=730)]
Horizon = Annotated[int, Field(ge=1, le=60)]
Sector = Literal[
    "mag7", "ai_semis", "broad_etf", "cloud_tech", "crypto_fintech", "space_defense", "value_health", "other"
]
Mode = Literal["observed", "demo"]
Index = Literal["NDX", "SPX", "DJI"]
Basis = Literal["ex_financials", "all"]
Vintage = Literal["point_in_time", "restated"]
Report = Literal["futures_only", "combined"]
Contract = Literal[
    "ES",
    "NQ",
    "RTY",
    "YM",
    "VX",
    "ZN",
    "ZT",
    "ZF",
    "ZB",
    "UB",
    "SR3",
    "GC",
    "SI",
    "CL",
    "HG",
    "NG",
    "DXY",
    "6E",
    "6J",
    "6B",
    "6A",
    "6C",
    "6S",
    "BTC",
]
Template = Literal[
    "put_spread", "put_backspread", "risk_reversal", "short_strangle", "iron_condor", "calendar_spread"
]
FILTERS = ("iv_rank", "skew_score", "vrp", "term_slope")


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True)

    @model_serializer(mode="wrap")
    def active_parameters(self, handler):
        # A client can submit the echoed request again without inactive branch fields.
        return {k: v for k, v in handler(self).items() if v is not None}


class Health(Input):
    symbols: Symbols | None = None


class Snapshot(Input):
    valuation_date: Day | None = None
    data_mode: Mode = "observed"


class Ticker(Snapshot):
    symbol: Symbol
    include_evidence: bool = False


class Ranges(Input):
    min_iv_rank: Score | None = None
    max_iv_rank: Score | None = None
    min_skew_score: Score | None = None
    max_skew_score: Score | None = None
    min_vrp: float | None = None
    max_vrp: float | None = None
    min_term_slope: float | None = None
    max_term_slope: float | None = None

    @model_validator(mode="after")
    def ordered(self) -> Self:
        for metric in FILTERS:
            low, high = getattr(self, "min_" + metric), getattr(self, "max_" + metric)
            if low is not None and high is not None and low > high:
                raise ValueError("Reversed interval")
        return self


class Screen(Snapshot, Ranges):
    symbols: (
        Annotated[list[Symbol], Field(min_length=1, max_length=100), AfterValidator(_distinct)] | None
    ) = None
    sector: Sector | None = None
    sort_by: Literal[
        "atm_iv",
        "iv_rank",
        "raw_put_skew",
        "raw_put_skew_vol_points",
        "skew_score",
        "vrp_vol_points",
        "term_slope_30_90",
    ] = "iv_rank"
    order: Literal["asc", "desc"] = "desc"
    limit: int = Field(10, ge=1, le=50)


class Compare(Input):
    symbols: Annotated[list[Symbol], Field(min_length=2, max_length=8), AfterValidator(_distinct)]
    lookback_days: Lookback = 180

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(self.symbols) < 2:
            raise ValueError("Two distinct symbols required")
        return self


class Macro(Input):
    as_of_date: Day | None = None
    lookback_days: Lookback = 365


class Cross(Macro):
    symbol: CreditSymbol | None = None
    lookback_days: Lookback = 180


class Backtest(Macro, Ranges):
    symbol: Scope
    study: Literal["custom", "regime"] = "custom"
    liquidity_filter: Literal["all", "loose_normal", "caution_stress"] = "all"
    cooldown_days: int = Field(
        5, ge=0, le=60, description="Trading sessions. Defaults to 5 custom, 0 regime."
    )
    min_vrp: Bound | None = None
    max_vrp: Bound | None = None
    min_term_slope: Bound | None = None
    max_term_slope: Bound | None = None
    horizon: Horizon | None = Field(None, description="Custom only. Default 10 sessions.")
    direction: Literal["long", "short"] | None = Field(None, description="Custom only. Default long.")
    horizons: list[Horizon] | None = Field(
        None, min_length=1, max_length=5, description="Regime only. Default [5,10,20]."
    )
    transitions_only: bool | None = Field(None, description="Regime only. Default false.")

    @model_validator(mode="after")
    def branch(self) -> Self:
        fields = self.model_fields_set
        if self.study == "custom":
            if fields & {"horizons", "transitions_only"}:
                raise ValueError("Unexpected regime parameter")
            if self.horizon is None:
                self.horizon = 10
            if self.direction is None:
                self.direction = "long"
        else:
            if fields & (set(Ranges.model_fields) | {"direction", "horizon"}):
                raise ValueError("Unexpected custom parameter")
            if "cooldown_days" not in fields:
                self.cooldown_days = 0
            if self.horizons is None:
                self.horizons = [5, 10, 20]
            if len(set(self.horizons)) != len(self.horizons):
                raise ValueError("Repeated horizon")
            if self.transitions_only is None:
                self.transitions_only = False
        return self


class Valuation(Input):
    index_id: Index
    years: int = Field(5, ge=1, le=10)
    basis: Basis = "ex_financials"
    mode: Vintage = "point_in_time"


class Position(Input):
    symbols: Annotated[
        list[Annotated[Contract, BeforeValidator(_normalize)]],
        Field(min_length=1, max_length=8),
        AfterValidator(_distinct),
    ] = ["ES", "NQ", "RTY", "YM"]
    report_mode: Report = "futures_only"
    lookback_days: int = Field(730, ge=1, le=3650)


class Strategy(Snapshot):
    symbol: Symbol
    days_elapsed: int = Field(0, ge=0, le=180)
    template_id: Template = "put_spread"


# Wire units are checked against the backend's public catalog in the offline contract suite.
AXES = {
    "put_25d_iv_pct": "scan_cds_put_z", "atm_iv_pct": "scan_cds_atm_z",
    "raw_skew_vol": "scan_cds_skew_z", "spot": "scan_cds_inverse_spot_z",
}
UNITS = {
    "0-100": ("liquidity_stress", "iv_rank"),
    "USD": ("spot",),
    "USD billions": ("cftc_net_notional_b",),
    "USD trillions": ("fed_net_liquidity_t",),
    "bps": ("cdx_ig_bps", "cdx_hy_bps", "big_tech_cds_median_bps", "cds_5y_bps",
            "cds_change_1d_bps", "cds_change_5d_bps", "cds_change_30d_bps",
            "merton_residual_bps", "credit_merton_residual_bps"),
    "difference of z-scores": (*AXES.values(), "divergence_z"),
    "index points": ("move_index", "spx_index_price", "ndx_index_price", "dji_index_price"),
    "multiple": ("spx_pe", "ndx_pe", "dji_pe"),
    "percent": ("spy_atm_iv_pct", "qqq_atm_iv_pct", "implied_correlation_pct", "cta_position_pct",
                "high_skew_pct", "high_iv_pct", "spx_pe_percentile", "spx_fcf_yield_pct",
                "ndx_pe_percentile", "ndx_fcf_yield_pct", "dji_pe_percentile", "dji_fcf_yield_pct",
                "cftc_percentile_3y", "put_25d_iv_pct", "atm_iv_pct"),
    "volatility points": ("spy_vrp_vol", "qqq_vrp_vol", "spy_term_slope_30_90", "qqq_term_slope_30_90",
                          "dispersion_vol_points", "raw_skew_vol"),
}
METRIC_UNIT = {key: unit for unit, keys in UNITS.items() for key in keys}
MetricId = Literal[*METRIC_UNIT]
Axis = Literal[*AXES]
SnapshotId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
ResearchMode = Literal["strict", "revised"]


def _research_day(value):
    if not date(1900, 1, 1) <= date.fromisoformat(value) <= datetime.now(UTC).date():
        raise ValueError("Invalid research day")
    return value


ResearchDay = Annotated[Day, AfterValidator(_research_day)]


class Research(Input):
    """Closed read-only research routes."""


class Comparison(Research):
    a: ResearchDay | SnapshotId
    b: ResearchDay | SnapshotId
    mode: ResearchMode = "strict"
    lookback_days: Lookback = 180
    metric_id: MetricId | None = None
    symbol: CreditSymbol | None = None
    limit: int = Field(10, ge=1, le=20)


class Selection(Research):
    as_of_date: ResearchDay | None = None
    snapshot_id: SnapshotId | None = None
    mode: ResearchMode | None = None
    lookback_days: Lookback | None = None

    @model_validator(mode="after")
    def selection(self):
        if not (self.as_of_date or self.snapshot_id):
            raise ValueError("Provide an Eastern date or saved ID")
        return self


class Provenance(Selection):
    metric_id: MetricId
    symbol: CreditSymbol | None = None


class Scan(Selection):
    symbol: CreditSymbol | None = None
    metric: Axis = "put_25d_iv_pct"
    limit: int = Field(10, ge=1, le=20)


class Explain(Selection):
    symbol: CreditSymbol


class Similar(Explain):
    metric: Axis = "put_25d_iv_pct"
    limit: int = Field(5, ge=1, le=10)


def _event_horizon(value):
    if type(value) is not int:
        raise ValueError("Expected integer sessions")
    return value


EventHorizon = Annotated[Literal[5, 10, 20, 60], BeforeValidator(_event_horizon)]


class EventStudy(Research):
    symbol: CreditSymbol
    start: ResearchDay
    end: ResearchDay
    event: Literal["credit", "options", "joint", "inversion"]
    basis: Literal["scanner", "alert"] = "scanner"
    metric: Axis = "put_25d_iv_pct"
    source_snapshot: SnapshotId | None = None
    lookback_days: Lookback = 180
    occurrence: Literal["first", "persistent"] = "persistent"
    cooldown: int = Field(0, ge=0, le=252)
    benchmark: Symbol = "SPY"
    horizons: list[EventHorizon] = Field(default_factory=lambda: [5, 10, 20, 60], min_length=1, max_length=4)
    cost_bps: float = Field(0.0, ge=0, le=1000)
    slippage_bps: float = Field(0.0, ge=0, le=1000)
    seed: int | None = Field(None, ge=0, le=4294967295)
    limit: int = Field(5, ge=1, le=8, description="Newest events displayed. All hits enter the summary.")

    @model_validator(mode="after")
    def check_study(self):
        days = (date.fromisoformat(self.end) - date.fromisoformat(self.start)).days
        if not 0 <= days < 3653 or len(set(self.horizons)) != len(self.horizons):
            raise ValueError("Invalid range or duplicate horizons")
        if self.event in ("joint", "inversion") and (self.basis != "scanner" or self.source_snapshot
                                                     or self.lookback_days != 180
                                                     or self.metric != "put_25d_iv_pct" or "_" in self.symbol):
            raise ValueError("Unexpected paired parameter")
        if self.basis == "alert" and (self.metric != "put_25d_iv_pct" or self.source_snapshot):
            raise ValueError("Expected a put alert without a scanner reference")
        return self
