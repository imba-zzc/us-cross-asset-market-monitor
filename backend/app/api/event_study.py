"""Preview without writes. Persist only an explicitly accepted, server-recomputed report."""

import csv
from datetime import datetime, timezone
import io
import json
from uuid import uuid4
import zlib

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..analytics.market_calendar import us_eastern_today
from ..config import settings
from ..db.database import get_db
from ..db.models import EventReportDB
from ..models.event_study import StudySpec
from ..models.metrics import OPTION_SOURCE
from ..services.event_study_service import VERSION, study
from ..services.replay_service import _encode
from ..services.workspace_service import list_watchlist_groups
from .replay import no_cache

router = APIRouter(prefix="/analytics/event-study", dependencies=[Depends(no_cache)])


@router.get("/options")
def options(db: Session = Depends(get_db)):
    r = EventReportDB
    saved = db.query(r.id, r.event, r.scope, r.end, r.saved_at).order_by(r.saved_at.desc())
    return dict(
        version=VERSION,
        today=us_eastern_today(),
        tickers=settings.tickers,
        seed=settings.EVENT_BOOTSTRAP_SEED,
        max_days=settings.EVENT_MAX_DAYS,
        option_source=OPTION_SOURCE,
        groups=list_watchlist_groups(db, read_only=True),
        reports=[dict(row._mapping) for row in saved],
    )


@router.post("")
def preview(spec: StudySpec, db: Session = Depends(get_db)):
    try:
        return study(db, spec)
    except ValueError as exc:
        if str(exc) in (
            "watchlist_unavailable",
            "watchlist_empty",
            "invalid_research_date",
            "source_mismatch",
        ):
            raise HTTPException(422, str(exc)) from None
        raise


@router.post("/reports", status_code=201)
def save(spec: StudySpec, fingerprint: str = Query(pattern=r"^[a-f0-9]{64}$"), db: Session = Depends(get_db)):
    data = preview(spec, db)
    if data["fingerprint"] != fingerprint:
        raise HTTPException(409, "preview_changed")
    summary = dict(
        id=uuid4().hex,
        event=spec.event,
        scope=spec.watchlist or spec.symbol,
        end=spec.end.isoformat(),
        saved_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(EventReportDB(**summary, payload=zlib.compress(_encode(data))))
    db.commit()
    return summary


@router.get("/reports/{report_id}")
def report(report_id: str, db: Session = Depends(get_db)):
    row = db.get(EventReportDB, report_id)
    if not row:
        raise HTTPException(404, "report_not_found")
    return dict(json.loads(zlib.decompress(row.payload)), report_id=row.id, saved_at=row.saved_at)


def _cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return value


@router.get("/export")
def export(id: str = Query(pattern=r"^[a-f0-9]{32}$"), db: Session = Depends(get_db)):
    data = report(id, db)
    output = io.StringIO()
    writer = csv.writer(output)
    columns = [
        "symbol",
        "signal_date",
        "first_known_at",
        "entry_at",
        "entry_date",
        "signal_price",
        "entry_price",
        "entry_source",
        "term_method",
        "evidence",
    ]
    outcomes = [
        "exit_date",
        "exit_price",
        "exit_source",
        "reason",
        "gross_pct",
        "return_pct",
        "gap_date",
        "drawdown_pct",
        "benchmark_entry",
        "benchmark_exit",
        "benchmark_pct",
        "excess_pct",
        "benchmark_reason",
    ]
    meta = dict(
        report_id=id,
        version=data["rule"]["version"],
        method=data["rule"]["method"],
        mode=data["mode"],
        availability_basis=data["availability_basis"],
        price_cutoff=data["price_cutoff"],
        source=data["option_source"],
        returns=data["returns"],
        parameters=data["parameters"],
        sampling=data["sampling"],
    )
    writer.writerow([*columns, "horizon", *outcomes, *meta])
    for event in data["events"]:
        for h in data["parameters"]["horizons"]:
            outcome = event["outcomes"][str(h)]
            writer.writerow(
                [
                    *(_cell(event[k]) for k in columns),
                    h,
                    *(_cell(outcome[k]) for k in outcomes),
                    *map(_cell, meta.values()),
                ]
            )
    return Response(
        "\ufeff" + output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="event-study-{id}.csv"',
            "Cache-Control": "no-store",
        },
    )
