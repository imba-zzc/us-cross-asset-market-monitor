"""One read-only projection for all research routes. Snapshots contain outputs, never ORM references."""

from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4
import zlib

from ..analytics.cds_changes import cds_changes, exclusion
from ..analytics.liquidity_metrics import build_liquidity_dashboard
from ..analytics.overview_signals import rank_signals
from ..analytics.quality import finite_or_none, positive
from ..config import settings, VALUATION_METHOD_VERSION
from ..db.cds_repository import get_cds_observations
from ..db.liquidity_repository import get_liquidity_series_map, known_macro_series
from ..db.models import IndexConstituentSnapshotDB, ResearchSnapshotDB
from ..db.replay import ResearchClock, research_session
from ..db.score_projection import ScorePolicy
from ..models.liquidity import MacroVintage
from ..models.metrics import BY_ID, OPTION_SOURCE
from .analytics_service import get_tri_pillar_overview
from .cds_service import load_cds_entity_configs
from .overview_service import assemble_overview
from .positioning_service import positioning_service
from .valuation_service import valuation_service

VERSION = "research-close-v1"
LIMITS = {
    "liquidity": "publication_or_vintage_missing",
    "valuation": "constituents_prices_fx_not_versioned",
    "credit": "tape_and_rate_vintages_missing",
    "options": "quote_release_and_vintage_missing",
    "positioning": "futures_and_report_vintages_missing",
    "analytics": "joint_vintages_missing",
}


