"""Synthetic offline regression fixtures only. No account, notifications, or on-disk user data."""

from datetime import date

import pytest
from sqlalchemy import event

from app.analytics.market_calendar import add_us_business_days
from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.models import CtaPositioningRecordDB, RadarEvaluationDB, WatchlistGroupDB
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from app.services import analytics_service

HOME = "/api/overview/command-center"
SAVE = "/api/overview/evaluations"
SCAN = "/api/analytics/cross-asset"
DAYS = [add_us_business_days(date(2025, 3, 31), i).isoformat() for i in range(12)]


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    today = [date.fromisoformat(DAYS[1])]
    monkeypatch.setattr(analytics_service, "us_eastern_today", lambda: today[0])
    monkeypatch.setattr(settings, "tickers", ["ORCL", "NVDA", "SPY"])
    monkeypatch.setattr(settings, "skew_ranges", {})
    monkeypatch.setattr(settings, "iv_ranges", {sym: {"low": 0.2, "high": 0.6} for sym in settings.tickers})
    return today


def option(day, symbol="ORCL", atm=0.28, put=0.36, skew=0, spot=100, **kw):
    return TickerSkewRecord(
        symbol=symbol,
        valuation_date=day,
        provider="SyntheticOffline",
        underlying_price=spot,
        atm_iv=atm,
        put_25d_iv=put,
        raw_put_skew_vol_points=skew,
        **kw,
    )


def credit(day, spread, symbol="ORCL", confidence="high"):
    return CdsDailyObservation(
        symbol=symbol,
        trade_date=day,
        par_spread_bps=spread,
        entity_name="Synthetic",
        category="benchmark" if symbol.startswith("CDX") else "big_tech",
        confidence=confidence,
    )


def radar(client, **params):
    return client.get(HOME, params=params).json()["radar"]


def test_baseline_advances_only_on_explicit_save_and_full_comparable_observations(
    api_client, db_session, clock, monkeypatch, test_engine
):
    db = db_session
    assert radar(api_client)["saved_on"] is None
    assert api_client.post(SAVE).json()["saved"] == 0
    upsert_records(db, [option(DAYS[0], atm=0.2), option(DAYS[0], "NVDA", 0.4)])
    first = radar(api_client)["items"]
    assert len(first) == 1 and first[0]["metric_value"] == 0
    assert first[0]["change"] == "insufficient_data" and first[0]["comparison_reason"] == "no_baseline"
    assert not db.query(RadarEvaluationDB).count()
    assert api_client.post(SAVE).json()["saved"] > 1
    assert api_client.post(SAVE).json()["saved"] == 0

    # A new warning outranks the old info row, but does not clear it.
    clock[0] = date.fromisoformat(DAYS[2])
    upsert_records(db, [option(DAYS[1], atm=0.21), option(DAYS[1], "NVDA", 0.6)])
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement.split()[0].upper())

    event.listen(test_engine, "before_cursor_execute", record)
    try:
        page = radar(api_client, pillar="options", limit=1)
    finally:
        event.remove(test_engine, "before_cursor_execute", record)
    assert set(statements) <= {"SELECT", "PRAGMA"}
    assert page["counts"] == {"new": 1, "ongoing": 1, "resolved": 0, "insufficient_data": 0}
    assert page["items"][0]["symbol"] == "NVDA"
    (row,) = radar(api_client, offset=1, limit=1)["items"]
    assert row["business_key"] == "options:ORCL:iv_low" and row["change"] == "ongoing"
    assert row["previous_value"] == 0 and row["gap_days"] == 1
    assert row == radar(api_client, change="ongoing", severity="info")["items"][0]
    assert api_client.post(SAVE).json()["saved"] > 0
    assert radar(api_client, limit=1)["counts"] == page["counts"]
    # Expired, then absent at a new session. Neither can be a negative comparison.
    clock[0] = date.fromisoformat(DAYS[8])
    assert radar(api_client)["counts"]["insufficient_data"] == 2
    assert all(r["comparison_reason"] == "expired" for r in radar(api_client)["items"])
    assert api_client.post(SAVE).json()["saved"] == 0
    upsert_records(db, [option(DAYS[7], "NVDA", atm=None)])
    assert radar(api_client)["counts"]["insufficient_data"] == 2
    assert all(r["comparison_reason"] == "missing_observation" for r in radar(api_client)["items"])
    assert not api_client.get(HOME).json()["signals"]
    upsert_records(db, [option(DAYS[7], atm=0.4)])
    (cleared,) = radar(api_client, change="resolved")["items"]
    assert cleared["metric_value"] == 50 and cleared["previous_date"] == DAYS[1] and cleared["gap_days"] == 8
    assert not cleared["active"]
    monkeypatch.setattr(settings, "ALERT_IV_LOW", 10)
    assert not radar(api_client)["counts"]["resolved"]
    assert any(r["comparison_reason"] == "method_changed" for r in radar(api_client)["items"])


def test_same_day_correction_and_prior_date_backfill_cannot_clear(api_client, db_session, clock):
    clock[0] = date.fromisoformat(DAYS[2])
    upsert_records(db_session, [option(DAYS[1], atm=0.6)])
    api_client.post(SAVE)
    upsert_records(db_session, [option(DAYS[0], atm=0.4), option(DAYS[1], atm=0.4)])
    (row,) = radar(api_client)["items"]
    assert row["change"] == "insufficient_data" and row["gap_days"] == 0
    assert row["comparison_reason"] == "revision_or_backfill"
    api_client.post(SAVE)
    assert radar(api_client)["counts"]["resolved"] == 0
    clock[0] = date.fromisoformat(DAYS[3])
    upsert_records(db_session, [option(DAYS[2], atm=0.6)])
    assert radar(api_client)["counts"]["new"] == 1


def test_representative_samples_keep_zero_and_separate_methods(api_client, db_session, clock, monkeypatch):
    clock[0] = date.fromisoformat(DAYS[-1])
    monkeypatch.setattr(settings, "OVERVIEW_RANK_MIN", 3)
    upsert_records(
        db_session,
        [
            option(
                d,
                "SPY",
                atm=0.3 if i else 0.2,
                term_method="single_expiry" if i else "constant_maturity_total_variance",
            )
            for i, d in enumerate(DAYS[:11])
        ],
    )
    upsert_cds_observations(db_session, [credit(d, 0, "CDX_IG") for d in DAYS[:11]])
    db_session.add_all(
        [
            CtaPositioningRecordDB(
                symbol="US_EQ_COMP", obs_date=d, asset_class="composite", cta_position_pct=0
            )
            for d in DAYS[:3]
        ]
    )
    db_session.commit()
    pillars = api_client.get(HOME).json()["pillars"]
    assert all(p["trend"]["method_version"] for p in pillars.values())
    spy = pillars["options"]["trend"]
    assert spy["samples"] == 10 and spy["percentile"] == 50
    assert spy["points"][0] == {"date": DAYS[1], "value": 30}
    assert pillars["credit"]["trend"]["points"][-1]["value"] == 0
    assert pillars["credit"]["trend"]["percentile"] == 50
    assert pillars["positioning"]["trend"]["reason"] == "expired"
    assert pillars["positioning"]["trend"]["percentile"] is None
    assert pillars["valuation"]["trend"]["reason"] == "missing_observation"


def seed_pair(db, count):
    upsert_records(
        db,
        [
            option(d, put=0.4 + i / 100, atm=0.28, spot=100 - i, skew=i - 9)
            for i, d in enumerate(DAYS[:count])
        ],
    )
    upsert_cds_observations(db, [credit(d, 100 + 5 * i) for i, d in enumerate(DAYS[:count])])


