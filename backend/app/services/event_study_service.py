"""Read a bounded session once. Keep the information clock separate from delayed price labels."""

from collections import defaultdict
from dataclasses import asdict
from datetime import date, timedelta

from ..analytics.cds_changes import warmup_start
from ..analytics.event_signals import available_closes, reconstruct
from ..analytics.event_study import evaluate
from ..analytics.quality import finite_or_none, lag_day, positive, sessions, valid_term
from ..config import settings
from ..db.cds_repository import get_cds_observations
from ..db.models import OptionSkewRecordDB as Row
from ..db.replay import ResearchClock, research_session
from ..db.score_projection import MOCK_PROVIDER_PREFIX, ScorePolicy, score_book
from ..models.event_study import StudyMark, StudySpec
from ..models.metrics import BY_ID, OPTION_SOURCE, SCAN_METRICS
from .cds_service import load_cds_entity_configs, resolve_options_symbol_for_cds
from .replay_service import VERSION as CLOCK_VERSION, _digest, load_snapshot
from .workspace_service import list_watchlist_groups

VERSION = "event-study-v1"


def _scope(db, spec):
    symbols = [spec.symbol]
    if spec.watchlist:
        group = next(
            (g for g in list_watchlist_groups(db, read_only=True) if g["id"] == spec.watchlist), None
        )
        if not group or group["symbols"] is None:
            raise ValueError("watchlist_unavailable")
        symbols = group["symbols"]
        if not symbols:
            raise ValueError("watchlist_empty")
    mapping = {}
    aliases = {}
    if spec.paired:
        for entity in load_cds_entity_configs():
            symbol = resolve_options_symbol_for_cds(entity.symbol)
            if symbol in settings.tickers:
                mapping[symbol] = entity.symbol
                aliases[entity.symbol] = symbol
    selected = sorted({aliases.get(s, s) for s in symbols})
    return selected, {s: mapping.get(s) for s in selected}


def _inputs(db, spec, selected, start):
    book = score_book(db) if spec.event == "joint" or (spec.paired and spec.basis == "alert") else None
    timelines = defaultdict(dict)
    rows = db.query(
        Row.symbol,
        Row.valuation_date,
        Row.underlying_price,
        Row.underlying_price_source,
        Row.status,
        Row.atm_iv,
        Row.put_25d_iv,
        Row.raw_put_skew_vol_points,
        Row.term_method,
        Row.term_slope_30_90,
        Row.iv_90d,
        Row.term_dte,
        Row.term_expiration,
    ).filter(
        Row.symbol.in_([*selected, spec.benchmark]),
        Row.valuation_date >= start,
        ~Row.provider.startswith(MOCK_PROVIDER_PREFIX),
    )
    for r in rows:
        key = r.valuation_date, r.symbol
        price = r.underlying_price if positive(r.underlying_price) else None
        skew = finite_or_none(r.raw_put_skew_vol_points)
        atm = r.atm_iv if positive(r.atm_iv) else None
        axis = {
            "spot": price,
            "raw_skew_vol": skew,
            "atm_iv_pct": atm * 100 if atm else None,
            "put_25d_iv_pct": r.put_25d_iv * 100 if positive(r.put_25d_iv) else None,
        }[spec.metric]
        iv = book.iv_scores.get(key) if book else None
        pair = book.pairs.get(key) if book else None
        source = (
            book.policy.method
            if book and book.policy.method == "cross_sectional_percentile"
            else (pair.source if pair else None)
        )
        timelines[r.symbol][r.valuation_date] = StudyMark(
            price=price,
            valid=r.status == "valid",
            term_method=r.term_method,
            axis=axis,
            slope=r.term_slope_30_90 if spec.event == "inversion" and valid_term(r) else None,
            skew_score=book.score(*key) if book else None,
            iv_rank=iv.rank if iv else None,
            skew_source=source,
            iv_source=iv.source if iv else None,
            raw_skew_vol=skew,
            atm_iv=atm,
            price_source=r.underlying_price_source,
            iv_90d=finite_or_none(r.iv_90d),
            term_expiration=r.term_expiration,
        )
    return timelines, book.policy if book else ScorePolicy.current()


