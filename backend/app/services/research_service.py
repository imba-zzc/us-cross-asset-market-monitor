"""Small, public-only views of replay and scanner evidence. No workspace or settings payloads."""

from datetime import datetime

from ..analytics.similar_regimes import assumed_known, neighbours
from ..db.replay import research_session
from ..models.metrics import BY_ID, OPTION_SOURCE, SCAN_METRICS
from . import replay_service as replay
from .analytics_service import get_cross_asset_divergence


def pair_view(parent, clock, mode, lookback):
    cross = None
    if mode == "revised":
        with research_session(parent, clock, strict=False) as db:
            cross = get_cross_asset_divergence(
                db, lookback_days=lookback, as_of_date=clock.day.isoformat(), scanner="archive"
            )
    return dict(
        version=replay.VERSION,
        as_of_date=clock.day.isoformat(),
        cutoff=clock.cutoff.isoformat(),
        bond_cutoff=clock.bond.isoformat(),
        option_cutoff=clock.options.isoformat(),
        option_source=OPTION_SOURCE,
        mode=mode,
        cross=cross,
        config={"scan_days": lookback},
    )


def context(view):
    return dict(
        version=view["version"],
        as_of_date=view["as_of_date"],
        cutoff=view["cutoff"],
        option_cutoff=view["option_cutoff"],
        bond_cutoff=view["bond_cutoff"],
        lookback_days=view["config"]["scan_days"],
        mode=view["mode"],
        snapshot_id=view.get("snapshot_id"),
        saved_at=view.get("saved_at"),
        fingerprint=view.get("fingerprint"),
        option_source=view["option_source"],
        vintage="eligible_releases_only" if view["mode"] == "strict" else "current_revisions",
    )


def definition(metric):
    return BY_ID[metric].model_dump(
        include={"id", "unit", "method_version", "source", "frequency", "available_at", "missing_policy"}
    )


def _reading(view, row):
    if row is None:
        return None
    metric = row["metric_id"]
    method = BY_ID[metric]
    day = row["observation_date"]
    reason = row["reason"]
    if row["unit"] != method.unit:
        reason = "unit_mismatch"
    elif row["method_version"] != method.method_version or row["source"] != method.source:
        reason = "different_method"
    elif not day:
        reason = reason or "missing_observation_date"
    value = row["value"] if not reason else None
    stamp = row.get("published_at")
    vintage = None
    if metric == "move_index" and view["mode"] == "strict":
        raw = view["readings"].get("liquidity/yahoo_move/input", {})
        if day and raw.get("observation_date") == day and raw.get("value") == value:
            stamp, vintage = raw.get("published_at"), raw.get("vintage_date")
    samples = None
    if row["module"] == "analytics":
        detail = (view.get("cross") or {}).get("scan_archive", {}).get(row["symbol"], {})
        cell = next((c for c in detail.get("cells", {}).values() if c["metric_id"] == metric), {})
        samples = (cell.get("last") or {}).get("count")
    elif metric in ("spot", "cds_5y_bps", "put_25d_iv_pct", "atm_iv_pct", "raw_skew_vol", "move_index"):
        samples = int(value is not None)
    elif metric.startswith("cds_change_") and value is not None:
        samples = 2
    indicator = next(
        (
            item
            for item in view["overview"]["pillars"].get(row["module"], {}).get("indicators", [])
            if not row["symbol"] and item["metric"] == metric
        ),
        {},
    )
    stale = row.get("stale") or indicator.get("state") == "stale"
    basis = row.get("basis")
    term = basis[0] if metric == "iv_rank" and isinstance(basis, list) else basis
    if row["module"] == "analytics" and isinstance(basis, list):
        term = basis[-1]
    if value is None:
        kind = "unknown"
    elif row["module"] == "analytics" or "percentile" in metric:
        kind = "statistical_inference"
    elif (row["module"] == "options" and metric != "spot") or metric == "cta_position_pct":
        kind = "model_estimate"
    else:
        kind = "fact"
    samples = indicator.get("sample_count", samples)
    return dict(
        module=row["module"],
        symbol=row["symbol"] or None,
        metric_id=metric,
        observation_date=day,
        baseline_date=row.get("baseline_date"),
        known_at=stamp,
        knowledge="verified_publication" if stamp else "day_vintage" if vintage else "timestamp_unavailable",
        vintage_date=vintage,
        unit=method.unit,
        method_version=method.method_version,
        source=method.source,
        kind=kind,
        value=value,
        reason=reason,
        samples=samples,
        sample_reason="count_not_retained" if samples is None else None,
        coverage=row.get("coverage", indicator.get("coverage")),
        term_method=term if term in ("single_expiry", "constant_maturity_total_variance") else None,
        rank_source=basis[1] if metric == "iv_rank" and isinstance(basis, list) else None,
        quality="unavailable" if value is None else "stale" if stale else "available",
    )


