"""All numbers are synthetic offline test fixtures. No account or provider."""

from datetime import date
import json
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.api.charts import create, list_templates
from app.analytics.charts import display, grid, paired
from app.config import settings
from app.db.database import Base
from app.db.liquidity_repository import upsert_liquidity_points
from app.db.models import (
    ChartTemplateDB,
    IndexValuationSeriesDB,
    CftcPositioningRecordDB,
    CtaPositioningRecordDB,
    EventAnnotationDB,
)
from app.db.repository import upsert_records
from app.db.cds_repository import upsert_cds_observations
from app.models.charts import ChartParams, TemplateInput
from app.models.cds import CdsDailyObservation
from app.models.dashboard import TickerSkewRecord
from app.models.liquidity import MacroVintage
from app.services.chart_service import PRESETS

URL = "/api/analytics/charts"
STORE = "/api/workspace/charts"
RANGE = dict(start="2025-04-01", end="2025-04-11")


def series(vals, freq="daily"):
    days = list(vals)
    return dict(dates=days, values=vals, frequency=freq)


def test_gaps_keep_lag_slots_and_zero_returns():
    dates = grid(date(2025, 4, 1), date(2025, 4, 8), "equity")
    x = series(dict(zip(dates, [0, 1, None, 2, 5, 1])))
    y = series(dict(zip(dates, [None, 0, 1, None, 2, 5])))
    params = ChartParams(series=PRESETS[0], window=3, lag=1)
    data = paired(x, y, params, 2)
    assert [p["n"] for p in data["rolling"]] == [0, 1, 1, 1, 1, 2]
    assert data["lags"][2] == dict(lag=1, n=4, r=1, reason=None)
    assert data["lags"][0]["n"] == 2
    params.basis = "difference"
    changes = paired(x, y, params, 2)
    assert [p["x"] for p in changes["rolling"]] == [None, 1, None, None, 3, -4]
    params.basis = "return"
    after_zero = paired(x, y, params, 2)["rolling"][1]
    assert after_zero["x"] is None and after_zero["x_reason"] == "zero_previous"
    same = series(dict.fromkeys(dates, 1))
    params.basis = "level"
    assert paired(same, y, params, 2)["lags"][1]["reason"] == "zero_variance"


def test_daily_weekly_exact_match_and_calendar():
    sessions = grid(date(2025, 4, 1), date(2025, 4, 22), "equity")
    tues = grid(date(2025, 4, 1), date(2025, 4, 22), "cftc")
    assert grid(date(2025, 4, 14), date(2025, 4, 19), "week_close") == ["2025-04-17"]
    x = series({d: None if d == "2025-04-08" else i for i, d in enumerate(sessions)})
    y = series(dict(zip(tues, [1, 2, None, 3])), "weekly")
    params = ChartParams(series=PRESETS[2], window=3, lag=1)
    view = paired(x, y, params, 2)
    assert view["frequency"] == "weekly"
    assert [r["date"] for r in view["rolling"]] == tues
    assert view["lags"][1]["n"] == 2 and view["rolling"][-1]["r"] is None
    assert (
        paired(x, y, params.model_copy(update=dict(basis="difference")), 2)["lags"][1][
            "n"
        ]
        == 0
    )
    # Equity market is open on the October bond holiday. Tuesday cannot bridge that mismatch.
    a, b = date(2025, 10, 10), date(2025, 10, 14)
    params.basis = "difference"
    axes = [series(dict.fromkeys(grid(a, b, c), 4)) for c in ("bond", "equity")]
    assert paired(*axes, params, 2)["rolling"][-1]["x"] == 0
    assert paired(*axes, params, 2)["rolling"][-1]["y"] is None


def test_transform_zero_constant_ties_and_window():
    vals = dict(enumerate([None, 0, 2, 2, 2]))

    def transform(t):
        return display(
            list(vals), vals, ChartParams(series=PRESETS[0], transform=t, window=3), 3
        )[0]

    assert transform("base")[-1]["reason"] == "zero_base"
    assert transform("percentile")[3]["value"] == 75
    assert transform("z")[2]["reason"] == "insufficient_history"
    assert transform("z")[3]["value"] == pytest.approx(1 / (3**0.5))
    assert transform("z")[-1]["reason"] == "zero_variance"
    assert transform("raw")[1]["value"] == 0


def read(client, series, **kw):
    r = client.get(URL, params=dict(RANGE, series=series, **kw))
    assert r.status_code == 200, r.text[:500]
    return r.json()


def measured(data):
    return [
        [(p["date"], p["raw"]) for p in item["points"] if p["raw"] is not None]
        for item in data["series"]
    ]


