from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import DBSession
from app.schemas.catalog_item import (
    CatalogItemRead,
    CatalogItemUpdate,
    ItemType,
)
from app.schemas.catalog_item_full import (
    CatalogItemFullCreate,
    CatalogItemFullRead,
)
from app.schemas.catalog_item_unit import (
    CatalogItemUnitCreate,
    CatalogItemUnitRead,
    CatalogItemUnitUpdate,
)
from app.services import (
    catalog_item_full_service,
    catalog_item_service,
    catalog_item_unit_service,
)

router = APIRouter(
    prefix="/catalog-items",
    tags=["Catalogue"],
)


@router.get(
    "",
    response_model=list[CatalogItemRead],
)
def list_catalog_items(
    db: DBSession,
    item_type: ItemType | None = None,
    category_id: UUID | None = None,
    search: Annotated[
        str | None,
        Query(max_length=255),
    ] = None,
    include_inactive: bool = False,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    return catalog_item_service.list_catalog_items(
        db,
        item_type=item_type,
        category_id=category_id,
        search=search,
        include_inactive=include_inactive,
        skip=skip,
        limit=limit,
    )


@router.post(
    "",
    response_model=CatalogItemFullRead,
    status_code=status.HTTP_201_CREATED,
)
def create_catalog_item(
    data: CatalogItemFullCreate,
    db: DBSession,
):
    return catalog_item_full_service.create_catalog_item_full(
        db,
        data,
    )


@router.get(
    "/{item_id}",
    response_model=CatalogItemFullRead,
)
def get_catalog_item(
    item_id: UUID,
    db: DBSession,
):
    return catalog_item_full_service.get_catalog_item_full(
        db,
        item_id,
    )


@router.patch(
    "/{item_id}",
    response_model=CatalogItemRead,
)
def update_catalog_item(
    item_id: UUID,
    data: CatalogItemUpdate,
    db: DBSession,
):
    return catalog_item_service.update_catalog_item(
        db,
        item_id,
        data,
    )


@router.get(
    "/{item_id}/units",
    response_model=list[CatalogItemUnitRead],
)
def list_item_units(
    item_id: UUID,
    db: DBSession,
    include_inactive: bool = False,
):
    return catalog_item_unit_service.list_item_units(
        db,
        item_id,
        include_inactive=include_inactive,
    )


@router.post(
    "/{item_id}/units",
    response_model=CatalogItemUnitRead,
    status_code=status.HTTP_201_CREATED,
)
def create_item_unit(
    item_id: UUID,
    data: CatalogItemUnitCreate,
    db: DBSession,
):
    return catalog_item_unit_service.create_item_unit(
        db,
        item_id,
        data,
    )


@router.get(
    "/{item_id}/units/{item_unit_id}",
    response_model=CatalogItemUnitRead,
)
def get_item_unit(
    item_id: UUID,
    item_unit_id: UUID,
    db: DBSession,
):
    return catalog_item_unit_service.get_item_unit(
        db,
        item_id,
        item_unit_id,
    )


@router.patch(
    "/{item_id}/units/{item_unit_id}",
    response_model=CatalogItemUnitRead,
)
def update_item_unit(
    item_id: UUID,
    item_unit_id: UUID,
    data: CatalogItemUnitUpdate,
    db: DBSession,
):
    return catalog_item_unit_service.update_item_unit(
        db,
        item_id,
        item_unit_id,
        data,
    )