def _matches(row, metric, symbol):
    return (
        row["metric_id"] in BY_ID
        and (not metric or row["metric_id"] == metric)
        and (not symbol or row["symbol"] == symbol)
    )


def provenance(view, metric, symbol):
    rows = [
        _reading(view, row)
        for row in view["readings"].values()
        if _matches(row, metric, symbol) and row["symbol"] == (symbol or "")
    ]
    row = rows[0] if rows else None
    # The original alert lives in the replay's pair archive, separately from rolling scanner readings.
    if metric == "divergence_z" and symbol:
        pair = next(
            (
                p
                for p in (view.get("cross") or {}).get("pairs", [])
                if symbol in (p["cds_symbol"], p["option_symbol"])
            ),
            None,
        )
        if pair:
            d = pair["divergence"]
            row = _reading(
                view,
                dict(
                    module="analytics",
                    symbol=symbol,
                    metric_id=metric,
                    observation_date=d["last_pair_date"],
                    value=d["evidence"]["divergence_z"],
                    unit=d["unit"],
                    source=BY_ID[metric].source,
                    method_version=d["method_version"],
                    reason=d["reason"] or d["z_reason"],
                ),
            )
            row["samples"] = d["sample_count"]
            row["sample_reason"] = None
    reason = row["reason"] if row else "not_in_projection"
    if not row and view["mode"] == "strict":
        reason = "vintage_unavailable"
    return dict(clock=context(view), definition=definition(metric), reading=row, reason=reason)


def comparison(a, b, metric, symbol, limit):
    diff = replay.compare(a, b)
    rows = []
    for pair in diff["readings"].values():
        row = pair["a"] or pair["b"]
        if not _matches(row, metric, symbol):
            continue
        left, right = _reading(a, pair["a"]), _reading(b, pair["b"])
        reason = pair["reason"]
        for item in (left, right):
            if item and item["reason"] in ("different_method", "unit_mismatch"):
                reason = item["reason"]
        unit = BY_ID[row["metric_id"]].unit
        rows.append(
            dict(
                a=left,
                b=right,
                delta=None if reason else pair["delta"],
                reason=reason,
                delta_unit="percentage points" if unit == "percent" else unit,
            )
        )
    rows.sort(
        key=lambda item: (
            item["delta"] is None,
            not any(r and r["value"] is not None for r in (item["a"], item["b"])),
        )
    )
    return dict(
        a=context(a),
        b=context(b),
        version=diff["version"],
        rows=rows[:limit],
        total=len(rows),
        reason=None if rows else "not_in_projection",
    )


def _cell(pair, cross, axis):
    audit = cross["scan_archive"][pair["cds_symbol"]]
    cell = audit["cells"][axis]
    last = cell["last"] or {}
    stamp = assumed_known(cell["last_date"])
    return dict(
        option_symbol=pair["option_symbol"],
        cds_symbol=pair["cds_symbol"],
        mapping=pair["mapping"],
        latest_option_date=pair["latest_option_date"],
        latest_cds_date=pair["latest_cds_date"],
        assumed_known_at=stamp.isoformat() if stamp else None,
        expires_on=audit["expires_on"],
        term_method=cell["term_method"],
        metric_id=cell["metric_id"],
        method_version=cell["method_version"],
        state=cell["state"],
        current_gap=cell["current_gap"],
        reason=cell["reason"],
        last_date=cell["last_date"],
        count=cell["count"],
        sessions=cell["sessions"],
        coverage=cell["coverage"],
        samples=last.get("count", 0),
        cds_z=last.get("cds_z"),
        pressure_z=last.get("pressure_z"),
        cds_bps=last.get("cds_bps"),
        axis=last.get("value"),
        correlation=last.get("correlation"),
        change_count=last.get("change_count"),
        percentile=cell["percentile"],
        percentile_samples=cell["percentile_samples"],
        exclusions=cell["exclusions"],
    )


