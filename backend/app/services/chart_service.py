"""Read-only local series adapters for cross-chart-v1."""

from datetime import datetime, timedelta

from ..analytics.cds_changes import exclusion
from ..analytics.charts import grid, display, paired
from ..analytics.liquidity_series import compute_derived_series_map
from ..analytics.market_calendar import US_EASTERN, us_eastern_today
from ..analytics.positioning_engine import (
    build_equity_aggregate_cftc_series,
    EQUITY_FUTURES,
)
from ..analytics.quality import finite_or_none, positive
from ..config import settings, CHART_VERSION
from ..db.cds_repository import get_cds_observations
from ..db.liquidity_repository import known_macro_series, get_liquidity_series_map, historical_macro_series
from ..db.models import OptionSkewRecordDB
from ..db.positioning_repository import get_cta_series_map, get_cftc_series_map
from ..db.replay import ResearchClock, research_session
from ..db.score_projection import MOCK_PROVIDER_PREFIX
from ..db.valuation_repository import get_index_valuation_series_map
from ..models.metrics import BY_ID
from .calendar_service import list_calendar_events
from .cds_service import load_cds_entity_configs
from .replay_service import LIMITS, load_snapshot
from .workspace_service import annotation_rows

PRESETS = [
    ["cds_5y_bps:ORCL", "put_25d_iv_pct:ORCL"],
    ["fed_net_liquidity_t:WALCL", "spx_index_price:SPX"],
    ["cta_position_pct:US_EQ_COMP", "cftc_net_notional_b:CFTC"],
]
OPTIONS = ("put_25d_iv_pct", "atm_iv_pct", "raw_skew_vol", "spot")
MACRO = ("fred_walcl", "fred_wtregen", "fred_rrpontsyd", "yahoo_move")


def chart_catalog():
    items = {}

    def add(module, calendar, symbol, key):
        ref = f"{key}:{symbol}"
        items[ref] = dict(
            key=ref,
            module=module,
            calendar=calendar,
            symbol=symbol,
            **BY_ID[key].model_dump(mode="json"),
        )

    add("liquidity", "fed", "WALCL", "fed_net_liquidity_t")
    add("liquidity", "equity", "MOVE", "move_index")
    for symbol in sorted(set(settings.tickers) | {"ORCL"}):
        for key in OPTIONS:
            add("options", "equity", symbol, key)
    for symbol in sorted({e.symbol for e in load_cds_entity_configs()} | {"ORCL"}):
        add("credit", "bond", symbol, "cds_5y_bps")
    for symbol in ("SPX", "NDX", "DJI"):
        for field in ("index_price", "pe", "fcf_yield_pct"):
            add("valuation", "week_close", symbol, f"{symbol.lower()}_{field}")
    add("positioning", "equity", "US_EQ_COMP", "cta_position_pct")
    add("positioning", "cftc", "CFTC", "cftc_net_notional_b")
    return items


def selected(params, catalog=None):
    if catalog is None:
        catalog = chart_catalog()
    if any(key not in catalog for key in params.series):
        raise ValueError("unsupported_series")
    return [catalog[key] for key in params.series]


def _release(events, stamp, title, title_zh):
    if stamp:
        d = datetime.fromisoformat(stamp).astimezone(US_EASTERN).date()
        events.append(
            dict(
                date=d.isoformat(),
                kind="published",
                title=title,
                title_zh=title_zh,
                stamp=stamp,
            )
        )


def _overlays(db, items, start, end):
    symbols = {s["symbol"] for s in items}
    scopes = symbols | {"GLOBAL"} | {s["module"].upper() for s in items}
    if "CREDIT" in scopes:
        scopes.add("CDS")
    schedule = list_calendar_events(
        db, days_back=(us_eastern_today() - start).days, read_only=True
    )
    events = [
        dict(
            date=e["event_date"],
            kind="planned",
            title=e["title"],
            title_zh=e["title_zh"],
        )
        for e in schedule["items"]
        if not e["symbol"] or e["symbol"] in symbols
    ]
    for row in annotation_rows(db, scopes, start.isoformat(), end.isoformat()):
        events.append(
            dict(
                date=row.event_date,
                kind="annotation",
                title=row.label,
                title_zh=row.label,
            )
        )
    return events


