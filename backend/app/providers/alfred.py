"""Optional ALFRED ingestion, deliberately unreachable from the scheduler and all HTTP reads."""

from datetime import date
import json
import math
from urllib.parse import urlencode
from urllib.request import urlopen

from ..models.liquidity import MacroVintage
from .macro_liquidity import FRED_SERIES_MAP


def parse_vintages(series: str, observations: list[dict]) -> list[MacroVintage]:
    code = FRED_SERIES_MAP[series]
    result = []
    for row in observations:
        obs = date.fromisoformat(row["date"])
        vintage = date.fromisoformat(row["realtime_start"])
        end = (
            date.fromisoformat(row["realtime_end"]) if row.get("realtime_end") else None
        )
        value = None if row["value"] == "." else float(row["value"])
        if (value is not None and not math.isfinite(value)) or (end and end < vintage):
            raise ValueError("invalid_vintage")
        # An open-ended interval later gains a closing date. Its original start identifies
        # the same public release. The subsequent start supersedes it, including withdrawals.
        result.append(
            MacroVintage(
                series_id=series,
                obs_date=obs.isoformat(),
                source=f"ALFRED:{code}",
                value=value,
                vintage_date=vintage,
                vintage_end=end,
                revision_id=vintage.isoformat(),
                method_version="alfred-day-v1",
            )
        )
    return result


def fetch_vintages(series: str, key: str, timeout: int) -> list[MacroVintage]:
    if not key:
        raise ValueError("missing_alfred_key")
    params = dict(
        series_id=FRED_SERIES_MAP[series],
        api_key=key,
        file_type="json",
        realtime_start="1776-07-04",
        realtime_end="9999-12-31",
        output_type=1,
    )
    result = []
    while True:
        url = "https://api.stlouisfed.org/fred/series/observations?" + urlencode(
            dict(params, offset=len(result))
        )
        try:
            with urlopen(url, timeout=timeout) as response:
                page = json.load(response)
            rows = page["observations"]
            result.extend(parse_vintages(series, rows))
            if len(result) == int(page["count"]):
                return result
            if not rows or len(result) > int(page["count"]):
                raise ValueError("incomplete_page")
        except Exception:
            # Never propagate an exception containing the request URL.
            raise ValueError("alfred_import_failed") from None
