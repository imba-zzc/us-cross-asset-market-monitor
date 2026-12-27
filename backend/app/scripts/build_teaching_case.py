"""Build the explicitly synthetic lesson, offline. No runtime API imports this module."""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "frontend/src/components/lesson/case.json"
VERSION = "cross-asset-lesson-v1"
SYMBOL = "LAB-X"
START = "2025-04-28"
GAP_DAY = "2025-06-04"
CLOCKS = ("2025-06-09", "2025-06-16")


def _market_inputs():
    from ..analytics.scanner import common_grid
    from ..models.cds import CdsDailyObservation
    from ..providers.mock import DEMO_LABEL as LABEL, MockMarketDataProvider
    from ..services.refresh_service import RefreshService

    engine = RefreshService()  # Never borrow the process-wide mock cache or start a job.
    marks, credit = {}, []
    for i, day in enumerate(common_grid(START, "2025-06-13", set())):
        # Fixed fictional inputs. Credit steps up while the option smile stays in range.
        provider = MockMarketDataProvider(
            {
                SYMBOL: dict(
                    spot=180 + (i * 3 % 11) - 5,
                    base_iv=0.32 + (i * 7 % 13) / 1000,
                    skew=0.04 + (i * 5 % 7) / 1000,
                )
            }
        )
        mark = engine.process_symbol(
            provider, SYMBOL, day, provider.get_risk_free_rate(day), fetch_term_structure=False
        )
        if mark.status != "valid":
            raise ValueError(f"Lesson option chain rejected on {day}: {mark.status}")
        marks[day] = mark
        if day != GAP_DAY:
            spread = 108 if day >= "2025-06-12" else 70 + (i * 3 % 9)
            credit.append(
                CdsDailyObservation(
                    symbol=SYMBOL,
                    entity_name=LABEL,
                    category="big_tech",
                    trade_date=day,
                    data_source=LABEL,
                    pricing_method="synthetic_input",
                    par_spread_bps=spread,
                )
            )
    return marks, credit


def _context():
    from ..analytics.index_valuation import compute_metric_summary_stats
    from ..analytics.liquidity_series import compute_derived_series_map
    from ..analytics.positioning_engine import build_equity_aggregate_cftc_series
    from ..models.liquidity import LiquidityRawPoint
    from ..models.valuation import IndexValuationPoint
    from ..providers.mock import DEMO_LABEL as LABEL

    raw = {
        key: [
            LiquidityRawPoint(series_id=key, obs_date=day, value=v, source=LABEL)
            for day, v in zip(("2025-06-04", "2025-06-11"), values, strict=True)
        ]
        for key, values in {
            "fred_walcl": (6900000, 6870000),
            "fred_wtregen": (600000, 650000),
            "fred_rrpontsyd": (80, 0),
        }.items()
    }
    liquidity = compute_derived_series_map(raw)["fed_net_liquidity"]
    basket = [
        IndexValuationPoint(index_id="LAB", basis="ex_financials", obs_date=day, pe=pe)
        for day, pe in (
            ("2025-05-16", 18),
            ("2025-05-23", 20),
            ("2025-05-30", 21),
            ("2025-06-06", 20),
            ("2025-06-13", 20),
        )
    ]
    valuations = [compute_metric_summary_stats(basket[:end], "pe", "P/E") for end in (4, 5)]
    reports = {
        symbol: [
            dict(report_mode="futures_only", report_date=day, est_notional_b=v)
            for day, v in zip(("2025-06-03", "2025-06-10"), values, strict=True)
            if v is not None
        ]
        for symbol, values in {"ES": (4, 3), "NQ": (-2, -2), "RTY": (-1, 1), "YM": (-1, None)}.items()
    }
    return liquidity, basket, valuations, build_equity_aggregate_cftc_series(reports)


