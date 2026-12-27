"""Explicit version-history import only. Never replace the standard latest-value cache."""

import argparse
import json
import os
from pathlib import Path

from ..config import settings
from ..db.database import SessionLocal
from ..db.liquidity_repository import append_versions
from ..providers.alfred import FRED_SERIES_MAP, fetch_vintages, parse_vintages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", choices=sorted(FRED_SERIES_MAP))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--file", type=Path)
    mode.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.file:
        rows = parse_vintages(
            args.series,
            json.loads(args.file.read_text(encoding="utf-8"))["observations"],
        )
    else:
        key = os.environ.get("ALFRED_API_KEY")
        if not key:
            parser.error("--fetch requires ALFRED_API_KEY")
        rows = fetch_vintages(args.series, key, settings.LIQUIDITY_HTTP_TIMEOUT_SECONDS)
    with SessionLocal.begin() as db:
        count = append_versions(db, rows)
    print(json.dumps(dict(series=args.series, inserted=count)))


if __name__ == "__main__":
    main()
