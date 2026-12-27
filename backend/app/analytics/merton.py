"""Two existing 5Y structural benchmarks, sharing pricing and a dated calibration audit."""
from datetime import date
from statistics import median

from ..config import settings
from ..models.cds import MertonAudit
from ..models.metrics import BY_ID
from .cds_pricing import calibrate_merton_leverage, merton_fair_cds_bps
from .equity_credit import joint_validity
from .quality import finite_or_none, positive


def estimate(*, paired: bool, evaluation: date, start: str | None, end: str | None,
             rows: list, option=None) -> MertonAudit:
    """Paired rows are exact chart points. Credit rows are eligible CDS prints only."""
    metric = BY_ID["merton_residual_bps" if paired else "credit_merton_residual_bps"]
    last = rows[-1] if rows else None
    spots = []
    if paired:
        spreads = [p["cds_bps"] for p in rows]
        first = rows[0]["date"] if rows else None
        day = option_day = last["date"] if last else None
        atm = last["atm_iv_pct"] / 100 if last else None
        ref_iv = median(p["atm_iv_pct"] for p in rows) / 100 if rows else None
        ref_source = "paired_atm_median"
        spots = [p["spot"] for p in rows if positive(p["spot"])]
        spot = last["spot"] if last and positive(last["spot"]) else None
        rate, rate_source = settings.CDS_FALLBACK_RISK_FREE_RATE, "configured_flat"
        recovery = settings.CDS_RECOVERY_RATE
    else:
        spreads = [r.par_spread_bps for r in rows]
        first = rows[0].trade_date if rows else None
        day = last.trade_date if last else None
        option_day = option.valuation_date if option else None
        atm = option.atm_iv if option and positive(option.atm_iv) else None
        if option and positive(option.iv_52w_low) and positive(option.iv_52w_high):
            ref_iv = (option.iv_52w_low + option.iv_52w_high) / 2
            ref_source = "range_midpoint"
        else:
            ref_iv, ref_source = atm, "snapshot_atm"
        spot = None
        rate = finite_or_none(last.risk_free_rate) if last else None
        rate_source = last.rate_source if last else None
        recovery = last.recovery_rate if last and last.recovery_rate is not None else settings.CDS_RECOVERY_RATE

    target = median(spreads) if spreads else None
    ref_spot = median(spots) if spots else None
    leverage = effective = fair = residual = reason = None
    if not rows:
        reason = "no_paired_atm" if paired else "missing_cds"
    elif atm is None:
        reason = "missing_atm_iv"
    elif rate is None:
        reason = "missing_rate"
    else:
        leverage = calibrate_merton_leverage(target, ref_iv, risk_free_rate=rate, recovery=recovery)
        if leverage is not None:
            effective = min(0.97, max(0.02, leverage * ref_spot / spot)) if spot else leverage
            fair = merton_fair_cds_bps(atm, effective, risk_free_rate=rate, recovery=recovery)
        if fair is not None:
            residual = round(spreads[-1] - fair, 2)
        else:
            reason = "calibration_failed" if leverage is None else "pricing_failed"
    color = "unavailable" if residual is None else "neutral"
    if residual is not None and abs(residual) > settings.MERTON_COLOR_BPS:
        color = "wide" if residual > 0 else "tight"
    expiry, invalid = joint_validity(evaluation, day, option_day)
    return MertonAudit(
        metric_id=metric.id, method_version=metric.method_version,
        window_start=start, window_end=end, sample_count=len(rows), sample_start=first, sample_end=day,
        option_date=option_day, reference_cds_bps=target, actual_cds_bps=spreads[-1] if spreads else None,
        reference_iv=ref_iv, reference_iv_source=ref_source, atm_iv=atm,
        range_source=option.range_source if option and ref_source == "range_midpoint" else None,
        reference_spot=ref_spot, spot=spot, calibrated_leverage=leverage, effective_leverage=effective,
        risk_free_rate=rate, rate_source=rate_source, recovery_rate=recovery,
        fair_cds_bps=fair, residual_bps=residual, reason=reason, color_band=color,
        color_threshold_bps=settings.MERTON_COLOR_BPS, expires_on=expiry, alert_blocked_by=reason or invalid,
    )
