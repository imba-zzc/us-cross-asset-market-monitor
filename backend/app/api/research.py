"""Bounded public research reads. Deliberately separate from snapshot/report creation."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.replay import ResearchClock
from ..models.metrics import BY_ID
from ..services import research_service as research
from .replay import Mode, _view, no_cache, snapshot

router = APIRouter(prefix="/analytics/research", dependencies=[Depends(no_cache)])
Symbol = Annotated[str, Field(pattern=r"^([A-Z0-9][A-Z0-9.\-]{0,9}|CDX_IG|CDX_HY)$")]
Axis = Literal["put_25d_iv_pct", "atm_iv_pct", "raw_skew_vol", "spot"]
Reference = Annotated[str, Field(pattern=r"^([a-f0-9]{32}|[0-9]{4}-[0-9]{2}-[0-9]{2})$")]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lookback_days: int | None = Field(None, ge=1, le=730)
    mode: Mode | None = None
    symbol: Symbol | None = None


class Selection(Request):
    as_of_date: date | None = None
    snapshot_id: str | None = Field(None, pattern=r"^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def identity(self):
        if not (self.as_of_date or self.snapshot_id):
            raise ValueError("missing_research_date")
        return self


class Scan(Selection):
    metric: Axis = "put_25d_iv_pct"
    limit: int = Field(10, ge=1, le=20)


class Signal(Selection):
    symbol: Symbol


class Similar(Signal):
    metric: Axis = "put_25d_iv_pct"
    limit: int = Field(5, ge=1, le=10)


class Provenance(Selection):
    metric_id: str = Field(max_length=64)


class Comparison(Request):
    a: Reference
    b: Reference
    metric_id: str | None = Field(None, max_length=64)
    limit: int = Field(10, ge=1, le=20)


def _resolve(db, q, *, ref=None, pairs=False):
    if ref:
        if len(ref) == 32:
            return snapshot(ref, db)
        try:
            day = date.fromisoformat(ref)
        except ValueError:
            raise HTTPException(422, "invalid_research_date") from None
    elif q.snapshot_id:
        view = snapshot(q.snapshot_id, db)
        if (
            q.as_of_date
            and q.as_of_date.isoformat() != view["as_of_date"]
            or q.mode
            and q.mode != view["mode"]
            or q.lookback_days
            and q.lookback_days != view["config"]["scan_days"]
        ):
            raise HTTPException(422, "source_mismatch")
        return view
    else:
        day = q.as_of_date
    lookback = q.lookback_days or (730 if isinstance(q, Similar) else 180)
    if not pairs:
        return _view(db, day, q.mode or "strict", lookback)
    try:
        clock = ResearchClock.at(day)
    except ValueError:
        raise HTTPException(422, "invalid_research_date") from None
    return research.pair_view(db, clock, q.mode or "revised", lookback)


@router.get("/compare")
def compare(q: Annotated[Comparison, Query()], db: Session = Depends(get_db)):
    if q.metric_id is not None and q.metric_id not in BY_ID:
        raise HTTPException(422, "unknown_metric")
    a = _resolve(db, q, ref=q.a)
    b = a if q.a == q.b else _resolve(db, q, ref=q.b)
    return research.comparison(a, b, q.metric_id, q.symbol, q.limit)


@router.get("/provenance")
def provenance(q: Annotated[Provenance, Query()], db: Session = Depends(get_db)):
    if q.metric_id not in BY_ID:
        raise HTTPException(422, "unknown_metric")
    return research.provenance(_resolve(db, q), q.metric_id, q.symbol)


@router.get("/scan")
def scan(q: Annotated[Scan, Query()], db: Session = Depends(get_db)):
    return research.scan(_resolve(db, q, pairs=True), q.symbol, q.metric, q.limit)


@router.get("/explain")
def explain(q: Annotated[Signal, Query()], db: Session = Depends(get_db)):
    return research.explain(_resolve(db, q, pairs=True), q.symbol)


@router.get("/similar")
def similar(q: Annotated[Similar, Query()], db: Session = Depends(get_db)):
    return research.similar(_resolve(db, q, pairs=True), q.symbol, q.metric, q.limit)