def _encode(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def _digest(data):
    return hashlib.sha256(_encode(data)).hexdigest()


def _configuration(db, strict, lookback):
    # Deliberate allowlist. Never serialize Settings, a provider or a workspace record.
    parameters = (
        "MIN_DTE",
        "MAX_DTE",
        "TARGET_DTE",
        "MIN_OPTION_MID",
        "MAX_RELATIVE_SPREAD",
        "MAX_DELTA_DISTANCE",
        "MAX_DELTA_BRACKET_WIDTH",
        "TARGET_PUT_DELTA",
        "TARGET_CALL_DELTA",
        "SCANNER_WINDOW_SESSIONS",
        "SCANNER_GAP_Z",
        "CROSS_ASSET_MIN_PAIRS",
        "CDS_RECOVERY_RATE",
        "CDS_ANCHOR_MAX_AGE_DAYS",
        "CDS_STALE_THRESHOLD_DAYS",
        "VALUATION_SHARE_MAX_FACTOR",
        "VALUATION_SHARE_CONFIRM_FACTOR",
        "VALUATION_STALE_DAYS",
        "POSITIONING_CTA_STALE_DAYS",
        "POSITIONING_CFTC_STALE_DAYS",
        "LIQUIDITY_STALE_DAILY_DAYS",
        "LIQUIDITY_STALE_WEEKLY_DAYS",
        "LIQUIDITY_STALE_MONTHLY_DAYS",
        "OPTIONS_MAX_SESSIONS",
        "CREDIT_MAX_SESSIONS",
        "LIQUIDITY_MAX_SESSIONS",
        "DIVERGENCE_IV_RANK_BELOW",
        "DIVERGENCE_CLASS_Z",
        "OVERVIEW_HISTORY_DAYS",
        "OVERVIEW_RANK_MIN",
        "OVERVIEW_TREND_POINTS",
        "RADAR_TERM_SCALE_VOL",
        "CONSTANT_MATURITY_ENABLED",
        "TERM_TARGET_DTE",
        "TERM_MIN_DTE",
        "TERM_MAX_DTE",
        "CDS_TARGET_TENOR_MIN_YEARS",
        "CDS_TARGET_TENOR_MAX_YEARS",
        "VALUATION_MAX_YEARS",
    )
    thresholds = {
        k: getattr(settings, k)
        for k in type(settings).model_fields
        if k in parameters
        or k.startswith(("PILLAR_", "BREADTH_", "ALERT_"))
        and isinstance(getattr(settings, k), (float, int))
    }
    config = dict(
        thresholds=thresholds,
        scan_days=lookback,
        liquidity=settings.liquidity_thresholds,
        valuation_basis="point_in_time/ex_financials/5y",
        report_mode="futures_only",
        valuation_method=VALUATION_METHOD_VERSION,
    )
    if not strict:
        members = defaultdict(list)
        row = IndexConstituentSnapshotDB
        for index, cik, ticker in db.query(row.index_id, row.cik, row.ticker).order_by(
            row.index_id, row.cik
        ):
            members[index].append((cik, ticker))
        config.update(
            options=asdict(ScorePolicy.current()),
            symbols=sorted(settings.tickers),
            credit=sorted(c.symbol for c in load_cds_entity_configs()),
            roster={key: _digest(ids) for key, ids in members.items()},
        )
    return config


def _readings(
    db, overview, records, liquidity, positioning, cross, raw, strict, reports
):
    rows = {}

    def add(
        module,
        metric,
        value,
        day,
        symbol="",
        *,
        method=None,
        reason=None,
        label=None,
        **details,
    ):
        value = finite_or_none(value)
        if label is None:
            definition = BY_ID[metric]
            label = (
                definition.name_zh,
                definition.name_en,
                definition.unit,
                definition.source,
            )
            method = method or definition.method_version
        zh, en, unit, source = label
        if value is None:
            reason = reason or (LIMITS[module] if strict else "missing_or_rejected")
        key = f"{module}/{symbol}/{metric}"
        rows[key] = dict(
            module=module,
            metric_id=metric,
            symbol=symbol,
            name_zh=zh,
            name_en=en,
            unit=unit,
            source=source,
            method_version=method,
            value=value,
            observation_date=day,
            reason=reason,
            **details,
        )

    macro_sources = sorted(
        {
            (sid, p.source, getattr(p, "method_version", "macro-latest-v1"))
            for sid, points in raw.items()
            for p in points
        }
    )
    macro_basis = _digest(macro_sources)
    terms = {sym: r.term_method for sym, r in sorted(records.items())}
    for module, pillar in overview["pillars"].items():
        for metric, value in pillar["metrics"].items():
            day = overview["market_pulse_dates"].get(metric)
            info = {}
            if module == "liquidity":
                info["basis"] = macro_basis
            if module == "valuation":
                index = metric.split("_")[0].upper()
                day = next(
                    i["date"] for i in pillar["indicators"] if i["symbol"] == index
                )
                info["basis"] = VALUATION_METHOD_VERSION
            if module == "options":
                sym = metric.split("_")[0].upper()
                info["basis"] = (
                    terms.get(sym) if sym in ("SPY", "QQQ") else _digest(terms)
                )
            if metric.startswith("cftc_"):
                day = positioning.metadata.cftc_as_of_date
                info["published_at"] = reports.get(day)
                if not day and not strict:
                    info["reason"] = "report_publication_unverified"
            add(module, metric, value, day, **info)
    for card in liquidity.indicators:
        add(
            "liquidity",
            "indicator_" + card.id,
            card.latest_value,
            card.latest_date,
            card.id,
            method="liquidity-indicator-v1",
            label=(card.name_zh, card.name_en, card.unit, card.source_name),
            stale=card.is_stale,
            basis=macro_basis,
        )
    for sid, points in sorted(raw.items()):
        if not points:
            continue
        pt = points[-1]
        audit = pt.model_dump(
            mode="json",
            include={"published_at", "vintage_date", "revision_id", "received_at"},
        )
        add(
            "liquidity",
            "input",
            pt.value,
            pt.obs_date,
            sid,
            method=pt.method_version
            if isinstance(pt, MacroVintage)
            else "macro-latest-v1",
            label=("原始观测", "Raw observation", "source", pt.source),
            **audit,
        )

    if not strict:
        for sym in sorted(set(settings.tickers)):
            r = records.get(sym)
            for metric, field in (
                ("atm_iv_pct", "atm_iv"),
                ("put_25d_iv_pct", "put_25d_iv"),
                ("raw_skew_vol", "raw_put_skew_vol_points"),
                ("iv_rank", "iv_rank"),
                ("spot", "underlying_price"),
            ):
                v = getattr(r, field, None)
                if metric.endswith("_iv_pct"):
                    v = 100 * v if positive(v) else None
                if metric == "spot" and not positive(v):
                    v = None
                basis = getattr(r, "term_method", None)
                if metric == "iv_rank" and r:
                    basis = [basis, r.range_source]
                if metric == "spot" and r:
                    basis = r.underlying_price_source
                add(
                    "options",
                    metric,
                    v,
                    r.valuation_date if r else None,
                    sym,
                    basis=basis,
                )
            if r:
                score_basis = (
                    r.skew_range_source
                    if r.skew_score_method == "52w_rank"
                    else _digest(terms)
                )
                add(
                    "options",
                    "skew_score",
                    r.skew_score,
                    r.valuation_date,
                    sym,
                    method=r.skew_score_method,
                    basis=[r.term_method, score_basis],
                    label=("偏度评分", "Skew score", "0-100", OPTION_SOURCE),
                )
        histories = defaultdict(list)
        for item in get_cds_observations(
            db, end_date=overview["evaluated_on"], include_sample_trades=False
        ):
            histories[item.symbol].append(item)
        for entity in load_cds_entity_configs():
            history = histories[entity.symbol]
            last = next((r for r in reversed(history) if not exclusion(r)), None)
            add(
                "credit",
                "cds_5y_bps",
                last.par_spread_bps if last else None,
                last.trade_date if last else None,
                entity.symbol,
                basis=last.method_version if last else None,
                reason=exclusion(history[-1]) if history and not last else None,
            )
            for window, change in cds_changes(history).items():
                add(
                    "credit",
                    f"cds_change_{window}_bps",
                    change.change_bps,
                    change.end_date,
                    entity.symbol,
                    reason=change.reason,
                    baseline_date=change.baseline_date,
                )
        for card in positioning.cta_contracts:
            add(
                "positioning",
                "cta_position_pct",
                card.cta_position_pct,
                card.as_of_date,
                card.symbol,
            )
        for card in positioning.cftc_contracts:
            add(
                "positioning",
                "cftc_contract_percentile_3y",
                card.percentile_3y,
                card.report_date,
                card.symbol,
                method="cftc-contract-v1",
                basis=[card.report_type, card.focus_group, card.stat_unit],
                label=(
                    "CFTC 合约三年分位",
                    "CFTC contract 3Y percentile",
                    "percent",
                    "CFTC futures-only",
                ),
                published_at=reports.get(card.report_date),
                stale=card.is_stale,
                reason=None if card.report_date else "report_publication_unverified",
            )
        for pair in (cross or {}).get("pairs", []):
            for key, cell in pair["scan"].items():
                add(
                    "analytics",
                    cell["metric_id"],
                    cell["current_gap"],
                    cell["last_date"],
                    pair["cds_symbol"],
                    basis=[
                        pair["option_symbol"],
                        pair["mapping"],
                        pair["term_method"] if key != "spot" else key,
                    ],
                    reason=cell["reason"],
                    coverage=cell["coverage"],
                )
    return rows, macro_sources


def project(parent, clock: ResearchClock, mode, lookback):
    strict = mode == "strict"
    day = clock.day.isoformat()
    with research_session(parent, clock, strict) as db:
        reports = {} if strict else clock.published_reports()
        raw = (
            known_macro_series(db, clock.cutoff)
            if strict
            else get_liquidity_series_map(db, end_date=day)
        )
        tri = get_tri_pillar_overview(
            db,
            lookback_days=settings.OVERVIEW_HISTORY_DAYS,
            as_of_date=day,
            macro_inputs=raw,
        )
        valuation = valuation_service.get_dashboard(db, as_of_date=clock.day)
        positioning = positioning_service.get_dashboard(
            db, as_of_date=clock.day, published_reports=set(reports)
        )
        liquidity = build_liquidity_dashboard(
            raw,
            today=clock.day,
            thresholds_override=settings.liquidity_thresholds,
            stale_daily=settings.LIQUIDITY_STALE_DAILY_DAYS,
            stale_weekly=settings.LIQUIDITY_STALE_WEEKLY_DAYS,
            stale_monthly=settings.LIQUIDITY_STALE_MONTHLY_DAYS,
        )
        overview, records, signals, cross = assemble_overview(
            db, tri, valuation, positioning, liquidity, lookback, scanner="archive"
        )
        if strict:
            # A single as-known vintage cannot establish a series of earlier public knowledge states.
            for pillar in overview["pillars"].values():
                pillar.pop("trend", None)
        overview.update(
            lookback_days=lookback,
            option_source=OPTION_SOURCE,
            signals=rank_signals(signals, None, None, len(signals)),
            metric_definitions={k: m.model_dump(mode="json") for k, m in BY_ID.items()},
        )
        readings, macro_sources = _readings(
            db, overview, records, liquidity, positioning, cross, raw, strict, reports
        )
        config = _configuration(db, strict, lookback)
        config["report_publications"] = reports
        config["macro_sources"] = macro_sources
        coverage = {
            key: pillar["coverage"] for key, pillar in overview["pillars"].items()
        }
        warnings = (
            LIMITS
            if strict
            else {
                "options": "current_universe",
                "credit": "recomputed_tape_date",
                "liquidity": "latest_revisions",
                "valuation": "current_constituents",
                "positioning": "verified_releases_only",
                "analytics": "current_universe",
            }
        )
        return dict(
            version=VERSION,
            mode=mode,
            as_of_date=day,
            cutoff=clock.cutoff.isoformat(),
            equity_cutoff=clock.equity.isoformat(),
            option_cutoff=clock.options.isoformat(),
            bond_cutoff=clock.bond.isoformat(),
            option_source=OPTION_SOURCE,
            config=config,
            coverage=coverage,
            warnings=warnings,
            overview=overview,
            readings=readings,
            cross=cross,
        )


def freeze(db, data):
    row = ResearchSnapshotDB(
        id=uuid4().hex,
        as_of_date=data["as_of_date"],
        mode=data["mode"],
        saved_at=datetime.now(timezone.utc).isoformat(),
        payload=zlib.compress(_encode(data)),
    )
    summary = dict(
        id=row.id, as_of_date=row.as_of_date, mode=row.mode, saved_at=row.saved_at
    )
    db.add(row)
    db.commit()
    return summary


def load_snapshot(db, identifier):
    record = db.get(ResearchSnapshotDB, identifier)
    if not record:
        return None
    return dict(
        json.loads(zlib.decompress(record.payload)),
        snapshot_id=record.id,
        saved_at=record.saved_at,
    )


def _policy(config, item):
    """Only compare settings used by the metric. A different scanner window cannot change a CDS print."""
    module = item["module"]
    keys, prefixes = {
        "options": (
            ("options", "symbols"),
            (
                "BREADTH_",
                "SKEW_",
                "IV_",
                "MIN_",
                "MAX_",
                "TARGET_",
                "TERM_",
                "CONSTANT_MATURITY_",
                "OPTIONS_",
            ),
        ),
        "credit": (("credit",), ("CDS_", "CREDIT_")),
        "positioning": (("report_mode",), ("POSITIONING_",)),
        "liquidity": (("liquidity",), ("LIQUIDITY_",)),
        "valuation": (("valuation_basis", "valuation_method"), ("VALUATION_",)),
        "analytics": (
            ("scan_days", "symbols", "credit"),
            ("SCANNER_", "CROSS_ASSET_", "CDS_", "OPTIONS_"),
        ),
    }[module]
    if any(k not in config for k in (*keys, "thresholds")):
        return None
    policy = {k: config[k] for k in keys}
    policy["settings"] = {
        k: v for k, v in config["thresholds"].items() if k.startswith(prefixes)
    }
    if module == "valuation":
        index = item["metric_id"].split("_")[0].upper()
        policy["members"] = config.get("roster", {}).get(index)
    return policy


def _compatibility(a, b, left, right):
    if not left or not right or left["value"] is None or right["value"] is None:
        return "missing_value"
    if any(not item.get("observation_date") for item in (left, right)):
        return "missing_value"
    if not all(
        item.get("source") and item["source"] != "unknown" for item in (left, right)
    ):
        return "missing_method"
    if a["mode"] != b["mode"]:
        return "different_mode"
    if not a.get("version") or a["version"] != b.get("version"):
        return "different_method"
    if not left.get("method_version") or not right.get("method_version"):
        return "missing_method"
    if any(
        left.get(k) != right.get(k)
        for k in ("method_version", "source", "unit", "basis")
    ):
        return "different_method"
    if "basis" in left and (
        not left["basis"] or isinstance(left["basis"], list) and not all(left["basis"])
    ):
        return "missing_method"
    if not a.get("config") or not b.get("config"):
        return "missing_method"
    if left["module"] == "valuation":
        index = left["metric_id"].split("_")[0].upper()
        if not all(view["config"].get("roster", {}).get(index) for view in (a, b)):
            return "missing_roster"
    policy_a, policy_b = _policy(a["config"], left), _policy(b["config"], right)
    if not policy_a or not policy_b:
        return "missing_method"
    if policy_a != policy_b:
        return "different_config"
    return None


def compare(a, b):
    rows = {}
    for key in sorted(a["readings"].keys() | b["readings"].keys()):
        left, right = a["readings"].get(key), b["readings"].get(key)
        reason = _compatibility(a, b, left, right)
        rows[key] = dict(
            a=left,
            b=right,
            reason=reason,
            delta=None if reason else finite_or_none(right["value"] - left["value"]),
        )
    return dict(
        version="research-difference-v1",
        a=a["as_of_date"],
        b=b["as_of_date"],
        readings=rows,
        fingerprint_a=a.get("fingerprint"),
        saved_at_b=b.get("saved_at"),
        mode_b=b["mode"],
    )
