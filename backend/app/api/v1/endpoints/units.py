from uuid import UUID

from fastapi import APIRouter, status

from app.api.dependencies import DBSession
from app.schemas.unit import (
    UnitCreate,
    UnitRead,
    UnitUpdate,
)
from app.services import unit_service

router = APIRouter(
    prefix="/units",
    tags=["Units"],
)


@router.get(
    "",
    response_model=list[UnitRead],
)
def list_units(
    db: DBSession,
    include_inactive: bool = False,
):
    return unit_service.list_units(
        db,
        include_inactive=include_inactive,
    )


@router.post(
    "",
    response_model=UnitRead,
    status_code=status.HTTP_201_CREATED,
)
def create_unit(
    data: UnitCreate,
    db: DBSession,
):
    return unit_service.create_unit(db, data)


@router.get(
    "/{unit_id}",
    response_model=UnitRead,
)
def get_unit(
    unit_id: UUID,
    db: DBSession,
):
    return unit_service.get_unit(db, unit_id)


@router.patch(
    "/{unit_id}",
    response_model=UnitRead,
)
def update_unit(
    unit_id: UUID,
    data: UnitUpdate,
    db: DBSession,
):
    return unit_service.update_unit(
        db,
        unit_id,
        data,
    )
