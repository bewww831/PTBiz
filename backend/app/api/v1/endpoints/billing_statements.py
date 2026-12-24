"""Billing statement management API."""

from datetime import date
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.billing_statement import (
    BillingCollectionStatus,
    BillingStatementCancel,
    BillingStatementCreate,
    BillingStatementFullRead,
    BillingStatementIssue,
    BillingStatementPeriod,
    BillingStatementPreview,
    BillingStatementPreviewRequest,
    BillingStatementRead,
    BillingStatementUpdate,
)
from app.schemas.billing_statement_payment import BillingStatementPaymentRead
from app.schemas.payment import (
    PaymentCreate,
    PaymentFullRead,
    PaymentPreview,
    PaymentPreviewRequest,
    ReceivableRead,
)
from app.services import billing_statement_service as service
from app.services.billing_statement_list_service import list_billing_statements
from app.services.billing_statement_payment_service import (
    cancel_billing_statement,
    create_statement_payment,
    list_statement_payments,
    preview_statement_payment,
)
from app.services.billing_statement_pdf import render_billing_statement_pdf
from app.services.billing_statement_preview_service import (
    list_eligible_invoices,
    preview_billing_statement,
)
from app.services.invoice_pdf import PdfUnavailable

router = APIRouter(prefix="/billing-statements", tags=["billing-statements"])


@router.get("", response_model=list[BillingStatementRead])
def list_statements(
    db: DBSession,
    customer_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=255),
    date_from: date | None = None,
    date_to: date | None = None,
    status: BillingCollectionStatus | None = None,
    overdue_only: bool = False,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return list_billing_statements(
            db,
            customer_id=customer_id,
            search=search,
            date_from=date_from,
            date_to=date_to,
            status=status,
            overdue_only=overdue_only,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


# Literal routes must come before the UUID detail route.
@router.get("/eligible-invoices", response_model=list[ReceivableRead])
def eligible_invoices(
    db: DBSession,
    customer_id: UUID,
    period_start: date,
    period_end: date,
    billing_date: date,
    search: str | None = Query(default=None, max_length=255),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        period = BillingStatementPeriod(
            customer_id=customer_id,
            period_start=period_start,
            period_end=period_end,
            billing_date=billing_date,
        )
        return list_eligible_invoices(db, period, search=search, skip=skip, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.post("/preview", response_model=BillingStatementPreview)
def preview_statement(data: BillingStatementPreviewRequest, db: DBSession):
    try:
        return preview_billing_statement(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.post("", response_model=BillingStatementFullRead, status_code=201)
def create_statement(data: BillingStatementCreate, db: DBSession):
    try:
        return service.create_billing_statement(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{statement_id}", response_model=BillingStatementFullRead)
def get_statement(statement_id: UUID, db: DBSession):
    try:
        return service.get_billing_statement(db, statement_id)
    finally:
        db.rollback()


@router.put("/{statement_id}", response_model=BillingStatementFullRead)
def update_statement(statement_id: UUID, data: BillingStatementUpdate, db: DBSession):
    try:
        return service.update_billing_statement(db, statement_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{statement_id}/preview", response_model=BillingStatementPreview)
def preview_saved_statement(statement_id: UUID, db: DBSession):
    try:
        return service.preview_saved_billing_statement(db, statement_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.post("/{statement_id}/issue", response_model=BillingStatementFullRead)
def issue_statement(statement_id: UUID, data: BillingStatementIssue, db: DBSession):
    try:
        return service.issue_billing_statement(db, statement_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{statement_id}/cancel", response_model=BillingStatementFullRead)
def cancel_statement(statement_id: UUID, data: BillingStatementCancel, db: DBSession):
    return cancel_billing_statement(db, statement_id, data)


@router.get(
    "/{statement_id}/payments", response_model=list[BillingStatementPaymentRead]
)
def statement_payments(
    statement_id: UUID,
    db: DBSession,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return list_statement_payments(db, statement_id, skip=skip, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.post("/{statement_id}/payments/preview", response_model=PaymentPreview)
def preview_payment(statement_id: UUID, data: PaymentPreviewRequest, db: DBSession):
    try:
        return preview_statement_payment(db, statement_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.post(
    "/{statement_id}/payments", response_model=PaymentFullRead, status_code=201
)
def create_payment(statement_id: UUID, data: PaymentCreate, db: DBSession):
    try:
        return create_statement_payment(db, statement_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/{statement_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_statement_pdf(statement_id: UUID, db: DBSession):
    try:
        record = service.get_billing_statement(db, statement_id)
    finally:
        db.rollback()
    try:
        pdf = render_billing_statement_pdf(record)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PdfUnavailable, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Billing statement PDF unavailable. Check PDF assets and Chromium.",
        ) from exc
    number = record.billing_statement_number or f"billing-draft-{record.id}"
    filename = quote(f"{number}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )
