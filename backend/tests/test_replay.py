"""Only synthetic, isolated offline fixtures. No provider clients or desktop data."""

from datetime import date, datetime

import pytest
from sqlalchemy import event

from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.liquidity_repository import (
    append_versions,
    get_liquidity_series_map,
    upsert_liquidity_points,
)
from app.db.models import (
    MacroVersionDB,
    CtaPositioningRecordDB,
    CftcPositioningRecordDB,
    IndexValuationSeriesDB,
    IndexConstituentSnapshotDB,
)
from app.db.replay import ResearchClock
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from app.models.liquidity import MacroVintage, LiquidityRawPoint
from app.providers.alfred import parse_vintages

URL = "/api/replay"
DAY = "2025-04-02"
PRIOR = "2025-04-01"


@pytest.fixture(autouse=True)
def universe(monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL", "SPY"])
    monkeypatch.setattr(settings, "CFTC_PUBLICATIONS", {})


def option(day, iv=0.2, symbol="SPY", **kw):
    return TickerSkewRecord(
        symbol=symbol,
        valuation_date=day,
        provider="SyntheticOffline",
        atm_iv=iv,
        put_25d_iv=iv,
        raw_put_skew_vol_points=0,
        **kw,
    )


def credit(day, spread):
    return CdsDailyObservation(
        symbol="ORCL",
        trade_date=day,
        par_spread_bps=spread,
        entity_name="Synthetic",
        category="big_tech",
        confidence="high",
    )


def get(client, day=DAY, mode="strict"):
    r = client.get(URL, params={"as_of_date": day, "mode": mode})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    return r.json()


def save(client, data):
    r = client.post(
        URL + "/snapshots",
        params={k: data[k] for k in ("as_of_date", "mode", "fingerprint")},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_read_only_and_delayed(api_client, db_session, test_engine):
    upsert_records(
        db_session, [option(PRIOR), option(DAY, 0.8), option("2025-04-04", 0.9)]
    )
    upsert_cds_observations(
        db_session, [credit(PRIOR, 0), credit(DAY, 10), credit("2025-04-03", 20)]
    )
    sql = []

    def collect(conn, cursor, statement, *args):
        sql.append(statement.split()[0])

    event.listen(test_engine, "before_cursor_execute", collect)
    try:
        for mode in ("strict", "revised", "strict"):
            data = get(api_client, mode=mode)
            assert data["option_cutoff"] == PRIOR
            assert data["readings"]["options//spy_atm_iv_pct"]["value"] == (
                20 if mode == "revised" else None
            )
            if mode == "strict":
                assert data["cross"] is None
                assert (
                    data["readings"]["credit//big_tech_cds_median_bps"]["value"] is None
                )
                assert data["overview"]["signals"] == []
            else:
                assert data["cross"]["as_of_date"] == DAY
                assert data["readings"]["credit/ORCL/cds_change_1d_bps"]["value"] == 10
                assert data["readings"]["options/SPY/raw_skew_vol"]["value"] == 0
                assert data["overview"]["pillars"]["options"]["date"] == PRIOR
    finally:
        event.remove(test_engine, "before_cursor_execute", collect)
    assert set(sql) <= {"SELECT", "BEGIN", "PRAGMA"}
    assert api_client.get(URL, params={"as_of_date": "2100-01-01"}).status_code == 422


def macro(value, published, obs=PRIOR, revision=None):
    return MacroVintage(
        series_id="yahoo_move",
        obs_date=obs,
        source="SyntheticOffline",
        value=value,
        published_at=published,
        revision_id=revision,
    )


def test_same_day_versions_delayed_release_duplicate_and_latest(api_client, db_session):
    rows = [
        macro(0, "2025-04-02T19:59:59Z"),
        macro(5, "2025-04-02T20:00:01Z"),
        macro(77, "2025-04-02T12:30:00Z", "2025-04-08"),
    ]
    for _ in range(2):
        assert upsert_liquidity_points(db_session, rows) == 2
    assert db_session.query(MacroVersionDB).count() == 3
    assert get_liquidity_series_map(db_session)["yahoo_move"][0].value == 5
    key = "liquidity//move_index"
    assert get(api_client, PRIOR)["readings"][key]["value"] is None
    assert get(api_client)["readings"][key]["value"] == 0
    # An actual publication takes priority over the last-write cache in both views.
    assert get(api_client, mode="revised")["readings"][key]["value"] == 0
    assert get(api_client, "2025-04-03", "revised")["readings"][key]["value"] == 5
    assert get(api_client, "2025-04-03")["readings"][key]["value"] == 5
    audit = get(api_client)["readings"]["liquidity/yahoo_move/input"]
    assert (
        audit["revision_id"]
        and audit["received_at"]
        and audit["published_at"].startswith(DAY)
    )


def test_alfred_no_same_day_assumption_or_latest_overwrite(api_client, db_session):
    raw = [
        {
            "date": PRIOR,
            "realtime_start": DAY,
            "realtime_end": "2025-04-03",
            "value": "0",
        },
        {"date": PRIOR, "realtime_start": "2025-04-04", "value": "2.2"},
    ]
    versions = parse_vintages("fred_sofr", raw)
    assert append_versions(db_session, versions) == 2
    assert append_versions(db_session, versions) == 0
    db_session.commit()
    assert not get_liquidity_series_map(db_session)
    key = "liquidity/fred_sofr/input"
    assert key not in get(api_client)["readings"]
    assert get(api_client, "2025-04-03")["readings"][key]["value"] == 0
    assert key not in get(api_client, "2025-04-04")["readings"]
    assert get(api_client, "2025-04-07")["readings"][key]["value"] == 2.2


def test_dst_early_close_filing_and_bond_holiday(api_client, db_session):
    from app.models.valuation import FundamentalObservation
    from app.analytics.filings import events

    assert (
        ResearchClock.at(date(2025, 3, 7)).cutoff.isoformat().endswith("16:00:00-05:00")
    )
    assert (
        ResearchClock.at(date(2025, 3, 10))
        .cutoff.isoformat()
        .endswith("16:00:00-04:00")
    )
    early = date(2025, 11, 28)
    assert ResearchClock.at(early).cutoff.isoformat().endswith("13:00:00-05:00")
    rows = [
        FundamentalObservation(
            value=0, end_date="2025-09-30", available_at=stamp, filed_date="2025-11-28"
        )
        for stamp in ("2025-11-28T18:00:00Z", "2025-11-28T18:00:01Z", None)
    ]
    assert [r.available_date for r in events(rows)] == [
        "2025-11-28",
        "2025-12-01",
        "2025-12-01",
    ]
    upsert_liquidity_points(
        db_session,
        [
            macro(1, "2025-11-28T17:59:00Z", early.isoformat()),
            macro(2, "2025-11-28T18:01:00Z", early.isoformat()),
        ],
    )
    assert (
        get(api_client, early.isoformat())["readings"]["liquidity//move_index"]["value"]
        == 1
    )
    upsert_records(db_session, [option("2025-11-11")])
    upsert_cds_observations(
        db_session, [credit("2025-11-10", 0), credit("2025-11-11", 80)]
    )
    rows = get(api_client, "2025-11-12", "revised")["readings"]
    assert rows["credit/ORCL/cds_5y_bps"]["value"] == 0
    assert rows["options//spy_atm_iv_pct"]["observation_date"] == "2025-11-11"


def test_upgrade_never_promotes_updated_at(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.models import MacroLiquidityRecordDB
    from app.db.liquidity_repository import known_macro_series
    from app.scripts.upgrade_integrity import migrate

    path = tmp_path / "synthetic.sqlite"
    engine = create_engine(f"sqlite:///{path}")
    MacroLiquidityRecordDB.__table__.create(engine)
    with Session(engine) as db:
        db.add(
            MacroLiquidityRecordDB(
                series_id="yahoo_move",
                obs_date=PRIOR,
                value=0,
                source="SyntheticOffline",
                updated_at=datetime(2025, 4, 1),
            )
        )
        db.commit()
    assert migrate(path, True)["backup"]
    assert "backup" not in migrate(path, True)
    with Session(engine) as db:
        legacy = db.query(MacroVersionDB).one()
        assert (
            legacy.value == 0
            and legacy.published_at is None
            and legacy.received_at is None
        )
        upsert_liquidity_points(
            db, [LiquidityRawPoint(series_id="yahoo_move", obs_date=PRIOR, value=2)]
        )
        assert (
            db.query(MacroVersionDB).count() == 2
            and get_liquidity_series_map(db)["yahoo_move"][0].value == 2
        )
        assert not known_macro_series(
            db, ResearchClock.at(date.fromisoformat(DAY)).cutoff
        )
    engine.dispose()


def test_freeze_survives_backfills_new_members_future_and_method_drift(
    api_client, db_session, monkeypatch
):
    db = db_session
    upsert_records(db, [option(PRIOR), option(DAY, 0.3)])
    upsert_cds_observations(db, [credit(PRIOR, 0)])
    upsert_liquidity_points(db, [macro(0, "2025-04-01T15:00:00Z")])
    db.add(
        IndexValuationSeriesDB(
            index_id="SPX", basis="ex_financials", obs_date="2025-03-28", pe=14
        )
    )
    db.add(
        IndexConstituentSnapshotDB(
            index_id="SPX", ticker="OLD", cik="1", company_name="Synthetic"
        )
    )
    db.commit()
    data = get(api_client, mode="revised")
    assert data["readings"]["valuation//spx_pe"]["value"] == 14
    a = save(api_client, data)
    b = save(api_client, get(api_client, "2025-04-03", "revised"))
    strict = save(api_client, get(api_client))

    def frozen(ref):
        return api_client.get(f"{URL}/snapshots/{ref}").json()

    def compare(ref):
        result = api_client.get(f"{URL}/compare", params={"a": a, "b": ref})
        assert result.status_code == 200
        return result.json()["readings"]

    old_a, old_strict = frozen(a), frozen(strict)
    before = compare(b)
    assert before["options//spy_atm_iv_pct"]["delta"] == 10
    assert before["liquidity//move_index"]["delta"] == 0
    assert before["credit/ORCL/cds_change_1d_bps"]["delta"] is None
    assert compare(strict)["liquidity//move_index"]["reason"] == "different_mode"
    upsert_records(
        db, [option(DAY, 0.3, term_method="constant_maturity_total_variance")]
    )
    changed = save(api_client, get(api_client, "2025-04-03", "revised"))
    assert compare(changed)["options//spy_atm_iv_pct"]["reason"] == "different_method"

    upsert_records(
        db, [option(PRIOR, 0.8), option("2025-04-07"), option(PRIOR, 0.4, symbol="NEW")]
    )
    upsert_cds_observations(db, [credit(PRIOR, 120), credit("2025-04-10", 101)])
    upsert_liquidity_points(
        db, [macro(1, "2025-04-01T16:00:00Z"), macro(5, "2025-04-09T17:00:00Z")]
    )
    db.add(
        IndexValuationSeriesDB(
            index_id="SPX", basis="ex_financials", obs_date="2025-04-04", pe=90
        )
    )
    db.add(
        IndexConstituentSnapshotDB(
            index_id="SPX", ticker="NEW", cik="2", company_name="Synthetic"
        )
    )
    db.commit()
    monkeypatch.setattr(settings, "tickers", ["SPY", "ORCL", "NEW"])
    assert frozen(a) == old_a and frozen(strict) == old_strict and before == compare(b)
    assert get(api_client)["readings"]["liquidity//move_index"]["value"] == 1
    revised = get(api_client, mode="revised")
    assert revised["readings"]["liquidity//move_index"]["value"] == 1
    assert get_liquidity_series_map(db)["yahoo_move"][0].value == 5
    assert revised["readings"]["valuation//spx_pe"]["value"] == 14
    assert (
        compare(save(api_client, revised))["valuation//spx_pe"]["reason"]
        == "different_config"
    )
    assert (
        api_client.post(
            URL + "/snapshots",
            params={
                "as_of_date": DAY,
                "mode": "revised",
                "fingerprint": data["fingerprint"],
            },
        ).status_code
        == 409
    )
    assert api_client.get(URL + "/snapshots/bad").status_code == 404
    assert len(api_client.get(URL + "/snapshots").json()) == 5


def test_positioning_requires_release_not_tuesday_and_excludes_live(
    api_client, db_session, monkeypatch
):
    db_session.add_all(
        [
            CtaPositioningRecordDB(
                symbol="US_EQ_COMP",
                asset_class="composite",
                obs_date=day,
                cta_position_pct=v,
                is_live_quote=live,
            )
            for day, v, live in [(PRIOR, 0, 0), (DAY, 30, 1), ("2025-04-09", 60, 0)]
        ]
    )
    db_session.add(
        CftcPositioningRecordDB(
            symbol="ES",
            cftc_code="test",
            report_type="tff",
            report_mode="futures_only",
            report_date=PRIOR,
            market_name="Synthetic",
            asset_class="equities",
        )
    )
    db_session.commit()
    k = "positioning//cftc_net_notional_b"
    assert (
        get(api_client, "2025-04-04", "revised")["readings"][k]["observation_date"]
        is None
    )
    monkeypatch.setattr(settings, "CFTC_PUBLICATIONS", {PRIOR: "2025-04-04T19:30:00Z"})
    data = get(api_client, mode="revised")
    assert data["readings"][k]["observation_date"] is None
    assert data["readings"]["positioning//cta_position_pct"]["value"] == 0
    assert (
        get(api_client, "2025-04-04", "revised")["readings"][k]["observation_date"]
        == PRIOR
    )
    assert get(api_client, "2025-04-04")["readings"][k]["observation_date"] is None


def test_checked_clock_before_close_and_unordered_versions(
    monkeypatch, db_session, api_client
):
    from app.analytics.market_calendar import US_EASTERN
    from app.db import replay

    now = datetime(2025, 4, 2, 10, 0, tzinfo=US_EASTERN)
    monkeypatch.setattr(replay, "us_eastern_now", lambda: now)
    clock = ResearchClock.at(now.date())
    assert clock.equity.isoformat() == clock.bond.isoformat() == PRIOR
    assert clock.cutoff == now
    upsert_liquidity_points(
        db_session, [macro(0, "2025-04-02T13:59:59Z"), macro(8, "2025-04-02T14:00:01Z")]
    )
    assert get(api_client)["readings"]["liquidity//move_index"]["value"] == 0
    upsert_liquidity_points(db_session, [macro(2, "2025-04-02T13:59:59Z")])
    assert get(api_client)["readings"]["liquidity//move_index"]["value"] is None
    assert (
        get(api_client, mode="revised")["readings"]["liquidity//move_index"]["value"]
        is None
    )
    assert api_client.get(URL, params={"as_of_date": "2025-04-03"}).status_code == 422
    assert (
        api_client.get(URL, params={"as_of_date": DAY, "mode": "unknown"}).status_code
        == 422
    )


def test_estimated_releases_and_future_version_do_not_leak(api_client, db_session):
    rows = [
        LiquidityRawPoint(series_id=sid, obs_date=obs, value=value, source="fixture")
        for sid, obs, value in [
            ("fred_sofr", PRIOR, 0), ("fred_sofr", DAY, 3),
            ("fred_walcl", DAY, 4), ("fred_nfci", "2025-04-04", 1),
        ]
    ]
    rows.append(macro(9, "2025-04-03T20:00:01Z"))
    upsert_liquidity_points(db_session, rows)
    day = get(api_client, mode="revised")
    readings = day["readings"]
    assert readings["liquidity/fred_sofr/input"]["value"] == 0
    assert readings["liquidity/fred_sofr/input"]["estimated_release"].startswith(DAY + "T08:00")
    assert "liquidity/fred_walcl/input" not in readings
    assert "liquidity/yahoo_move/input" not in readings
    assert "liquidity/fred_sofr/input" not in get(api_client)["readings"]
    thu = get(api_client, "2025-04-03", "revised")["readings"]
    assert "liquidity/fred_walcl/input" not in thu  # H.4.1 after market close
    assert thu["liquidity/fred_sofr/input"]["value"] == 3
    fri = get(api_client, "2025-04-04", "revised")["readings"]
    assert fri["liquidity/fred_walcl/input"]["value"] == 4
    assert "liquidity/fred_nfci/input" not in fri
    wed = get(api_client, "2025-04-09", "revised")["readings"]
    assert wed["liquidity/fred_nfci/input"]["value"] == 1


def test_eod_capture_is_bounded_and_idempotent(api_client, db_session):
    from app.services.replay_service import capture_eod

    clock = ResearchClock.at(date.fromisoformat(DAY))
    upsert_records(db_session, [option(PRIOR), option(DAY, 0.8)])
    assert capture_eod(db_session, clock, DAY) is None
    first = capture_eod(db_session, clock, PRIOR)
    assert capture_eod(db_session, clock, PRIOR) is None
    frozen = api_client.get(URL + "/snapshots/" + first["id"]).json()
    assert set(frozen["panels"]) == {"options", "liquidity", "credit", "valuation", "positioning"}
    assert frozen["panels"]["options"]["items"][0]["atm_iv"] == 0.2
    assert frozen["panels"]["options"]["valuation_date"] == PRIOR
    assert "panels" not in get(api_client)
    upsert_records(db_session, [option(PRIOR, 0.4)])
    assert capture_eod(db_session, clock, PRIOR)["id"] != first["id"]
    assert api_client.get(URL + "/snapshots/" + first["id"]).json() == frozen


def test_refresh_auto_capture_and_failure_isolation(db_session, monkeypatch):
    from types import SimpleNamespace
    from app.analytics import market_calendar
    from app.db.models import ResearchSnapshotDB
    from app.db.repository import get_records_for_date
    from app.models.market_data import InterestRateObservation
    from app.services import replay_service
    from app.services.refresh_service import RefreshService

    service = RefreshService()
    provider = SimpleNamespace(
        get_provider_metadata=lambda: SimpleNamespace(name="SyntheticOffline"),
        get_risk_free_rate=lambda d: InterestRateObservation(valuation_date=d, rate=None, source="MISSING_RATE"),
    )
    monkeypatch.setattr(settings, "AUTO_EOD_SNAPSHOT", True)
    monkeypatch.setattr(market_calendar, "us_eastern_today", lambda: date.fromisoformat(DAY))
    monkeypatch.setattr(service, "process_symbol", lambda p, s, d, r: option(d, symbol=s))
    service.run_refresh_sync(db_session, provider, PRIOR)
    assert db_session.query(ResearchSnapshotDB).count() == 1

    def failed(*args):
        raise RuntimeError("fixture")

    monkeypatch.setattr(replay_service, "capture_eod", failed)
    monkeypatch.setattr(service, "process_symbol", lambda p, s, d, r: option(d, 0.4, symbol=s))
    service.run_refresh_sync(db_session, provider, PRIOR)
    assert service.progress.status == "completed"
    assert "eod_snapshot_failed" in service.progress.warnings
    assert db_session.query(ResearchSnapshotDB).count() == 1
    assert get_records_for_date(db_session, PRIOR)[0].atm_iv == 0.4


def test_date_comparison_null_method_and_unrelated_config(
    api_client, db_session, monkeypatch
):
    from copy import deepcopy
    from app.services.replay_service import compare

    key = "liquidity//move_index"
    upsert_liquidity_points(
        db_session, [macro(0, "2025-04-01T16:00:00Z"), macro(2, "2025-04-02T16:00:00Z")]
    )
    result = api_client.get(URL + "/compare", params={"a": PRIOR, "b": DAY}).json()
    assert result["readings"][key]["delta"] == 2
    first = get(api_client, PRIOR)
    monkeypatch.setattr(
        settings, "SCANNER_WINDOW_SESSIONS", settings.SCANNER_WINDOW_SESSIONS + 1
    )
    second = get(api_client)
    assert compare(first, second)["readings"][key]["delta"] == 2
    for field in ("method_version", "source", "observation_date"):
        missing = deepcopy(second)
        missing["readings"][key][field] = None
        row = compare(first, missing)["readings"][key]
        assert row["reason"] and row["delta"] is None


def test_same_day_tape_and_scanner_freeze_is_select_only(
    api_client, db_session, test_engine, monkeypatch
):
    from app.db.models import ResearchSnapshotDB

    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 2)
    days = ["2025-03-28", "2025-03-31", PRIOR]
    upsert_records(
        db_session, [option(day, 0.2 + i / 100, "ORCL") for i, day in enumerate(days)]
    )
    upsert_cds_observations(db_session, [credit(day, i) for i, day in enumerate(days)])
    data = get(api_client, DAY, "revised")
    cross = data["cross"]
    assert cross["scan_archive"]["ORCL"]["cells"]["put_25d_iv_pct"]["count"] == 3
    old = api_client.get(
        "/api/analytics/cross-asset", params={"as_of_date": DAY, "symbol": "ORCL"}
    ).json()
    assert old["scan_detail"] == cross["scan_archive"]["ORCL"]
    ref = save(api_client, data)
    upsert_cds_observations(db_session, [credit(PRIOR, 0)])
    statements = []

    def trace(conn, cursor, stmt, *args):
        statements.append(stmt)

    event.listen(test_engine, "before_cursor_execute", trace)
    try:
        frozen = api_client.get(URL + "/snapshots/" + ref).json()
        assert frozen["cross"] == cross
        assert (
            api_client.get(URL + "/compare", params={"a": ref, "b": ref}).status_code
            == 200
        )
    finally:
        event.remove(test_engine, "before_cursor_execute", trace)
    assert all(
        stmt.startswith("SELECT") and ResearchSnapshotDB.__tablename__ in stmt
        for stmt in statements
    )


def test_optional_import_refuses_missing_configuration(monkeypatch):
    from app.providers import alfred

    def forbidden(*args):
        pytest.fail("network should never be attempted")

    monkeypatch.setattr(alfred, "urlopen", forbidden)
    with pytest.raises(ValueError, match="missing_alfred_key"):
        alfred.fetch_vintages("fred_sofr", "", 10)
    with pytest.raises(ValueError):
        parse_vintages(
            "fred_sofr", [{"date": PRIOR, "value": "nan", "realtime_start": DAY}]
        )
