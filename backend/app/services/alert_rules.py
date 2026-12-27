"""Scope contracts shared by rule creation, evaluation of stored rules and settings."""
from __future__ import annotations

import math
import operator
from datetime import date

from ..analytics.cds_changes import comparison_label
from ..analytics.liquidity_metrics import INDICATOR_SPEC_MAP
from ..analytics.market_calendar import us_eastern_today
from ..config import settings

OPERATORS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}
OPTION_METRICS = (
    "vrp_vol_points", "skew_score", "iv_rank", "term_slope_30_90", "raw_put_skew_vol_points",
    "atm_iv_pct", "butterfly_25d_vol_points", "skew_score_chg_1d", "iv_rank_chg_1d", "volume_spike_ratio",
)
CDS_FIELDS = {
    "cds_5y_bps": "par_spread_bps",
    "cds_change_1d_bps": "change_1d_bps",
    "cds_change_5d_bps": "change_5d_bps",
    "cds_change_30d_bps": "change_30d_bps",
    "slope_1s5s_bps": "slope_1s5s_bps",
    "spread_vs_ig_bps": "spread_vs_ig_bps",
    "merton_residual_bps": "merton_residual_bps",
}
METRIC_FIELDS = {
    **CDS_FIELDS, "composite_stress": "composite_stress_score", "indicator_value": "latest_value",
    "atm_iv_pct": "atm_iv",
}
METRICS = {
    "universe": OPTION_METRICS, "symbol": OPTION_METRICS, "watchlist": OPTION_METRICS,
    "cds": tuple(CDS_FIELDS), "liquidity": ("composite_stress", "indicator_value"),
}


def rule_options(groups):
    return {
        "metrics": METRICS,
        "symbol": settings.tickers,
        "cds": [e["symbol"] for e in settings.cds_entities if e.get("symbol")],
        "liquidity": [{"id": s.id, "zh": s.name_zh, "en": s.name_en} for s in INDICATOR_SPEC_MAP.values()],
        "watchlist": [{"id": g["id"], "name": g["name"]} for g in groups if g["symbols"] is not None],
    }


def rule_error(rule, groups):
    scope, target = rule.scope, rule.target
    if scope not in METRICS or rule.metric not in METRICS[scope]:
        return "invalid_scope_metric"
    if target and not target.strip():
        return "invalid_target"
    if scope == "universe" and target:
        return "unexpected_target"
    if scope == "symbol":
        if not target:
            return "target_required"
        if target not in settings.tickers:
            return "unknown_target"
    if scope == "cds" and target and target != "*" and not any(
        e.get("symbol") == target for e in settings.cds_entities
    ):
        return "unknown_target"
    if scope == "watchlist":
        selected = [g for g in groups if not target or g["id"] == target]
        if target and not selected:
            return "unknown_target"
        if any(g["symbols"] is None for g in selected):
            return "unreadable_watchlist"
    if scope == "liquidity":
        if rule.metric == "composite_stress" and target and target != "composite_stress":
            return "invalid_target"
        if rule.metric == "indicator_value" and target not in INDICATOR_SPEC_MAP:
            return "unknown_target" if target else "target_required"
    if rule.operator not in OPERATORS or not math.isfinite(rule.threshold):
        return "invalid_condition"
    secondary = (rule.secondary_metric, rule.secondary_operator, rule.secondary_threshold)
    if any(v is not None for v in secondary):
        if (scope == "liquidity" or rule.secondary_metric not in METRICS[scope]
                or rule.secondary_operator not in OPERATORS or rule.secondary_threshold is None
                or not math.isfinite(rule.secondary_threshold)):
            return "invalid_secondary_condition"
    return None


def stale_credit(entity):
    if entity.is_stale:
        return True
    if entity.latest_date:
        age = (us_eastern_today() - date.fromisoformat(entity.latest_date)).days
        return not 0 <= age <= settings.CDS_STALE_THRESHOLD_DAYS
    return False


def credit_alerts(entity):
    """Independent credit alerts use the same live freshness check as custom rules."""
    if (entity.category == "benchmark" or entity.status == "unavailable"
            or not entity.latest_date or stale_credit(entity)):
        return []
    alerts = []
    if entity.change_5d_bps is not None and entity.change_5d_bps >= settings.ALERT_CDS_WIDENING_BPS:
        alerts.append("5d")
    if entity.change_30d_bps is not None and entity.change_30d_bps >= settings.ALERT_CDS_WIDENING_30D_BPS:
        alerts.append("30d")
    if entity.is_curve_inverted:
        alerts.append("inverted")
    return alerts


