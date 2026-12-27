"""Synthetic observations only. Offline public research paths and temporal invariants."""

from datetime import date
from math import sqrt

import pytest

from app.analytics.market_calendar import add_us_business_days
from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.liquidity_repository import upsert_liquidity_points
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from app.models.liquidity import MacroVintage

BASE = "/api/analytics/research/"
DAYS = [add_us_business_days(date(2025, 3, 24), n).isoformat() for n in range(20)]
QUERY = dict(symbol="ORCL", as_of_date=DAYS[15])


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    monkeypatch.setattr(settings, "SCANNER_WINDOW_SESSIONS", 3)
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 3)
    monkeypatch.setattr(settings, "iv_ranges", {"ORCL": {"low": 0.20, "high": 0.60}})


def mark(n, put=None):
    return TickerSkewRecord(
        symbol="ORCL",
        valuation_date=DAYS[n],
        provider="SyntheticOffline",
        put_25d_iv=put if put is not None else 0.30 - (n % 3) * 0.01,
        atm_iv=0.20,
        raw_put_skew_vol_points=0,
        underlying_price=100 + n,
    )


def credit(n, spread):
    return CdsDailyObservation(
        symbol="ORCL",
        entity_name="Synthetic",
        category="big_tech",
        trade_date=DAYS[n],
        par_spread_bps=spread,
        confidence="high",
    )


def seed(db):
    upsert_records(db, [mark(n) for n in range(15)])
    upsert_cds_observations(db, [credit(n, n % 3) for n in range(15)])


def read(client, route, **params):
    response = client.get(BASE + route, params=params)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    return response.json()


def test_exact_z_contributions_earlier_ties_and_no_future_filter(api_client, db_session):
    seed(db_session)
    before = read(api_client, "similar", **QUERY)
    m = before["matches"]
    assert m["target"]["start"] == DAYS[12] and m["target"]["end"] == DAYS[14]
    assert m["target"]["cds_z"] == 1 and m["target"]["pressure_z"] == -1
    assert m["eligible"] == 10 and m["disjoint"] == 4 and m["exclusions"]["overlap"] == 6
    assert [w["end"] for w in m["neighbours"]] == DAYS[2:12:3]
    for w in m["neighbours"]:
        assert w["coverage"] == 1 and w["samples"] == 3 and w["distance"] == 0
        assert w["contributions"] == {"cds_z": 0, "pressure_z": 0}
    # Change all later outcomes, including the delayed option mark on the evaluation date.
    upsert_records(db_session, [mark(i, 0.9) for i in range(15, 20)])
    upsert_cds_observations(db_session, [credit(i, 500) for i in range(16, 20)])
    assert read(api_client, "similar", **QUERY) == before
    # A different target axis has its own normalization. The stock pressure uses minus spot.
    other = read(api_client, "similar", metric="spot", **QUERY)
    assert other["matches"]["target"]["pressure_z"] == -1
    assert other["axis"]["unit"] == "USD"
    upsert_records(db_session, [mark(14, 0.5)])
    changed = read(api_client, "similar", **QUERY)["matches"]
    for w in changed["neighbours"]:
        expected = {k: (changed["target"][k] - w[k]) ** 2 for k in ("cds_z", "pressure_z")}
        assert w["contributions"] == expected
        assert w["distance"] == pytest.approx(sqrt(sum(expected.values())))


def test_missing_windows_variance_and_date_mismatch(api_client, db_session, monkeypatch):
    seed(db_session)
    short = read(api_client, "similar", **{**QUERY, "as_of_date": "2025-03-29"})["matches"]
    assert short["reason"] == "insufficient_disjoint_windows" and short["neighbours"] == []
    flat = read(api_client, "similar", metric="raw_skew_vol", **QUERY)
    assert flat["reason"] == "zero_variance" and flat["cells"][0]["axis"] == 0
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 2)
    upsert_records(db_session, [mark(13, 0)])
    assert read(api_client, "similar", **QUERY)["reason"] == "low_coverage"
    upsert_cds_observations(db_session, [credit(15, 0)])
    assert read(api_client, "similar", **QUERY)["reason"] == "date_mismatch"
    data = read(api_client, "explain", **QUERY)
    assert data["decision"]["severity"] is None and data["cells"][0]["current_gap"] is None
    assert all(r["stance"] == "unknown" for r in data["rules"])
    assert read(api_client, "scan", mode="strict", **QUERY)["reason"] == "joint_vintages_missing"


