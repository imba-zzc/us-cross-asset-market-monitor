from __future__ import annotations
import datetime
import hashlib
import json
import logging
from itertools import groupby
from typing import Dict, List, Optional, Sequence
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .models import MacroLiquidityRecordDB, MacroVersionDB
from ..analytics.market_calendar import US_EASTERN, add_us_business_days, is_us_bond_business_day
from ..config import settings
from ..models.liquidity import LiquidityRawPoint, MacroVintage

logger = logging.getLogger(__name__)


def _utc(stamp):
    return stamp.astimezone(datetime.timezone.utc).isoformat(timespec="microseconds") if stamp else None


def append_versions(db: Session, points: Sequence[LiquidityRawPoint]) -> int:
    """Append every distinct release in the caller's transaction, before last-value deduplication."""
    now = datetime.datetime.now(datetime.timezone.utc)
    rows = []
    for point in points:
        if not point.series_id or not point.obs_date:
            continue
        if not isinstance(point, MacroVintage):
            point = MacroVintage(**point.model_dump())
        row = dict(series_id=point.series_id, observation_date=point.obs_date, value=point.value,
                   source=point.source, method_version=point.method_version,
                   published_at=_utc(point.published_at),
                   vintage_date=point.vintage_date.isoformat() if point.vintage_date else None,
                   vintage_end=point.vintage_end.isoformat() if point.vintage_end else None,
                   meta_json=json.dumps(point.meta, sort_keys=True, ensure_ascii=False) if point.meta else None)
        # Re-fetching an unchanged CSV must never create a new vintage or move first receipt.
        revision = point.revision_id or hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        row.update(revision_id=revision, received_at=_utc(point.received_at or now))
        rows.append(row)
    saved = 0
    if db.get_bind().dialect.name == "sqlite":
        # Executemany stays below the variable limit on older desktop SQLite builds.
        if rows:
            saved = db.connection().execute(sqlite_insert(MacroVersionDB).on_conflict_do_nothing(), rows).rowcount
    else:
        for row in rows:
            key = {k: row[k] for k in ("series_id", "observation_date", "source", "method_version", "revision_id")}
            if not db.query(MacroVersionDB).filter_by(**key).first():
                db.add(MacroVersionDB(**row))
                db.flush()
                saved += 1
    return saved


def known_macro_series(db: Session, cutoff: datetime.datetime):
    """Public information vintage. Local receipt is evidence for snapshots, never a release time."""
    if cutoff.tzinfo is None:
        raise ValueError("timezone_required")
    local = cutoff.astimezone(US_EASTERN)
    day = local.date().isoformat()
    v = MacroVersionDB
    query = db.query(v).filter(
        v.observation_date <= day, v.source.notin_(("", "unknown")), v.method_version != "",
        (v.published_at <= _utc(local)) | ((v.published_at.is_(None)) & (v.vintage_date <= day)),
    ).order_by(v.series_id, v.observation_date)
    grouped = {}
    for (sid, obs), versions in groupby(query.yield_per(1000), lambda row: (row.series_id, row.observation_date)):
        def effective(row):
            if row.published_at:
                return datetime.datetime.fromisoformat(row.published_at)
            # Day precision cannot establish availability before the close on the vintage day.
            d = datetime.date.fromisoformat(row.vintage_date)
            return datetime.datetime.combine(add_us_business_days(d, 1), datetime.time(), US_EASTERN)

        candidates = [(effective(r), r) for r in versions]
        latest = max(stamp for stamp, _ in candidates)
        winners = [r for stamp, r in candidates if stamp == latest]
        if latest > local or len(winners) != 1:
            continue  # no defensible ordering for simultaneous conflicting revisions
        row = winners[0]
        if row.vintage_end and row.vintage_end < day:
            continue
        point = MacroVintage(
            series_id=sid, obs_date=obs, source=row.source, value=row.value,
            meta=json.loads(row.meta_json or "{}"), revision_id=row.revision_id,
            published_at=row.published_at, vintage_date=row.vintage_date, vintage_end=row.vintage_end,
            received_at=row.received_at, method_version=row.method_version,
        )
        grouped.setdefault(sid, []).append(point)
    return grouped


def scheduled_release(sid, observation):
    rule = settings.REPLAY_RELEASE_RULES.get(sid)
    if rule is None:
        return None
    lag, hour, minute = rule
    day = datetime.date.fromisoformat(observation) + datetime.timedelta(days=lag)
    # Chicago Fed moves its weekly release to Thursday for an early-week holiday.
    if sid in ("fred_nfci", "fred_anfci") and any(
        not is_us_bond_business_day(day - datetime.timedelta(days=i)) for i in range(3)
    ):
        day += datetime.timedelta(days=1)
    while not is_us_bond_business_day(day):
        day += datetime.timedelta(days=1)
    return datetime.datetime.combine(day, datetime.time(hour, minute), US_EASTERN)


