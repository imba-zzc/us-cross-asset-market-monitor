"""Event-time paths, hypothetical long returns and calendar-block inference."""

from collections import Counter, defaultdict
from datetime import date
import statistics

import numpy as np

from ..config import settings
from .backtest import _max_drawdown
from .market_calendar import add_us_business_days


def _mean(values):
    return statistics.fmean(values) if values else None


def _price(marks, key):
    item = marks.get(key)
    return item.price if item else None


def _outcome(event, h, days, index, marks, benchmark, drag):
    start = event["entry_date"]
    entry = _price(marks, start)
    i = index.get(start)
    end = days[i + h] if i is not None and i + h < len(days) else None
    exit_price = _price(marks, end)
    reason = None
    if i is None:
        reason = "entry_after_cutoff"
    elif entry is None:
        reason = "missing_entry"
    elif end is None:
        reason = "exit_after_cutoff"
    elif exit_price is None:
        reason = "missing_exit"
    # A scheduled date is useful for purging even if there is no close yet.
    scheduled = end or add_us_business_days(date.fromisoformat(start), h).isoformat()
    result = dict(
        exit_date=scheduled,
        exit_price=exit_price,
        exit_source=marks[end].price_source if end in marks else None,
        reason=reason,
        gap_date=None,
        gross_pct=None,
        return_pct=None,
        drawdown_pct=None,
        benchmark_pct=None,
        benchmark_entry=None,
        benchmark_exit=None,
        excess_pct=None,
        benchmark_reason=None,
    )
    if reason:
        return result
    gross = 100 * (exit_price / entry - 1)
    result.update(gross_pct=gross, return_pct=gross - drag)
    b0, b1 = _price(benchmark, start), _price(benchmark, end)
    result.update(benchmark_entry=b0, benchmark_exit=b1)
    if b0 is not None and b1 is not None:
        relative = 100 * (b1 / b0 - 1)
        result.update(benchmark_pct=relative, excess_pct=gross - drag - relative)
    else:
        result["benchmark_reason"] = "missing_benchmark_entry" if b0 is None else "missing_benchmark_exit"
    path = []
    for key in days[i : i + h + 1]:
        value = _price(marks, key)
        if value is None:
            result["gap_date"] = key
            break
        path.append(value)
    else:
        result["drawdown_pct"] = _max_drawdown(path)
    return result


def _event_path(offsets, event, days, index, marks, radius):
    base = event["signal_price"]
    if base is None:
        return
    origin = index[event["signal_date"]]
    offsets[0].append(0.0)
    for sign in (-1, 1):
        for n in range(1, radius + 1):
            j = origin + sign * n
            if not 0 <= j < len(days):
                break
            price = _price(marks, days[j])
            if price is None:
                break
            offsets[sign * n].append(100 * (price / base - 1))


def _cluster_interval(rows, seed):
    """Connected inclusive holding intervals. Draw whole clusters, retain event weights."""
    groups = []
    last_end = None
    for start, end, value in sorted(rows):
        if last_end is None or start > last_end:
            groups.append([])
        groups[-1].append(value)
        last_end = max(end, last_end or end)
    count = len(groups)
    if count < settings.EVENT_MIN_CLUSTERS:
        return count, None
    sums = np.array([sum(g) for g in groups])
    sizes = np.array([len(g) for g in groups])
    rng = np.random.default_rng(seed)
    estimates = []
    remaining = settings.EVENT_BOOTSTRAP_DRAWS
    while remaining:
        batch = min(remaining, 128)
        draws = rng.integers(0, count, size=(batch, count))
        estimates.extend(sums[draws].sum(axis=1) / sizes[draws].sum(axis=1))
        remaining -= batch
    return count, np.quantile(estimates, [0.025, 0.975]).tolist()


def _summary(events, h, seed, boundary=None):
    returns, excess, drawdowns = [], [], []
    skipped, diagnostics = Counter(), Counter()
    for event in events:
        outcome = event["outcomes"][str(h)]
        start, end = event["entry_date"], outcome["exit_date"]
        if boundary and end > boundary:
            skipped["cross_boundary"] += 1
        elif outcome["reason"]:
            skipped[outcome["reason"]] += 1
        else:
            returns.append((start, end, outcome["return_pct"]))
            if outcome["benchmark_reason"]:
                diagnostics[outcome["benchmark_reason"]] += 1
            else:
                excess.append((start, end, outcome["excess_pct"]))
            if outcome["gap_date"]:
                diagnostics["path_gap"] += 1
            else:
                drawdowns.append(outcome["drawdown_pct"])
    values = [r[2] for r in returns]
    clusters, ci = _cluster_interval(returns, seed)
    relative_clusters, relative_ci = _cluster_interval(excess, seed)
    return dict(
        horizon=h,
        events=len(events),
        samples=len(values),
        skipped=dict(skipped),
        diagnostics=dict(diagnostics),
        mean_pct=_mean(values),
        median_pct=statistics.median(values) if values else None,
        down_pct=100 * sum(v < 0 for v in values) / len(values) if values else None,
        drawdown_samples=len(drawdowns),
        mean_drawdown_pct=_mean(drawdowns),
        excess_samples=len(excess),
        mean_excess_pct=_mean([v[2] for v in excess]),
        clusters=clusters,
        mean_ci95=ci,
        ci_reason="insufficient_clusters" if ci is None else None,
        excess_clusters=relative_clusters,
        excess_ci95=relative_ci,
        excess_ci_reason="insufficient_clusters" if relative_ci is None else None,
    )


def _validation(spec, events, days):
    """Fixed rules, no fitting. Partition by session before checking outcome quality."""
    grid = [day for day in days if day >= spec.start.isoformat()]
    n = len(grid)
    size = n * spec.train_pct // 100
    if not 0 < size < n:
        return None

    def part(start, stop):
        first, last = grid[start], grid[stop - 1]
        selected = [e for e in events if first <= e["signal_date"] <= last]
        return dict(
            start=first,
            end=last,
            windows=[_summary(selected, h, spec.seed, last if stop < n else None) for h in spec.horizons],
        )

    folds = []
    if n - size >= spec.folds:
        edges = [size + (n - size) * i // spec.folds for i in range(spec.folds + 1)]
        for a, b in zip(edges, edges[1:]):
            folds.append(dict(train=part(a - size, a), test=part(a, b)))
    return dict(train=part(0, size), test=part(size, n), rolling=folds)


def evaluate(spec, events, days, timelines):
    """The service has already bounded marks and decisions to the research clock."""
    index = {day: i for i, day in enumerate(days)}
    drag = 2 * (spec.cost_bps + spec.slippage_bps) / 100
    radius = max(spec.horizons)
    offsets = defaultdict(list)
    benchmark = timelines.get(spec.benchmark, {})
    events.sort(key=lambda e: (e["signal_date"], e["symbol"]))
    for event in events:
        marks = timelines[event["symbol"]]
        _event_path(offsets, event, days, index, marks, radius)
        entry = marks.get(event["entry_date"])
        event.update(
            entry_price=entry.price if entry else None,
            entry_source=entry.price_source if entry else None,
            outcomes={str(h): _outcome(event, h, days, index, marks, benchmark, drag) for h in spec.horizons},
        )
    return dict(
        events=events,
        windows=[_summary(events, h, spec.seed) for h in spec.horizons],
        path=[
            dict(offset=k, mean_pct=_mean(offsets[k]), samples=len(offsets[k]))
            for k in range(-radius, radius + 1)
        ],
        validation=_validation(spec, events, days),
        returns="net" if drag else "gross",
        round_trip_pct=drag,
        sampling=dict(
            method="overlap-cluster-bootstrap-v1",
            seed=spec.seed,
            draws=settings.EVENT_BOOTSTRAP_DRAWS,
            min_clusters=settings.EVENT_MIN_CLUSTERS,
            confidence=0.95,
        ),
    )
