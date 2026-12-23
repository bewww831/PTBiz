from datetime import date
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.sales_return import (
    ReturnAvailability,
    ReturnPreview,
    ReturnPreviewRequest,
    ReturnStatus,
    SalesReturnCancel,
    SalesReturnCreate,
    SalesReturnFullRead,
    SalesReturnRead,
)
from app.services import invoice_service
from app.services import sales_return_service as service
from app.services.invoice_pdf import PdfUnavailable
from app.services.sales_return_pdf import render_return_pdf

router = APIRouter(prefix="/sales-returns", tags=["sales-returns"])


@router.get("", response_model=list[SalesReturnRead])
def list_sales_returns(
    db: DBSession,
    search: str | None = Query(default=None, max_length=255),
    status: ReturnStatus | None = None,
    invoice_id: UUID | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return service.list_returns(
            db,
            search=search,
            status=status,
            invoice_id=invoice_id,
            customer_id=customer_id,
            date_from=date_from,
            date_to=date_to,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/availability/{invoice_id}", response_model=ReturnAvailability)
def get_return_availability(invoice_id: UUID, db: DBSession):
    return service.get_availability(db, invoice_id)


@router.post("/preview", response_model=ReturnPreview)
def preview_sales_return(data: ReturnPreviewRequest, db: DBSession):
    try:
        return service.preview_return(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=SalesReturnFullRead, status_code=201)
def create_sales_return(data: SalesReturnCreate, db: DBSession):
    try:
        return service.create_return(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{return_id}", response_model=SalesReturnFullRead)
def get_sales_return(return_id: UUID, db: DBSession):
    return service.get_return(db, return_id)


@router.post("/{return_id}/cancel", response_model=SalesReturnFullRead)
def cancel_sales_return(return_id: UUID, data: SalesReturnCancel, db: DBSession):
    return service.cancel_return(db, return_id, data)


@router.get("/{return_id}/pdf", response_class=Response)
def get_return_pdf(return_id: UUID, db: DBSession):
    record = service.get_return(db, return_id)
    invoice = invoice_service.get_invoice(db, record.invoice_id)
    # Pydantic snapshots are detached from the ORM read transaction.
    db.rollback()
    try:
        pdf = render_return_pdf(record, invoice)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PdfUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    filename = quote(f"{record.return_number}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )
