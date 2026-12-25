"""Read-only commission reporting API."""

from datetime import date
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.core.company_identity import get_company_snapshot
from app.schemas.commission import BaselineReview, CommissionReport, LegacyBaseline
from app.services.commission_ledger_service import list_pending, review_baseline
from app.services.commission_pdf import MAX_PDF_INVOICES, render_commission_pdf
from app.services.commission_report import validate_report_filters
from app.services.commission_service import get_commission_report
from app.services.invoice_pdf import PdfUnavailable

router = APIRouter(prefix="/commissions", tags=["commissions"])


@router.get("/report", response_model=CommissionReport)
def read_commission_report(
    db: DBSession,
    response: Response,
    date_from: date,
    date_to: date,
    salesman_id: UUID | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    """Permanent sales commission events grouped by posting date.

    Totals and salesman summaries cover the whole filtered period; only
    commission event lines are paginated. This operation records no payout.
    """
    response.headers["Cache-Control"] = "private, no-store"
    try:
        validate_report_filters(date_from, date_to, skip, limit)
        return get_commission_report(
            db,
            date_from=date_from,
            date_to=date_to,
            salesman_id=salesman_id,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.get(
    "/report/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def read_commission_pdf(
    db: DBSession,
    date_from: date,
    date_to: date,
    salesman_id: UUID | None = None,
):
    # Retrieve the entire export in one consistent query, not separate pages.
    try:
        report = get_commission_report(
            db,
            date_from=date_from,
            date_to=date_to,
            salesman_id=salesman_id,
            skip=0,
            limit=MAX_PDF_INVOICES,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()

    try:
        company = get_company_snapshot()
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Configure app/assets/company.json before exporting reports.",
        ) from exc
    try:
        pdf = render_commission_pdf(report, company)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PdfUnavailable, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Commission PDF unavailable. Check PDF assets and Chromium.",
        ) from exc
    suffix = f"-{salesman_id}" if salesman_id else ""
    filename = quote(f"commission-{date_from}-{date_to}{suffix}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/baselines", response_model=list[LegacyBaseline])
def pending_commission_baselines(
    db: DBSession,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return list_pending(db, skip, limit)
    finally:
        db.rollback()


@router.post("/baselines/{invoice_id}", status_code=204)
def review_commission_baseline(invoice_id: UUID, data: BaselineReview, db: DBSession):
    try:
        review_baseline(db, invoice_id, data)
    except Exception:
        db.rollback()
        raise
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})
