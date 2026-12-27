"""Explicitly fictional, offline fixtures. Never touch personal credentials or local market files."""

import csv
from io import StringIO
import json
from unittest.mock import Mock

import pytest
from sqlalchemy import event

from app.config import settings
from app.db.database import Base, engine
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord
from app.providers.mock import DEMO_LABEL, MOCK_BASE_DATA, MockMarketDataProvider
from app.scripts.build_teaching_case import OUTPUT, SYMBOL, normalized_case
from app.services import notification_service
from app.services.refresh_service import refresh_service
from desktop.exports import PAGES, navigation


def test_committed_lesson_reproduces_without_sql_jobs_providers_or_notifications(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The teaching generator may use only its own in-memory inputs")

    for name in (
        "send_webhook_notification",
        "send_desktop_notification",
        "dispatch_post_sync_notifications",
    ):
        monkeypatch.setattr(notification_service, name, forbidden)
    monkeypatch.setattr(refresh_service, "trigger_refresh_async", forbidden)
    monkeypatch.setattr(refresh_service, "get_or_build_mock_snapshot", forbidden)
    monkeypatch.setattr(MockMarketDataProvider, "get_latest_available_date", forbidden)
    event.listen(engine, "before_cursor_execute", forbidden)
    try:
        case = normalized_case()
        assert case == json.loads(OUTPUT.read_text(encoding="utf-8"))
    finally:
        event.remove(engine, "before_cursor_execute", forbidden)
    assert case["label"] == DEMO_LABEL and SYMBOL not in MOCK_BASE_DATA
    assert case["option_convention"].startswith("THETADATA FREE EOD · 1-DAY DELAYED")
    scan = case["scan"]["cells"]["put_25d_iv_pct"]
    assert scan["state"] == "credit" and scan["current_gap"] == 2.31
    assert scan["count"] + 1 == scan["sessions"]
    gap = next(p for p in scan["points"] if p["date"] == case["gap_day"])
    assert gap["exclusion"] == "missing_cds" and gap["gap"] is None and gap["cds_bps"] is None
    assert scan["last"]["date"] == case["snapshots"][1]["day"]
    for snapshot in case["snapshots"]:
        o = snapshot["option"]
        assert o["raw_put_skew"] == pytest.approx(o["put_25d_iv"] - o["call_25d_iv"])
        assert o["raw_put_skew_vol_points"] == round(100 * o["raw_put_skew"], 4)
        for side in ("put", "call"):
            wing = o[side + "_contract_details"]
            qs = wing["source_contracts"]
            assert len(qs) == 2
            assert min(q["delta"] for q in qs) <= wing["target_delta"] <= max(q["delta"] for q in qs)
            assert all(0 < q["bid"] <= q["mid"] <= q["ask"] for q in qs)
        assert all(move["end_date"] <= snapshot["day"] for move in snapshot["credit"])
    rows = case["comparison"]["readings"]
    assert rows["lab_pe"]["delta"] == rows["fed_net_liquidity_t"]["delta"] == 0
    assert rows["cds_5y_bps"]["delta"] == 35
    assert case["snapshots"][1]["credit"][0]["change_bps"] == 0
    assert len({r["b"]["observation_date"] for r in rows.values()}) == 3
    funds = rows["cftc_net_notional_b"]
    assert funds["a"]["value"] == 0 and funds["b"]["value"] is funds["delta"] is None
    assert funds["reason"] == "missing_value"


@pytest.mark.parametrize("seed", [False, True])
def test_production_and_old_demo_are_separate(api_client, db_session, monkeypatch, seed):
    monkeypatch.setattr(settings, "tickers", ["NVDA"])
    if seed:
        upsert_records(
            db_session,
            [
                TickerSkewRecord(
                    symbol="NVDA",
                    valuation_date="2025-06-13",
                    provider="SyntheticOfflineTest",
                    underlying_price=119,
                    atm_iv=0.25,
                    raw_put_skew=0,
                    raw_put_skew_vol_points=0,
                )
            ],
        )

    def counts():
        return {t.name: db_session.query(t).count() for t in Base.metadata.sorted_tables}

    before = counts()
    home = "/api/overview/command-center"
    export = "/api/dashboard/export"
    cache = api_client.get(home).json()
    real = api_client.get(export).text
    assert bool(list(csv.DictReader(StringIO(real)))) is seed
    assert SYMBOL not in real and "demo_notice" not in real
    for url in (
        home,
        "/api/analytics/cross-asset",
        "/api/dashboard",
        "/api/watchlists?read_only=true",
        "/api/replay/snapshots",
        "/api/overview/setup",
    ):
        response = api_client.get(url, params={"demo": "case"}) if "?" not in url else api_client.get(url)
        assert response.is_success and SYMBOL not in response.text and DEMO_LABEL not in response.text
    mock = api_client.get(export, params={"force_mock": "true", "valuation_date": "2025-06-13"})
    items = list(csv.DictReader(StringIO(mock.text)))
    assert items and all(DEMO_LABEL in item["demo_notice"] for item in items)
    assert SYMBOL not in mock.text
    assert api_client.get(export).text == real
    assert api_client.get(home).json() == cache
    assert before == counts()


def test_configuration_guide_has_no_raw_errors_or_settings(api_client, monkeypatch):
    from app.services.cds_service import cds_service

    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 17)
    monkeypatch.setattr(
        cds_service,
        "get_refresh_status",
        Mock(return_value={"status": "error", "error": "private detail", "warnings": ["private detail"]}),
    )
    response = api_client.get("/api/overview/setup")
    assert "private detail" not in response.text
    guide = response.json()
    assert guide["jobs"]["credit"] == "error" and guide["history"]["scan_pairs"] == 17
    assert guide["options"] == "unconfigured"
    assert set(guide) == {"jobs", "options", "history", "sec_default_contact"}


def test_desktop_allows_the_existing_pages_only():
    origin = "http://127.0.0.1:19777"
    for path in PAGES:
        assert navigation(origin + path + "?demo=case", origin) == "page"
    assert navigation(origin + "/analytics/?demo=case&step=compare", origin) == "page"
    assert navigation(origin + "/api/dashboard/export?demo=case", origin) == "deny"
