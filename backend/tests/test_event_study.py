"""Synthetic hand-calculated observations only, isolated in-memory SQLite."""

import csv
from datetime import date, timedelta
import io

import pytest

from app.analytics.market_calendar import add_us_business_days
from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.models import EventReportDB, WatchlistGroupDB
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from desktop.exports import navigation

URL = "/api/analytics/event-study"
D = [add_us_business_days(date(2025, 1, 16), i).isoformat() for i in range(70)]
BASE = dict(event="inversion", symbol="ORCL", start=D[0], end=D[10], horizons=[5])


def mark(i, price=100, sym="ORCL", inverted=False, put=0.3, atm=0.2, skew=0, **extra):
    day = date.fromisoformat(D[i])
    far = atm - 0.01 if inverted else atm + 0.01
    return TickerSkewRecord(
        symbol=sym,
        valuation_date=D[i],
        underlying_price=price,
        provider="SyntheticOffline05",
        atm_iv=atm,
        put_25d_iv=put,
        raw_put_skew_vol_points=skew,
        term_dte=90,
        term_expiration=(day + timedelta(days=90)).isoformat(),
        iv_90d=far,
        term_slope_30_90=1 if inverted else -1,
        **extra,
    )


def tape(i, value, **kw):
    return CdsDailyObservation(
        symbol="ORCL",
        entity_name="Synthetic",
        category="big_tech",
        trade_date=D[i],
        par_spread_bps=value,
        **kw,
    )


