"""Explicitly synthetic offline contract fixtures. Only writable to in-memory SQLite."""

from datetime import date, timedelta
from math import exp
from app.analytics.market_calendar import add_us_business_days
from app.analytics.pricing import bsm_price
from app.db.cds_repository import upsert_cds_observations
from app.db.repository import upsert_records
from app.db.positioning_repository import upsert_cta_records, upsert_cftc_records
from app.db.valuation_repository import upsert_index_valuation_series
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord, Chain, ContractDetail
from app.models.valuation import IndexValuationPoint

DAY = "2025-04-01"
DAYS = [add_us_business_days(date.fromisoformat(DAY), n).isoformat() for n in range(36)]
END, EVALUATION = DAYS[-2:]


def quoted():
    chains = []
    for days, iv in [(30, 0.35), (90, 0.31)]:
        expiry = (date.fromisoformat(DAY) + timedelta(days=days)).isoformat()
        quotes = []
        for strike in range(120, 186):
            for side in ("put", "call"):
                px = bsm_price(150, strike, days / 365, 0.04, 0, iv, side)
                if px > 0.2:
                    quotes.append(
                        ContractDetail(
                            strike=strike,
                            option_type=side,
                            bid=px - 0.025,
                            ask=px + 0.025,
                            mid=round(px, 2),
                            iv=iv,
                            delta=0.0,
                        )
                    )
        chains.append(
            Chain(
                expiration=expiry, rate=0.04, carry=0.0, forward=150 * exp(0.04 * days / 365), quotes=quotes
            )
        )
    return TickerSkewRecord(
        symbol="NVDA",
        provider="ThetaData",
        valuation_date=DAY,
        underlying_price=150,
        expiration=chains[0].expiration,
        dte=30,
        risk_free_rate=0.04,
        implied_forward=chains[0].forward,
        implied_carry=0.0,
        atm_iv=0.35,
        chains=chains,
        term_expiration=chains[1].expiration,
        term_dte=90,
        iv_90d=0.31,
        term_slope_30_90=4.0,
    )


def seed(db):
    assert db.get_bind().url.database in (None, ":memory:")
    rows = [
        TickerSkewRecord(
            symbol=sym,
            provider="ThetaData",
            valuation_date=d,
            underlying_price=100 + n,
            atm_iv=0.64 + n * 0.001,
            put_25d_iv=0.65 + n * 0.001,
            call_25d_iv=0.60 + n * 0.001,
            raw_put_skew=0.05,
            raw_put_skew_vol_points=5.0,
        )
        for sym in ("MSFT", "ORCL")
        for n, d in enumerate(DAYS[:-1])
    ]
    rows.append(quoted())
    upsert_records(db, rows)
    upsert_cds_observations(
        db,
        [
            CdsDailyObservation(
                symbol="MSFT",
                entity_name="Synthetic",
                category="big_tech",
                trade_date=d,
                par_spread_bps=80 + n,
                confidence="high",
            )
            for n, d in enumerate(DAYS)
            if n != 10
        ],
    )
    upsert_index_valuation_series(
        db,
        [
            IndexValuationPoint(
                index_id="NDX",
                basis=basis,
                obs_date=d,
                pe=multiple + n,
                ps=5,
                pb=4,
                pcf=13,
                p_fcf=20,
                fcf_yield_pct=5,
                constituent_count=10,
                covered_pe=10,
                covered_ps=10,
                covered_pb=10,
                covered_pcf=9,
                covered_fcf=9,
            )
            for basis, multiple in (("ex_financials", 20), ("restated_ex_financials", 30))
            for n, d in enumerate(DAYS[3:30:5])
        ],
    )
    rows = []
    for sym in ("ES", "NQ", "RTY", "YM"):
        for mode in ("futures_only", "combined"):
            for n in range(12):
                if sym == "NQ" and n == 11 and mode == "futures_only":
                    continue
                rows.append(
                    dict(
                        symbol=sym,
                        report_date=(date.fromisoformat(DAY) + timedelta(weeks=n)).isoformat(),
                        report_mode=mode,
                        report_type="tff",
                        cftc_code="TEST",
                        market_name="Synthetic",
                        asset_class="equities",
                        open_interest=10000 if mode == "futures_only" else None,
                        focus_net=n * 100,
                        est_notional_b=n - 5,
                        underlying_price=1000,
                        asset_mgr_net=100000,
                        dealer_net=-100000,
                    )
                )
    upsert_cftc_records(db, rows)
    upsert_cta_records(
        db, [dict(symbol="ES", asset_class="equities", obs_date=END, close_price=5000, cta_position_pct=0.0)]
    )


# Isolated study D. Periodic shocks on artificial tapes, never an account or a vendor download.
RESEARCH = {"symbol": "AMD", "as_of_date": "2024-12-14", "lookback_days": 180}
STUDY = {"symbol": "AMD", "event": "credit", "basis": "alert", "start": "2024-07-01",
         "end": RESEARCH["as_of_date"], "horizons": [5, 20]}


def seed_research(db):
    from app.analytics.market_calendar import previous_us_trading_day, is_us_bond_business_day

    assert db.get_bind().url.database in (None, ":memory:")
    cur = date.fromisoformat(RESEARCH["as_of_date"])
    days = []
    for _ in range(130):
        cur = previous_us_trading_day(cur)
        days.append(cur.isoformat())
    rows, credit = [], []
    for n, day in enumerate(reversed(days)):
        shock = n in (39, 69, 99, 129)
        rows.append(TickerSkewRecord(
            symbol="AMD", provider="SyntheticOffline", valuation_date=day, underlying_price=100,
            atm_iv=0.20 if shock else 0.35 + n % 5 / 100, put_25d_iv=0.22 if shock else 0.37 + n % 5 / 100,
            raw_put_skew_vol_points=0,
        ))
        if not is_us_bond_business_day(date.fromisoformat(day)):
            continue
        credit.append(CdsDailyObservation(
            symbol="AMD", entity_name="Synthetic", category="big_tech", trade_date=day,
            par_spread_bps=110 if shock else 80 + n % 5, confidence="high",
        ))
    upsert_records(db, rows)
    upsert_cds_observations(db, credit)
