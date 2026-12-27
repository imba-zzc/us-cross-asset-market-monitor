"""WKWebView navigation policy and bounded, loopback-only report downloads."""

from __future__ import annotations

import base64
import http.client
import re
from urllib.parse import parse_qsl, urlsplit

PAGES = ("/", "/options/", "/cds/", "/liquidity/", "/valuation/", "/positioning/", "/analytics/")
LIMIT = 32 * 1024 * 1024
FILTERS = {
    "/api/analytics/event-study/export": {"id": "[a-f0-9]{32}"},
    "/api/dashboard/export": {"force_mock": "true|false", "valuation_date": r"\d{4}-\d{2}-\d{2}"},
    "/api/cds/export": {"lookback_days": r"\d{1,5}"},
    "/api/liquidity/export": {"lookback_days": r"\d{1,5}"},
    "/api/valuation/export": {
        "years": r"\d{1,2}",
        "basis": "ex_financials|all",
        "index_id": "ALL|SPX|NDX|DJI",
        "mode": "point_in_time|restated",
    },
    "/api/positioning/export": {
        "scope": "all|cta|cftc",
        "report_mode": "combined|futures_only",
        "lookback_days": r"\d{1,5}",
    },
    "/api/reports/tearsheet": {"format": "html|markdown", "lang": "en|zh"},
}


def navigation(url: str, origin: str) -> str:
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
            return "deny"
        if f"{parts.scheme}://{parts.netloc}" != origin:
            return "external"
        if parts.path in PAGES or parts.path + "/" in PAGES:
            return "page"
        if parts.path not in FILTERS or parts.fragment:
            return "deny"
        params = parse_qsl(parts.query, strict_parsing=True, keep_blank_values=True, max_num_fields=5)
        if len(dict(params)) != len(params):
            return "deny"
        for key, value in params:
            if not re.fullmatch(FILTERS[parts.path][key], value, re.ASCII):
                return "deny"
        return "export"
    except (ValueError, KeyError):
        return "deny"


def download(url: str, port: int):
    if navigation(url, f"http://127.0.0.1:{port}") != "export":
        raise ValueError("Unsupported export")
    parts = urlsplit(url)
    params = dict(parse_qsl(parts.query))
    module = parts.path.split("/")[2]
    if module == "analytics":
        module = "event-study"
    ext, mime = "csv", "text/csv"
    if module == "reports":
        ext, mime = ("html", "text/html") if params.get("format") == "html" else ("md", "text/markdown")
        module = "每日量化研报" if params.get("lang", "zh") == "zh" else "daily_quant_tearsheet"
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        conn.request("GET", parts.path + ("?" + parts.query if parts.query else ""))
        response = conn.getresponse()
        if response.status != 200 or response.headers.get_content_type() != mime:
            raise ValueError("Unexpected export response")
        body = response.read(LIMIT + 1)
        if not body or len(body) > LIMIT or (ext != "html" and body.lstrip().startswith(b"<")):
            raise ValueError("Invalid export content")
        body.decode("utf-8")
        return f"{module}.{ext}", body
    finally:
        conn.close()


def chart_export(payload):
    """Only fixed file types, chosen by the app. The save panel alone selects a path."""
    if not isinstance(payload, dict) or set(payload) != {"format", "body"}:
        raise ValueError("Invalid chart file")
    fmt, encoded = payload["format"], payload["body"]
    if fmt not in ("csv", "png") or not isinstance(encoded, str) or len(encoded) > 4 * ((LIMIT + 2) // 3):
        raise ValueError("Invalid chart type or length")
    body = base64.b64decode(encoded, validate=True)
    if not body or len(body) > LIMIT:
        raise ValueError("Empty or oversized chart")
    if fmt == "png":
        if not body.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") or not body.endswith(b"IEND\xaeB`\x82"):
            raise ValueError("Invalid chart image")
    elif not body.decode("utf-8-sig").startswith(('"研究口径","cross-chart-v1"', '"Method","cross-chart-v1"')):
        raise ValueError("Invalid chart CSV")
    return f"cross-chart.{fmt}", body
