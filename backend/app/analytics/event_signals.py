"""Forward-only event classification on normalized observations, independent of outcome availability."""

from collections import Counter, deque
from datetime import date, datetime, timedelta

from ..config import CDS_CHANGE_WARMUP, settings
from ..models.event_study import StudyMark, StudySpec
from .cds_changes import compare_cds, exclusion
from .equity_credit import divergence_decision, joint_validity
from .market_calendar import US_EASTERN, add_us_business_days, equity_close, is_us_bond_business_day
from .scanner import paired_gap
from .volatility_metrics import classify_joint_regime


def close(day: date):
    return datetime.combine(day, equity_close(day), US_EASTERN)


def entry_close(day: date, known: datetime):
    """Next session or first later close at/after a delayed release, including half days."""
    prior = max(day, known.date() - timedelta(days=1))
    entry = close(add_us_business_days(prior, 1))
    if entry < known:
        entry = close(add_us_business_days(entry.date(), 1))
    return entry


def available_closes(days, spec, cutoff):
    """A late batch holds back the prefix, including outcome marks and cross-sectional ranks."""
    releases = deque(sorted(spec.release_floors.items()))
    floor = None
    known = {}
    for key in days:
        day = date.fromisoformat(key)
        while releases and releases[0][0] <= day:
            release = releases.popleft()[1].astimezone(US_EASTERN)
            floor = max(floor, release) if floor else release
        stamp = close(day + timedelta(days=1))
        if floor:
            stamp = max(stamp, floor)
        if stamp > cutoff:
            break
        known[key] = stamp
    return known


def _single(spec, mark, policy):
    if spec.event == "inversion":
        if mark.slope is None:
            return None, "invalid_term"
        return mark.slope > 0, dict(
            slope_vol=mark.slope, atm_iv=mark.atm_iv, iv_90d=mark.iv_90d, term_expiration=mark.term_expiration
        )
    joint = classify_joint_regime(
        mark.skew_score, mark.iv_rank, policy.low, policy.high, policy.iv_low, policy.iv_high
    )
    if joint is None:
        return None, "missing_rank"
    return joint == "high_high", dict(
        skew_score=mark.skew_score,
        iv_rank=mark.iv_rank,
        skew_source=mark.skew_source,
        iv_source=mark.iv_source,
        raw_skew_vol=mark.raw_skew_vol,
        atm_iv=mark.atm_iv,
    )


class PairWindow:
    """One issuer. Empty joint sessions consume slots, each endpoint selects its own tenor."""

    def __init__(self, spec, issuer, credit):
        self.spec = spec
        self.issuer = issuer
        self.credit = credit
        self.pairs = deque(maxlen=settings.SCANNER_WINDOW_SESSIONS if spec.basis == "scanner" else None)
        self.recent = deque()

    def advance(self, day, mark):
        if not self.issuer:
            return "unmapped_issuer"
        if not is_us_bond_business_day(day):
            return "closed_bond_session"
        row = self.credit.get(day.isoformat())
        if row:
            self.recent.append(row)
        while self.recent and (day - date.fromisoformat(self.recent[0].trade_date)).days > CDS_CHANGE_WARMUP:
            self.recent.popleft()
        if self.spec.lookback_days:
            while self.pairs and (day - self.pairs[0][0]).days > self.spec.lookback_days:
                self.pairs.popleft()
        reason = exclusion(row) if row else "missing_cds"
        value = mark.axis if mark and mark.valid else None
        if value is None or reason:
            self.pairs.append((day, None, None))
            return reason or "missing_" + self.spec.metric
        pressure = -value if self.spec.metric == "spot" else value
        self.pairs.append((day, mark.term_method, (row.par_spread_bps, pressure)))
        return None

    def classify(self, day, known, mark):
        spec = self.spec
        stamp = day.isoformat()
        _, reason = joint_validity(known.date(), stamp, stamp)
        if reason:
            return None, reason
        match_term = spec.basis == "scanner" and spec.metric != "spot"
        sample = [
            pair for _, term, pair in self.pairs if pair and (not match_term or term == mark.term_method)
        ]
        left, right, gap = paired_gap(sample)
        evidence = dict(
            issuer=self.issuer,
            window_start=self.pairs[0][0].isoformat(),
            cds_bps=sample[-1][0],
            axis=mark.axis,
            pairs=len(sample),
            cds_z=left,
            pressure_z=right,
            gap=gap,
        )
        if spec.metric == "spot":
            evidence["price_source"] = mark.price_source
        if spec.basis == "scanner":
            if gap is None:
                short = len(sample) < settings.CROSS_ASSET_MIN_PAIRS
                return None, "insufficient_pairs" if short else "zero_variance"
            signed = gap if spec.event == "credit" else -gap
            return signed >= settings.SCANNER_GAP_Z, evidence

        change = compare_cds(self.recent, 5)
        decision = divergence_decision(
            dict(
                latest_cds_date=stamp,
                latest_option_date=stamp,
                put_25d_iv_pct=mark.axis,
                paired_samples={"put_25d_iv_pct": dict(count=len(sample), last_date=stamp)},
                cds_zscore=left,
                put_iv_zscore=right,
                divergence_z=gap,
                iv_rank=mark.iv_rank,
                iv_rank_source=mark.iv_source,
                cds_changes={"5d": change.model_dump()},
            ),
            known.date(),
            spec.lookback_days,
        )
        if decision["reason"]:
            return None, decision["reason"]
        evidence.update(
            triggers=decision["triggers"],
            iv_rank=mark.iv_rank,
            iv_source=mark.iv_source,
            change_bps=change.change_bps,
            baseline=change.baseline_date,
        )
        return decision["direction"] == spec.event, evidence


def reconstruct(spec: StudySpec, available, marks: dict[str, StudyMark], policy, issuer, credit):
    window = PairWindow(spec, issuer, credit) if spec.paired else None
    previous = last = None
    counts = Counter()
    events = []
    for i, (key, known) in enumerate(available.items()):
        day = date.fromisoformat(key)
        mark = marks.get(key)
        reason = window.advance(day, mark) if window else None
        if not mark or not mark.valid:
            hit, evidence = None, "rejected_option" if mark else "missing_option"
        elif reason:
            hit, evidence = None, reason
        elif window:
            hit, evidence = window.classify(day, known, mark)
        else:
            hit, evidence = _single(spec, mark, policy)
        prior, previous = previous, hit
        if day < spec.start:
            continue
        if hit is None:
            counts[evidence] += 1
        elif not hit:
            counts["no_hit"] += 1
        elif spec.occurrence == "first" and prior is not False:
            counts["continuing" if prior else "unknown_prior"] += 1
        elif last is not None and i - last < spec.cooldown:
            counts["cooldown"] += 1
        else:
            # An event starts cooldown even if its future entry or exit later proves unobservable.
            last = i
            entry = entry_close(day, known)
            events.append(
                dict(
                    signal_date=key,
                    first_known_at=known.isoformat(),
                    entry_at=entry.isoformat(),
                    entry_date=entry.date().isoformat(),
                    term_method=mark.term_method,
                    signal_price=mark.price,
                    evidence=evidence,
                )
            )
    return events, dict(counts)
