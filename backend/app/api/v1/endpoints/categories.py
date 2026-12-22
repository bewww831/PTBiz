from uuid import UUID

from fastapi import APIRouter, status

from app.api.dependencies import DBSession
from app.schemas.category import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
)
from app.services import category_service

router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
)


@router.get(
    "",
    response_model=list[CategoryRead],
)
def list_categories(
    db: DBSession,
    include_inactive: bool = False,
):
    return category_service.list_categories(
        db,
        include_inactive=include_inactive,
    )


@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    data: CategoryCreate,
    db: DBSession,
):
    return category_service.create_category(db, data)


@router.get(
    "/{category_id}",
    response_model=CategoryRead,
)
def get_category(
    category_id: UUID,
    db: DBSession,
):
    return category_service.get_category(
        db,
        category_id,
    )


@router.patch(
    "/{category_id}",
    response_model=CategoryRead,
)
def update_category(
    category_id: UUID,
    data: CategoryUpdate,
    db: DBSession,
):
    return category_service.update_category(
        db,
        category_id,
        data,
    )