def test_current_cells_and_window_specific_alert_history(api_client, db_session, clock, monkeypatch):
    clock[0] = date.fromisoformat(DAYS[9])
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 3)
    seed_pair(db_session, 9)
    api_client.post(SAVE, params={"lookback_days": 90})
    clock[0] = date.fromisoformat(DAYS[10])
    seed_pair(db_session, 10)

    def divergence(days):
        return next(
            r
            for r in radar(api_client, pillar="credit", lookback_days=days)["items"]
            if r["business_key"] == "credit:ORCL:divergence"
        )

    assert divergence(90)["change"] == "ongoing"
    assert divergence(180)["comparison_reason"] == "no_baseline"
    data = api_client.get(SCAN, params={"symbol": "ORCL", "lookback_days": 90}).json()
    assert data["focus_pair"]["mapping"] == "issuer"
    assert next(p for p in data["pairs"] if p["cds_symbol"] == "CDX_IG")["mapping"] == "etf_proxy"
    cells = data["scan_detail"]["cells"]
    assert len({c["metric_id"] for c in cells.values()}) == 4
    for key in ("put_25d_iv_pct", "raw_skew_vol", "spot"):
        c = cells[key]
        assert c["count"] == 10 and c["current_gap"] == 0 and c["state"] == "both_high"
        assert c["percentile"] == 50 and c["last"]["correlation"] is None
        assert c["last"]["change_count"] == 9 and c["last"]["date"] == DAYS[9]
    assert cells["raw_skew_vol"]["last"]["value"] == 0
    assert cells["atm_iv_pct"]["reason"] == "zero_variance" and cells["atm_iv_pct"]["state"] is None
    assert data["focus_pair"]["divergence"]["triggers"] == ["cds_5d_and_iv_rank"]
    short = api_client.get(SCAN, params={"lookback_days": 1}).json()["scan_detail"]["cells"]["spot"]
    assert short["count"] == 2 and short["reason"] == "insufficient_pairs"
    assert short["state"] is short["current_gap"] is None
    later = api_client.get(SCAN, params={"as_of_date": "2025-04-28"}).json()["scan_detail"]["cells"]["spot"]
    assert later["reason"] == "expired" and later["state"] is None and later["last"]["gap"] == 0
    upsert_cds_observations(db_session, [credit(DAYS[10], 1)])
    mismatch = api_client.get(SCAN, params={"lookback_days": 90}).json()["scan_detail"]["cells"]["spot"]
    assert mismatch["reason"] == "date_mismatch" and mismatch["current_gap"] is None
    assert mismatch["sessions"] == sum(p["exclusion"] != "beyond_cutoff" for p in mismatch["points"])
    assert mismatch["points"][-1]["exclusion"] == "beyond_cutoff"
    assert divergence(90)["change"] == "insufficient_data"
    assert divergence(90)["comparison_reason"] == "date_mismatch"
    empty = api_client.get(SCAN, params={"lookback_days": 0, "symbol":"NVDA"}).json()
    assert empty["scan_detail"]["cells"]["spot"]["coverage"] is None