def test_clock_and_archive(db_session, api_client, monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    credit, put = PRESETS[0]

    def seed(v):
        upsert_records(
            db_session,
            [
                TickerSkewRecord(
                    symbol="ORCL",
                    valuation_date=d,
                    put_25d_iv=v,
                    underlying_price=100,
                    atm_iv=0.3,
                    provider=provider,
                )
                for d, provider in [
                    ("2025-04-09", "offline"),
                    ("2025-04-10", "MockProvider"),
                    ("2025-04-11", "offline"),
                ]
            ],
        )

    seed(0.25)
    upsert_cds_observations(
        db_session,
        [
            CdsDailyObservation(
                symbol="ORCL",
                entity_name="Synthetic",
                category="big_tech",
                trade_date=d,
                par_spread_bps=0,
                confidence=c,
            )
            for d, c in [("2025-04-09", "high"), ("2025-04-10", "low")]
        ],
    )
    clock = dict(as_of_date=RANGE["end"], mode="revised")
    result = read(api_client, [credit, put], **clock)
    assert measured(result) == [[("2025-04-09", 0)], [("2025-04-09", 25)]]
    assert "THETADATA FREE EOD · 1-DAY DELAYED" in result["series"][1]["source"]
    assert measured(
        read(api_client, [credit, put], mode="strict", as_of_date=RANGE["end"])
    ) == [[], []]
    saved = api_client.post("/api/replay/snapshots", params=clock).json()
    seed(0.55)
    archived = read(
        api_client,
        [credit, put],
        mode="snapshot",
        snapshot_id=saved["id"],
        as_of_date=RANGE["end"],
    )
    assert measured(archived) == measured(result)
    assert archived["events"] == []


def test_archive_selects_in_range_option_method_even_without_cds(db_session, api_client, monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    upsert_records(
        db_session,
        [
            TickerSkewRecord(
                symbol="ORCL", valuation_date=day, provider="offline", underlying_price=100,
                term_method=method, put_25d_iv=iv, atm_iv=iv,
            )
            for day, method, iv in [
                ("2025-04-07", "single_expiry", 0.2),
                ("2025-04-08", "constant_maturity_total_variance", 0.25),
                ("2025-04-09", "constant_maturity_total_variance", 0.3),
            ]
        ],
    )
    upsert_cds_observations(db_session, [
        CdsDailyObservation(
            symbol="ORCL", entity_name="Synthetic", category="big_tech",
            trade_date="2025-04-09", par_spread_bps=0,
        )
    ])
    clock = dict(as_of_date=RANGE["end"], mode="revised")
    saved = api_client.post("/api/replay/snapshots", params=clock).json()
    frozen = dict(as_of_date=RANGE["end"], mode="snapshot", snapshot_id=saved["id"])
    keys = ["put_25d_iv_pct:ORCL", "spot:ORCL"]
    for end, expected in [
        (RANGE["end"], [("2025-04-08", 25), ("2025-04-09", 30)]),
        ("2025-04-07", [("2025-04-07", 20)]),
    ]:
        current = read(api_client, keys, end=end, **clock)
        archived = read(api_client, keys, end=end, **frozen)
        assert measured(current)[0] == expected
        assert measured(archived) == measured(current)
        assert archived["series"][0]["term_method"] == current["series"][0]["term_method"]


def test_exact_macro_basket_and_revisions(db_session, api_client):
    def point(s, d, v, pub):
        return MacroVintage(
            series_id="fred_" + s,
            obs_date=d,
            source="offline",
            value=v,
            published_at=pub,
        )

    d = "2025-04-02"
    pub = "2025-04-03T18:00:00Z"
    upsert_liquidity_points(
        db_session,
        [
            point("walcl", d, 4e6, pub),
            point("wtregen", d, 1e6, pub),
            point("rrpontsyd", d, 0, pub),
            point("walcl", d, 5e6, "2025-05-01T18:00:00Z"),
            point("walcl", "2025-04-09", 6e6, pub),
        ],
    )
    db_session.add(
        IndexValuationSeriesDB(
            index_id="SPX", basis="ex_financials", obs_date="2025-04-04", index_price=99
        )
    )
    db_session.commit()
    current = read(api_client, PRESETS[1])
    assert measured(current) == [[(d, 4)], [("2025-04-04", 99)]]
    assert current["pair"]["rolling"][0]["n"] == 1
    past = read(api_client, PRESETS[1], as_of_date=RANGE["end"], mode="strict")
    assert measured(past) == [[(d, 3)], []]
    assert {e["date"] for e in past["events"]} == {"2025-04-03"}


def test_cta_cftc_release_and_annotations(api_client, db_session, monkeypatch):
    day = "2025-04-01"
    for sym in ("ES", "NQ", "YM", "RTY"):
        db_session.add(
            CftcPositioningRecordDB(
                symbol=sym,
                report_type="tff",
                cftc_code="test",
                report_mode="futures_only",
                report_date=day,
                market_name="Offline",
                asset_class="equities",
                est_notional_b=1,
            )
        )
    for d, live in [(day, 0), ("2025-04-02", 1)]:
        db_session.add(
            CtaPositioningRecordDB(
                symbol="US_EQ_COMP",
                asset_class="composite",
                obs_date=d,
                cta_position_pct=0,
                is_live_quote=live,
            )
        )
    db_session.add_all(
        [
            EventAnnotationDB(scope=s, event_date=day, label=s)
            for s in ("global", "US_EQ_COMP", "OTHER")
        ]
    )
    db_session.commit()
    api_client.post(
        "/api/calendar/events",
        json={"event_date": day, "event_type": "cpi", "title": "Offline"},
    )
    latest = read(api_client, PRESETS[2])
    assert {e["title"] for e in latest["events"] if e["kind"] == "annotation"} == {
        "global",
        "US_EQ_COMP",
    }
    assert any(
        e["kind"] == "planned" and e["title"] == "Offline" for e in latest["events"]
    )
    args = dict(as_of_date=RANGE["end"], mode="revised")
    assert measured(read(api_client, PRESETS[2], **args)) == [[(day, 0)], []]
    monkeypatch.setattr(settings, "CFTC_PUBLICATIONS", {day: "2025-04-04T18:00:00Z"})
    past = read(api_client, PRESETS[2], **args)
    assert measured(past) == [[(day, 0)], [(day, 4)]]
    assert [e["kind"] for e in past["events"]] == ["published"]


def test_no_writes_on_read_and_closed_schema(api_client, db_session, test_engine):
    statements = []

    def record(conn, cursor, sql, *args):
        statements.append(sql.split()[0].upper())

    event.listen(test_engine, "before_cursor_execute", record)
    try:
        assert api_client.get(STORE).json() == {"items": []}
        catalog = api_client.get(URL + "/catalog").json()
        assert len({i["module"] for i in catalog["items"]}) == 5
        assert measured(read(api_client, PRESETS[0])) == [[], []]
        assert not {"INSERT", "UPDATE", "DELETE", "CREATE"} & set(statements)
    finally:
        event.remove(test_engine, "before_cursor_execute", record)
    for params in [
        {"series": ["SELECT * FROM sqlite_master"]},
        {"series": PRESETS[0], "holdings": [1]},
        {"series": PRESETS[1], "window": 0},
        {"series": PRESETS[0], "expr": "x+y"},
    ]:
        assert api_client.get(URL, params=params).status_code == 422
        assert (
            api_client.post(STORE, json={"name": "Test", "params": params}).status_code
            == 422
        )
    payload = dict(name="图表", params=catalog["defaults"])
    new = api_client.post(STORE, json=payload).json()
    copy = api_client.post(STORE, json=payload).json()
    assert new["id"] != copy["id"]
    url = STORE + "/" + new["id"]
    edit = api_client.put(url, json=dict(payload, name="Saved", favorite=True)).json()
    assert api_client.get(STORE).json()["items"] == [edit, copy]
    assert api_client.delete(url).status_code == 200
    assert api_client.put(url, json=payload).status_code == 404


def test_reopen_file_and_legacy(tmp_path):
    url = "sqlite:///" + str(tmp_path / "offline.sqlite")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        params = ChartParams(
            series=PRESETS[2], lag=4, mode="strict", as_of_date="2025-04-02"
        )
        saved = create(TemplateInput(name="Test", params=params), db)
        db.add(
            ChartTemplateDB(
                id="legacy", name="Old", parameters=json.dumps(dict(series=PRESETS[0]))
            )
        )
        db.add(
            ChartTemplateDB(id="broken", name="Other", parameters='{"version":"v99"}')
        )
        db.commit()
    engine.dispose()
    with Session(create_engine(url)) as db:
        by_id = {v["id"]: v for v in list_templates(db)["items"]}
        assert by_id[saved["id"]]["params"] == params
        assert by_id["legacy"]["params"].transform == "raw"
        assert by_id["broken"]["params"] is None
        assert "version" not in db.get(ChartTemplateDB, "legacy").parameters


def test_native_save_bridge_only_accepts_chart_csv_and_png():
    import base64
    from desktop.exports import chart_export

    for label in ("研究口径", "Method"):
        csv = f'\ufeff"{label}","cross-chart-v1"'.encode()
        payload = dict(format="csv", body=base64.b64encode(csv).decode())
        assert chart_export(payload) == ("cross-chart.csv", csv)
    for change in [
        dict(path="/tmp"),
        dict(format="png"),
        dict(format="html"),
        dict(body="not base64"),
    ]:
        with pytest.raises(ValueError):
            chart_export(payload | change)
