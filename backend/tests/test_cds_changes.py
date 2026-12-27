"""Offline, synthetic daily CDS observations only."""
import csv
from datetime import date, timedelta
from io import StringIO

import pytest

from app.db.cds_repository import upsert_cds_observations
from app.models.cds import CdsDailyObservation

END = date(2026, 11, 27)  # Friday after US Thanksgiving


def obs(age, value=100, **kw):
    return CdsDailyObservation(symbol="ORCL", entity_name="Synthetic", category="big_tech",
                               trade_date=(END - timedelta(days=age)).isoformat(),
                               par_spread_bps=value, **kw)


def test_same_period_across_pages_and_exports(db_session, api_client):
    upsert_cds_observations(db_session, [obs(0, 120), obs(2), obs(5, 10, confidence="low"),
                                        obs(9, 120), obs(25, 80), obs(28, 90), obs(30, 100)])
    def read(days):
        dash = api_client.get(f"/api/cds/dashboard?lookback_days={days}").json()
        entity = next(e for e in dash["entities"] if e["symbol"] == "ORCL")
        cross = api_client.get("/api/analytics/cross-asset", params={
            "symbol": "ORCL", "as_of_date": END.isoformat(), "lookback_days": days}).json()
        pair = cross["focus_pair"]
        assert entity["change_30d_bps"] == pair["cds_change_30d_bps"] == 20
        assert entity["change_5d_bps"] == pair["cds_change_5d_bps"] == 0
        assert entity["cds_changes"] == pair["cds_changes"]
        return entity["cds_changes"]

    audit = read(90)
    assert audit["1d"]["actual_days"] == 2
    assert audit["5d"]["actual_days"] == 9
    assert audit["5d"]["baseline_date"] == obs(9).trade_date
    assert audit["5d"]["legacy"]["credit-v1"]["change_bps"] == 110
    assert audit["30d"]["legacy"]["credit-v1"]["actual_days"] == 28
    assert audit["30d"]["legacy"]["cross-v1"]["actual_days"] == 25
    assert read(3)["30d"]["actual_days"] == 30
    detail = api_client.get("/api/cds/entity/ORCL/history?lookback_days=3").json()
    assert len(detail["history"]) == 2
    assert detail["entity"]["cds_changes"]["30d"]["actual_days"] == 30
    csv_rows = csv.DictReader(StringIO(api_client.get("/api/cds/export").text))
    row = next(r for r in csv_rows if r["symbol"] == "ORCL")
    assert float(row["change_5d_bps"]) == 0 and row["change_5d_actual_days"] == "9"
    assert row["change_30d_baseline_date"] == obs(30).trade_date


@pytest.mark.parametrize("target, age, matched", [
    (1, 2, True), (1, 3, False), (5, 4, False), (5, 5, True), (5, 16, True), (5, 17, False),
    (30, 27, False), (30, 28, True), (30, 45, True), (30, 46, False),
])
def test_inclusive_windows(target, age, matched):
    from app.analytics.cds_changes import compare_cds
    result = compare_cds([obs(0, 0), obs(age, 0)], target)
    assert result.target_days == target
    if matched:
        assert result.actual_days == age and result.change_bps == 0
        assert result.status == ("exact" if target == 1 or target == age else "within_window")
    else:
        assert result.change_bps is result.baseline_date is result.actual_days is None
        assert result.reason and result.status == "unavailable"


@pytest.mark.parametrize("bad, reason", [(obs(6, confidence="low"), "low_confidence"),
                                           (obs(6, float("inf")), "missing_spread"),
                                           (obs(6, status="unavailable"), "invalid_status")])
def test_exclusions_and_ties(bad, reason):
    from app.analytics.cds_changes import compare_cds
    rows = [obs(0), bad, obs(-1, 800), obs(1, 55), obs(31), obs(29)]
    result = compare_cds(rows, 5, end=END.isoformat())
    assert result.change_bps is None and result.reason == reason
    assert compare_cds(rows, 30, end=END.isoformat()).actual_days == 29


def test_overlay_ignores_carry_and_future_and_exports(db_session, api_client):
    from app.db.repository import upsert_records
    from app.models.dashboard import TickerSkewRecord

    upsert_cds_observations(db_session, [obs(7), obs(0, 110), obs(-1, 800)])
    upsert_records(db_session, [TickerSkewRecord(symbol="ORCL", valuation_date=obs(i).trade_date)
                                for i in (5, 0)])
    day = END.isoformat()
    pair = api_client.get(f"/api/analytics/cross-asset?symbol=ORCL&as_of_date={day}").json()
    assert any(p["cds_filled"] for p in pair["series"])
    item = api_client.get(f"/api/dashboard?valuation_date={day}").json()["items"][0]
    assert item["cds_changes"] == pair["focus_pair"]["cds_changes"]
    assert item["cds_changes"]["5d"]["actual_days"] == 7
    assert item["cds_change_5d_bps"] == 10
    row = next(csv.DictReader(StringIO(api_client.get(f"/api/dashboard/export?valuation_date={day}").text)))
    assert row["change_5d_end_date"] == day
    assert not row["cds_change_30d_bps"] and row["change_30d_reason"] == "no_baseline_in_window"


def test_unknown_focus_does_not_select_a_different_pair(db_session, api_client):
    upsert_cds_observations(db_session, [obs(0), obs(5)])
    cross = api_client.get("/api/analytics/cross-asset?symbol=TYPO&as_of_date=" + END.isoformat()).json()
    assert cross["pairs"] and cross["focus_pair"] is None and not cross["series"]


def test_other_issuer_cannot_supply_baseline():
    from app.analytics.cds_changes import compare_cds
    other = obs(5, 200).model_copy(update={"symbol": "NVDA"})
    assert compare_cds([other, obs(0)], 5).change_bps is None
