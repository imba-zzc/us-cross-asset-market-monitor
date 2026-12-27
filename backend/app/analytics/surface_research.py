"""eod-slices-v1. Fixed spot Delta and forward ATM from archived, normalized EOD quotes."""

from __future__ import annotations

from datetime import date
from math import exp, sqrt

from scipy.special import ndtri

from ..config import SURFACE_RESEARCH_AXIS, SURFACE_RESEARCH_MIN_LAYERS, SURFACE_RESEARCH_VERSION, settings
from ..models.dashboard import ContractDetail, TickerSkewRecord
from .advanced_vol import calculate_forward_volatility
from .constant_maturity import total_variance_iv
from .option_selection import calculate_atm_iv, maturity_bracket, select_25delta_iv
from .pricing import bsm_delta, bsm_price
from .quality import positive, rate_available
from .quote_selection import canonical_contracts
from .skew import calculate_raw_put_skew
from .volatility_surface import calendar_evidence, local_shape_issue, smile_sample, verified_slices


def _point(issue, *, iv=None, strike=None, sources=(), method=None):
    return dict(
        iv=iv if not issue else None,
        diagnostic=issue,
        method=method,
        model_strike=strike,
        quotes=[dict(**quote.model_dump(), weight=w) for quote, w in sources],
    )


def _wing(contracts, target, spot, tau, chain):
    side = "put" if target < 0 else "call"
    nodes = {q.strike: q.iv for q in contracts if q.option_type == side}
    if len(nodes) < settings.SURFACE_MIN_STRIKES:
        return _point("insufficient_" + side + "_strikes")
    # The dashboard permits an off-target nearest contract. Here only an exact
    # match or a genuine two-sided bracket is comparable across observations.
    iv, _, selection, error = select_25delta_iv(
        contracts, side, target, max_delta_distance=0, max_bracket_width=settings.MAX_DELTA_BRACKET_WIDTH
    )
    if error or not positive(iv):
        return _point("missing_delta_bracket")
    quotes = selection.source_contracts
    exact = next((q for q in quotes if q.delta == target), None)
    if exact:
        strike, iv, sources = exact.strike, exact.iv, [(exact, 1.0)]
    else:
        lo, hi = quotes
        weight = (target - lo.delta) / (hi.delta - lo.delta)
        iv = lo.iv + weight * (hi.iv - lo.iv)
        sources = [(lo, 1 - weight), (hi, weight)]
        # Invert spot Delta at the interpolated IV solely for the local shape
        # check. This is a model coordinate and has no observed market.
        probability = target * exp(chain.carry * tau) + (side == "put")
        if not 0 < probability < 1:
            return _point("invalid_delta", sources=sources)
        d1 = float(ndtri(probability))
        strike = spot * exp((chain.rate - chain.carry + iv**2 / 2) * tau - d1 * iv * sqrt(tau))
        if not hi.strike < strike < lo.strike:
            return _point("strike_extrapolation", sources=sources)
    issue = local_shape_issue(nodes, strike, iv, spot, tau, chain)
    return _point(issue, iv=iv, strike=strike, sources=sources, method="local_bsm" if exact else "delta_linear")


def _samples(spot, tau, chain, nodes, exact):
    contracts = {}
    for (strike, side), (_, mid, iv, bid, ask) in exact.items():
        delta = bsm_delta(spot, strike, tau, chain.rate, chain.carry, iv, side)
        contracts[strike, side] = ContractDetail(
            strike=strike, option_type=side, bid=bid, ask=ask, mid=mid, iv=iv, delta=delta
        )
    points = {}
    for key, target in SURFACE_RESEARCH_AXIS.items():
        if target is not None:
            points[key] = _wing(list(contracts.values()), target, spot, tau, chain)
            continue
        iv, weights, issue = smile_sample(nodes, chain.forward, spot, tau, chain)
        sources = []
        for k, weight in weights:
            preferred = "call" if k >= chain.forward else "put"
            other = "put" if preferred == "call" else "call"
            sources.append((contracts.get((k, preferred)) or contracts[k, other], weight))
        points[key] = _point(
            issue,
            iv=iv,
            strike=chain.forward,
            sources=sources,
            method="log_strike" if len(sources) > 1 else "local_bsm",
        )
    return points


def _snapshot_leg(leg, spot, tau, chain, exact):
    """Historical ATM uses archived research mids at the nearest strike, not K=F."""
    if (
        leg.status != "valid"
        or not positive(leg.atm_iv)
        or leg.dte is None
        or leg.dte / 365 != tau
        or (leg.implied_forward, leg.implied_carry, leg.risk_free_rate) != (chain.forward, chain.carry, chain.rate)
    ):
        return None
    contracts = canonical_contracts(chain.quotes)
    iv, _ = calculate_atm_iv(contracts, chain.forward)
    if iv != leg.atm_iv:
        return None
    strike = min((q.strike for q in contracts), key=lambda k: (abs(k - chain.forward), k))
    inputs = [q for q in contracts if q.strike == strike]
    for q in inputs:
        retained = exact.get((strike, q.option_type))
        if not retained or retained[3:] != (q.bid, q.ask) or not settings.IV_MIN < q.iv < settings.IV_MAX:
            return None
        if q.mid not in (retained[1], round(retained[1], 2)) or not q.bid <= q.mid <= q.ask:
            return None
        args = (spot, strike, tau, chain.rate, chain.carry, q.iv, q.option_type)
        if abs(bsm_price(*args) - q.mid) > settings.QUOTE_REPRICE_TOLERANCE_USD:
            return None
        if bsm_delta(*args) != q.delta:
            return None
    return _point(
        None, iv=iv, strike=strike, method="snapshot_nearest", sources=[(q, 1 / len(inputs)) for q in inputs]
    )


def _snapshot_legs(record, legs, points):
    if not legs or not positive(record.dte) or not positive(record.atm_iv) or record.status != "valid":
        return []
    if any(leg.expiration not in points for leg in legs):
        return []
    if record.term_method == "single_expiry":
        return [dict(expiration=record.expiration, dte=record.dte, weight=1.0)]
    expected = maturity_bracket(
        [leg.expiration for leg in legs], record.valuation_date, record.dte, legs[0].dte, legs[-1].dte
    )
    if expected != [(leg.expiration, leg.dte, leg.weight) for leg in legs]:
        return []
    iv, _ = total_variance_iv(legs[0].atm_iv, legs[-1].atm_iv, legs[0].dte, legs[-1].dte, record.dte)
    if iv != record.atm_iv:
        return []
    return [dict(expiration=e, dte=d, weight=w) for e, d, w in expected]


def _calendar_checks(slices):
    # Compare adjacent retained expiries before masking any cells. Never bridge
    # an invalid expiry to obtain a more convenient bracket.
    rejected = []
    for short, long in zip(slices, slices[1:]):
        for key in SURFACE_RESEARCH_AXIS:
            first, last = short["points"][key], long["points"][key]
            _, issue = total_variance_iv(first["iv"], last["iv"], short["dte"], long["dte"], short["dte"])
            if issue == "calendar_variance_inversion":
                rejected.extend([first, last])
    for point in rejected:
        point.update(iv=None, diagnostic="calendar_variance_inversion")
    for i, row in enumerate(slices):
        p = row["points"]
        _, row["skew_vol"] = calculate_raw_put_skew(p["P25"]["iv"], p["C25"]["iv"])
        row["forward_vol_pct"] = row["forward_diagnostic"] = None
        if i:
            prev = slices[i - 1]
            result = calculate_forward_volatility(
                prev["points"]["ATM"]["iv"], prev["dte"], p["ATM"]["iv"], row["dte"]
            )
            row["forward_vol_pct"] = result["forward_vol_pct"]
            if row["forward_vol_pct"] is None:
                row["forward_diagnostic"] = (
                    p["ATM"]["diagnostic"] or prev["points"]["ATM"]["diagnostic"] or "nonpositive_forward_variance"
                )


def _day(record: TickerSkewRecord | None, rejected: list[str], day: str, failure: str | None):
    result = dict(date=day, slices=[], diagnostic=failure)
    if not record:
        return result
    result.update(
        provider=record.provider,
        spot=record.underlying_price,
        rate_source=record.rate_source,
        term_method=record.term_method,
        snapshot_dte=record.dte,
    )
    if record.iv_method != "local_bsm" or record.delta_method != "local_bsm":
        return dict(result, diagnostic="incompatible_model")
    if record.term_method == "constant_maturity_total_variance" and not positive(record.dte):
        return dict(result, diagnostic="invalid_snapshot")
    if not rate_available(record) or not positive(record.underlying_price):
        return dict(result, diagnostic="missing_pricing_inputs")
    as_of = date.fromisoformat(day)
    issues = dict.fromkeys(rejected, "unreadable_chain_archive")
    rows, snapshots = {}, {}
    legs = [record] if record.term_method == "single_expiry" else record.term_inputs
    for expiration in {chain.expiration for chain in record.chains}.union(rejected):
        try:
            expiry = date.fromisoformat(expiration)
        except ValueError:
            return dict(result, diagnostic="invalid_expiration")
        if expiry <= as_of or expiry.isoformat() != expiration:
            return dict(result, diagnostic="invalid_expiration")
        rows[expiration] = dict(expiration=expiration, dte=(expiry - as_of).days)
    for tau, chain, nodes, exact in verified_slices(record, as_of, issues=issues, archived_only=True):
        if chain.expiration in issues:
            continue
        count, failure = calendar_evidence(chain, exact, record.underlying_price, tau)
        if failure:
            issues[chain.expiration] = failure
            continue
        rows[chain.expiration].update(
            forward=chain.forward,
            carry=chain.carry,
            rate=chain.rate,
            quality=chain.quality,
            parity_pairs=count,
            verified_quotes=len(exact),
            warnings=chain.forward_warnings,
            points=_samples(record.underlying_price, tau, chain, nodes, exact),
        )
        for leg in legs:
            if leg.expiration == chain.expiration:
                point = _snapshot_leg(leg, record.underlying_price, tau, chain, exact)
                if point:
                    snapshots[leg.expiration] = point
    result["snapshot_legs"] = _snapshot_legs(record, legs, snapshots)
    if result["snapshot_legs"]:
        result["snapshot_atm_iv"] = record.atm_iv
        for expiration, point in snapshots.items():
            rows[expiration]["points"]["snapshot_atm"] = point
    for expiry, row in sorted(rows.items()):
        if "points" not in row:
            reason = issues.get(expiry) or (record.status if record.status != "valid" else "no_verified_quotes")
            row["points"] = {key: _point(reason) for key in SURFACE_RESEARCH_AXIS}
        result["slices"].append(row)
    _calendar_checks(result["slices"])
    result["has_depth"] = (
        sum(
            sum(row["points"][key]["iv"] is not None for key in SURFACE_RESEARCH_AXIS)
            >= settings.SURFACE_MIN_STRIKES
            for row in result["slices"]
        )
        >= SURFACE_RESEARCH_MIN_LAYERS
    )
    return result


