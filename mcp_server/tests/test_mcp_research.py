"""End-to-end public contract tests. Synthetic, in memory, offline."""

import pytest

from synthetic import RESEARCH, STUDY, seed_research
from test_contract import call, direct
from quant_terminal_mcp import inputs as i
from quant_terminal_mcp.server import invoke

pytestmark = pytest.mark.anyio
READING = dict(**RESEARCH, mode="revised", metric_id="raw_skew_vol")
DIFF = dict(a="2024-12-07", b=RESEARCH["as_of_date"], mode="revised", symbol="AMD", metric_id="raw_skew_vol")
REQUESTS = {
    "explain_signal": RESEARCH,
    "scan_divergences": RESEARCH,
    "find_similar_regimes": RESEARCH,
    "run_event_study": STUDY,
    "get_data_provenance": READING,
    "compare_market_snapshots": DIFF,
}


@pytest.mark.parametrize("name,args", REQUESTS.items())
async def test_no_data(terminal, readonly, name, args):
    readonly()
    obj = await call(terminal, name, **args)
    assert obj["status"] == "no_data"
    assert "THETADATA FREE EOD · 1-DAY DELAYED" in obj["provenance"]["source"]


async def test_research(terminal, db, readonly):
    seed_research(db)
    readonly()
    data = {name: (await call(terminal, name, **args))["data"] for name, args in REQUESTS.items()}
    signal = data["explain_signal"]
    decision = signal["decision"]
    original = await direct("analytics/cross-asset", **RESEARCH)
    assert decision == original["focus_pair"]["divergence"]
    assert decision["direction"] == "credit"
    assert signal["cells"] == data["scan_divergences"]["cells"]
    assert data["get_data_provenance"]["reading"]["value"] == 0
    assert data["compare_market_snapshots"]["rows"][0]["delta"] == 0
    assert data["find_similar_regimes"]["matches"]["neighbours"]
    report = data["run_event_study"]
    assert report["events"][0]["signal_date"] == decision["last_pair_date"]
    assert report["events"][0]["outcomes"]["5"]["return_pct"] is None
    assert report["windows"][0]["mean_pct"] == 0
    assert report["windows"][0]["ci_reason"] == "insufficient_clusters"


async def test_mismatch(history, terminal):
    result = await call(terminal, "explain_signal", symbol="MSFT", as_of_date="2025-05-21")
    data = result["data"]
    assert data["reason"] == "date_mismatch" and data["decision"]["severity"] is None
    assert all(row["triggered"] is None for row in data["rules"])
    assert (await invoke(terminal, "explain_signal", {"symbol": "MSFT", "snapshot_id": "0" * 32})).is_error


async def test_wire_units():
    from app.models.metrics import BY_ID, SCAN_METRICS

    assert i.METRIC_UNIT == {key: d.unit for key, d in BY_ID.items()}
    assert i.AXES == SCAN_METRICS


@pytest.mark.parametrize(
    "name,bad",
    [
        ("explain_signal", {"symbol": "http://127.0.0.1"}),
        ("explain_signal", {"as_of_date": "2099-01-01"}),
        ("scan_divergences", {"snapshot_id": "../config"}),
        ("scan_divergences", {"limit": 21}),
        ("scan_divergences", {"metric": "raw_put_skew"}),
        ("scan_divergences", {"include_watchlists": True}),
        ("find_similar_regimes", {"limit": 11}),
        ("find_similar_regimes", {"lookback_days": 731}),
        ("find_similar_regimes", {"sort_by": "return_pct"}),
        ("compare_market_snapshots", {"a": "2025-02-30"}),
        ("compare_market_snapshots", {"b": "/api/replay/snapshots"}),
        ("compare_market_snapshots", {"save": True}),
        ("get_data_provenance", {"metric_id": "config"}),
        ("get_data_provenance", {"mode": "demo"}),
        ("run_event_study", {"watchlist": "private"}),
        ("run_event_study", {"release_floors": {}}),
        ("run_event_study", {"source_snapshot": "f" * 32}),
        ("run_event_study", {"end": "2024-01-01"}),
        ("run_event_study", {"start": "2010-01-01"}),
        ("run_event_study", {"cooldown": 253}),
        ("run_event_study", {"seed": True}),
        ("run_event_study", {"cost_bps": -1}),
        ("run_event_study", {"horizons": [5.0]}),
        ("run_event_study", {"horizons": [5, 5]}),
        ("run_event_study", {"horizons": [10, 61]}),
        ("run_event_study", {"metric": "spot"}),
        ("run_event_study", {"limit": 9}),
        ("run_event_study", {"url": "http://other.invalid"}),
        ("run_event_study", {"save": True}),
    ],
)
async def test_bad_input_before_health(name, bad):
    from test_adapters import mock

    calls = []
    response = await invoke(mock({}, calls=calls), name, {**REQUESTS[name], **bad})
    assert response.structured_content["error"]["code"] == "INVALID_INPUT"
    assert calls == []


