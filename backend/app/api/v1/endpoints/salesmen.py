from uuid import UUID

from fastapi import APIRouter, Query

from app.api.dependencies import DBSession
from app.schemas.salesman import SalesmanCreate, SalesmanRead, SalesmanUpdate
from app.services import salesman_service as service

router = APIRouter(prefix="/salesmen", tags=["salesmen"])


@router.get("", response_model=list[SalesmanRead])
def list_records(
    db: DBSession,
    search: str | None = Query(default=None, max_length=255),
    include_inactive: bool = False,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    return service.list_salesmen(
        db, search=search, include_inactive=include_inactive, skip=skip, limit=limit
    )


@router.post("", response_model=SalesmanRead, status_code=201)
def create_record(data: SalesmanCreate, db: DBSession):
    return service.create_salesman(db, data)


@router.get("/{record_id}", response_model=SalesmanRead)
def get_record(record_id: UUID, db: DBSession):
    return service.get_salesman(db, record_id)


@router.patch("/{record_id}", response_model=SalesmanRead)
def update_record(record_id: UUID, data: SalesmanUpdate, db: DBSession):
    return service.update_salesman(db, record_id, data)
