"""Validated local study specification and normalized inputs."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..config import settings


class StudySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    event: Literal["credit", "options", "joint", "inversion"]
    symbol: str | None = Field(None, pattern=r"^[A-Z0-9][A-Z0-9._-]{0,15}$")
    watchlist: str | None = Field(None, min_length=1, max_length=64)
    source_snapshot: str | None = Field(None, pattern=r"^[a-f0-9]{32}$")
    start: date
    end: date
    basis: Literal["scanner", "alert"] = "scanner"
    metric: Literal["put_25d_iv_pct", "atm_iv_pct", "raw_skew_vol", "spot"] = "put_25d_iv_pct"
    lookback_days: int = Field(180, ge=0, le=730)
    occurrence: Literal["first", "persistent"] = "persistent"
    cooldown: int = Field(0, ge=0, le=252)
    benchmark: str = Field("SPY", pattern=r"^[A-Z0-9][A-Z0-9._-]{0,15}$")
    horizons: list[Literal[5, 10, 20, 60]] = Field(
        default_factory=lambda: [5, 10, 20, 60], min_length=1, max_length=4
    )
    cost_bps: float = Field(0, ge=0, le=1000)
    slippage_bps: float = Field(0, ge=0, le=1000)
    train_pct: int = Field(70, ge=10, le=90)
    folds: int = Field(3, ge=2, le=10)
    seed: int = Field(default_factory=lambda: settings.EVENT_BOOTSTRAP_SEED, ge=0, le=4294967295)
    # Optional conservative timing assumptions for a delayed batch. Never infer release from a DB write.
    release_floors: dict[date, AwareDatetime] = Field(default_factory=dict, max_length=500)

    @model_validator(mode="after")
    def check(self):
        if bool(self.symbol) == bool(self.watchlist):
            raise ValueError("choose_one_scope")
        if self.start.year < 1900 or not 0 <= (self.end - self.start).days < settings.EVENT_MAX_DAYS:
            raise ValueError("invalid_range")
        if self.basis == "alert" and self.metric != "put_25d_iv_pct":
            raise ValueError("alert_requires_put_iv")
        if len(set(self.horizons)) != len(self.horizons):
            raise ValueError("duplicate_horizon")
        return self

    @property
    def paired(self):
        return self.event in ("credit", "options")


@dataclass(frozen=True, slots=True)
class StudyMark:
    price: float | None
    valid: bool
    term_method: str
    axis: float | None
    slope: float | None
    skew_score: float | None
    iv_rank: float | None
    skew_source: str | None
    iv_source: str | None
    raw_skew_vol: float | None
    atm_iv: float | None
    price_source: str | None
    iv_90d: float | None
    term_expiration: str | None