@pytest.mark.parametrize(
    "name,path",
    [
        ("compare_market_snapshots", "research/compare"),
        ("scan_divergences", "research/scan"),
        ("explain_signal", "research/explain"),
        ("get_data_provenance", "research/provenance"),
        ("find_similar_regimes", "research/similar"),
        ("run_event_study", "event-study"),
    ],
)
async def test_closed_routes_redaction_and_timeout(terminal, history, name, path):
    import json
    import httpx
    from quant_terminal_mcp.client import Terminal
    from quant_terminal_mcp.server import TOOLS
    from test_adapters import mock, MARKER
    from test_connection import HEALTH

    args = REQUESTS[name]
    request = TOOLS[name].request.model_validate(args)
    raw = (await terminal.fetch(request)).body
    raw.update(account=MARKER, portfolio=MARKER, home=MARKER, warnings=[MARKER])
    for obj in list(raw.values()):
        if isinstance(obj, dict):
            obj["private_notes"] = MARKER
    calls = []
    response = await invoke(mock(raw, calls=calls), name, args)
    assert not response.is_error and MARKER not in str(response)
    probe, action = calls
    assert probe.url.path == "/api/health" and action.url.path == "/api/analytics/" + path
    assert action.url.host == "127.0.0.1" and action.headers["X-UQT-Research"] == "1"
    if name == "run_event_study":
        assert action.method == "POST" and not action.url.params
        assert json.loads(action.content) == request.model_dump(exclude={"limit"})
    else:
        assert action.method == "GET" and not action.content
        assert dict(action.url.params) == dict(httpx.QueryParams(request.model_dump()))

    def timeout(req):
        if req.url.path == "/api/health":
            return httpx.Response(200, json=HEALTH)
        raise httpx.ReadTimeout(MARKER)

    err = await invoke(Terminal(httpx.MockTransport(timeout)), name, args)
    assert err.structured_content["error"]["code"] == "TIMEOUT" and MARKER not in str(err)
    calls.clear()
    blocked = await invoke(mock(raw, calls=calls, provider="MockProvider (DEMO DATA)"), name, args)
    assert blocked.structured_content["error"]["code"] == "SOURCE_MISMATCH" and len(calls) == 1


@pytest.mark.parametrize(
    "name,path,value",
    [
        ("compare_market_snapshots", ("b", "as_of_date"), "2024-12-15"),
        ("compare_market_snapshots", ("rows", 0, "b", "unit"), "percent"),
        ("get_data_provenance", ("definition", "unit"), "bps"),
        ("get_data_provenance", ("reading", "known_at"), "2024-12-14T21:01:00Z"),
        ("scan_divergences", ("axis", "unit"), "bps"),
        ("scan_divergences", ("cells", 0, "latest_option_date"), RESEARCH["as_of_date"]),
        ("explain_signal", ("decision", "last_pair_date"), RESEARCH["as_of_date"]),
        ("explain_signal", ("rules", 0, "unit"), "percent"),
        ("find_similar_regimes", ("matches", "neighbours", 0, "end"), "2024-12-13"),
        ("run_event_study", ("events", -1, "outcomes", "5", "return_pct"), 1),
        ("run_event_study", ("events", -1, "first_known_at"), "2024-12-14T16:01:00-05:00"),
        ("run_event_study", ("parameters", "watchlist"), "private"),
    ],
)
async def test_conflicting_wire_evidence(terminal, db, readonly, name, path, value):
    from quant_terminal_mcp.server import TOOLS
    from test_adapters import mock

    seed_research(db)
    readonly()
    args = REQUESTS[name]
    raw = (await terminal.fetch(TOOLS[name].request.model_validate(args))).body
    obj = raw
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value
    response = await invoke(mock(raw), name, args)
    assert response.structured_content["error"]["code"] == "SOURCE_MISMATCH"


