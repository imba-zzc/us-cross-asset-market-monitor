"""Compare one issuer's observed daily spreads. Chart carry never enters this module."""
from __future__ import annotations

from datetime import date, timedelta
from math import isfinite
from typing import Sequence

from ..config import CDS_CHANGE_VERSION, CDS_CHANGE_WINDOWS, CDS_CHANGE_WARMUP
from ..models.cds import CdsChange, CdsComparison, CdsDailyObservation
from .market_calendar import is_us_bond_business_day, previous_us_bond_business_day


def warmup_start(start: str | None) -> str | None:
    return (date.fromisoformat(start) - timedelta(days=CDS_CHANGE_WARMUP)).isoformat() if start else None


def exclusion(row: CdsDailyObservation, version: str = CDS_CHANGE_VERSION) -> str | None:
    if getattr(row, "status", "valid") != "valid":
        return "invalid_status"
    if row.par_spread_bps is None or not isfinite(row.par_spread_bps):
        return "missing_spread"
    confidence = getattr(row, "confidence", "high")
    if version != "credit-v1" and confidence == "low":
        return "low_confidence"
    if version == CDS_CHANGE_VERSION and confidence not in ("medium", "high"):
        return "unknown_confidence"
    return None


def compare_cds(
    observations: Sequence[CdsDailyObservation],
    target_days: int,
    *,
    version: str = CDS_CHANGE_VERSION,
    start: str | None = None,
    end: str | None = None,
) -> CdsComparison:
    """Use the latest eligible endpoint in view. Only v2 can use pre-window baselines."""
    windows = CDS_CHANGE_WINDOWS[version]
    rows = sorted((r for r in observations if not end or r.trade_date <= end),
                  key=lambda r: r.trade_date, reverse=True)
    visible = [r for r in rows if not start or r.trade_date >= start]
    current = next((r for r in visible if not exclusion(r, version)), None)
    result = CdsComparison(version=version, target_days=target_days)
    if current is None:
        result.reason = exclusion(visible[0], version) if visible else "no_observation"
        return result

    result.end_date = current.trade_date
    day = date.fromisoformat(current.trade_date)
    if target_days == 1:
        if not is_us_bond_business_day(day):
            result.reason = "closed_bond_session"
            return result
        lower = upper = (day - previous_us_bond_business_day(day)).days
    else:
        lower, upper = windows[target_days]

    candidates = []
    rejected = None
    for row in rows if version == CDS_CHANGE_VERSION else visible:
        if getattr(row, "symbol", None) != getattr(current, "symbol", None):
            continue
        if row.trade_date >= current.trade_date:
            continue
        age = (day - date.fromisoformat(row.trade_date)).days
        if age > upper:
            break
        if age < lower:
            continue
        if reason := exclusion(row, version):
            rejected = rejected or reason
            continue
        distance = abs(age - target_days) if version == CDS_CHANGE_VERSION else 0
        candidates.append((distance, age, row))

    if not candidates:
        result.reason = rejected or ("missing_prior_bond_session" if target_days == 1 else "no_baseline_in_window")
        return result
    _, age, base = min(candidates, key=lambda item: item[:2])
    result.status = "exact" if age == target_days or target_days == 1 else "within_window"
    result.actual_days = age
    result.baseline_date = base.trade_date
    result.change_bps = round(current.par_spread_bps - base.par_spread_bps, 2)
    return result


def cds_changes(rows: Sequence[CdsDailyObservation], start: str | None = None,
                end: str | None = None) -> dict[str, CdsChange]:
    """Keep prior results when either endpoint or the numeric answer changed."""
    changes = {}
    for days in (1, 5, 30):
        current = compare_cds(rows, days, start=start, end=end)
        legacy = {}
        for version in ("credit-v1", "cross-v1"):
            if days == 1 and version == "cross-v1":
                continue
            old = compare_cds(rows, days, version=version, start=start, end=end)
            if (old.end_date, old.baseline_date, old.change_bps) != (
                current.end_date, current.baseline_date, current.change_bps
            ):
                legacy[version] = old
        changes[f"{days}d"] = CdsChange(**current.model_dump(), legacy=legacy)
    return changes


def comparison_label(change: CdsComparison) -> str:
    if change.change_bps is None:
        return f"N/A ({change.reason})"
    return f"{change.baseline_date} → {change.end_date} ({change.actual_days}d, {change.version})"
