from datetime import date
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.sales import InvoiceFullRead, InvoiceIssue, InvoiceRead
from app.services import invoice_service as service
from app.services.invoice_pdf import CopyKind, PdfUnavailable, render_invoice_pdf

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("", response_model=list[InvoiceRead])
def list_invoices(
    db: DBSession,
    search: str | None = Query(default=None, max_length=255),
    status: Literal["issued", "cancelled"] | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return service.list_invoices(
            db,
            search=search,
            status=status,
            customer_id=customer_id,
            date_from=date_from,
            date_to=date_to,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/from-order/{order_id}", response_model=InvoiceFullRead)
def issue_invoice(order_id: UUID, data: InvoiceIssue, db: DBSession):
    try:
        return service.issue_invoice(db, order_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{invoice_id}", response_model=InvoiceFullRead)
def get_invoice(invoice_id: UUID, db: DBSession):
    return service.get_invoice(db, invoice_id)


@router.get("/{invoice_id}/pdf", response_class=Response)
def get_invoice_pdf(
    invoice_id: UUID,
    db: DBSession,
    copy: CopyKind = "all",
):
    invoice = service.get_invoice(db, invoice_id)
    # Finish the read transaction before launching a browser.
    db.rollback()
    try:
        pdf = render_invoice_pdf(invoice, copy)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PdfUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    filename = quote(f"{invoice.invoice_number}-{copy}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )
