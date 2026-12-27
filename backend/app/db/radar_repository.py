"""One batched read for the last evaluation and its predecessor per rule."""

import json
from collections import defaultdict

from sqlalchemy import func

from ..analytics.radar_changes import unchanged
from .models import RadarEvaluationDB as Row


def prior_evaluations(db, today, days):
    position = (
        func.row_number()
        .over(
            partition_by=(Row.scope_days, Row.business_key),
            order_by=(Row.observed_on.desc(), Row.id.desc()),
        )
        .label("position")
    )
    recent = (
        db.query(Row.id, position).filter(Row.evaluated_on <= today, Row.scope_days.in_((0, days))).subquery()
    )
    rows = (
        db.query(Row)
        .join(recent, Row.id == recent.c.id)
        .filter(recent.c.position <= 2)
        .order_by(recent.c.position)
    )
    history = defaultdict(list)
    for row in rows:
        history[row.business_key].append(dict(json.loads(row.payload), evaluated_on=row.evaluated_on))
    return history


def append_evaluations(db, today, days, current, history):
    saved = 0
    for key, item in current.items():
        if not item["eligible"]:
            continue
        last = next(iter(history.get(key, ())), None)
        if last and (item["day"] < last["day"] or unchanged(item, last)):
            continue
        db.add(
            Row(
                scope_days=days if key.startswith("credit:") else 0,
                business_key=key,
                observed_on=item["day"],
                evaluated_on=today,
                payload=json.dumps(item, allow_nan=False),
            )
        )
        saved += 1
    db.commit()
    return saved