def test_competing_triggers_and_saved_config(api_client, db_session, monkeypatch):
    # A large positive 5D move conflicts with more intense relative put pressure.
    upsert_records(db_session, [mark(i, 1 if i == 14 else 0.3) for i in range(15)])
    upsert_cds_observations(
        db_session, [credit(i, 100 if i == 14 else 50 + (i + 1) % 2 * 100) for i in range(15)]
    )
    monkeypatch.setattr(settings, "ALERT_CDS_WIDENING_BPS", 10)
    data = read(api_client, "explain", **QUERY)
    d = data["decision"]
    assert d["direction"] == "credit" and d["z_band"] == "options"
    assert d["evidence"]["iv_rank"] == 0
    assert {r["rule"] for r in data["rules"] if r["stance"] == "support"} == {"cds_5d_and_iv_rank"}
    assert "z_options" in {r["rule"] for r in data["rules"] if r["stance"] == "counter"}
    ref = api_client.post("/api/replay/snapshots", params=dict(as_of_date=DAYS[15], mode="revised")).json()[
        "id"
    ]
    monkeypatch.setattr(settings, "ALERT_CDS_WIDENING_BPS", 999)
    assert read(api_client, "explain", **QUERY)["decision"]["direction"] == "options"
    frozen = read(api_client, "explain", symbol="ORCL", snapshot_id=ref)
    assert frozen["decision"] == d and frozen["clock"]["saved_at"]
    assert (
        read(api_client, "provenance", snapshot_id=ref, symbol="ORCL", metric_id="divergence_z")["reading"][
            "samples"
        ]
        == d["sample_count"]
    )
    assert api_client.get(BASE + "scan", params=dict(snapshot_id=ref, as_of_date=DAYS[14])).status_code == 422


def test_release_evidence_and_frozen_differences(api_client, db_session):
    def revision(value, stamp):
        upsert_liquidity_points(
            db_session,
            [
                MacroVintage(
                    source="SyntheticOffline",
                    series_id="yahoo_move",
                    obs_date="2025-04-01",
                    published_at=stamp,
                    value=value,
                )
            ],
        )

    revision(0, "2025-04-02T19:00:00Z")
    revision(7, "2025-04-02T20:00:01Z")
    args = dict(as_of_date="2025-04-02", metric_id="move_index")
    row = read(api_client, "provenance", **args)["reading"]
    assert row["value"] == 0 and row["known_at"].startswith("2025-04-02T19:00:00")
    assert read(api_client, "provenance", mode="revised", **args)["reading"]["known_at"] is None
    ref = api_client.post("/api/replay/snapshots", params={"as_of_date": args["as_of_date"]}).json()["id"]
    diff = read(api_client, "compare", a=ref, b="2025-04-03", metric_id="move_index")
    assert diff["rows"][0]["delta"] == 7
    mixed = read(api_client, "compare", a=ref, b="2025-04-03", mode="revised", metric_id="move_index")
    assert mixed["rows"][0]["delta"] is None and mixed["rows"][0]["reason"] == "different_mode"


@pytest.mark.parametrize(
    "path,params",
    [
        ("scan", {"watchlist": "test"}),
        ("similar", {"limit": 11}),
        ("scan", {"limit": 0}),
        ("provenance", {"metric_id": "input"}),
        ("scan", {"as_of_date": "2100-01-01"}),
        ("explain", {"symbol": "../config"}),
        ("explain", {"mode": "demo"}),
        ("scan", {"metric": "iv_decimal"}),
        ("scan", {"lookback_days": 731}),
    ],
)
def test_reject_private_and_out_of_bounds(api_client, path, params):
    assert api_client.get(BASE + path, params={**QUERY, **params}).status_code == 422
    assert api_client.post(BASE + path, json=QUERY).status_code == 405
