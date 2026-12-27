"""Decisions over normalized, dated observations. No display carry or provider calls."""
from datetime import date, timedelta

from ..config import settings
from ..models.metrics import BY_ID
from .market_calendar import add_us_business_days, is_us_equity_trading_day
from .quality import finite_or_none, positive


def joint_validity(evaluation: date, cds_day: str | None, option_day: str | None) -> tuple[str | None, str | None]:
    """Return the first excluded day and any reason the latest observations cannot alert."""
    if not cds_day or not option_day:
        return None, "missing_cds" if not cds_day else "missing_option"
    if cds_day != option_day:
        return None, "date_mismatch"
    day = date.fromisoformat(cds_day)
    if not is_us_equity_trading_day(day):
        return None, "closed_equity_session"
    expiry = min(
        day + timedelta(days=settings.CDS_STALE_THRESHOLD_DAYS + 1),
        add_us_business_days(day, settings.OPTIONS_MAX_SESSIONS + 1),
        add_us_business_days(day, settings.CREDIT_MAX_SESSIONS + 1, bond_calendar=True),
    )
    reason = "not_available_yet" if evaluation <= day else "expired" if evaluation >= expiry else None
    return expiry.isoformat(), reason


def divergence_decision(pair: dict, evaluation: date, days: int) -> dict:
    """Retain the original credit-first precedence, including the independent 5D + Rank branch."""
    metric = BY_ID["divergence_z"]
    s = settings
    sample = pair["paired_samples"]["put_25d_iv_pct"]
    z = finite_or_none(pair["divergence_z"])
    rank = finite_or_none(pair.get("iv_rank"))
    change = pair["cds_changes"]["5d"]
    move = change["change_bps"]
    expiry, reason = joint_validity(evaluation, pair["latest_cds_date"], pair["latest_option_date"])
    reason = pair.get("latest_rejection") or reason
    if not reason and (not positive(pair["put_25d_iv_pct"]) or sample["last_date"] != pair["latest_option_date"]):
        reason = "missing_put_iv"

    z_reason = None
    if z is None:
        z_reason = "insufficient_pairs" if sample["count"] < s.CROSS_ASSET_MIN_PAIRS else "zero_variance"
    band = "unavailable" if z is None else "neutral"
    if z is not None and abs(z) >= s.DIVERGENCE_CLASS_Z:
        band = "credit" if z > 0 else "options"
    triggers = []
    severity = None
    direction = "unavailable"
    if not reason:
        if band in ("credit", "options"):
            triggers.append("z_credit" if band == "credit" else "z_options")
        if (move is not None and move >= s.ALERT_CDS_WIDENING_BPS
                and rank is not None and rank < s.DIVERGENCE_IV_RANK_BELOW):
            triggers.append("cds_5d_and_iv_rank")
        direction = "credit" if "cds_5d_and_iv_rank" in triggers else band
        if triggers:
            severity = "warning"
        if z is not None and abs(z) >= s.ALERT_DIVERGENCE_Z:
            triggers.append("critical_abs_z")
            severity = "critical"
        if direction == "unavailable":
            reason = z_reason

    # A lone 5D + Rank trigger must cite the change, even when a small finite Z gap exists.
    primary = "cds_change_5d_bps" if triggers == ["cds_5d_and_iv_rank"] else metric.id
    return dict(
        metric_id=metric.id, unit=metric.unit, method_version=metric.method_version,
        evaluated_on=evaluation.isoformat(), lookback_days=days, sample_count=sample["count"],
        last_pair_date=sample["last_date"], expires_on=expiry, reason=reason, z_reason=z_reason,
        direction=direction, z_band=band, severity=severity, triggers=triggers, primary_metric=primary,
        critical_direction=("credit" if z > 0 else "options") if severity == "critical" else None,
        thresholds=dict(class_abs_z=s.DIVERGENCE_CLASS_Z, critical_abs_z=s.ALERT_DIVERGENCE_Z,
                        min_pairs=s.CROSS_ASSET_MIN_PAIRS, cds_5d_bps=s.ALERT_CDS_WIDENING_BPS,
                        iv_rank_below=s.DIVERGENCE_IV_RANK_BELOW),
        evidence=dict(cds_zscore=pair["cds_zscore"], put_iv_zscore=pair["put_iv_zscore"],
                      divergence_z=z, iv_rank=rank, iv_rank_source=pair.get("iv_rank_source"),
                      cds_change_5d_bps=move, baseline_date=change["baseline_date"],
                      end_date=change["end_date"], actual_days=change["actual_days"], version=change["version"]),
    )


SIGNALS = {"credit": "credit_leading_stress", "options": "options_leading_stress",
           "neutral": "aligned", "unavailable": "unavailable"}


def decision_reference(decision: dict) -> str:
    """Language-neutral evidence for the radar and both brief formats."""
    t, e = decision["thresholds"], decision["evidence"]
    triggers = decision["triggers"]
    parts = [f"{decision['lookback_days']}D", f"n={decision['sample_count']}", decision["last_pair_date"]]
    if "cds_5d_and_iv_rank" in triggers:
        parts.extend([
            f"CDS 5D {e['cds_change_5d_bps']:+g} ≥ {t['cds_5d_bps']:g} bp",
            f"{e['baseline_date']} → {e['end_date']} ({e['actual_days']}d, {e['version']})",
            f"IV Rank {e['iv_rank']:g} < {t['iv_rank_below']:g} ({e['iv_rank_source'] or 'N/A'})",
        ])
    gap = (f"N/A ({decision['z_reason']}, n ≥ {t['min_pairs']})"
           if e["divergence_z"] is None else f"{e['divergence_z']:+.2f}")
    if "z_credit" in triggers:
        gap += f" ≥ {t['class_abs_z']:g}"
    if "z_options" in triggers:
        gap += f" ≤ −{t['class_abs_z']:g}"
    parts.append(f"Z(CDS) − Z(25Δ Put IV) = {gap}")
    if "critical_abs_z" in triggers:
        parts.append(f"|ΔZ| ≥ {t['critical_abs_z']:g}")
    parts.append(f"t < {decision['expires_on']}")
    return " · ".join(parts)