def test_no_bridging_holidays_rejections_or_gaps_and_constant_query_count(
    api_client, db_session, clock, monkeypatch, test_engine
):
    days = [
        "2025-11-06",
        "2025-11-07",
        "2025-11-10",
        "2025-11-11",
        "2025-11-12",
        "2025-11-13",
        "2025-11-14",
        "2025-11-17",
        "2025-11-18",
        "2025-11-19",
    ]
    clock[0] = date(2025, 11, 20)
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 2)
    db_session.add(WatchlistGroupDB(group_id="test", name="Synthetic", symbols_json='["ORCL"]'))
    upsert_records(
        db_session,
        [
            option(
                d,
                atm=0.2 + (i * i) / 1000,
                put=None if i == 4 else 0.3 + i / 100,
                spot=100 + i * i,
                skew=i,
                status="invalid" if i == 6 else "valid",
            )
            for i, d in enumerate(days)
            if i != 8
        ],
    )
    upsert_cds_observations(
        db_session,
        [credit(d, i * i, confidence="low" if i == 5 else "high") for i, d in enumerate(days) if i != 8],
    )

    def query(symbols):
        monkeypatch.setattr(settings, "tickers", symbols)
        statements = []

        def record(conn, cursor, statement, *args):
            statements.append(statement.split()[0].upper())

        event.listen(test_engine, "before_cursor_execute", record)
        try:
            result = api_client.get(
                SCAN, params={"symbol": "ORCL", "lookback_days": 13, "include_watchlists": True}
            ).json()
        finally:
            event.remove(test_engine, "before_cursor_execute", record)
        assert set(statements) <= {"SELECT", "PRAGMA"}
        return result, len(statements)

    data, many = query(["ORCL", "NVDA", "SPY", "GOOG", "HYG"])
    assert query(["ORCL"])[1] == many
    assert data["watchlists"][0]["symbols"] == ["ORCL"]
    cells = data["scan_detail"]["cells"]
    atm = cells["atm_iv_pct"]
    points = {p["date"]: p for p in atm["points"]}
    assert points[days[0]]["cds_bps"] == 0
    assert points[days[3]]["exclusion"] == "closed_bond_session"
    assert points[days[4]]["difference_reason"] == "calendar_mismatch"
    assert points[days[5]]["exclusion"] == "low_confidence"
    assert points[days[6]]["exclusion"] == "rejected_option"
    assert points[days[8]]["gap"] is None and points[days[9]]["difference_reason"] == "missing_prior_pair"
    assert atm["last"]["change_count"] == 2 and atm["last"]["correlation"] == 1
    assert cells["spot"]["last"]["correlation"] == -1
    assert cells["put_25d_iv_pct"]["count"] == atm["count"] - 1
    assert atm["sessions"] == 9 and atm["coverage"] == 6 / 9


def test_scanner_method_partition_rejected_update_and_research_privacy(
    api_client, db_session, clock, monkeypatch
):
    clock[0] = date.fromisoformat(DAYS[10])
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 3)
    seed_pair(db_session, 10)
    upsert_records(
        db_session,
        [
            option(DAYS[6], term_method="constant_maturity_total_variance"),
            option(DAYS[8], spot=0),
            option(DAYS[9], underlying_price_source="nbbo_mid"),
        ],
    )
    params = {"symbol": "ORCL", "include_watchlists": True}
    result = api_client.get(SCAN, params=params).json()
    cells = result["scan_detail"]["cells"]
    assert cells["put_25d_iv_pct"]["exclusions"]["different_term_method"] == 1
    assert "different_term_method" not in cells["spot"]["exclusions"]
    assert cells["spot"]["last"]["price_source"] == "nbbo_mid"
    assert cells["spot"]["exclusions"]["missing_spot"] == 1
    assert "watchlists" in result
    research = api_client.get(SCAN, params=params, headers={"X-UQT-Research": "1"}).json()
    assert "watchlists" not in research and "scan_detail" not in research
    assert result["focus_pair"]["divergence"] == research["focus_pair"]["divergence"]
    upsert_cds_observations(db_session, [credit(DAYS[9], spread=100, confidence="low")])
    rejected = api_client.get(SCAN, params=params).json()["scan_detail"]["cells"]
    assert all(c["state"] is None and c["reason"] == "low_confidence" for c in rejected.values())


def test_additive_schema_keeps_legacy_rows(tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from app.db.database import init_db

    engine = create_engine(f"sqlite:///{tmp_path}/synthetic.db")
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE cds_spread_records (value INTEGER)"))
            conn.execute(text("INSERT INTO cds_spread_records VALUES (0)"))
        init_db(engine)
        init_db(engine)
        assert "radar_evaluations_v1" in inspect(engine).get_table_names()
        with engine.connect() as conn:
            assert conn.execute(text("SELECT value FROM cds_spread_records")).scalar_one() == 0
            assert conn.execute(text("SELECT count(*) FROM radar_evaluations_v1")).scalar_one() == 0
    finally:
        engine.dispose()