def definition(spec, policy):
    rule = dict(version=VERSION, event=spec.event)
    if spec.paired:
        metric = "divergence_z" if spec.basis == "alert" else SCAN_METRICS[spec.metric]
        rule.update(
            metric_id=metric,
            method=BY_ID[metric].method_version,
            minimum=settings.CROSS_ASSET_MIN_PAIRS,
            credit_expiry=settings.CREDIT_MAX_SESSIONS,
            option_expiry=settings.OPTIONS_MAX_SESSIONS,
            stale_days=settings.CDS_STALE_THRESHOLD_DAYS,
        )
        if spec.basis == "alert":
            rule.update(
                threshold=settings.DIVERGENCE_CLASS_Z,
                critical=settings.ALERT_DIVERGENCE_Z,
                widening_bps=settings.ALERT_CDS_WIDENING_BPS,
                rank_below=settings.DIVERGENCE_IV_RANK_BELOW,
                change_method=BY_ID["cds_change_5d_bps"].method_version,
            )
        else:
            rule.update(threshold=settings.SCANNER_GAP_Z, window=settings.SCANNER_WINDOW_SESSIONS)
    elif spec.event == "joint":
        rule.update(
            method="joint-high-high-v1",
            skew_method=policy.method,
            skew_min=policy.high,
            iv_min=policy.iv_high,
        )
    else:
        rule.update(
            method=BY_ID["spy_term_slope_30_90"].method_version,
            term_min=settings.TERM_MIN_DTE,
            term_max=settings.TERM_MAX_DTE,
            expression="valid 30D - 90D > 0 vol",
        )
    if spec.event == "joint" or (spec.paired and spec.basis == "alert"):
        rule.update(iv_method=BY_ID["iv_rank"].method_version, score_policy=asdict(policy))
    return rule


def _source(db, spec):
    """Retain the original cell as an audit reference. Never splice frozen and revised series."""
    if not spec.source_snapshot:
        return None
    snapshot = load_snapshot(db, spec.source_snapshot)
    cross = snapshot and snapshot.get("cross")
    if (
        not cross
        or snapshot["as_of_date"] != spec.end.isoformat()
        or spec.basis != "scanner"
        or cross["lookback_days"] != spec.lookback_days
        or not spec.paired
    ):
        raise ValueError("source_mismatch")
    for pair in cross["pairs"]:
        if pair["option_symbol"] == spec.symbol:
            cell = pair["scan"][spec.metric]
            if cell["state"] == ("credit" if spec.event == "credit" else "equity"):
                return dict(
                    snapshot_id=spec.source_snapshot,
                    saved_at=snapshot["saved_at"],
                    issuer=pair["cds_symbol"],
                    signal_date=cell["last_date"],
                    gap=cell["current_gap"],
                    method=cell["method_version"],
                    config=cross["scan_config"],
                )
    raise ValueError("source_mismatch")


def study(parent, spec: StudySpec):
    clock = ResearchClock.at(spec.end)
    cutoff = clock.options.isoformat()
    # Include the exact preceding session even for a one-day transition study.
    first = lag_day(spec.start.isoformat(), max(spec.horizons))
    load_from = first
    if spec.paired:
        load_from = (
            (date.fromisoformat(first) - timedelta(days=spec.lookback_days)).isoformat()
            if spec.lookback_days
            else "1900-01-01"
        )
    with research_session(parent, clock, strict=False) as db:
        source = _source(db, spec)
        selected, issuers = _scope(db, spec)
        timelines, policy = _inputs(db, spec, selected, load_from)
        credit = defaultdict(dict)
        if spec.paired:
            needed = set(issuers.values())
            # Advance the independent CDS history even on dates without an option mark.
            # PairWindow still bounds paired Z scores to the requested lookback.
            if spec.basis == "alert":
                first = warmup_start(first)
            for row in get_cds_observations(
                db, start_date=min(first, load_from), end_date=cutoff, include_sample_trades=False
            ):
                if row.symbol in needed:
                    credit[row.symbol][row.trade_date] = row
            first = min(first, *(min(timelines[s], default=first) for s in selected))
    days = list(sessions(first, cutoff))
    available = available_closes(days, spec, clock.cutoff)
    withheld = [d for d in days[len(available) :] if d >= spec.start.isoformat()]
    # Even price-only rows from rejected chains must respect the same information boundary.
    for marks in timelines.values():
        for key in list(marks):
            if key not in available:
                del marks[key]
    events, counts = [], {}
    for symbol in selected:
        issuer = issuers[symbol]
        found, counts[symbol] = reconstruct(
            spec, available, timelines[symbol], policy, issuer, credit[issuer]
        )
        if withheld:
            counts[symbol]["not_available_yet"] = len(withheld)
        events.extend(dict(symbol=symbol, **row) for row in found)
    result = evaluate(spec, events, list(available), timelines)
    result.update(
        parameters=spec.model_dump(mode="json"),
        rule=definition(spec, policy),
        source=source,
        option_source=OPTION_SOURCE,
        mode="revised",
        availability_basis="next_calendar_close_with_release_floors",
        actual_publication_verified=False,
        clock_version=CLOCK_VERSION,
        cutoff=clock.cutoff.isoformat(),
        option_cutoff=cutoff,
        price_cutoff=next(reversed(available), None),
        symbols=selected,
        issuers=issuers,
        exclusions=counts,
        warnings=["unverified_publication_and_revisions", "current_membership", "multiple_comparisons"],
    )
    result["fingerprint"] = _digest({k: v for k, v in result.items() if k != "cutoff"})
    return result