def stale_composite(snapshot):
    # The dashboard score includes each scored card. Never alert on expired contributors.
    return any(c.is_stale and c.stress_score is not None for c in snapshot.indicators)


def _candidates(rule, snapshot, groups):
    """Resolve identities before considering freshness, quality or values."""
    scope, target = rule.scope, rule.target
    if scope == "cds":
        for row in snapshot.entities:
            if target and target != "*":
                if row.symbol.upper() != target:
                    continue
            elif row.category == "benchmark":
                continue
            yield row.symbol, row.latest_date, row, stale_credit(row)
    elif scope == "liquidity":
        if rule.metric == "composite_stress":
            yield "composite_stress", snapshot.as_of_date, snapshot.diagnosis, stale_composite(snapshot)
        else:
            for card in snapshot.indicators:
                if card.id == target:
                    yield card.id, card.latest_date, card, card.is_stale
    else:
        if scope == "symbol":
            symbols = {target}
        elif scope == "watchlist":
            symbols = {s for g in groups if not target or g["id"] == target for s in g["symbols"]}
        else:
            symbols = set(settings.tickers)
        for row in snapshot.items:
            if row.symbol.upper() in symbols:
                yield row.symbol, snapshot.valuation_date, row, snapshot.is_stale


def _condition(row, metric, op, threshold):
    value = getattr(row, METRIC_FIELDS.get(metric, metric), None)
    change = None
    if metric == "merton_residual_bps" and row.merton and row.merton.alert_blocked_by:
        reason = row.merton.alert_blocked_by
        return ("stale" if reason == "expired" else "no_data"), reason
    if metric.startswith("cds_change_"):
        period = metric.split("_")[2]
        change = row.cds_changes.get(period)
        if not change or change.change_bps is None:
            return "no_data", change.reason if change else "missing_comparison"
        value = change.change_bps
    if value is None or not math.isfinite(value):
        return "no_data", "missing_metric"
    if metric == "atm_iv_pct":
        value *= 100
    if not OPERATORS[op](value, threshold):
        return "not_triggered", "threshold_not_met"
    summary = f"{metric}={value:.2f} ({op} {threshold:g})"
    if change:
        summary += f" [{comparison_label(change)}]"
    if metric == "merton_residual_bps" and row.merton:
        summary += f" bp [{row.merton.method_version}, {row.merton.sample_end}, actual − fair]"
    return "triggered", summary


def evaluate_rule(rule, snapshot, groups):
    matches, outcomes = [], {}
    for symbol, day, row, stale in _candidates(rule, snapshot, groups):
        if stale:
            outcomes["stale"] = "expired_observation"
            continue
        if rule.scope == "cds" and (row.status == "unavailable" or row.par_spread_bps is None or not day):
            detail = row.cds_changes.get("1d")
            outcomes["no_data"] = (detail.reason if detail else None) or "no_observation"
            continue
        if not day:
            outcomes["no_data"] = "no_observation"
            continue
        if rule.scope in ("universe", "watchlist", "symbol") and (
            row.status != "valid" or getattr(snapshot, "status_message", None) == "DEMO_MODE"
        ):
            outcomes["no_data"] = "invalid_observation"
            continue
        status, summary = _condition(row, rule.metric, rule.operator, rule.threshold)
        if status == "triggered" and rule.secondary_metric:
            status, second = _condition(row, rule.secondary_metric, rule.secondary_operator, rule.secondary_threshold)
            summary = f"{summary} & {second}" if status == "triggered" else second
        if status != "triggered":
            outcomes[status] = summary
            continue
        matches.append(dict(rule_id=rule.id, rule_name=rule.name, scope=rule.scope, target=symbol,
                            valuation_date=day, metric_summary=summary, severity=rule.severity))

    if matches:
        return matches, "triggered", "threshold_met"
    for state in ("not_triggered", "stale", "no_data"):
        if state in outcomes:
            return [], state, outcomes[state]
    return [], "no_data", "no_observation"
