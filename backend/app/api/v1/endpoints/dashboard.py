"""Management dashboard API. No writes or changes to business documents."""

from datetime import date

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text

from app.api.dependencies import DBSession
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard_calculation import validate_period
from app.services.dashboard_service import get_dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def read_summary(db: DBSession, response: Response, date_from: date, date_to: date):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        validate_period(date_from, date_to)
        # The request's fresh DBSession has not queried any rows yet.
        # One consistent PostgreSQL snapshot across all financial metrics.
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        return get_dashboard_summary(db, date_from=date_from, date_to=date_to)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()
