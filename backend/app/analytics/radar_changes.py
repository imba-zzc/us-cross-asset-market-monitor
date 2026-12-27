"""Compare only dated, assessable rules. The original generators remain the sole hit tests."""

from datetime import date
import json

from ..config import VALUATION_METHOD_VERSION, settings
from .overview_signals import rank_signals
from .quality import finite_or_none, positive

VERSION = "radar-change-v1"
STATES = ("new", "ongoing", "resolved", "insufficient_data")


def business_key(pillar, symbol, kind):
    if pillar == "liquidity":
        kind = "pressure"  # caution -> stress is a severity change
    if pillar == "credit" and kind != "merton_residual":
        kind = "divergence"
    return f"{pillar}:{symbol}:{kind}"


def evaluations(today, signals, records, pillars, liquidity, dashboard, pairs):
    """A missing hit is not evidence of a negative test. Record its measured input explicitly."""
    hits = {business_key(r["pillar"], r["symbol"], r["signal_type"]): r for r in signals}
    result = {}
    s = settings

    def observe(domain, symbol, kind, day, value, method, *, inputs=None, eligible=True, reason=None):
        key = business_key(domain, symbol, kind)
        hit = hits.get(key)
        value = finite_or_none(value)
        result[key] = dict(
            day=day,
            reason=reason if not eligible else None,
            value=value,
            inputs=inputs,
            hit=hit["signal_type"] if hit else None,
            eligible=bool(day and eligible and value is not None),
            method=json.dumps([VERSION, method], sort_keys=True, allow_nan=False),
            signal=hit,
        )

    if not any(i["state"] == "stale" for i in pillars["options"]["indicators"]):
        for r in records.values():
            term = [r.term_method, s.TARGET_DTE, s.CONSTANT_MATURITY_TARGET_DTE]

            def score(kind, value, policy):
                for side in ("low", "high"):
                    observe("options", r.symbol, f"{kind}_{side}", r.valuation_date, value, [term, policy])

            skew = [s.SKEW_SCORE_METHOD, s.ALERT_SKEW_LOW, s.ALERT_SKEW_HIGH]
            if s.SKEW_SCORE_METHOD == "52w_rank":
                skew.extend(
                    [
                        r.skew_range_source,
                        s.MIN_HISTORY_FOR_ROLLING_52W,
                        s.SKEW_HISTORY_LIMIT_VOL,
                        s.SKEW_BASELINE_PADDING_VOL,
                        s.skew_ranges.get(r.symbol) if r.skew_range_source == "config_baseline" else None,
                    ]
                )
            score("skew", r.skew_score, skew)
            score(
                "iv",
                r.iv_rank,
                [
                    s.ALERT_IV_LOW,
                    s.ALERT_IV_HIGH,
                    r.range_source,
                    s.IV_HISTORY_MIN,
                    s.IV_HISTORY_MAX,
                    s.MIN_HISTORY_FOR_ROLLING_52W,
                    s.IV_BASELINE_PADDING,
                    s.iv_ranges.get(r.symbol) if r.range_source == "config_baseline" else None,
                ],
            )
            observe(
                "options",
                r.symbol,
                "backwardation",
                r.valuation_date,
                r.term_slope_30_90,
                [term, s.TERM_TARGET_DTE, s.TERM_MIN_DTE, s.TERM_MAX_DTE],
            )
            observe(
                "options", r.symbol, "vrp", r.valuation_date, r.vrp_vol_points, [term, s.ALERT_VRP_ABS_VOL]
            )

    for c in liquidity.indicators:
        if c.latest_date and c.latest_date <= today.isoformat() and not c.is_stale:
            observe(
                "liquidity",
                c.id,
                "pressure",
                c.latest_date,
                c.latest_value,
                [c.source_series, c.unit, s.liquidity_thresholds.get(c.id)],
                eligible=c.status in ("loose", "normal", "caution", "stress"),
            )
    for m in pillars["valuation"]["indicators"]:
        for kind in ("pe_high", "pe_low"):
            observe(
                "valuation",
                m["symbol"],
                kind,
                m["date"],
                m["value"],
                [
                    VALUATION_METHOD_VERSION,
                    s.PILLAR_PE_LOW,
                    s.PILLAR_PE_HIGH,
                    s.PILLAR_VALUATION_MIN_WEEKS,
                    s.PILLAR_VALUATION_MIN_COVERAGE,
                ],
                eligible=m["state"] in ("normal", "stressed") and m["sufficient"],
                reason="expired" if m["state"] == "stale" else "incomplete_comparison",
            )
    for c in (dashboard.cta_composite_card, *dashboard.cta_contracts):
        if (
            c.as_of_date
            and 0 <= (today - date.fromisoformat(c.as_of_date)).days <= s.POSITIONING_CTA_STALE_DAYS
        ):
            complete = (
                c is not dashboard.cta_composite_card or pillars["positioning"]["indicators"][0]["sufficient"]
            )
            observe(
                "positioning",
                c.symbol,
                "cta_heavy",
                c.as_of_date,
                c.cta_position_pct,
                s.PILLAR_CTA_ABS_HIGH,
                eligible=complete,
            )
            observe(
                "positioning",
                c.symbol,
                "cta_pivot",
                c.as_of_date,
                c.nearest_pivot_dist_pct,
                s.ALERT_PIVOT_DISTANCE_PCT,
                eligible=complete and positive(c.nearest_pivot_price) and positive(c.price),
            )
    limits = [s.PILLAR_CFTC_LOW, s.PILLAR_CFTC_HIGH]
    for c in dashboard.cftc_contracts:
        if (
            c.report_date
            and 0 <= (today - date.fromisoformat(c.report_date)).days <= s.POSITIONING_CFTC_STALE_DAYS
        ):
            observe(
                "positioning",
                c.symbol,
                "cftc_crowding",
                c.report_date,
                c.percentile_3y,
                [limits, c.report_type, c.stat_unit],
            )
    week = pillars["positioning"]["indicators"][1]
    observe(
        "positioning",
        "US EQ",
        "cftc_crowding",
        week["date"],
        week["value"],
        limits,
        eligible=week["state"] in ("normal", "stressed"),
    )

    for p in pairs:
        sym, term = p["option_symbol"], p["term_method"]
        d, m = p["divergence"], p["merton"]
        e = d["evidence"]
        move = "cds_5d_and_iv_rank" in d["triggers"]
        complete = e["cds_change_5d_bps"] is not None and e["iv_rank"] is not None
        observe(
            "credit",
            sym,
            "divergence",
            d["last_pair_date"],
            e[d["primary_metric"]],
            [term, p["cds_symbol"], d["method_version"], d["thresholds"], e["version"], e["iv_rank_source"]],
            inputs=[e, d["triggers"], d["sample_count"]],
            eligible=not d["reason"] and (move or not d["z_reason"]) and (complete or d["severity"]),
            reason=d["reason"] or d["z_reason"] or "incomplete_comparison",
        )
        observe(
            "credit",
            sym,
            "merton_residual",
            m["sample_end"],
            m["residual_bps"],
            [
                term,
                p["cds_symbol"],
                m["method_version"],
                m["risk_free_rate"],
                m["recovery_rate"],
                p["merton_alert_threshold_bps"],
                m["spot"] is not None,
            ],
            inputs=[m["sample_count"]],
            eligible=not m["alert_blocked_by"],
            reason=m["alert_blocked_by"],
        )

    return result