def _legs(day, target):
    if not day:
        return []
    if isinstance(target, str):
        return [
            dict(expiration=target, dte=s["dte"], weight=1.0) for s in day["slices"] if s["expiration"] == target
        ]
    if not day["slices"]:
        return []
    dates = [s["expiration"] for s in day["slices"]]
    bracket = maturity_bracket(dates, day["date"], target, day["slices"][0]["dte"], day["slices"][-1]["dte"])
    return [dict(expiration=e, dte=d, weight=w) for e, d, w in bracket]


def _value(day, legs, target, key):
    if not day:
        return None, "missing_comparison_date"
    if day["diagnostic"]:
        return None, day["diagnostic"]
    if not legs:
        return None, "missing_expiration" if isinstance(target, str) else "maturity_extrapolation"
    points = [s["points"][key] for s in day["slices"] if any(s["expiration"] == leg["expiration"] for leg in legs)]
    for point in points:
        if point["diagnostic"]:
            return None, point["diagnostic"]
    if len(points) == 1:
        return points[0]["iv"], None
    return total_variance_iv(points[0]["iv"], points[1]["iv"], legs[0]["dte"], legs[1]["dte"], target)


def _row(a, b, target, mismatch):
    left, right = _legs(a, target), _legs(b, target)
    cells = {}
    for key in SURFACE_RESEARCH_AXIS:
        x, dx = _value(a, left, target, key)
        y, dy = _value(b, right, target, key)
        change = None if mismatch or x is None or y is None else 100 * (y - x)
        cells[key] = dict(iv_a=x, iv_b=y, diagnostic_a=dx, diagnostic_b=dy, change_vol=change)
    return dict(target=target, legs_a=left, legs_b=right, cells=cells)


def compare_slices(records, failures, date_a, date_b):
    days = {}
    for day in dict.fromkeys([date_a, date_b]):
        if day:
            record, rejected = records.get(day, (None, []))
            days[day] = _day(record, rejected, day, failures.get(day))
    a, b = days.get(date_a), days[date_b]
    mismatch = None
    if a and not a["diagnostic"] and not b["diagnostic"]:
        if not a["provider"] or a["provider"] != b["provider"]:
            mismatch = "incompatible_provider"
        elif a["term_method"] != b["term_method"] or (
            a["term_method"] == "constant_maturity_total_variance" and a["snapshot_dte"] != b["snapshot_dte"]
        ):
            mismatch = "incompatible_term_method"
    expiries = sorted({s["expiration"] for day in days.values() for s in day["slices"]})
    targets = {s["dte"] for day in days.values() for s in day["slices"]}
    targets.update(
        [
            settings.CONSTANT_MATURITY_TARGET_DTE or settings.TARGET_DTE,
            settings.TERM_BUCKET_60D[0],
            settings.TERM_TARGET_DTE,
        ]
    )
    return dict(
        version=SURFACE_RESEARCH_VERSION,
        date_a=date_a,
        date_b=date_b,
        days=days,
        axis=SURFACE_RESEARCH_AXIS,
        diagnostic=mismatch,
        fixed_dte=[_row(a, b, d, mismatch) for d in sorted(targets)],
        same_expiry=[_row(a, b, e, mismatch) for e in expiries],
    )
