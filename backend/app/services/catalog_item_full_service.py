from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import BusinessValidationError
from app.schemas.catalog_item import CatalogItemCreate
from app.schemas.catalog_item_full import (
    CatalogItemFullCreate,
    CatalogItemFullRead,
)
from app.schemas.catalog_item_unit import (
    CatalogItemUnitCreate,
    CatalogItemUnitRead,
)
from app.services.catalog_item_service import (
    create_catalog_item,
    get_catalog_item,
)
from app.services.catalog_item_unit_service import (
    create_item_unit,
    list_item_units,
)


def get_catalog_item_full(
    db: Session,
    item_id: UUID,
) -> CatalogItemFullRead:
    item = get_catalog_item(db, item_id)

    units = list_item_units(
        db,
        item_id,
        include_inactive=True,
    )

    return CatalogItemFullRead(
        id=item.id,
        code=item.code,
        name=item.name,
        item_type=item.item_type,
        category_id=item.category_id,
        description=item.description,
        is_active=item.is_active,
        created_at=item.created_at,
        updated_at=item.updated_at,
        units=[CatalogItemUnitRead.model_validate(unit) for unit in units],
    )


def create_catalog_item_full(
    db: Session,
    data: CatalogItemFullCreate,
) -> CatalogItemFullRead:
    try:
        item_data = CatalogItemCreate(**data.model_dump(exclude={"units"}))

        item = create_catalog_item(
            db,
            item_data,
            commit=False,
        )

        pending = list(data.units)

        created_units: dict[str, UUID] = {}

        while pending:
            progress = False

            for packaging in pending[:]:
                parent_code = packaging.parent_packaging_code

                if parent_code is not None and parent_code not in created_units:
                    continue

                parent_id = (
                    created_units[parent_code] if parent_code is not None else None
                )

                unit_data = CatalogItemUnitCreate(
                    unit_id=packaging.unit_id,
                    packaging_code=packaging.packaging_code,
                    parent_item_unit_id=parent_id,
                    quantity_per_parent=(packaging.quantity_per_parent),
                    selling_price=packaging.selling_price,
                    is_sellable=packaging.is_sellable,
                )

                item_unit = create_item_unit(
                    db,
                    item.id,
                    unit_data,
                    commit=False,
                )

                created_units[packaging.packaging_code] = item_unit.id

                pending.remove(packaging)

                progress = True

            if not progress:
                raise BusinessValidationError(
                    "Unable to resolve packaging hierarchy. "
                    "Check for circular references."
                )

        result = get_catalog_item_full(db, item.id)

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise
