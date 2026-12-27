"""cross-chart-v1. Native display grids and a separate complete two-series clock."""

from datetime import date, timedelta
from math import sqrt

from ..config import PAIR_STD_EPSILON
from .market_calendar import (
    add_us_business_days,
    is_us_bond_business_day,
    is_us_equity_trading_day,
)
from .positioning_engine import deterministic_percentile_rank
from .quality import finite_or_none
from .scanner import pearson_corr


def grid(start, end, calendar):
    """One expected date per slot, independent of the rows supplied by either market."""
    days = []
    d = start
    while d <= end:
        if calendar == "equity":
            due = is_us_equity_trading_day(d)
        elif calendar == "bond":
            due = is_us_bond_business_day(d)
        elif calendar == "week_close":
            due = (
                is_us_equity_trading_day(d)
                and add_us_business_days(d, 1).isocalendar()[:2] != d.isocalendar()[:2]
            )
        else:
            due = d.weekday() == {"fed": 2, "cftc": 1}[calendar]
        if due:
            days.append(d.isoformat())
        d += timedelta(days=1)
    return days


def display(dates, values, params, minimum):
    """Trailing windows include the current observation. The first measured base stays fixed."""
    base = next((d for d in dates if values.get(d) is not None), None)
    points = []
    series = [values.get(d) for d in dates]
    for i, (day, raw) in enumerate(zip(dates, series)):
        value, reason, count = raw, None, None
        if raw is None:
            reason = "no_observation"
        elif params.transform == "base":
            if values[base] == 0:
                value, reason = None, "zero_base"
            else:
                value = finite_or_none(100 * (raw / values[base] - 1))
        elif params.transform != "raw":
            sample = [
                x
                for x in series[max(0, i + 1 - params.window) : i + 1]
                if x is not None
            ]
            count = len(sample)
            if i + 1 < params.window or count < minimum:
                value, reason = None, "insufficient_history"
            elif params.transform == "percentile":
                value = deterministic_percentile_rank(sample, raw)
            else:
                mean = sum(sample) / count
                sd = sqrt(sum((x - mean) * (x - mean) for x in sample) / (count - 1))
                if sd <= PAIR_STD_EPSILON:
                    value, reason = None, "zero_variance"
                else:
                    value = finite_or_none((raw - mean) / sd)
        points.append(
            dict(
                date=day,
                raw=raw,
                value=value,
                n=count,
                reason=reason or ("nonfinite" if value is None else None),
            )
        )
    return points, base if params.transform == "base" else None


def _periods(left, right):
    a, b = left["dates"], right["dates"]
    aw, bw = (s["frequency"] == "weekly" for s in (left, right))
    if aw and bw:
        # Distinct weekly releases retain both actual dates. Never move a partial week into range.
        def weeks(days):
            return {date.fromisoformat(d).isocalendar()[:2]: d for d in days}

        x, y = weeks(a), weeks(b)
        return [(x[w], y[w]) for w in sorted(x.keys() & y.keys())]
    if aw or bw:
        return [(d, d) for d in (a if aw else b)]
    return [(d, d) for d in sorted(set(a) & set(b))]


def _inputs(item, days, basis, weekly):
    values = item["values"]
    prior = dict(zip(item["dates"][1:], item["dates"]))
    result = []
    for i, d in enumerate(days):
        x = values.get(d)
        reason = "no_observation" if x is None else None
        if x is not None and basis != "level":
            prev = (
                values.get(days[i - 1])
                if i and (weekly or prior.get(d) == days[i - 1])
                else None
            )
            if prev is None:
                x, reason = None, "missing_previous"
            elif basis == "return" and prev == 0:
                x, reason = None, "zero_previous"
            else:
                x = finite_or_none(x - prev if basis == "difference" else x / prev - 1)
        result.append((x, reason or ("nonfinite" if x is None else None)))
    return result


def paired(left, right, params, minimum):
    periods = _periods(left, right)
    weekly = "weekly" in (left["frequency"], right["frequency"])
    left_inputs, right_inputs = [
        _inputs(item, [p[j] for p in periods], params.basis, weekly)
        for j, item in enumerate((left, right))
    ]

    xs = [value for value, _ in left_inputs]
    ys = [value for value, _ in right_inputs]

    def correlation(pairs, complete=True):
        eligible = [(x, y) for x, y in pairs if x is not None and y is not None]
        n = len(eligible)
        r = None
        reason = "insufficient_pairs"
        if complete and n >= minimum:
            a, b = zip(*eligible)
            try:
                r = finite_or_none(pearson_corr(a, b, minimum))
            except OverflowError:
                r = None
            reason = "zero_variance" if r is None else None
        return dict(n=n, r=r, reason=reason)

    rolling = []
    for i, (a, b) in enumerate(periods):
        start = max(0, i + 1 - params.window)
        rolling.append(
            dict(
                date=max(a, b),
                x_date=a,
                y_date=b,
                x=xs[i],
                y=ys[i],
                x_reason=left_inputs[i][1],
                y_reason=right_inputs[i][1],
                start=max(periods[start]),
                **correlation(
                    zip(xs[start : i + 1], ys[start : i + 1]), i + 1 >= params.window
                ),
            )
        )
    lags = [
        dict(lag=k, **correlation(zip(xs[max(-k, 0) :], ys[max(k, 0) :])))
        for k in range(-params.lag, params.lag + 1)
    ]
    return dict(frequency="weekly" if weekly else "daily", rolling=rolling, lags=lags)
