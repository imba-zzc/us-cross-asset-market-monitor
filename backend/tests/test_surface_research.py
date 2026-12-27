"""Synthetic offline EOD archives. No live accounts, provider requests or persistent SQLite files."""

from datetime import date, timedelta
from math import exp, sqrt

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.analytics.pricing import bsm_price
from app.analytics.volatility_surface import local_shape_issue
from app.db.models import OptionSkewRecordDB
from app.db.repository import upsert_records
from app.db.surface_repository import read_archives

A, B = "2025-04-01", "2025-04-02"
URL = "/api/ticker/test/volatility-research?as_of_date=" + B


def reprice(rec, days, vols):
    for chain, n, iv in zip(rec.chains, days, vols):
        chain.expiration = (date.fromisoformat(rec.valuation_date) + timedelta(days=n)).isoformat()
        chain.forward = rec.underlying_price * exp((chain.rate - chain.carry) * n / 365)
        chain.dte = n
        for q in chain.quotes:
            mid = bsm_price(rec.underlying_price, q.strike, n / 365, chain.rate, chain.carry, iv, q.option_type)
            q.mid, q.bid, q.ask, q.iv = mid, mid - 0.015, mid + 0.015, iv
    rec.expiration, rec.dte = rec.chains[0].expiration, days[0]
    rec.implied_forward = rec.chains[0].forward
    return rec


def get(client, params=""):
    response = client.get(URL + params)
    assert response.status_code == 200, response.text[:300]
    return response.json()


def test_coverage_exact_date_and_compact_evidence(api_client, db_session, quoted_terms):
    mock = quoted_terms(day="2025-03-31")
    mock.provider = "MockProvider"
    upsert_records(db_session, [quoted_terms(day=d) for d in (A, B, "2025-04-03")] + [mock])
    data = get(api_client, "&date_a=" + B)
    assert data["archive_dates"] == [B, A]
    assert data["date_a"] == data["date_b"] == B
    assert list(data["days"]) == [B]
    assert data["version"] == "eod-slices-v1"
    assert data["data_label"] == "THETADATA FREE EOD · 1-DAY DELAYED"
    assert data["iv_method"] == data["delta_method"] == "local_bsm"
    for row in data["fixed_dte"] + data["same_expiry"]:
        for key in ("P25", "ATM", "C25"):
            assert row["cells"][key]["change_vol"] == 0
    for s in data["days"][B]["slices"]:
        assert "chains_v2" not in s and "quotes" not in s
        assert s["skew_vol"] == 0
        assert s["parity_pairs"] > 0
        assert s["verified_quotes"] > sum(len(p["quotes"]) for p in s["points"].values())
        for key in ("P25", "C25", "ATM"):
            p = s["points"][key]
            assert sum(q["weight"] for q in p["quotes"]) == pytest.approx(1)
            assert sum(q["iv"] * q["weight"] for q in p["quotes"]) == pytest.approx(p["iv"])
            if key != "ATM":
                assert sum(q["delta"] * q["weight"] for q in p["quotes"]) == pytest.approx(data["axis"][key])
    assert data["days"][B]["slices"][1]["forward_vol_pct"] == pytest.approx(
        100 * sqrt((90 * 0.31**2 - 30 * 0.35**2) / 60), abs=0.005
    )
    assert api_client.get(URL + "&date_b=2025-04-03").status_code == 422


def test_expiry_roll_and_constant_remaining_days(api_client, db_session, quoted_terms):
    a = quoted_terms(day=A)
    b = reprice(quoted_terms(day=B), [29, 89], [0.37, 0.32])
    upsert_records(db_session, [a, b])
    data = get(api_client)
    assert (data["date_a"], data["date_b"]) == (A, B)
    front = data["same_expiry"][0]
    assert front["target"] == a.expiration == b.expiration
    assert front["legs_a"][0]["dte"] == 30 and front["legs_b"][0]["dte"] == 29
    assert front["cells"]["P25"]["change_vol"] == pytest.approx(2.0)
    fixed = {row["target"]: row for row in data["fixed_dte"]}
    assert fixed[29]["cells"]["P25"]["change_vol"] is None
    assert fixed[29]["cells"]["P25"]["diagnostic_a"] == "maturity_extrapolation"
    assert fixed[90]["cells"]["ATM"]["diagnostic_b"] == "maturity_extrapolation"
    assert [leg["weight"] for leg in fixed[30]["legs_b"]] == pytest.approx([59 / 60, 1 / 60])
    expected = sqrt((59 / 60 * 0.37**2 * 29 + 1 / 60 * 0.32**2 * 89) / 30)
    assert fixed[30]["cells"]["P25"]["change_vol"] == pytest.approx(100 * (expected - 0.35))
    for name, rec in [("a", a), ("b", b)]:
        for leg in fixed[30]["legs_" + name]:
            day = data["days"][data["date_" + name]]
            assert day["date"] == rec.valuation_date
            s = next(s for s in day["slices"] if s["expiration"] == leg["expiration"])
            chain = next(c for c in rec.chains if c.expiration == s["expiration"])
            for q in s["points"]["P25"]["quotes"]:
                assert any(
                    q["strike"] == orig.strike
                    and orig.option_type == "put"
                    and (q["bid"], q["ask"]) == (orig.bid, orig.ask)
                    for orig in chain.quotes
                )
    reverse = get(api_client, "&date_a=" + B + "&date_b=" + A)
    assert reverse["same_expiry"][0]["cells"]["P25"]["change_vol"] == pytest.approx(-2.0)