def scan(view, symbol, axis, limit):
    cross = view.get("cross") or {}
    pairs = [
        pair
        for pair in cross.get("pairs", [])
        if not symbol or symbol in (pair["option_symbol"], pair["cds_symbol"])
    ]
    cells = [_cell(p, cross, axis) for p in pairs if p["cds_symbol"] in cross.get("scan_archive", {})]
    cells.sort(key=lambda c: (c["current_gap"] is None, -abs(c["current_gap"] or 0), c["cds_symbol"]))
    reason = None
    if not cells:
        reason = (
            "joint_vintages_missing"
            if view["mode"] == "strict"
            else "missing_scanner_archive"
            if pairs
            else "no_pair"
        )
    return dict(
        clock=context(view),
        definition=definition(SCAN_METRICS[axis]),
        axis=definition(axis),
        credit=definition("cds_5y_bps"),
        config=cross.get("scan_config"),
        cells=cells[:limit],
        total=len(cells),
        reason=reason,
    )


def _rules(decision):
    """Explain recorded triggers (including opposing triggers) without reclassifying a signal."""
    t, e = decision["thresholds"], decision["evidence"]
    direction, triggers = decision["direction"], decision["triggers"]
    gap = e["divergence_z"]
    tests = [
        ("z_credit", "credit", "divergence_z", ">=", gap, t["class_abs_z"]),
        ("z_options", "options", "divergence_z", "<=", gap, -t["class_abs_z"]),
        ("critical_abs_z", decision["critical_direction"], "divergence_z", "abs>=", gap, t["critical_abs_z"]),
        ("cds_5d_and_iv_rank", "credit", "cds_change_5d_bps", ">=", e["cds_change_5d_bps"], t["cds_5d_bps"]),
        ("cds_5d_and_iv_rank", "credit", "iv_rank", "<", e["iv_rank"], t["iv_rank_below"]),
    ]
    rules = []
    for key, side, metric, op, actual, threshold in tests:
        reason = decision["reason"]
        if actual is None:
            reason = reason or (decision["z_reason"] if metric == "divergence_z" else "missing_input")
        elif key == "cds_5d_and_iv_rank" and (e["iv_rank"] is None or e["cds_change_5d_bps"] is None):
            reason = reason or "missing_input"
        fired = None if reason else key in triggers
        stance = (
            "unknown"
            if fired is None
            else "not_triggered"
            if not fired
            else "counter"
            if direction in ("credit", "options") and side != direction
            else "support"
        )
        rules.append(
            dict(
                rule=key,
                metric_id=metric,
                unit=BY_ID[metric].unit,
                operator=op,
                actual=actual,
                threshold=threshold,
                triggered=fired,
                stance=stance,
                reason=reason,
            )
        )
    return rules


def explain(view, symbol):
    data = scan(view, symbol, "put_25d_iv_pct", 1)
    decision = None
    if data["cells"]:
        cell = data["cells"][0]
        pair = next(p for p in view["cross"]["pairs"] if p["cds_symbol"] == cell["cds_symbol"])
        decision = pair["divergence"]
        data["reason"] = decision["reason"]
    return dict(**data, decision=decision, rules=_rules(decision) if decision else [])


def similar(view, symbol, axis, limit):
    data = scan(view, symbol, axis, 1)
    matches = None
    if data["cells"]:
        issuer = data["cells"][0]["cds_symbol"]
        cell = view["cross"]["scan_archive"][issuer]["cells"][axis]
        matches = neighbours(cell, data["config"], axis, datetime.fromisoformat(view["cutoff"]), limit)
        data["reason"] = matches["reason"]
    return dict(**data, matches=matches)
