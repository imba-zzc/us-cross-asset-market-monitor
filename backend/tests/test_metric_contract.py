"""Synthetic, offline, isolated SQLite regressions. No vendor account or notification delivery."""
from datetime import date
from html import unescape
from importlib import import_module
from statistics import mean, stdev

import pytest

from app.analytics.market_calendar import add_us_business_days
from app.analytics.option_selection import filter_valid_quotes
from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from app.models.market_data import OptionEODObservation
from app.services import analytics_service, notification_service

DAYS = [add_us_business_days(date(2025, 3, 31), n).isoformat() for n in range(12)]
END, EVAL = DAYS[9:11]
PATH = "/api/analytics/cross-asset"
RADAR = "/api/overview/command-center?pillar=credit&lookback_days=120"
BRIEF = "/api/notifications/brief"


@pytest.fixture(autouse=True)
def isolated_clock(monkeypatch):
    cds_service = import_module("app.services.cds_service")
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    monkeypatch.setattr(settings, "iv_ranges", {"ORCL": {"low": .20, "high": .60}})
    monkeypatch.setattr(analytics_service, "us_eastern_today", lambda: date.fromisoformat(EVAL))
    monkeypatch.setattr(cds_service, "us_eastern_today", lambda: date.fromisoformat(EVAL))


def seed(db, *, put=lambda i: .3 + i / 100, spread=lambda i: 100 + i * 5, atm=lambda i: .28,
         count=10, rate=0., confidence=lambda i: "high", quality=lambda i: "valid"):
    upsert_records(db, [
        TickerSkewRecord(symbol="ORCL", valuation_date=d, underlying_price=100 + i,
                         atm_iv=atm(i), put_25d_iv=put(i), call_25d_iv=put(i),
                         raw_put_skew_vol_points=0 if put(i) is not None else None, status=quality(i))
        for i, d in enumerate(DAYS[:count])
    ])
    upsert_cds_observations(db, [
        CdsDailyObservation(symbol="ORCL", entity_name="Synthetic", category="big_tech", trade_date=d,
                            par_spread_bps=spread(i), risk_free_rate=rate, rate_source="synthetic_test",
                            recovery_rate=.35, confidence=confidence(i))
        for i, d in enumerate(DAYS[:count])
    ])


def read(client, day=EVAL):
    data = client.get(PATH, params=dict(symbol="ORCL", as_of_date=day, lookback_days=120)).json()
    assert data["evaluated_on"] == day
    return data["focus_pair"]


def radar(client):
    return [s for s in client.get(RADAR).json()["signals"] if s["signal_type"] != "merton_residual"]


def test_catalog_read_only_and_normalized(api_client):
    path = "/api/analytics/metrics"
    items = api_client.get(path).json()
    catalog = {m["id"]: m for m in items}
    assert len(items) == len(catalog)
    home = api_client.get("/api/overview/command-center").json()
    assert set(home["market_pulse"]) == set(home["market_pulse_dates"])
    assert set(home["market_pulse"]) <= home["metric_definitions"].keys()
    for pillar in home["pillars"].values():
        assert set(pillar["metrics"]) <= home["metric_definitions"].keys()
    assert all(catalog[k] == v for k, v in home["metric_definitions"].items())
    assert all(set(item) == {"id", "name_zh", "name_en", "source", "frequency", "available_at",
                             "unit", "missing_policy", "method_version", "analyses"} for item in items)
    assert all(all(item.values()) for item in items)
    assert catalog["raw_skew_vol"]["unit"] == "volatility points"
    assert catalog["divergence_z"]["unit"] == "difference of z-scores"
    assert catalog["cds_change_5d_bps"]["method_version"] == "cds-change-v2"
    assert "THETADATA FREE EOD · 1-DAY DELAYED" in catalog["atm_iv_pct"]["source"]
    assert catalog["atm_iv_pct"]["unit"] == "percent"
    assert catalog["merton_residual_bps"]["method_version"] != catalog["credit_merton_residual_bps"]["method_version"]
    assert api_client.get(path + "/divergence_z").json() == catalog["divergence_z"]
    assert api_client.get(path + "/unknown").status_code == 404
    assert api_client.post(path).status_code == 405


def test_zero_difference_but_credit_and_rank_drive_all_surfaces(db_session, api_client, monkeypatch):
    seed(db_session)
    p = read(api_client)
    d = p["divergence"]
    assert p["raw_skew_vol"] == p["divergence_z"] == 0
    assert p["divergence_signal"] == "credit_leading_stress"
    assert d["triggers"] == ["cds_5d_and_iv_rank"]
    assert d["severity"] == "warning" and d["z_band"] == "neutral"
    assert d["evidence"]["iv_rank"] == 20 and d["evidence"]["iv_rank_source"] == "config_baseline"
    assert d["evidence"]["baseline_date"] == DAYS[4] and d["evidence"]["actual_days"] == 7
    assert d["last_pair_date"] == END and d["expires_on"] == "2025-04-16"
    row, = radar(api_client)
    assert row["divergence"] == d and row["metric_value"] == 25 and row["metric_id"] == "cds_change_5d_bps"
    brief = api_client.get(BRIEF).json()
    assert brief["divergences"][0]["divergence"] == d
    for message in (row["reference_note"], brief["summary_text"], brief["summary_text_zh"],
                    notification_service.build_quant_tearsheet_markdown(db_session),
                    unescape(notification_service.build_quant_tearsheet_html(db_session, "en"))):
        assert "IV Rank 20 < 45" in message and "CDS 5D +25 ≥ 15 bp" in message
        assert "Z(CDS) − Z(25Δ Put IV) = +0.00" in message and "σ" not in message
        assert "cds-change-v2" in message and DAYS[4] in message and END in message
        assert "2025-04-16" in message
    monkeypatch.setattr(settings, "DIVERGENCE_IV_RANK_BELOW", 20)
    assert read(api_client)["divergence_signal"] == "aligned"
    assert not radar(api_client) and not api_client.get(BRIEF).json()["divergences"]
    monkeypatch.setattr(settings, "DIVERGENCE_IV_RANK_BELOW", 21)
    monkeypatch.setattr(settings, "ALERT_CDS_WIDENING_BPS", 26)
    assert not read(api_client)["divergence"]["severity"] and not radar(api_client)
    assert not api_client.get(BRIEF).json()["divergences"]


@pytest.mark.parametrize("sign", [1, -1])
def test_two_sample_z_scores_classification_and_critical_are_independent(db_session, api_client, monkeypatch, sign):
    seed(db_session, put=lambda i: .42 - sign*i/100, spread=lambda i: 100 + sign*i, atm=lambda i: .5)
    p = read(api_client)
    cds = [100 + sign*i for i in range(10)]
    put = [42 - sign*i for i in range(10)]
    def z(v):
        return round((v[-1] - mean(v)) / stdev(v), 2)
    gap = round(z(cds) - z(put), 2)
    assert p["divergence_z"] == gap == 2.98 * sign
    assert p["divergence"]["direction"] == ("credit" if sign > 0 else "options")
    assert p["divergence"]["severity"] == "critical"
    monkeypatch.setattr(settings, "ALERT_DIVERGENCE_Z", 4)
    assert read(api_client)["divergence"]["severity"] == "warning"
    assert radar(api_client)[0]["severity"] == "warning"
    assert api_client.get(BRIEF).json()["divergences"][0]["divergence"]["severity"] == "warning"
    monkeypatch.setattr(settings, "DIVERGENCE_CLASS_Z", 3)
    assert read(api_client)["divergence_signal"] == "aligned" and not radar(api_client)
    monkeypatch.setattr(settings, "ALERT_DIVERGENCE_Z", abs(gap))
    d = read(api_client)["divergence"]
    assert d["direction"] == "neutral" and d["triggers"] == ["critical_abs_z"]
    assert radar(api_client)[0]["severity"] == "critical"
    assert api_client.get(BRIEF).json()["divergences"][0]["divergence"] == d


