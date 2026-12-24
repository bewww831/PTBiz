from datetime import date
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.payment import (
    PaymentCancel,
    PaymentCreate,
    PaymentFullRead,
    PaymentPreview,
    PaymentPreviewRequest,
    PaymentRead,
    PaymentStatus,
)
from app.services import payment_service as service
from app.services.invoice_pdf import PdfUnavailable
from app.services.payment_pdf import render_payment_pdf

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("", response_model=list[PaymentRead])
def list_payments(
    db: DBSession,
    customer_id: UUID | None = None,
    invoice_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=255),
    status: PaymentStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return service.list_payments(
            db,
            customer_id=customer_id,
            invoice_id=invoice_id,
            search=search,
            status=status,
            date_from=date_from,
            date_to=date_to,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/preview", response_model=PaymentPreview)
def preview_payment(data: PaymentPreviewRequest, db: DBSession):
    try:
        return service.preview_payment(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=PaymentFullRead, status_code=201)
def create_payment(data: PaymentCreate, db: DBSession):
    try:
        return service.create_payment(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{payment_id}", response_model=PaymentFullRead)
def get_payment(payment_id: UUID, db: DBSession):
    return service.get_payment(db, payment_id)


@router.post("/{payment_id}/cancel", response_model=PaymentFullRead)
def cancel_payment(payment_id: UUID, data: PaymentCancel, db: DBSession):
    return service.cancel_payment(db, payment_id, data)


@router.get("/{payment_id}/pdf", response_class=Response)
def get_payment_pdf(payment_id: UUID, db: DBSession):
    record = service.get_payment(db, payment_id)
    # Release the read transaction before launching Chromium.
    db.rollback()
    try:
        pdf = render_payment_pdf(record)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PdfUnavailable, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Payment PDF unavailable. Check PDF assets and Chromium.",
        ) from exc
    filename = quote(f"{record.payment_number}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )
