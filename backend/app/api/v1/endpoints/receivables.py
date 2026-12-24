from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import DBSession
from app.schemas.payment import ReceivableRead
from app.services import receivable_service as service

router = APIRouter(prefix="/receivables", tags=["receivables"])


@router.get("", response_model=list[ReceivableRead])
def list_receivables(
    db: DBSession,
    customer_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=255),
    date_from: date | None = None,
    date_to: date | None = None,
    outstanding_only: bool = True,
    overdue_only: bool = False,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return service.list_receivables(
            db,
            customer_id=customer_id,
            search=search,
            date_from=date_from,
            date_to=date_to,
            outstanding_only=outstanding_only,
            overdue_only=overdue_only,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{invoice_id}", response_model=ReceivableRead)
def get_receivable(invoice_id: UUID, db: DBSession):
    return service.get_receivable(db, invoice_id)