def unchanged(current, previous):
    return all(current[k] == previous[k] for k in ("day", "method", "value", "hit", "inputs"))


def compare(current, history, *, options_expired=False):
    changes = []
    for key in sorted(current.keys() | history.keys()):
        item = current.get(key)
        prior = history.get(key, ())
        before = prior[0] if prior else None
        eligible = item and item["eligible"]
        if eligible and before and unchanged(item, before):
            before = prior[1] if len(prior) > 1 else None
        active = item and item["signal"]
        old = before and before["signal"]
        if not active and not old:
            continue
        day = item["day"] if eligible else None
        gap = (date.fromisoformat(day) - date.fromisoformat(before["day"])).days if day and before else None
        reason = None
        if not eligible:
            if key.startswith("options:"):
                reason = "expired" if options_expired else "missing_observation"
            else:
                reason = (item and item.get("reason")) or "missing_or_stale"
        elif not before:
            reason = "no_baseline"
        elif item["method"] != before["method"]:
            reason = "method_changed"
        elif gap <= 0:
            reason = "revision_or_backfill"
        previous_label = old["metric_label"] if old else None
        if before and not old and key.endswith(":divergence"):
            previous_label = "Z(CDS) − Z(25Δ Put IV)"
        if reason:
            state = "insufficient_data"
        elif not active:
            state = "resolved"
        else:
            state = "ongoing" if old else "new"
        row = dict(
            active or old,
            business_key=key,
            change=state,
            comparison_reason=reason,
            active=bool(active),
            previous_date=before["day"] if before else None,
            previous_evaluation=before["evaluated_on"] if before else None,
            previous_value=before["value"] if before else None,
            gap_days=gap,
            previous_metric_label=previous_label,
            previous_signal_type=before["hit"] if before else None,
        )
        if not active:
            # Prior rule metadata is context. Never present an old alert as today's metric or decision.
            row.update(metric_value=item["value"] if eligible else None, as_of_date=day)
            if key.endswith(":divergence"):
                row["metric_label"] = "Z(CDS) − Z(25Δ Put IV)"
            row.pop("divergence", None)
            row.pop("merton", None)
        changes.append(row)
    return changes


def radar_page(rows, pillar, severity, state, offset, limit):
    ordered = rank_signals(rows, pillar, severity, None)
    counts = {k: sum(r["change"] == k for r in ordered) for k in STATES}
    selected = [r for r in ordered if not state or r["change"] == state]
    return dict(
        method_version=VERSION,
        counts=counts,
        total=len(selected),
        offset=offset,
        limit=limit,
        items=selected[offset : offset + limit],
    )