def test_min_pairs_zero_variance_no_rank_and_zero_print(db_session, api_client, monkeypatch):
    seed(db_session, spread=lambda i: 0)
    p = read(api_client)
    assert p["cds_5y_bps"] == p["cds_change_5d_bps"] == 0
    assert p["divergence_z"] is p["corr_cds_put_iv"] is p["merton_residual_bps"] is None
    assert p["merton"]["reason"] == "calibration_failed"
    assert p["divergence"]["reason"] == "zero_variance"
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 11)
    seed(db_session)
    p = read(api_client)
    assert p["divergence_z"] is p["corr_cds_put_iv"] is None
    assert p["divergence"]["z_reason"] == "insufficient_pairs"
    assert p["divergence"]["severity"] == "warning"  # The 5D + Rank path needs no z-score.
    monkeypatch.setattr(settings, "iv_ranges", {})
    assert read(api_client)["divergence"]["reason"] == "insufficient_pairs"
    assert not radar(api_client)
    monkeypatch.setattr(settings, "CROSS_ASSET_MIN_PAIRS", 10)
    p = read(api_client)
    assert p["corr_cds_put_iv"] == 1 and p["divergence_z"] == 0


def test_exact_samples_expiry_and_mismatched_dates(db_session, api_client):
    seed(db_session, put=lambda i: None if i == 9 else .4, atm=lambda i: None if i >= 8 else .3)
    p = read(api_client)
    assert p["paired_samples"] == {
        "put_25d_iv_pct": {"count": 9, "last_date": DAYS[8]},
        "atm_iv_pct": {"count": 8, "last_date": DAYS[7]},
        "raw_skew_vol": {"count": 9, "last_date": DAYS[8]},
    }
    assert p["merton"]["sample_end"] == DAYS[7] and p["merton"]["alert_blocked_by"] == "superseded_pair"
    assert p["divergence"]["reason"] == "missing_put_iv"
    seed(db_session)
    assert read(api_client, "2025-04-15")["divergence"]["severity"] == "warning"
    for day in ("2025-04-16", "2025-04-28"):
        p = read(api_client, day)
        assert p["divergence_z"] == 0 and p["divergence"]["reason"] == "expired"
        assert not p["divergence"]["severity"] and not p["merton_alert"]
    seed(db_session, count=11)
    p = read(api_client)
    assert p["divergence"]["last_pair_date"] == END and p["divergence"]["reason"] == "date_mismatch"
    assert not radar(api_client) and not api_client.get(BRIEF).json()["divergences"]


def test_low_quality_observations_and_nbbo_rejections(db_session, api_client):
    seed(db_session, confidence=lambda i: "low" if i == 9 else "high",
         quality=lambda i: "insufficient_quotes" if i == 8 else "valid")
    p = read(api_client)
    assert p["aligned_points"] == 8 and p["divergence"]["last_pair_date"] == DAYS[7]
    assert not p["divergence"]["severity"] and not p["merton_alert"]
    quotes = [OptionEODObservation(underlying="ORCL", valuation_date=END, dte=30, expiration="2025-05-11",
                                  strike=100, option_type="put", bid=bid, ask=ask, mid=(bid+ask)/2)
              for bid, ask in [(1, 0), (2, 1), (.01, 5), (0, .001)]]
    assert not filter_valid_quotes(quotes, min_mid=.05, max_relative_spread=.5)


