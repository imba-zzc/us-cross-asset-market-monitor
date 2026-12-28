"""Bounded, transaction-local view of the stored market observations."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import json

from sqlalchemy import event, false
from sqlalchemy.orm import Session, with_loader_criteria

from ..analytics.market_calendar import (
    US_EASTERN,
    equity_close,
    is_us_bond_business_day,
    is_us_equity_trading_day,
    previous_us_bond_business_day,
    previous_us_trading_day,
    us_eastern_now,
)
from ..config import settings
from .models import (
    CdsSpreadRecordDB,
    CtaPositioningRecordDB,
    IndexValuationSeriesDB,
    OptionSkewRecordDB,
)


@dataclass(frozen=True)
class ResearchClock:
    day: date
    cutoff: datetime
    equity: date
    options: date
    bond: date

    @classmethod
    def at(cls, day: date):
        now = us_eastern_now()
        if day > now.date() or day.year < 1900:
            raise ValueError("invalid_research_date")
        close = datetime.combine(day, equity_close(day), US_EASTERN)
        completed = day if close <= now else day - timedelta(days=1)
        equity = (
            completed
            if is_us_equity_trading_day(completed)
            else previous_us_trading_day(completed)
        )
        bond = (
            completed
            if is_us_bond_business_day(completed)
            else previous_us_bond_business_day(completed)
        )
        return cls(day, min(now, close), equity, previous_us_trading_day(day), bond)

    def published_reports(self):
        result = {}
        for report, release in settings.CFTC_PUBLICATIONS.items():
            try:
                stamp = datetime.fromisoformat(release)
                if (
                    stamp.tzinfo
                    and date.fromisoformat(report)
                    <= stamp.astimezone(US_EASTERN).date()
                    and stamp <= self.cutoff
                ):
                    result[report] = stamp.isoformat()
            except (ValueError, OverflowError):
                continue
        return result


@contextmanager
def research_session(parent, clock: ResearchClock, strict: bool):
    # SQLite legacy transaction mode otherwise allows successive SELECTs to see different commits.
    connection = parent.connection()
    if (
        connection.dialect.name == "sqlite"
        and not connection.connection.driver_connection.in_transaction
    ):
        connection.exec_driver_sql("BEGIN")
    with Session(bind=connection, autoflush=False) as db:
        criteria = []
        for model, field, end, calendar in (
            (
                OptionSkewRecordDB,
                "valuation_date",
                clock.options,
                is_us_equity_trading_day,
            ),
            (CdsSpreadRecordDB, "trade_date", clock.bond, is_us_bond_business_day),
            (
                IndexValuationSeriesDB,
                "obs_date",
                clock.equity,
                is_us_equity_trading_day,
            ),
            (
                CtaPositioningRecordDB,
                "obs_date",
                clock.equity,
                is_us_equity_trading_day,
            ),
        ):
            # The same restrictions apply to aggregate, raw history, score and enrichment queries.
            col = getattr(model, field)
            predicate = false()
            if not strict:
                predicate = col <= end.isoformat()
                closed = []
                for (day,) in db.query(col).filter(predicate).distinct():
                    try:
                        if calendar(date.fromisoformat(day)):
                            continue
                    except ValueError:
                        pass
                    closed.append(day)
                if closed:
                    predicate &= col.notin_(closed)
                if model is CdsSpreadRecordDB:
                    # A daily aggregate cannot be split safely. Withhold it if any
                    # input is known to have arrived after the requested close.
                    late = []
                    for key, audit in db.query(model.id, model.resolution_json).filter(
                        col == end.isoformat(), model.resolution_json.isnot(None)
                    ):
                        stamp = json.loads(audit).get("last_dissemination_at")
                        if stamp and datetime.fromisoformat(stamp) > clock.cutoff:
                            late.append(key)
                    if late:
                        predicate &= model.id.notin_(late)
            criteria.append(with_loader_criteria(model, predicate))

        @event.listens_for(db, "do_orm_execute")
        def restrict(state):
            if not state.is_select:
                raise RuntimeError("read_only_replay")
            state.statement = state.statement.options(*criteria)

        yield db