def test_no_roll_substitution_and_one_wing_missing(api_client, db_session, quoted_terms):
    a, b = quoted_terms(day=A), quoted_terms(day=B)
    b.chains[0].quotes = [q for q in b.chains[0].quotes if q.option_type == "put" or q.strike <= 154]
    upsert_records(db_session, [a, b])
    data = get(api_client)
    assert all(row["cells"]["ATM"]["change_vol"] is None for row in data["same_expiry"])
    for row in data["fixed_dte"][:2]:
        assert row["cells"]["P25"]["change_vol"] == 0
        assert row["cells"]["C25"]["diagnostic_b"] == "missing_delta_bracket"
        assert row["cells"]["C25"]["change_vol"] is None
    assert data["days"][B]["slices"][0]["skew_vol"] is None


@pytest.mark.parametrize("failure", ["crossed", "bounds", "sparse", "dte", "parity", "quality"])
def test_reject_bad_inputs(api_client, db_session, quoted_terms, failure):
    rec = quoted_terms(day=B)
    c = rec.chains[0]
    if failure in ("crossed", "bounds"):
        for q in c.quotes:
            q.ask, q.bid = (1.0, 2.0) if failure == "crossed" else (300.0, 300.0)
    elif failure == "sparse":
        c.quotes = [q for q in c.quotes if q.strike == 150]
    elif failure == "dte":
        c.dte = 31
    elif failure == "parity":
        c.forward_sample_count = 0
    else:
        c.quality = "display_only"
    upsert_records(db_session, [rec])
    data = get(api_client, "&date_a=" + B)
    assert data["fixed_dte"][0]["cells"]["ATM"]["change_vol"] is None
    assert data["fixed_dte"][0]["cells"]["ATM"]["diagnostic_b"]
    assert data["fixed_dte"][1]["cells"]["P25"]["change_vol"] is None
    assert data["fixed_dte"][-1]["cells"]["P25"]["change_vol"] == 0


def test_calendar_reversal_and_local_checks(api_client, db_session, quoted_terms):
    rec = reprice(quoted_terms(day=B), [30, 90], [0.48, 0.22])
    upsert_records(db_session, [rec])
    data = get(api_client, "&date_a=" + B)
    for row in data["fixed_dte"] + data["same_expiry"]:
        assert row["cells"]["ATM"]["change_vol"] is None
        assert row["cells"]["ATM"]["diagnostic_a"] == "calendar_variance_inversion"
    assert data["days"][B]["slices"][1]["forward_vol_pct"] is None
    c = rec.chains[0]
    for center, code in [(0.51, "convexity_failed"), (0.9, "vertical_spread_failed")]:
        assert local_shape_issue({145: 0.48, 150: center, 155: 0.48}, 150, center, 150, 30 / 365, c) == code


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("term_method", "constant_maturity_total_variance", "incompatible_term_method"),
        ("provider", "OTHER_TEST_SOURCE", "incompatible_provider"),
        ("iv_method", "other", "incompatible_model"),
    ],
)
def test_method_change(api_client, db_session, quoted_terms, field, value, reason):
    a, b = quoted_terms(day=A), quoted_terms(day=B)
    setattr(b, field, value)
    upsert_records(db_session, [a, b])
    data = get(api_client)
    cell = data["fixed_dte"][0]["cells"]["ATM"]
    assert (data["diagnostic"] or cell["diagnostic_b"]) == reason
    assert cell["change_vol"] is None


def test_legacy_without_chains_or_column(api_client, db_session, quoted_terms):
    old = quoted_terms(day=B)
    old.chains = []
    upsert_records(db_session, [old])
    data = get(api_client)
    assert data["archive_dates"] == [] and data["date_a"] is None
    assert data["days"][B]["diagnostic"] == "missing_chain_archive"
    db_session.query(OptionSkewRecordDB).one().chains_v2 = b"bad-archive"
    db_session.commit()
    assert get(api_client)["days"][B]["diagnostic"] == "unreadable_chain_archive"
    with Session(create_engine("sqlite:///:memory:")) as db:
        db.execute(text("CREATE TABLE option_skew_records (symbol TEXT, valuation_date TEXT)"))
        assert read_archives(db, "TEST", B, A, B)[-1][A] == "missing_chain_archive"


