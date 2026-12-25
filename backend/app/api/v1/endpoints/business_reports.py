"""Read-only report preview and complete filtered exports."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import text

from app.api.dependencies import DBSession
from app.core.company_identity import get_company_snapshot
from app.schemas.business_report import BusinessReport, ReportKind, SalesGroup
from app.services.business_report_export import export_pdf, export_xlsx
from app.services.business_report_service import get_business_report
from app.services.invoice_pdf import PdfUnavailable

router = APIRouter(prefix="/reports", tags=["reports"])


def _read(db, kind, group, date_from, date_to, search):
    try:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        return get_business_report(
            db,
            kind=kind,
            group=group,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.get("/data", response_model=BusinessReport)
def report_data(
    db: DBSession,
    response: Response,
    kind: ReportKind,
    date_from: date,
    date_to: date,
    group: SalesGroup = "date",
    search: str = Query("", max_length=255),
):
    response.headers["Cache-Control"] = "private, no-store"
    return _read(db, kind, group, date_from, date_to, search)


@router.get("/export")
def report_export(
    db: DBSession,
    kind: ReportKind,
    date_from: date,
    date_to: date,
    format: Literal["xlsx", "pdf"],
    group: SalesGroup = "date",
    search: str = Query("", max_length=255),
):
    report = _read(db, kind, group, date_from, date_to, search)
    try:
        if format == "xlsx":
            data = export_xlsx(report)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            data = export_pdf(report, get_company_snapshot())
            mime = "application/pdf"
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PdfUnavailable, OSError, ImportError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Export unavailable. Check dependencies and PDF assets.",
        ) from exc
    suffix = (
        str(report.balance_as_of) if report.balance_as_of else f"{date_from}-{date_to}"
    )
    filename = f"ptbiz-{kind}-{suffix}.{format}"
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
