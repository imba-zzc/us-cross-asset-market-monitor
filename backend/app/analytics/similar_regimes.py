"""Descriptive neighbours of one scanner cell. No prices after an endpoint enter its features."""

from collections import Counter
from datetime import date, datetime, timedelta
from math import sqrt

from ..config import settings
from .event_signals import close
from .scanner import common_grid, paired_gap

VERSION = "joint-regime-distance-v1"


def assumed_known(day):
    return close(date.fromisoformat(day) + timedelta(days=1)) if day else None


def neighbours(cell, config, metric, cutoff: datetime, limit):
    """Use only the normalized, same-tenor ledger. Never consult an outcome or a return."""
    width, minimum = config["window"], config["minimum"]
    rejected = Counter()
    result = dict(
        method_version=VERSION,
        min_coverage=settings.REGIME_MIN_COVERAGE,
        min_windows=settings.REGIME_MIN_WINDOWS,
        target=None,
        neighbours=[],
        eligible=0,
        disjoint=0,
        exclusions=rejected,
        reason=cell["reason"],
    )
    if cell["reason"]:
        return result
    end = cell["last_date"]
    ledger = {p["date"]: p for p in cell["points"] if p["date"] <= end}
    grid = common_grid(min(ledger, default=end), end, set())
    if not grid or grid[-1] != end or len(grid) < width:
        return dict(result, reason="incomplete_target_window")

    def describe(i):
        day = grid[i]
        known = assumed_known(day)
        if known > cutoff:
            return None, "not_available_yet"
        rows = [ledger.get(key) for key in grid[i + 1 - width : i + 1]]
        if not rows[-1] or rows[-1]["exclusion"]:
            return None, "invalid_endpoint"
        sample = [
            (r["cds_bps"], -r["value"] if metric == "spot" else r["value"])
            for r in rows
            if r and not r["exclusion"]
        ]
        if len(sample) < minimum:
            return None, "insufficient_pairs"
        if len(sample) / width < settings.REGIME_MIN_COVERAGE:
            return None, "low_coverage"
        x, y, gap = paired_gap(sample, minimum=minimum)
        if gap is None:
            return None, "zero_variance"
        return dict(
            start=grid[i + 1 - width],
            end=day,
            assumed_known_at=known.isoformat(),
            samples=len(sample),
            coverage=len(sample) / width,
            cds_bps=sample[-1][0],
            axis=rows[-1]["value"],
            cds_z=x,
            pressure_z=y,
            gap=gap,
        ), None

    target, reason = describe(len(grid) - 1)
    if reason:
        return dict(result, reason=reason)
    if target["gap"] != cell["current_gap"]:
        return dict(result, reason="inconsistent_target")
    result["target"] = target
    ranked = []
    # Reserve the entire target window, including missing slots, before measuring distances.
    for i in range(width - 1, len(grid) - width):
        point, reason = describe(i)
        if reason:
            rejected[reason] += 1
            continue
        contributions = {key: (point[key] - target[key]) ** 2 for key in ("cds_z", "pressure_z")}
        ranked.append(dict(**point, contributions=contributions, distance=sqrt(sum(contributions.values()))))
    result["eligible"] = len(ranked)
    selected = []
    for point in sorted(ranked, key=lambda r: (r["distance"], r["end"])):
        if any(point["start"] <= r["end"] and r["start"] <= point["end"] for r in selected):
            rejected["overlap"] += 1
        else:
            selected.append(point)
    result["disjoint"] = len(selected)
    if len(selected) < settings.REGIME_MIN_WINDOWS:
        return dict(result, reason="insufficient_disjoint_windows")
    return dict(result, neighbours=selected[:limit])