def test_calibrations_are_distinct_dated_and_reproducible(db_session, api_client, monkeypatch):
    from app.analytics.cds_pricing import merton_fair_cds_bps
    seed(db_session)
    def credit():
        return api_client.get("/api/cds/entity/ORCL/history?lookback_days=120").json()["entity"]
    cm = credit()["merton"]
    p = read(api_client)
    xm = p["merton"]
    assert cm["method_version"] == "merton-snapshot-v1"
    assert cm["reference_iv_source"] == "range_midpoint" and cm["reference_iv"] == .4
    assert cm["risk_free_rate"] == 0 and cm["recovery_rate"] == .35 and cm["rate_source"] == "synthetic_test"
    assert cm["calibrated_leverage"] == cm["effective_leverage"]
    assert xm["method_version"] == "merton-paired-v1"
    assert xm["reference_iv"] == pytest.approx(.28) and xm["rate_source"] == "configured_flat"
    assert xm["effective_leverage"] == pytest.approx(xm["calibrated_leverage"] * 104.5 / 109)
    for m in (cm, xm):
        assert m["sample_start"] == DAYS[0] and m["sample_end"] == m["option_date"] == END
        assert m["sample_count"] == 10 and m["reference_cds_bps"] == 122.5
        fair = merton_fair_cds_bps(m["atm_iv"], m["effective_leverage"], m["risk_free_rate"], recovery=m["recovery_rate"])
        assert fair == m["fair_cds_bps"] and round(145 - fair, 2) == m["residual_bps"]
    monkeypatch.setattr(settings, "MERTON_COLOR_BPS", 10000)
    monkeypatch.setattr(settings, "ALERT_MERTON_ABS_BPS", abs(xm["residual_bps"]))
    assert read(api_client)["merton_alert"] and read(api_client)["merton"]["color_band"] == "neutral"
    assert credit()["merton"]["color_band"] == "neutral"
    assert any(s["signal_type"] == "merton_residual" for s in api_client.get(RADAR).json()["signals"])
    assert api_client.get(BRIEF).json()["merton_alerts"][0]["merton"]["sample_end"] == END
    monkeypatch.setattr(settings, "MERTON_COLOR_BPS", 0)
    monkeypatch.setattr(settings, "ALERT_MERTON_ABS_BPS", 10000)
    assert not read(api_client)["merton_alert"] and read(api_client)["merton"]["color_band"] == "wide"
    assert not api_client.get(BRIEF).json()["merton_alerts"]
    seed(db_session, rate=None)
    assert credit()["merton"]["reason"] == "missing_rate" and credit()["merton_residual_bps"] is None
    assert read(api_client)["merton"] | {"color_band": xm["color_band"], "color_threshold_bps": xm["color_threshold_bps"]} == xm


def test_rejected_latest_pair_cannot_reactivate_a_prior_warning(db_session, api_client):
    seed(db_session, confidence=lambda i: "low" if i == 9 else "high",
         quality=lambda i: "insufficient_quotes" if i == 9 else "valid")
    p = read(api_client)
    assert p["latest_cds_date"] == p["latest_option_date"] == DAYS[8]
    assert p["divergence"]["reason"] == "low_confidence"
    assert not p["divergence"]["severity"] and not p["merton_alert"]
    assert not radar(api_client) and not api_client.get(BRIEF).json()["divergences"]


def test_lag_minimum_does_not_change_pair_statistics(db_session, api_client, monkeypatch):
    seed(db_session)
    series = {d: i for i, d in enumerate(DAYS)}
    monkeypatch.setattr(settings, "LEAD_LAG_MIN_PAIRS", 13)
    assert api_client.get("/api/analytics/tri-pillar").json()["lead_lag_min_pairs"] == 13
    assert analytics_service._lead_lag_correlation(DAYS, series, series, (0,))[0]["corr"] is None
    assert read(api_client)["corr_cds_put_iv"] == 1
    monkeypatch.setattr(settings, "LEAD_LAG_MIN_PAIRS", 12)
    assert analytics_service._lead_lag_correlation(DAYS, series, series, (0,))[0]["corr"] == 1


def test_snapshot_mismatched_dates_disclose_model_but_block_rule(db_session, api_client, monkeypatch):
    from app.db.models import AlertRuleDB
    from app.services import alert_rules
    monkeypatch.setattr(alert_rules, "us_eastern_today", lambda: date.fromisoformat(EVAL))
    seed(db_session)
    db_session.add(AlertRuleDB(name="Synthetic", scope="cds", target="ORCL", metric="merton_residual_bps",
                               operator=">=", threshold=-10000))
    db_session.commit()
    result = api_client.post("/api/alerts/evaluate?persist=false").json()
    assert "merton-snapshot-v1" in result["hits"][0]["metric_summary"]
    seed(db_session, count=11)
    m = api_client.get("/api/cds/entity/ORCL/history").json()["entity"]["merton"]
    assert m["sample_end"] == EVAL and m["option_date"] == END and m["residual_bps"] is not None
    assert m["alert_blocked_by"] == "date_mismatch"
    result = api_client.post("/api/alerts/evaluate?persist=false").json()
    assert not result["hits"] and result["diagnostics"][0]["reason"] == "date_mismatch"
