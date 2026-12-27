"""Private workspace charts. No provider, refresh, or persistence in GET handlers."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import (
    CHART_MAX_DAYS,
    CHART_MAX_SERIES,
    CHART_MAX_WINDOW,
    CHART_MAX_LAG,
    settings,
)
from ..db.database import get_db
from ..db.models import ChartTemplateDB
from ..models.charts import ChartParams, TemplateInput
from ..services.chart_service import chart_catalog, chart, selected, PRESETS
from .replay import no_cache

router = APIRouter(prefix="/analytics/charts", dependencies=[Depends(no_cache)])
templates = APIRouter(prefix="/workspace/charts", dependencies=[Depends(no_cache)])


@router.get("/catalog")
def catalog():
    return dict(
        items=list(chart_catalog().values()),
        presets=PRESETS,
        defaults=ChartParams(series=PRESETS[0]),
        limits=dict(
            series=CHART_MAX_SERIES,
            window=CHART_MAX_WINDOW,
            lag=CHART_MAX_LAG,
            days=CHART_MAX_DAYS,
            minimum=settings.CROSS_ASSET_MIN_PAIRS,
        ),
    )


@router.get("")
def project_chart(params: ChartParams = Query(), db: Session = Depends(get_db)):
    try:
        return chart(db, params)
    except ValueError as exc:
        raise HTTPException(422, "invalid_chart_query") from exc


def _dto(row, definitions=None):
    try:
        params = ChartParams.model_validate_json(row.parameters)
        selected(params, definitions)
    except ValueError:
        params = None  # Preserve unreadable rows. Never expose unvalidated JSON or write on read.
    return dict(id=row.id, name=row.name, favorite=bool(row.favorite), params=params)


@templates.get("")
def list_templates(db: Session = Depends(get_db)):
    rows = db.query(ChartTemplateDB).order_by(
        ChartTemplateDB.favorite.desc(), ChartTemplateDB.name, ChartTemplateDB.id
    )
    definitions = chart_catalog()
    return {"items": [_dto(row, definitions) for row in rows]}


def _save(db, row, req):
    try:
        selected(req.params)
    except ValueError as exc:
        raise HTTPException(422, "unsupported_series") from exc
    row.name, row.favorite, row.parameters = (
        req.name,
        int(req.favorite),
        req.params.model_dump_json(),
    )
    db.add(row)
    db.commit()
    return _dto(row)


def _get(db, identifier):
    row = db.get(ChartTemplateDB, identifier)
    if not row:
        raise HTTPException(404, "template_not_found")
    return row


@templates.post("", status_code=201)
def create(req: TemplateInput, db: Session = Depends(get_db)):
    return _save(db, ChartTemplateDB(id=uuid4().hex), req)


@templates.put("/{identifier}")
def edit(identifier: str, req: TemplateInput, db: Session = Depends(get_db)):
    return _save(db, _get(db, identifier), req)


@templates.delete("/{identifier}")
def delete(identifier: str, db: Session = Depends(get_db)):
    db.delete(_get(db, identifier))
    db.commit()
    return {"deleted": True}
