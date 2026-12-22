from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    BusinessValidationError,
    ConflictError,
    NotFoundError,
)
from app.models.catalog_item import CatalogItem
from app.models.category import Category
from app.schemas.catalog_item import (
    CatalogItemCreate,
    CatalogItemUpdate,
    ItemType,
)


def validate_category(
    db: Session,
    category_id: UUID | None,
) -> None:
    if category_id is None:
        return

    category = db.get(Category, category_id)

    if category is None:
        raise BusinessValidationError("The selected category does not exist.")

    if not category.is_active:
        raise BusinessValidationError("The selected category is inactive.")


def list_catalog_items(
    db: Session,
    item_type: ItemType | None = None,
    category_id: UUID | None = None,
    search: str | None = None,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[CatalogItem]:
    statement = select(CatalogItem)

    if not include_inactive:
        statement = statement.where(CatalogItem.is_active.is_(True))

    if item_type is not None:
        statement = statement.where(CatalogItem.item_type == item_type)

    if category_id is not None:
        statement = statement.where(CatalogItem.category_id == category_id)

    if search and search.strip():
        search_term = search.strip()

        statement = statement.where(
            or_(
                CatalogItem.code.icontains(
                    search_term,
                    autoescape=True,
                ),
                CatalogItem.name.icontains(
                    search_term,
                    autoescape=True,
                ),
            )
        )

    statement = statement.order_by(CatalogItem.code).offset(skip).limit(limit)

    return list(db.scalars(statement).all())


def get_catalog_item(
    db: Session,
    item_id: UUID,
) -> CatalogItem:
    item = db.get(CatalogItem, item_id)

    if item is None:
        raise NotFoundError("Catalogue item not found.")

    return item


def create_catalog_item(
    db: Session,
    data: CatalogItemCreate,
    *,
    commit: bool = True,
) -> CatalogItem:
    validate_category(db, data.category_id)

    item = CatalogItem(**data.model_dump())

    db.add(item)

    try:
        db.flush()

        if commit:
            db.commit()
            db.refresh(item)

    except IntegrityError as exc:
        if commit:
            db.rollback()

        raise ConflictError(
            "Unable to create item. The item code may already exist."
        ) from exc

    return item


def update_catalog_item(
    db: Session,
    item_id: UUID,
    data: CatalogItemUpdate,
) -> CatalogItem:
    item = get_catalog_item(db, item_id)

    changes = data.model_dump(exclude_unset=True)

    if "category_id" in changes:
        validate_category(
            db,
            changes["category_id"],
        )

    for field, value in changes.items():
        setattr(item, field, value)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        raise ConflictError(
            "Unable to update item. The item code may already exist."
        ) from exc

    db.refresh(item)

    return item


def deactivate_catalog_item(
    db: Session,
    item_id: UUID,
) -> CatalogItem:
    return update_catalog_item(
        db,
        item_id,
        CatalogItemUpdate(is_active=False),
    )


def activate_catalog_item(
    db: Session,
    item_id: UUID,
) -> CatalogItem:
    return update_catalog_item(
        db,
        item_id,
        CatalogItemUpdate(is_active=True),
    )