@pytest.mark.parametrize("constant", [False, True])
def test_archived_snapshot_atm_has_its_own_evidence(constant, monkeypatch, db_session, api_client):
    # Use the project's synthetic refresh fixture, including its normalized mid precision.
    from test_constant_maturity import Market, process
    from app.config import settings

    monkeypatch.setattr(settings, "CONSTANT_MATURITY_ENABLED", constant)
    rec = process(Market([27, 33, 90] if constant else [30, 90]))
    upsert_records(db_session, [rec])
    url = f"/api/ticker/NVDA/volatility-research?as_of_date={A}&date_a={A}"
    day = api_client.get(url).json()["days"][A]
    assert day["snapshot_atm_iv"] == rec.atm_iv
    assert len(day["snapshot_legs"]) == (2 if constant else 1)
    assert sum(item["weight"] for item in day["snapshot_legs"]) == 1
    for item in day["snapshot_legs"]:
        s = next(s for s in day["slices"] if s["expiration"] == item["expiration"])
        snap = s["points"]["snapshot_atm"]
        assert snap["method"] == "snapshot_nearest"
        assert snap["iv"] == sum(q["iv"] * q["weight"] for q in snap["quotes"])
        assert all(q["strike"] == snap["model_strike"] for q in snap["quotes"])
    rec.atm_iv += 0.01
    upsert_records(db_session, [rec])
    assert api_client.get(url).json()["days"][A]["snapshot_legs"] == []


def test_repricing_and_strict_discounted_boundaries(quoted_terms, api_client, db_session):
    from app.analytics.pricing import bsm_price_bounds
    from app.analytics.volatility_surface import quote_iv

    record = quoted_terms(day=B)
    chain = record.chains[0]
    args = (record.underlying_price, 30 / 365, chain.rate, chain.carry)
    q = next(q for q in chain.quotes if q.option_type == "call" and q.strike == 140)
    for bound in bsm_price_bounds(args[0], q.strike, *args[1:], "call"):
        boundary = q.model_copy(update=dict(bid=bound, ask=bound, mid=bound))
        assert quote_iv(boundary, *args) is None
    for q in chain.quotes:
        q.iv, q.delta = 0.8, 0.99
    upsert_records(db_session, [record])
    p = get(api_client, "&date_a=" + B)["days"][B]["slices"][0]["points"]["P25"]
    assert p["iv"] == pytest.approx(0.35, abs=1e-6)
    assert all(q["delta"] < 0 for q in p["quotes"])


def test_invalid_middle_expiry_cannot_be_skipped(quoted_terms, api_client, db_session):
    rec = quoted_terms(day=B)
    rec.chains.insert(1, rec.chains[0].model_copy(deep=True))
    reprice(rec, [30, 60, 90], [0.35, 0.32, 0.31])
    rec.chains[1].dte = 59
    upsert_records(db_session, [rec])
    data = get(api_client, "&date_a=" + B)
    assert not data["days"][B]["has_depth"]
    rows = {r["target"]: r for r in data["fixed_dte"]}
    assert rows[60]["cells"]["ATM"]["diagnostic_b"] == "invalid_expiration"
    assert rows[30]["cells"]["ATM"]["change_vol"] == rows[90]["cells"]["ATM"]["change_vol"] == 0
    assert all(s["forward_vol_pct"] is None for s in data["days"][B]["slices"])


def test_partial_constant_snapshot_keeps_verified_coordinates(quoted_terms, api_client, db_session):
    rec = quoted_terms(day=B)
    rec.status = "constant_maturity_unavailable"
    rec.term_method = "constant_maturity_total_variance"
    rec.chains[0].quotes = [q for q in rec.chains[0].quotes if q.option_type == "put" or q.strike <= 154]
    upsert_records(db_session, [rec])
    grid = get(api_client, "&date_a=" + B)["fixed_dte"]
    assert grid[0]["cells"]["C25"]["change_vol"] is None
    assert grid[0]["cells"]["P25"]["change_vol"] == 0


def test_damaged_dated_slice_reserves_a_gap(api_client, db_session, quoted_terms):
    import json
    import zlib

    upsert_records(db_session, [quoted_terms(day=B)])
    row = db_session.query(OptionSkewRecordDB).one()
    payload = json.loads(zlib.decompress(row.chains_v2))
    payload.append({"expiration": "2025-06-01", "quotes": "unreadable"})
    row.chains_v2 = zlib.compress(json.dumps(payload).encode())
    db_session.commit()
    data = get(api_client, "&date_a=" + B)
    cells = {r["target"]: r["cells"]["ATM"] for r in data["fixed_dte"]}
    assert cells[60]["diagnostic_a"] == "unreadable_chain_archive"
    assert cells[60]["change_vol"] is None
    assert cells[30]["change_vol"] == cells[90]["change_vol"] == 0
