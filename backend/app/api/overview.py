from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..services.overview_service import get_command_center, save_radar

router = APIRouter(tags=["Overview"])


@router.get("/overview/command-center")
def command_center(
    lookback_days: int = Query(180, ge=1, le=730, description="Equity–credit divergence history"),
    pillar: Optional[Literal["liquidity", "options", "credit", "valuation", "positioning"]] = None,
    severity: Optional[Literal["critical", "warning", "info"]] = None,
    change: Optional[Literal["new", "ongoing", "resolved", "insufficient_data"]] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(18, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return get_command_center(db, lookback_days=lookback_days, pillar=pillar, severity=severity, limit=limit,
                              change=change, offset=offset)


@router.post("/overview/evaluations")
def save_evaluations(lookback_days: int = Query(180, ge=1, le=730), db: Session = Depends(get_db)):
    return save_radar(db, lookback_days)


@router.get("/overview/setup")
def setup_guide():
    """Public planning inputs only. No provider probes, raw errors, account details or job starts."""
    from ..analytics.positioning_engine import CTA_MIN_WARMUP_BARS
    from ..config import settings
    from ..providers.factory import get_market_data_provider
    from ..services.cds_service import cds_service
    from ..services.liquidity_service import liquidity_service
    from ..services.positioning_service import positioning_service
    from ..services.refresh_service import refresh_service
    from ..services.valuation_service import valuation_service

    jobs = dict(
        options=refresh_service.get_status(),
        credit=cds_service.get_refresh_status(),
        liquidity=liquidity_service.get_refresh_status(),
        valuation=valuation_service.get_refresh_status(),
        positioning=positioning_service.get_refresh_status(),
    )
    states = ("idle", "running", "completed", "error")
    return {
        "options": "mock" if settings.DATA_PROVIDER.lower() == "mock"
        else "configured" if get_market_data_provider().is_configured() else "unconfigured",
        "sec_default_contact": not settings.VALUATION_SEC_USER_AGENT.strip()
        or settings.VALUATION_SEC_USER_AGENT == type(settings).model_fields["VALUATION_SEC_USER_AGENT"].default,
        "history": dict(
            option_rank_samples=settings.MIN_HISTORY_FOR_ROLLING_52W,
            breadth_prior=settings.BREADTH_MIN_HISTORY,
            scan_sessions=settings.SCANNER_WINDOW_SESSIONS,
            scan_pairs=settings.CROSS_ASSET_MIN_PAIRS,
            liquidity_days=settings.LIQUIDITY_DEFAULT_LOOKBACK_DAYS,
            valuation_weeks=settings.PILLAR_VALUATION_MIN_WEEKS,
            positioning_years=settings.POSITIONING_HISTORY_YEARS,
            cta_warmup=CTA_MIN_WARMUP_BARS,
        ),
        "jobs": {key: job["status"] if job.get("status") in states else None
                 for key, job in jobs.items()},
    }
