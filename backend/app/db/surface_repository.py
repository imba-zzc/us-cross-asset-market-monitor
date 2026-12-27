"""Read the symbol's archive index and at most two blobs. No score projection or repair."""

from datetime import date

from sqlalchemy import inspect
from sqlalchemy.exc import NoSuchTableError
from sqlalchemy.orm import Session

from .models import OptionSkewRecordDB as Row
from .repository import _is_not_mock_filter, db_to_record, decode_chains
from ..analytics.market_calendar import is_us_equity_trading_day


def _session(day):
    try:
        return is_us_equity_trading_day(date.fromisoformat(day))
    except ValueError:
        return False


def read_archives(db: Session, symbol: str, cutoff: str, date_a: str | None, date_b: str):
    # A pre-v2 database can still contain scalar IV history. Do not reconstruct
    # surface evidence from its rounded display smiles or trigger a migration.
    try:
        columns = {c["name"] for c in inspect(db.connection()).get_columns(Row.__tablename__)}
    except NoSuchTableError:
        columns = set()
    if "chains_v2" not in columns:
        return [], date_a, {}, {d: "missing_chain_archive" for d in (date_a, date_b) if d}
    query = db.query(Row).filter(
        Row.symbol == symbol, _is_not_mock_filter(), Row.valuation_date <= cutoff, Row.chains_v2.isnot(None)
    )
    dates = [
        day
        for (day,) in query.with_entities(Row.valuation_date).order_by(Row.valuation_date.desc())
        if _session(day)
    ]
    if not date_a:
        date_a = next((d for d in dates if d < date_b), None)
    wanted = {day for day in (date_a, date_b) if day}
    records = {}
    failures = {day: "missing_chain_archive" if _session(day) else "not_equity_session" for day in wanted}
    for row in query.filter(Row.valuation_date.in_(wanted.intersection(dates))):
        day = row.valuation_date
        rejected = []
        chains = decode_chains(row.chains_v2, rejected_expirations=rejected)
        if not chains:
            failures[day] = "unreadable_chain_archive"
            continue
        try:
            record = db_to_record(row)
        except (TypeError, ValueError):
            failures[day] = "invalid_snapshot"
            continue
        record.chains = chains
        records[day] = record, rejected
        del failures[day]
    return dates, date_a, records, failures