def build_case():
    from ..analytics.cds_changes import compare_cds, exclusion
    from ..analytics.market_calendar import previous_us_trading_day
    from ..analytics.scanner import scan_pair
    from ..config import settings
    from ..models.metrics import BY_ID, OPTION_SOURCE
    from ..providers.mock import DEMO_LABEL as LABEL
    from ..services.overview_service import _scan_summary
    from ..services.replay_service import compare

    marks, credit = _market_inputs()
    liquidity, basket, valuations, positions = _context()
    snapshots, evidence = [], []
    for i, clock in enumerate(CLOCKS):
        evaluation = date.fromisoformat(clock)
        end = previous_us_trading_day(evaluation).isoformat()
        spreads = {r.trade_date: r.par_spread_bps for r in credit if r.trade_date <= end and not exclusion(r)}
        mark, net, week, valuation = marks[end], liquidity[i], positions[i], valuations[i]
        readings = {}
        for module, key, day, value in [
            ("options", "put_25d_iv_pct", end, mark.put_25d_iv * 100),
            ("options", "raw_skew_vol", end, mark.raw_put_skew_vol_points),
            ("credit", "cds_5y_bps", end, spreads[end]),
            ("liquidity", "fed_net_liquidity_t", net.obs_date, net.value),
            ("valuation", "lab_pe", basket[3 + i].obs_date, valuation.latest),
            ("positioning", "cftc_net_notional_b", week.report_date, week.lev_funds_net_notional_b),
        ]:
            definition = BY_ID.get(key)
            readings[key] = dict(
                module=module,
                value=value,
                observation_date=day,
                source=LABEL,
                metric_id=key,
                unit=definition.unit if definition else "multiple",
                method_version=definition.method_version if definition else VERSION,
            )
        snapshots.append(
            dict(
                version=VERSION,
                as_of_date=clock,
                readings=readings,
                mode="synthetic",
                config=dict(
                    options=mark.term_method,
                    symbols=[SYMBOL],
                    thresholds={},
                    credit="synthetic",
                    report_mode=week.report_mode,
                    liquidity="same_day",
                    valuation_basis="ex_financials",
                    valuation_method=VERSION,
                    roster={"LAB": ["LAB-A", "LAB-B"]},
                ),
            )
        )
        evidence.append(
            dict(
                day=end,
                option=mark.model_dump(
                    include={
                        "expiration",
                        "dte",
                        "underlying_price",
                        "risk_free_rate",
                        "implied_carry",
                        "implied_forward",
                        "put_25d_iv",
                        "call_25d_iv",
                        "put_contract_details",
                        "call_contract_details",
                        "raw_put_skew",
                        "raw_put_skew_vol_points",
                        "term_method",
                    }
                ),
                credit=[compare_cds(credit, days, end=end).model_dump() for days in (1, 5, 30)],
                liquidity=net.meta,
                valuation=valuation.model_dump(include={"sample_count", "percentile", "mean", "latest"}),
                positioning=week.model_dump(
                    include={"es_net_b", "nq_net_b", "rty_net_b", "ym_net_b", "lev_missing"}
                ),
            )
        )
    # Display the scanner at B only. Comparison A has already been bounded to its earlier close.
    options = {
        day: dict(
            put_25d_iv_pct=m.put_25d_iv * 100,
            atm_iv_pct=m.atm_iv * 100,
            raw_skew_vol=m.raw_put_skew_vol_points,
            spot=m.underlying_price,
            price_source=m.underlying_price_source,
            term_method=m.term_method,
        )
        for day, m in marks.items()
        if day <= end
    }
    pair = dict(
        option_symbol=SYMBOL,
        cds_symbol=SYMBOL,
        mapping="issuer",
        latest_cds_date=max(spreads),
        latest_option_date=max(options),
        latest_rejection=None,
    )
    scan = scan_pair(pair, evaluation, START, end, options, spreads, {}, {}, detail=True)
    return dict(
        version=VERSION,
        label=LABEL,
        option_convention=OPTION_SOURCE,
        symbol=SYMBOL,
        snapshots=evidence,
        comparison=compare(*snapshots),
        gap_day=GAP_DAY,
        basket=[dict(day=p.obs_date, pe=p.pe) for p in basket],
        scan_config=dict(
            window=settings.SCANNER_WINDOW_SESSIONS,
            minimum=settings.CROSS_ASSET_MIN_PAIRS,
            threshold=settings.SCANNER_GAP_Z,
        ),
        scan=scan,
        scan_summary=_scan_summary([dict(pair, scan=scan["cells"])]),
    )


def normalized_case():
    # Exclude platform-specific last-bit differences in the published JSON only.
    def normalize(value):
        if isinstance(value, float):
            return round(value, 10)
        if isinstance(value, dict):
            return {k: normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normalize(v) for v in value]
        return value

    return normalize(build_case())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    # CLI only. Isolate before importing app settings, including dotenv and local overrides.
    with tempfile.TemporaryDirectory(prefix="uqt-lesson-") as tmp:
        for name in list(os.environ):
            if name.upper() not in {"SYSTEMROOT", "PATH", "TEMP", "TMP", "TMPDIR", "LANG"}:
                del os.environ[name]
        os.environ.update(APP_ROOT_DIR=tmp, DATABASE_URL="sqlite:///:memory:")
        public = Path(tmp) / "config"
        public.mkdir()
        for name in ("thresholds", "tickers", "ticker_metadata", "iv_ranges", "skew_ranges", "cds_entities"):
            shutil.copyfile(ROOT / "config" / f"{name}.json", public / f"{name}.json")
        case = normalized_case()
        if args.check:
            if case != json.loads(OUTPUT.read_text(encoding="utf-8")):
                raise SystemExit(
                    "Stale teaching case. Rebuild with python -m app.scripts.build_teaching_case"
                )
        else:
            OUTPUT.write_text(
                json.dumps(case, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
            )


if __name__ == "__main__":
    main()
