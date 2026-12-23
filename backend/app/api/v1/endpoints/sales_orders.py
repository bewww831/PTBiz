from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.sales import (
    SalesOrderCreate,
    SalesOrderFullRead,
    SalesOrderRead,
    SalesOrderUpdate,
)
from app.schemas.sales_order_preview import SalesOrderPreview
from app.services import sales_order_service as service

router = APIRouter(prefix="/sales-orders", tags=["sales-orders"])


@router.get("", response_model=list[SalesOrderRead])
def list_sales_orders(
    db: DBSession,
    search: str | None = Query(default=None, max_length=255),
    status: Literal["draft", "issued"] | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return service.list_orders(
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


@router.post("/preview", response_model=SalesOrderPreview)
def preview_sales_order(data: SalesOrderCreate, db: DBSession):
    try:
        return service.preview_order(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=SalesOrderFullRead, status_code=201)
def create_sales_order(data: SalesOrderCreate, db: DBSession):
    try:
        return service.create_order(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{order_id}", response_model=SalesOrderFullRead)
def get_sales_order(order_id: UUID, db: DBSession):
    return service.get_order(db, order_id)


@router.put("/{order_id}", response_model=SalesOrderFullRead)
def update_sales_order(order_id: UUID, data: SalesOrderUpdate, db: DBSession):
    try:
        return service.update_order(db, order_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{order_id}", status_code=204, response_class=Response)
def delete_sales_order(order_id: UUID, db: DBSession):
    service.delete_order(db, order_id)
    return Response(status_code=204)