def historical_macro_series(db, cutoff, series_ids=None, start_date=None, end_date=None):
    """Use actual vintages first. Never fill a withheld release with the latest CSV."""
    day = cutoff.astimezone(US_EASTERN).date().isoformat()
    end = min(day, end_date or day)
    raw = get_liquidity_series_map(db, series_ids, start_date, end)
    v = MacroVersionDB
    evidence = db.query(v.series_id, v.observation_date).filter(
        v.observation_date <= end,
        (v.published_at.isnot(None) | v.vintage_date.isnot(None)),
    )
    if series_ids:
        evidence = evidence.filter(v.series_id.in_(series_ids))
    if start_date:
        evidence = evidence.filter(v.observation_date >= start_date)
    versioned = set(evidence.distinct())
    known = known_macro_series(db, cutoff) if versioned else {}
    result = {}
    for sid in sorted(raw.keys() | known.keys()):
        points = {p.obs_date: p for p in known.get(sid, []) if (sid, p.obs_date) in versioned}
        for point in raw.get(sid, []):
            if (sid, point.obs_date) in versioned:
                continue
            scheduled = scheduled_release(sid, point.obs_date)
            if scheduled is None or scheduled <= cutoff:
                points[point.obs_date] = point
        if points:
            result[sid] = [points[d] for d in sorted(points)]
    return result


def upsert_liquidity_points(db: Session, points: Sequence[LiquidityRawPoint]) -> int:
    """
    Bulk-upserts normalized macro liquidity observations into `macro_liquidity_records`.
    Uses SQLite ON CONFLICT DO UPDATE when bound to SQLite for fast idempotent syncs.
    """
    if not points:
        return 0

    append_versions(db, points)

    # Deduplicate in memory by (series_id, obs_date) keeping latest item
    dedup: Dict[tuple, LiquidityRawPoint] = {}
    for pt in points:
        if not pt.series_id or not pt.obs_date:
            continue
        dedup[(pt.series_id, pt.obs_date)] = pt

    if not dedup:
        return 0

    now = datetime.datetime.now(datetime.timezone.utc)
    rows = [
        {
            "series_id": pt.series_id,
            "obs_date": pt.obs_date,
            "value": float(pt.value) if pt.value is not None else None,
            "meta_json": json.dumps(pt.meta, ensure_ascii=False) if pt.meta else None,
            "source": pt.source,
            "updated_at": now,
        }
        for pt in dedup.values()
    ]

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "sqlite":
        batch_size = 500
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            stmt = sqlite_insert(MacroLiquidityRecordDB).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["series_id", "obs_date"],
                set_={
                    "value": stmt.excluded.value,
                    "meta_json": stmt.excluded.meta_json,
                    "source": stmt.excluded.source,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            db.execute(stmt)
        db.commit()
        return len(rows)

    # Generic SQLAlchemy fallback
    saved = 0
    for r in rows:
        existing = (
            db.query(MacroLiquidityRecordDB)
            .filter(
                MacroLiquidityRecordDB.series_id == r["series_id"],
                MacroLiquidityRecordDB.obs_date == r["obs_date"],
            )
            .first()
        )
        if existing:
            existing.value = r["value"]
            existing.meta_json = r["meta_json"]
            existing.source = r["source"]
            existing.updated_at = r["updated_at"]
        else:
            db.add(MacroLiquidityRecordDB(**r))
        saved += 1
    db.commit()
    return saved


def _row_to_point(row: MacroLiquidityRecordDB) -> LiquidityRawPoint:
    meta: Dict = {}
    if row.meta_json:
        try:
            parsed = json.loads(row.meta_json)
            if isinstance(parsed, dict):
                meta = parsed
            else:
                raise ValueError("invalid_metadata")
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.warning("row_to_point_failed: %s", type(e).__name__)
            meta = {"warnings": ["unreadable_liquidity_metadata"]}
    return LiquidityRawPoint(
        series_id=row.series_id,
        obs_date=row.obs_date,
        value=row.value,
        meta=meta,
        source=row.source,
    )


def get_liquidity_series_map(
    db: Session,
    series_ids: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, List[LiquidityRawPoint]]:
    """Returns date-ascending lists of observations keyed by `series_id`."""
    q = db.query(MacroLiquidityRecordDB)
    if series_ids:
        q = q.filter(MacroLiquidityRecordDB.series_id.in_(list(series_ids)))
    if start_date:
        q = q.filter(MacroLiquidityRecordDB.obs_date >= start_date)
    if end_date:
        q = q.filter(MacroLiquidityRecordDB.obs_date <= end_date)
    q = q.order_by(MacroLiquidityRecordDB.series_id.asc(), MacroLiquidityRecordDB.obs_date.asc())

    grouped: Dict[str, List[LiquidityRawPoint]] = {}
    for row in q.all():
        grouped.setdefault(row.series_id, []).append(_row_to_point(row))
    return grouped


def get_liquidity_latest_updated_at(db: Session) -> Optional[str]:
    val = db.query(func.max(MacroLiquidityRecordDB.updated_at)).scalar()
    if val is None:
        return None
    if isinstance(val, datetime.datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=datetime.timezone.utc)
        return val.isoformat()
    return str(val)


def get_liquidity_latest_obs_date(db: Session) -> Optional[str]:
    return db.query(func.max(MacroLiquidityRecordDB.obs_date)).scalar()


def get_liquidity_series_counts(db: Session) -> Dict[str, int]:
    rows = (
        db.query(MacroLiquidityRecordDB.series_id, func.count(MacroLiquidityRecordDB.id))
        .group_by(MacroLiquidityRecordDB.series_id)
        .all()
    )
    return {str(sid): int(cnt) for sid, cnt in rows}
