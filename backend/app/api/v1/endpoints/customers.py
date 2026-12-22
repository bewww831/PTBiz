from uuid import UUID

from fastapi import APIRouter, Query

from app.api.dependencies import DBSession
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate
from app.services import customer_service as service

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=list[CustomerRead])
def list_records(
    db: DBSession,
    search: str | None = Query(default=None, max_length=255),
    include_inactive: bool = False,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    return service.list_customers(
        db, search=search, include_inactive=include_inactive, skip=skip, limit=limit
    )


@router.post("", response_model=CustomerRead, status_code=201)
def create_record(data: CustomerCreate, db: DBSession):
    return service.create_customer(db, data)


@router.get("/{record_id}", response_model=CustomerRead)
def get_record(record_id: UUID, db: DBSession):
    return service.get_customer(db, record_id)


@router.patch("/{record_id}", response_model=CustomerRead)
def update_record(record_id: UUID, data: CustomerUpdate, db: DBSession):
    return service.update_customer(db, record_id, data)