def _macro(db, mode, clock, start, end, items, events):
    strict = mode == "strict"
    if strict:
        raw = known_macro_series(db, clock.cutoff)
    elif mode == "revised":
        raw = historical_macro_series(db, clock.cutoff, MACRO, start, end)
    else:
        raw = get_liquidity_series_map(db, MACRO, start, end)
    # The dashboard permits older TGA / RRP components. Require exact inputs for the chart.
    dates = {
        sid: {
            p.obs_date for p in raw.get(sid, []) if finite_or_none(p.value) is not None
        }
        for sid in MACRO
    }
    derived = compute_derived_series_map({sid: raw.get(sid, []) for sid in MACRO})
    for item in items:
        fed = item["calendar"] == "fed"
        ids = MACRO[:3] if fed else MACRO[3:]
        exact = set.intersection(*(dates[sid] for sid in ids))
        points = derived["fed_net_liquidity" if fed else "move_index"]
        item["values"] = {p.obs_date: p.value for p in points if p.obs_date in exact}
        if strict:
            for sid in ids:
                for p in raw.get(sid, []):
                    if start <= p.obs_date <= end and p.published_at:
                        label = f"{sid} · {p.obs_date}"
                        _release(events, p.published_at.isoformat(), label, label)


def _options(db, items, start, end):
    row = OptionSkewRecordDB
    q = (
        db.query(
            row.symbol,
            row.valuation_date,
            row.term_method,
            row.underlying_price,
            row.atm_iv,
            row.put_25d_iv,
            row.raw_put_skew_vol_points,
        )
        .filter(
            row.symbol.in_({i["symbol"] for i in items}),
            row.valuation_date.between(start, end),
            ~row.provider.startswith(MOCK_PROVIDER_PREFIX),
            row.status == "valid",
        )
        .order_by(row.valuation_date.desc())
    )
    for sym, day, term, price, atm, put, skew in q:
        values = dict(
            spot=price if positive(price) else None,
            raw_skew_vol=skew,
            atm_iv_pct=100 * atm if positive(atm) else None,
            put_25d_iv_pct=100 * put if positive(put) else None,
        )
        for item in items:
            key = item["id"]
            if sym != item["symbol"]:
                continue
            if key != "spot" and item.setdefault("term_method", term) != term:
                item["warning"] = "different_term_method"
                continue
            item["values"][day] = values[key]


def _read(db, params, clock, start, end, items, events):
    strict = params.mode == "strict"
    first, last = start.isoformat(), end.isoformat()

    def group(module):
        return [s for s in items if s["module"] == module]

    if macro := group("liquidity"):
        _macro(db, params.mode, clock, first, last, macro, events)
    if strict:
        return
    if opts := group("options"):
        _options(db, opts, first, last)
    for item in group("credit"):
        history = get_cds_observations(
            db, first, last, item["symbol"], include_sample_trades=False
        )
        item["values"] = {
            p.trade_date: p.par_spread_bps for p in history if not exclusion(p)
        }
    if indices := group("valuation"):
        history = get_index_valuation_series_map(db, start_date=first, end_date=last)
        for item in indices:
            field = item["id"].split("_", 1)[1]
            item["values"] = {
                p.obs_date: getattr(p, field) for p in history.get(item["symbol"], [])
            }
    for item in group("positioning"):
        sym = item["symbol"]
        if sym == "CFTC":
            reports = clock.published_reports()
            verified = set(reports) if params.mode == "revised" else None
            rows = get_cftc_series_map(
                db, start_date=first, symbols=EQUITY_FUTURES, published_reports=verified
            )
            for p in build_equity_aggregate_cftc_series(rows):
                if p.report_date > last:
                    continue
                item["values"][p.report_date] = p.lev_funds_net_notional_b
                stamp = reports.get(p.report_date)
                _release(
                    events, stamp, f"CFTC · {p.report_date}", f"CFTC · {p.report_date}"
                )
                if not stamp:
                    item["warning"] = "report_date_only"
            if verified is not None and not item["values"]:
                item["warning"] = "report_publication_unverified"
        else:
            history = get_cta_series_map(db, first, [sym], end_date=last)
            item["values"] = {
                p.obs_date: p.cta_position_pct for p in history.get(sym, [])
            }