async def test_frozen_identity_and_no_fallback(terminal, db, readonly):
    import httpx
    from app.main import app

    seed_research(db)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        ref = (
            await client.post(
                "/api/replay/snapshots", params=dict(as_of_date=RESEARCH["as_of_date"], mode="revised")
            )
        ).json()["id"]
    readonly()
    for name in ("scan_divergences", "explain_signal", "find_similar_regimes"):
        frozen = await call(terminal, name, snapshot_id=ref, symbol="AMD")
        assert frozen["data"]["clock"]["snapshot_id"] == ref and frozen["status"] == "ok"
        err = await invoke(terminal, name, dict(snapshot_id=ref, symbol="AMD", lookback_days=1))
        assert err.structured_content["error"]["code"] == "SOURCE_MISMATCH"
    comparison = await call(terminal, "compare_market_snapshots", **{**DIFF, "a": ref, "b": ref})
    assert comparison["data"]["rows"][0]["delta"] == 0
    report = await call(terminal, "run_event_study", **{**STUDY, "basis": "scanner", "source_snapshot": ref})
    assert report["data"]["source"]["snapshot_id"] == ref
    assert report["data"]["actual_publication_verified"] is False


async def test_filtered_display_preserves_inference(terminal, db, readonly):
    seed_research(db)
    readonly()
    report = await call(terminal, "run_event_study", **STUDY, limit=1)
    full = await call(terminal, "run_event_study", **STUDY, limit=8)
    assert report["truncated"] and report["returned_count"] == 1
    assert report["total_count"] == full["total_count"]
    assert report["data"]["windows"] == full["data"]["windows"]
    assert report["data"]["fingerprint"] == full["data"]["fingerprint"]


async def test_catalog_and_overview_projection(terminal, history):
    from app.models.metrics import BY_ID
    from quant_terminal_mcp.research import Definition

    for metric in BY_ID.values():
        Definition.model_validate(metric.model_dump(mode="json"))
    for mode in ("strict", "revised"):
        diff = await call(
            terminal, "compare_market_snapshots", a="2025-05-17", b="2025-05-21", mode=mode, limit=20
        )
        assert diff["returned_count"] == 20 and diff["truncated"]
        reading = await call(
            terminal, "get_data_provenance", as_of_date="2025-05-21", mode=mode, metric_id="ndx_pe_percentile"
        )
        assert reading["data"]["reading"]["module"] == "valuation"
        assert reading["provenance"]["estimates"] is None
    for metric in i.AXES:
        scan = await call(terminal, "scan_divergences", as_of_date="2025-05-17", metric=metric, limit=20)
        assert scan["data"]["axis"]["unit"] == i.METRIC_UNIT[metric]
        assert scan["data"]["cells"][0]["metric_id"] == i.AXES[metric]


@pytest.mark.parametrize("event", ["joint", "inversion", "credit", "options"])
async def test_all_event_branches(terminal, history, event):
    data = (
        await call(
            terminal,
            "run_event_study",
            event=event,
            symbol="MSFT",
            start="2025-04-01",
            end="2025-05-21",
            seed=0,
            cost_bps=1,
            slippage_bps=0,
        )
    )["data"]
    assert data["rule"]["event"] == event and data["sampling"]["seed"] == 0
    assert data["returns"] == "net" and len(data["windows"]) == 4


async def test_payload_caps(terminal, db, readonly, monkeypatch):
    from quant_terminal_mcp import server, client

    seed_research(db)
    readonly()
    monkeypatch.setattr(server, "MAX_OUTPUT", 512)
    assert (await invoke(terminal, "run_event_study", STUDY)).structured_content["error"][
        "code"
    ] == "RESPONSE_TOO_LARGE"
    monkeypatch.setattr(client, "MAX_BYTES", 512)
    with pytest.raises(client.Fault, match="RESPONSE_TOO_LARGE"):
        await terminal.fetch(i.Explain(**RESEARCH))
