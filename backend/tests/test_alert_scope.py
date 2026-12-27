"""Synthetic offline alert regressions. Only the isolated SQLite fixtures and fake senders."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.analytics.market_calendar import us_eastern_today
from app.config import settings
from app.db.cds_repository import upsert_cds_observations
from app.db.models import AlertRuleDB, AlertHistoryDB, WatchlistGroupDB
from app.models.cds import CdsDailyObservation
from app.services import notification_service as notify, workspace_service as workspace


def sample(symbol, spread, age=0, confidence="high"):
    return CdsDailyObservation(
        symbol=symbol, entity_name="Synthetic", category="big_tech",
        trade_date=(us_eastern_today() - timedelta(days=age)).isoformat(),
        par_spread_bps=spread, confidence=confidence,
    )


def saved_rule(db, target="ORCL", scope="cds", metric="cds_5y_bps", threshold=100, **kw):
    db.add(AlertRuleDB(name="Synthetic rule", scope=scope, target=target, metric=metric,
                       threshold=threshold, **kw))
    db.commit()


@pytest.mark.parametrize("state", ["missing", "stale", "unknown", "below", "low"])
def test_only_b_crosses_never_hit_a(db_session, api_client, monkeypatch, state):
    rows = [sample("MSFT", 120)]
    if state == "stale":
        rows.append(sample("ORCL", 110, settings.CDS_STALE_THRESHOLD_DAYS + 1))
    if state == "below":
        rows.append(sample("ORCL", 0))
    if state == "low":
        rows.append(sample("ORCL", 110, confidence="low"))
    upsert_cds_observations(db_session, rows)
    saved_rule(db_session, "ORCXL" if state == "unknown" else "ORCL")
    calls = []
    monkeypatch.setattr(settings, "NOTIFICATION_ON_AUTO_SYNC", True)
    monkeypatch.setattr(settings, "NOTIFICATION_DESKTOP_ENABLED", True)
    monkeypatch.setattr(settings, "NOTIFICATION_WEBHOOK_URL", "https://offline.invalid")
    monkeypatch.setattr(notify, "send_webhook_notification", lambda brief: calls.append("webhook"))
    monkeypatch.setattr(notify, "send_desktop_notification", lambda *args: calls.append("desktop"))
    result = api_client.post("/api/alerts/evaluate").json()
    delivery = notify.dispatch_post_sync_notifications(db_session)
    history = db_session.query(AlertHistoryDB).all()
    assert ([h["target"] for h in result["hits"]], [h.target for h in history], calls) == ([], [], [])
    assert not delivery["brief"]["custom_rule_hits"]
    expected = {"below": "not_triggered", "stale": "stale"}.get(state, "no_data")
    assert result["diagnostics"][0]["status"] == expected
    assert result["diagnostics"][0]["reason"]
    assert result["count"] == 0


@pytest.mark.parametrize("target, expected", [("orcl", ["ORCL"]), (None, ["MSFT", "ORCL"]),
                                               ("*", ["MSFT", "ORCL"]), ("CDX_IG", ["CDX_IG"])])
def test_scope_and_explicit_zero(target, expected, api_client, db_session):
    upsert_cds_observations(db_session, [sample("MSFT", 100), sample("ORCL", 0), sample("CDX_IG", 50)])
    req = dict(name="Synthetic", scope="cds", metric="cds_5y_bps", target=target, threshold=0)
    assert api_client.post("/api/alerts/rules", json=req).status_code == 200
    result = api_client.post("/api/alerts/evaluate?persist=false").json()
    assert sorted(h["target"] for h in result["hits"]) == expected
    assert result["diagnostics"][0]["status"] == "triggered"
    assert db_session.query(AlertHistoryDB).count() == 0


@pytest.mark.parametrize("scope, metric, target", [
    ("cds", "cds_5y_bps", "ORCXL"), ("cds", "cds_5y_bps", "  "),
    ("cds", "iv_rank", "ORCL"), ("symbol", "iv_rank", None), ("symbol", "iv_rank", "TYPO"),
    ("watchlist", "iv_rank", "missing"), ("watchlist", "indicator_value", None),
    ("universe", "skew_score", "ORCL"), ("liquidity", "indicator_value", None),
    ("liquidity", "indicator_value", "composite_stress"), ("liquidity", "indicator_value", "typo"),
    ("liquidity", "composite_stress", "srf_usage"), ("liquidity", "skew_score", None),
])
def test_reject_invalid_scope_metric_target(api_client, scope, metric, target):
    res = api_client.post("/api/alerts/rules", json=dict(
        name="Synthetic", scope=scope, metric=metric, target=target, threshold=0))
    assert res.status_code == 422
    assert api_client.get("/api/alerts/rules").json()["items"] == []


def test_legacy_rules_never_expand_and_zero_still_triggers(db_session):
    db = db_session
    workspace.save_watchlist_groups(db, [dict(id="a", name="A", symbols=["ORCL"]),
                                          dict(id="b", name="B", symbols=["MSFT"])])
    db.add(WatchlistGroupDB(group_id="corrupt", name="Broken", symbols_json="{"))
    db.commit()
    for scope, target in [("symbol", None), ("symbol", "ORCL"), ("watchlist", "a"),
                          ("watchlist", "deleted"), ("watchlist", "corrupt"), ("watchlist", "b")]:
        saved_rule(db, target, scope, "iv_rank", 0)
    for target, metric in [(None, "indicator_value"), ("srf_usage", "composite_stress"),
                           ("sofr_iorb", "indicator_value"), ("srf_usage", "indicator_value"),
                           (None, "composite_stress")]:
        saved_rule(db, target, "liquidity", metric, 0)
    day = us_eastern_today().isoformat()
    dash = SimpleNamespace(items=[SimpleNamespace(symbol="MSFT", status="valid", iv_rank=0)],
                           valuation_date=day, is_stale=False)
    liq = SimpleNamespace(as_of_date=day, diagnosis=SimpleNamespace(composite_stress_score=0),
                          indicators=[SimpleNamespace(id=k, latest_date=day, latest_value=0, stress_score=None,
                                                      is_stale=k == "sofr_iorb") for k in ("srf_usage", "sofr_iorb")])
    diagnostics = []
    hits = workspace.evaluate_alert_rules(db, dash=dash, liq_dash=liq, diagnostics=diagnostics)
    assert [h["target"] for h in hits] == ["MSFT", "srf_usage", "composite_stress"]
    assert [d["status"] for d in diagnostics] == ["no_data"] * 4 + [
        "query_failed", "triggered", "no_data", "no_data", "stale", "triggered", "triggered"]
    dash.is_stale = True
    liq.indicators[0].is_stale = True
    liq.indicators[1].stress_score = 0
    assert workspace.evaluate_alert_rules(db, dash=dash, liq_dash=liq) == []


def test_failed_source_isolated_and_safe(db_session, api_client, monkeypatch):
    from app.services.cds_service import cds_service

    def fail(*args, **kwargs):
        raise RuntimeError("private diagnostic")

    monkeypatch.setattr(cds_service, "get_dashboard", fail)
    saved_rule(db_session)
    saved_rule(db_session, "MSFT", "symbol", "skew_score")
    res = api_client.post("/api/alerts/evaluate")
    assert "private diagnostic" not in res.text
    assert [d["status"] for d in res.json()["diagnostics"]] == ["query_failed", "no_data"]
    assert not res.json()["hits"] and not db_session.query(AlertHistoryDB).count()


def test_change_history_and_offline_delivery(db_session, monkeypatch):
    db = db_session
    upsert_cds_observations(db, [sample("ORCL", 100, 11), sample("ORCL", 100)])
    saved_rule(db, metric="cds_change_5d_bps", threshold=0)
    saved_rule(db, target="MSFT")
    sent = []
    monkeypatch.setattr(settings, "NOTIFICATION_ON_AUTO_SYNC", True)
    monkeypatch.setattr(settings, "NOTIFICATION_DESKTOP_ENABLED", False)
    monkeypatch.setattr(settings, "NOTIFICATION_WEBHOOK_URL", "https://offline.invalid")
    monkeypatch.setattr(notify, "send_webhook_notification", lambda brief: sent.append(brief))
    notify.dispatch_post_sync_notifications(db)
    assert len(sent) == 1 and "rule_diagnostics" not in sent[0]
    assert all(h["target"] == "ORCL" for h in sent[0]["custom_rule_hits"])
    entry = workspace.list_alert_history(db)[0]
    for text in (entry["metric_summary"], sent[0]["summary_text"],
                 notify.build_quant_tearsheet_markdown(db), notify.build_quant_tearsheet_html(db)):
        assert sample("ORCL", 100, 11).trade_date in text
        assert "11d" in text and "cds-change-v2" in text and "=0.00" in text
    assert db.query(AlertHistoryDB).count() == 1


@pytest.mark.parametrize("age, status", [(0, "triggered"), (7, "triggered"), (8, "stale")])
def test_whole_tape_expiry_and_report(db_session, monkeypatch, age, status):
    from app.services.cds_service import cds_service
    monkeypatch.setattr(settings, "CDS_STALE_THRESHOLD_DAYS", 7)
    monkeypatch.setattr(settings, "ALERT_CDS_WIDENING_BPS", 15)
    monkeypatch.setattr(settings, "ALERT_CDS_WIDENING_30D_BPS", 25)
    upsert_cds_observations(db_session, [sample("ORCL", 120, age), sample("ORCL", 100, age + 6),
                                        sample("ORCL", 90, age + 32)])
    saved_rule(db_session, metric="cds_change_30d_bps", threshold=25,
               secondary_metric="cds_change_5d_bps", secondary_operator=">", secondary_threshold=0)
    dash = cds_service.get_dashboard(db_session)
    entity = next(e for e in dash.entities if e.symbol == "ORCL")
    assert entity.stale_days == 0  # cached as-of is independent of the current alert clock
    brief = notify.build_daily_eod_brief(db_session)
    assert brief["rule_diagnostics"][0]["status"] == status
    if status == "triggered":
        assert entity.alert_reasons == ["5d", "30d"]
        assert len(brief["cds_alerts"]) == len(brief["custom_rule_hits"]) == 1
        for text in (brief["summary_text_zh"], brief["summary_text"],
                     brief["custom_rule_hits"][0]["metric_summary"],
                     notify.build_quant_tearsheet_markdown(db_session)):
            assert "6d," in text and "32d," in text and sample("ORCL", 0, age + 32).trade_date in text
    else:
        assert entity.alert_reasons == brief["cds_alerts"] == brief["custom_rule_hits"] == []


def test_no_comparison_does_not_match_zero(db_session, api_client):
    upsert_cds_observations(db_session, [sample("ORCL", 100), sample("ORCL", 0, 5, "low"),
                                        sample("MSFT", 150), sample("MSFT", 100, 5)])
    saved_rule(db_session, metric="cds_change_5d_bps", threshold=0)
    result = api_client.post("/api/alerts/evaluate").json()
    assert not result["hits"] and result["diagnostics"][0]["reason"] == "low_confidence"
    assert not workspace.list_alert_history(db_session)


def test_rule_query_failure_has_no_side_effects(db_session, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError

    def fail(*args, **kwargs):
        raise SQLAlchemyError("private diagnostic")

    diagnostics = []
    with monkeypatch.context() as patch:
        patch.setattr(db_session, "query", fail)
        assert workspace.evaluate_alert_rules(db_session, persist_history=True, diagnostics=diagnostics) == []
    assert diagnostics[0]["status"] == "query_failed" and diagnostics[0]["rule_id"] is None
    assert "private diagnostic" not in str(diagnostics)
    assert workspace.list_alert_history(db_session) == []