def run(client, **params):
    response = client.post(URL, json={**BASE, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_holiday_entries_zero_and_audited_path(api_client, db_session):
    # Thu, Fri, Tue after MLK. Signal 50, entry 100, peak 150, trough 120, exit 135.
    prices = [45, 50, 100, 150, 120, 125, 130, 135]
    upsert_records(
        db_session,
        [mark(i, p, inverted=i == 1) for i, p in enumerate(prices)]
        + [mark(2, 200, "SPY"), mark(7, 220, "SPY")],
    )
    result = run(
        api_client, occurrence="first", start=D[1], cost_bps=3, slippage_bps=2, horizons=[5, 10, 20, 60]
    )
    (event,) = result["events"]
    assert event["signal_date"] == "2025-01-17" and event["entry_date"] == "2025-01-21"
    assert event["first_known_at"] == "2025-01-18T16:00:00-05:00"
    assert event["outcomes"]["5"]["exit_date"] == D[7]
    stats = result["windows"][0]
    assert stats["samples"] == stats["events"] == stats["drawdown_samples"] == stats["excess_samples"] == 1
    assert stats["mean_pct"] == stats["median_pct"] == pytest.approx(34.9)
    assert stats["mean_excess_pct"] == pytest.approx(24.9)
    assert stats["mean_drawdown_pct"] == pytest.approx(-20)
    assert stats["down_pct"] == 0 and stats["mean_ci95"] is None
    assert [p["mean_pct"] for p in result["path"][59:62]] == pytest.approx([-10, 0, 100])
    assert all(w["skipped"] == {"exit_after_cutoff": 1} for w in result["windows"][1:])
    # Revised prices stop strictly before the research day.
    assert run(api_client, end=D[7])["windows"][0]["samples"] == 0
    assert run(api_client, end=D[8])["windows"][0]["samples"] == 1
    assert run(api_client, end=D[1])["events"] == []
    assert run(api_client, end=D[2])["windows"][0]["skipped"] == {"entry_after_cutoff": 1}


def test_release_after_close_never_executes_earlier_or_leaks_into_cutoff(api_client, db_session):
    upsert_records(db_session, [mark(i, inverted=i in (0, 1)) for i in range(10)])
    floors = {D[0]: "2025-01-21T21:01:00Z"}
    assert not run(api_client, end=D[2], release_floors=floors)["events"]
    result = run(api_client, release_floors=floors)
    assert [e["entry_date"] for e in result["events"]] == [D[3], D[3]]
    assert result["events"][0]["first_known_at"] == "2025-01-21T16:01:00-05:00"
    assert result["windows"][0]["clusters"] == 1
    assert (
        api_client.post(URL, json={**BASE, "release_floors": {D[0]: D[1] + "T16:01:00"}}).status_code == 422
    )


@pytest.mark.parametrize("missing,reason", [(1, "missing_entry"), (6, "missing_exit"), (4, None)])
def test_price_gaps_and_missing_benchmark_are_separate(api_client, db_session, missing, reason):
    upsert_records(
        db_session,
        [
            mark(i, inverted=i == 0, status="valid" if i == 0 else "delta_too_far")
            for i in range(9)
            if i != missing
        ],
    )
    result = run(api_client)
    w = result["windows"][0]
    assert result["returns"] == "gross" and w["mean_excess_pct"] is None and w["excess_samples"] == 0
    assert w["mean_drawdown_pct"] is None
    if reason:
        assert w["skipped"] == {reason: 1} and w["mean_pct"] is None and w["down_pct"] is None
    else:
        assert w["samples"] == 1 and w["mean_pct"] == w["median_pct"] == w["down_pct"] == 0
        assert w["diagnostics"] == {"missing_benchmark_entry": 1, "path_gap": 1}
        assert result["path"][-1]["mean_pct"] is None
        assert result["events"][0]["outcomes"]["5"]["gap_date"] == D[4]


def test_transitions_cooldown_and_future_perturbation(api_client, db_session):
    upsert_records(db_session, [mark(i, inverted=i in (1, 2, 3, 5, 6, 8)) for i in range(10) if i != 4])
    first = run(api_client, occurrence="first", start=D[1])
    assert [e["signal_date"] for e in first["events"]] == [D[1], D[8]]
    assert first["exclusions"]["ORCL"]["unknown_prior"] == 1
    assert not run(api_client, start=D[2], occurrence="first", end=D[4])["events"]
    before = run(api_client, cooldown=4)
    assert [e["signal_date"] for e in before["events"]] == [D[1], D[5]]
    upsert_records(db_session, [mark(10, 900, inverted=True), mark(15, 50)])
    assert before == run(api_client, cooldown=4)
    upsert_records(db_session, [mark(2, None, inverted=True)])
    assert [e["signal_date"] for e in run(api_client, cooldown=4)["events"]] == [D[1], D[5]]


def test_rolling_and_holdout_purge_on_real_sessions(api_client, db_session):
    # 40 sessions, 20 in sample, 2 disjoint 10-session OOS blocks. Exit at i + 6.
    upsert_records(db_session, [mark(i, inverted=True) for i in range(41)])
    report = run(api_client, end=D[40], train_pct=50, folds=2)
    split = report["validation"]
    assert report["windows"][0]["samples"] == 34
    for side in ("train", "test"):
        assert split[side]["windows"][0]["samples"] == 14
    assert split["train"]["windows"][0]["skipped"] == {"cross_boundary": 6}
    a, b = split["rolling"]
    assert a["train"]["end"] < a["test"]["start"] <= a["test"]["end"] < b["test"]["start"]
    assert b["train"]["start"] == D[10] and b["train"]["end"] == D[29]
    assert a["test"]["windows"][0]["samples"] == b["test"]["windows"][0]["samples"] == 4
    assert a["test"]["windows"][0]["skipped"] == {"cross_boundary": 6}
    # Outcomes in test must not change the training report.
    upsert_records(db_session, [mark(22, 999, inverted=True)])
    assert run(api_client, end=D[40], train_pct=50, folds=2)["validation"]["train"] == split["train"]


def test_watchlist_same_date_transitive_overlap_and_bootstrap(api_client, db_session, monkeypatch):
    db_session.add(WatchlistGroupDB(group_id="g", name="Synthetic", symbols_json='["AMD","ORCL","AMD"]'))
    db_session.commit()
    monkeypatch.setattr(settings, "EVENT_MIN_CLUSTERS", 2)
    # [1,6], [6,11], [11,16] touch. [17,22] is independent. Both symbols travel together.
    upsert_records(
        db_session,
        [
            mark(i, 90 if i == 22 else 100, s, inverted=i in (0, 5, 10, 16))
            for i in range(23)
            for s in ("AMD", "ORCL")
        ],
    )

    def stats():
        return run(api_client, symbol=None, watchlist="g", end=D[23], seed=7)["windows"][0]

    w = stats()
    assert w["samples"] == 8 and w["clusters"] == 2
    assert w["mean_pct"] == pytest.approx(-2.5) and w["median_pct"] == 0 and w["down_pct"] == 25
    assert w["mean_ci95"] == pytest.approx([-10, 0]) and stats() == w
    assert api_client.post(URL, json={**BASE, "symbol": None, "watchlist": "missing"}).status_code == 422


def test_joint_uses_dated_rank_and_whole_cross_section(api_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "cross_sectional_percentile")
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 2)
    monkeypatch.setattr(settings, "iv_ranges", {})
    monkeypatch.setattr(settings, "SCORE_HIGH_MIN", 75)
    rows = [
        mark(0, atm=0.1),
        mark(1, skew=2, iv_rank=0, skew_score=0),
        mark(1, sym="AMD", skew=2),
        mark(1, sym="SPY", skew=0),
    ]
    upsert_records(db_session, rows)
    (event,) = run(api_client, event="joint")["events"]
    assert event["evidence"]["skew_score"] == 75 and event["evidence"]["iv_rank"] == 100
    upsert_records(db_session, [mark(5, skew=50, atm=3, term_method="constant_maturity_total_variance")])
    assert run(api_client, event="joint")["events"][0]["evidence"] == event["evidence"]


@pytest.mark.parametrize("sign,name", [(1, "credit"), (-1, "options")])
def test_causal_scanner_matches_selected_cell_and_ignores_future_method(
    api_client, db_session, monkeypatch, sign, name
):
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 3)
    monkeypatch.setattr(settings, "SCANNER_WINDOW_SESSIONS", 3)
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    upsert_records(db_session, [mark(i, 100 + sign * i, put=0.4 - sign * i / 100) for i in range(3)])
    upsert_cds_observations(db_session, [tape(i, 10 + sign * i) for i in range(3)])
    cross = api_client.get("/api/analytics/cross-asset", params={"symbol": "ORCL", "as_of_date": D[3]}).json()
    for metric in ("spot", "put_25d_iv_pct"):
        evidence = run(api_client, event=name, metric=metric)["events"][0]["evidence"]
        assert evidence["gap"] == cross["focus_pair"]["scan"][metric]["current_gap"] == sign * 2
    upsert_records(
        db_session, [mark(3, put=0.7, term_method="constant_maturity_total_variance"), mark(4, put=0.1)]
    )
    upsert_cds_observations(db_session, [tape(3, 3), tape(4, 45)])
    assert [e["signal_date"] for e in run(api_client, event=name)["events"]] == [D[2]]


