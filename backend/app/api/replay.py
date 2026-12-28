"""Local research API. The only write is an explicit server-computed snapshot."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..config import REPLAY_DEFAULT_LOOKBACK
from ..db.models import ResearchSnapshotDB
from ..db.replay import ResearchClock
from ..services.replay_service import compare, freeze, load_snapshot, build_view


def no_cache(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/replay", tags=["Historical research"], dependencies=[Depends(no_cache)]
)
Mode = Literal["strict", "revised"]


def _view(db, day, mode, lookback):
    try:
        clock = ResearchClock.at(day)
    except ValueError:
        raise HTTPException(422, "invalid_research_date") from None
    return build_view(db, clock, mode, lookback)


@router.get("")
def replay(
    as_of_date: date,
    mode: Mode = "strict",
    lookback_days: int = Query(REPLAY_DEFAULT_LOOKBACK, ge=1, le=730),
    db: Session = Depends(get_db),
):
    return _view(db, as_of_date, mode, lookback_days)


@router.post("/snapshots", status_code=201)
def save(
    as_of_date: date,
    mode: Mode = "strict",
    lookback_days: int = Query(REPLAY_DEFAULT_LOOKBACK, ge=1, le=730),
    fingerprint: str | None = None,
    db: Session = Depends(get_db),
):
    data = _view(db, as_of_date, mode, lookback_days)
    if fingerprint is not None and fingerprint != data["fingerprint"]:
        raise HTTPException(409, "preview_changed")
    return freeze(db, data)


@router.get("/snapshots")
def snapshots(db: Session = Depends(get_db)):
    row = ResearchSnapshotDB
    return [
        dict(item._mapping)
        for item in db.query(row.id, row.as_of_date, row.mode, row.saved_at).order_by(
            row.saved_at.desc(), row.id
        )
    ]


@router.get("/snapshots/{snapshot_id}")
def snapshot(snapshot_id: str, db: Session = Depends(get_db)):
    data = load_snapshot(db, snapshot_id)
    if data is None:
        raise HTTPException(404, "snapshot_not_found")
    return data


@router.get("/compare")
def difference(
    a: str,
    b: str,
    mode: Mode = "strict",
    lookback_days: int = Query(REPLAY_DEFAULT_LOOKBACK, ge=1, le=730),
    db: Session = Depends(get_db),
):
    def resolve(ref):
        if len(ref) == 32:
            return snapshot(ref, db)
        try:
            day = date.fromisoformat(ref)
        except ValueError:
            raise HTTPException(422, "expected_date_or_snapshot_id") from None
        return _view(db, day, mode, lookback_days)

    return compare(resolve(a), resolve(b))
