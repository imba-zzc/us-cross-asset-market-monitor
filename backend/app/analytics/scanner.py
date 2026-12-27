"""Exact common sessions only. Keep the scanner separate from alert classification."""

from collections import Counter, deque
from datetime import date
import math
from typing import List, Optional

from ..config import PAIR_STD_EPSILON, PEARSON_NORM_EPSILON, settings
from ..models.metrics import BY_ID, SCAN_METRICS
from .equity_credit import joint_validity
from .market_calendar import (
    is_us_bond_business_day,
    is_us_equity_trading_day,
    previous_us_bond_business_day,
    previous_us_trading_day,
)
from .positioning_engine import deterministic_percentile_rank
from .quality import sessions


def pearson_corr(xs: List[float], ys: List[float], minimum: int) -> Optional[float]:
    if len(xs) != len(ys) or not all(math.isfinite(v) for series in (xs, ys) for v in series):
        return None
    n = len(xs)
    if n < minimum:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    dx = math.sqrt(sum((xs[i] - mx) ** 2 for i in range(n)))
    dy = math.sqrt(sum((ys[i] - my) ** 2 for i in range(n)))
    if dx <= PEARSON_NORM_EPSILON or dy <= PEARSON_NORM_EPSILON:
        return None
    return round(num / (dx * dy), 3)


def latest_zscore(vals: List[float], *, minimum=None) -> Optional[float]:
    if len(vals) < (settings.CROSS_ASSET_MIN_PAIRS if minimum is None else minimum):
        return None
    mean_v = sum(vals) / len(vals)
    std_v = math.sqrt(sum((v - mean_v) ** 2 for v in vals) / (len(vals) - 1))
    if std_v <= PAIR_STD_EPSILON:
        return None
    return round((vals[-1] - mean_v) / std_v, 2)


def paired_gap(sample, *, minimum=None):
    """Two rounded sample Z values on exactly the same observations."""
    left = latest_zscore([p[0] for p in sample], minimum=minimum)
    right = latest_zscore([p[1] for p in sample], minimum=minimum)
    gap = round(left - right, 2) if left is not None and right is not None else None
    return left, right, gap


def common_grid(start, end, observed):
    """Include holes on joint sessions and any observed one-market / closed dates."""
    dates = {d for d in sessions(start, end) if is_us_bond_business_day(date.fromisoformat(d))}
    return sorted(dates | observed)


def _scan(key, grid, observations, term, blocked, detail, latest):
    # Invert the stock axis for pressure comparisons only. Display the actual USD price.
    sign = -1 if key == "spot" else 1
    window = deque(maxlen=settings.SCANNER_WINDOW_SESSIONS)
    minimum = settings.CROSS_ASSET_MIN_PAIRS
    previous = None
    rejected = Counter()
    history, points = [], []
    total = matched = 0
    last = None
    for day in grid:
        obs = observations[day]
        cds = obs["cds"]
        right = obs["right"].get(key)
        reason = obs["reason"]
        if not reason and right is None:
            reason = "missing_" + key
        if not reason and key != "spot" and obs["right"]["term_method"] != term:
            reason = "different_term_method"
        point = dict(
            date=day,
            cds_bps=cds,
            value=right,
            exclusion=reason,
            gap=None,
            correlation=None,
            change_count=None,
            count=None,
            difference_reason=None,
        )
        if detail:
            if key == "spot":
                point["price_source"] = obs["right"].get("price_source")
            points.append(point)
        if obs["common"]:
            total += 1
            window.append(None)
        if reason:
            rejected[reason] += 1
            continue

        matched += 1
        y = sign * right
        change = None
        if previous and previous[0] == obs["prior"]:
            change = (cds - previous[1], y - previous[2])
        else:
            point["difference_reason"] = "calendar_mismatch" if not obs["prior"] else "missing_prior_pair"
        previous = (day, cds, y)
        window[-1] = (cds, y, change)
        if not detail and day != latest:
            last = point
            continue
        sample = [p for p in window if p]
        changes = [p[2] for p in sample if p[2] is not None]
        point.update(count=len(sample), change_count=len(changes))
        if detail:
            point["correlation"] = pearson_corr([c[0] for c in changes], [c[1] for c in changes], minimum)
        left_z, right_z, point["gap"] = paired_gap(sample)
        if point["gap"] is not None:
            history.append(point["gap"])
        last = dict(point, cds_z=left_z, pressure_z=right_z)

    current = last or {}
    gap = current.get("gap")
    reason = blocked
    if not reason and current.get("date") != latest:
        reason = "missing_" + key
    if not reason and gap is None:
        reason = "insufficient_pairs" if current.get("count", 0) < minimum else "zero_variance"
    state = None
    if not reason:
        if abs(gap) >= settings.SCANNER_GAP_Z:
            state = "credit" if gap > 0 else "equity"
        elif current["cds_z"] * current["pressure_z"] > 0:
            state = "both_high" if current["cds_z"] > 0 else "both_low"
        else:
            state = "neutral"
    metric = BY_ID[SCAN_METRICS[key]]
    summary = dict(
        metric_id=metric.id,
        method_version=metric.method_version,
        count=matched,
        sessions=total,
        coverage=matched / total if total else None,
        last_date=current.get("date"),
        current_gap=gap if state else None,
        state=state,
        reason=reason,
    )
    if detail:
        percentile = (
            deterministic_percentile_rank(history, gap)
            if gap is not None and len(history) >= minimum
            else None
        )
        summary.update(
            last=last,
            percentile=percentile,
            percentile_samples=len(history),
            exclusions=dict(rejected),
            points=points,
            term_method=term if key != "spot" else None,
        )
    return summary


def scan_pair(
    pair, evaluation, start, end, options, spreads, rejected_cds, rejected_options, *, detail=False
):
    observed = set(options) | set(spreads) | set(rejected_cds) | set(rejected_options)
    start = start or min(observed, default=None)
    grid = common_grid(start, end, observed) if start else []
    expiry, invalid = joint_validity(evaluation, pair["latest_cds_date"], pair["latest_option_date"])
    blocked = pair["latest_rejection"] or invalid
    latest = pair["latest_option_date"]
    term = options.get(latest, {}).get("term_method")
    observations = {}
    for d in grid:
        day = date.fromisoformat(d)
        closed = (
            "beyond_cutoff"
            if d > end
            else "closed_equity_session"
            if not is_us_equity_trading_day(day)
            else "closed_bond_session"
            if not is_us_bond_business_day(day)
            else None
        )
        reason = closed or rejected_cds.get(d) or rejected_options.get(d)
        if not reason:
            reason = "missing_cds" if d not in spreads else "missing_option" if d not in options else None
        prior = previous_us_trading_day(day)
        observations[d] = dict(
            common=not closed,
            reason=reason,
            cds=spreads.get(d),
            right=options.get(d, {}),
            prior=prior.isoformat() if previous_us_bond_business_day(day) == prior else None,
        )
        if d == latest:
            blocked = blocked or reason
    return dict(
        expires_on=expiry,
        cells={key: _scan(key, grid, observations, term, blocked, detail, latest) for key in SCAN_METRICS},
    )