def test_independent_credit_alert_branch_and_null_gap(api_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    monkeypatch.setattr(settings, "iv_ranges", {"ORCL": {"low": 0.2, "high": 0.4}})
    upsert_records(db_session, [mark(0), mark(3)])
    upsert_cds_observations(db_session, [tape(0, 0), tape(3, 25)])
    assert not run(api_client, event="credit")["events"]
    (event,) = run(api_client, event="credit", basis="alert")["events"]
    assert event["evidence"]["change_bps"] == 25 and event["evidence"]["iv_rank"] == 0
    assert event["evidence"]["triggers"] == ["cds_5d_and_iv_rank"] and event["evidence"]["gap"] is None


@pytest.mark.parametrize("lookback", [1, 180])
def test_credit_baseline_does_not_depend_on_return_horizons(api_client, db_session, monkeypatch, lookback):
    # The eligible 13-day-old CDS baseline has no option chain and predates the 5-session path.
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    monkeypatch.setattr(settings, "iv_ranges", {"ORCL": {"low": 0.2, "high": 0.4}})
    upsert_records(db_session, [mark(8)])
    upsert_cds_observations(db_session, [tape(0, 0), tape(8, 25)])
    params = dict(event="credit", basis="alert", start=D[8], lookback_days=lookback)
    for horizons in ([5], [5, 60]):
        (event,) = run(api_client, **params, horizons=horizons)["events"]
        assert event["signal_date"] == D[8]
        assert event["evidence"]["baseline"] == D[0]
        assert event["evidence"]["change_bps"] == 25
        assert event["evidence"]["pairs"] == 1
        assert event["evidence"]["gap"] is None


def test_snapshot_preview_conflict_export_and_old_contract(api_client, db_session):
    assert api_client.get(URL + "/options").json()["groups"] == []
    assert not db_session.query(WatchlistGroupDB).count()
    assert run(api_client)["windows"][0]["mean_pct"] is None
    upsert_records(db_session, [mark(i, inverted=i == 0) for i in range(9)])
    before = run(api_client)
    assert not db_session.query(EventReportDB).count()
    url = URL + "/reports?fingerprint=" + before["fingerprint"]
    saved = api_client.post(url, json=BASE)
    assert saved.status_code == 201
    key = saved.json()["id"]
    upsert_records(db_session, [mark(6, 150)])
    assert api_client.post(url, json=BASE).status_code == 409
    assert api_client.get(URL + "/reports/" + key).json()["windows"][0]["mean_pct"] == 0
    assert api_client.get(URL + "/options").json()["reports"] == [saved.json()]
    path = URL + "/export?id=" + key
    response = api_client.get(path)
    assert response.headers["content-type"].startswith("text/csv")
    (row,) = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    assert row["benchmark_pct"] == "" and float(row["return_pct"]) == 0
    assert "THETADATA FREE EOD · 1-DAY DELAYED" in row["source"] and "BSM" in row["source"]
    origin = "http://127.0.0.1:8765"
    assert navigation(origin + path, origin) == "export"
    assert navigation(origin + path + "&bad=x", origin) == "deny"
    custom = api_client.get("/api/analytics/backtest/custom?symbol=ORCL&horizon=5&min_term_slope=0").json()
    assert custom["entry_lag_sessions"] == 1 and custom["avg_return_pct"] == 50
    assert "events" not in custom and "regimes" in api_client.get("/api/analytics/backtest").json()


@pytest.mark.parametrize(
    "bad",
    [
        dict(horizons=[]),
        dict(horizons=[1]),
        dict(start=D[11]),
        dict(watchlist="a"),
        dict(cost_bps=-1),
        dict(mode="strict"),
        dict(basis="alert", metric="spot"),
    ],
)
def test_reject_invalid_inputs(api_client, bad):
    assert api_client.post(URL, json={**BASE, **bad}).status_code == 422


def test_saved_scanner_cell_is_only_a_reference_after_revision(api_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 3)
    upsert_records(db_session, [mark(i, put=0.4 - i / 100) for i in range(3)])
    upsert_cds_observations(db_session, [tape(i, 10 + i) for i in range(3)])
    saved = api_client.post("/api/replay/snapshots", params={"as_of_date": D[3], "mode": "revised"}).json()
    spec = dict(event="credit", end=D[3], source_snapshot=saved["id"])
    assert run(api_client, **spec)["source"]["gap"] == 2
    upsert_records(db_session, [mark(2, put=0.8)])
    new = run(api_client, **spec)
    assert new["source"]["gap"] == 2 and not new["events"]
    assert api_client.post(URL, json={**BASE, **spec, "end": D[4]}).status_code == 422


def test_late_price_cannot_supply_exit_or_path(api_client, db_session):
    upsert_records(db_session, [mark(i, inverted=i == 0) for i in range(10)])
    result = run(api_client, release_floors={D[6]: D[10] + "T16:05:00-05:00"})
    assert result["price_cutoff"] == D[5]
    assert result["events"][0]["outcomes"]["5"]["exit_price"] is None
    assert result["windows"][0]["skipped"] == {"exit_after_cutoff": 1}
    assert result["exclusions"]["ORCL"]["not_available_yet"] == 4


def test_after_early_close_moves_to_next_session_and_respects_dst():
    from datetime import datetime
    from app.analytics.event_signals import entry_close

    friday = datetime.fromisoformat("2025-07-03T13:01:00-04:00")
    assert entry_close(date(2025, 7, 2), friday).isoformat() == "2025-07-07T16:00:00-04:00"