def _archive(snapshot, items):
    """Use only retained, correctly identified readings and scanner observations."""
    cross = snapshot.get("cross") or {}
    for item in items:
        key, sym, module = item["id"], item["symbol"], item["module"]
        symbol = sym if module in ("options", "credit") else ""
        reading = snapshot["readings"].get(f"{module}/{symbol}/{key}")
        item["warning"] = "snapshot_partial"
        # The aggregate liquidity card can contain carried components without their dates.
        if item["calendar"] == "fed":
            continue
        if (
            reading
            and reading["unit"] == item["unit"]
            and reading["method_version"] == item["method_version"]
        ):
            if reading.get("observation_date"):
                item["values"][reading["observation_date"]] = reading["value"]
        if module not in ("options", "credit"):
            continue
        for pair in cross.get("pairs", []):
            if sym != pair["cds_symbol" if module == "credit" else "option_symbol"]:
                continue
            archive = cross.get("scan_archive", {}).get(pair["cds_symbol"], {})
            cell = archive.get("cells", {}).get("spot" if module == "credit" else key, {})
            terms = archive.get("option_terms")
            if module == "options" and key != "spot":
                # Select the last valid option row in the chart range, just as _options does.
                item["term_method"] = (
                    next((terms[d] for d in reversed(item["dates"]) if d in terms), None)
                    if terms is not None else cell.get("term_method")
                )
            for p in cell.get("points", []):
                if module == "credit":
                    item["values"][p["date"]] = p["cds_bps"]
                    continue
                if key != "spot":
                    # Older snapshots prove a tenor match only for eligible pairs.
                    if terms is None and p["exclusion"]:
                        continue
                    if terms is not None and terms.get(p["date"]) != item["term_method"]:
                        continue
                item["values"][p["date"]] = p["value"]


def chart(parent, params):
    items = selected(params)
    day = params.as_of_date or us_eastern_today()
    if day.year < 1900:
        raise ValueError("invalid_research_date")
    end = params.end or day
    start = params.start or end - timedelta(days=params.days - 1)
    if end > day or start.year < 1900:
        raise ValueError("invalid_range")
    events = []
    for item in items:
        item["values"] = {}
        item["dates"] = grid(start, end, item["calendar"])
    mode = params.mode
    if mode == "snapshot":
        snapshot = load_snapshot(parent, params.snapshot_id)
        if not snapshot or snapshot["as_of_date"] != day.isoformat():
            raise ValueError("invalid_snapshot")
        _archive(snapshot, items)
        mode, cutoff, option_cutoff = (
            snapshot["mode"],
            snapshot["cutoff"],
            snapshot["option_cutoff"],
        )
    else:
        clock = ResearchClock.at(day)
        cutoff, option_cutoff = clock.cutoff.isoformat(), clock.options.isoformat()
        with research_session(parent, clock, mode == "strict") as db:
            if params.events and mode == "latest":
                events = _overlays(db, items, start, end)
            _read(db, params, clock, start, end, items, events)
    minimum = settings.CROSS_ASSET_MIN_PAIRS
    for item in items:
        item["values"] = {
            d: finite_or_none(item["values"].get(d)) for d in item["dates"]
        }
        if all(v is None for v in item["values"].values()):
            if params.snapshot_id:
                item["reason"] = "snapshot_missing"
            elif mode == "strict":
                item["reason"] = LIMITS[item["module"]]
            elif item.get("warning") == "report_publication_unverified":
                item["reason"] = item.pop("warning")
            else:
                item["reason"] = "missing_or_rejected"
        item["points"], item["base_date"] = display(
            item["dates"], item["values"], params, minimum
        )
    pair = paired(items[0], items[1], params, minimum) if len(items) > 1 else None
    for item in items:
        del item["dates"], item["values"]
    return dict(
        version=CHART_VERSION,
        params=params,
        start=start,
        end=end,
        as_of_date=day,
        mode=mode,
        cutoff=cutoff,
        option_cutoff=option_cutoff,
        minimum=minimum,
        series=items,
        pair=pair,
        events=sorted(
            (
                e
                for e in events
                if params.events and start.isoformat() <= e["date"] <= end.isoformat()
            ),
            key=lambda e: e["date"],
        ),
    )
