from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    BusinessValidationError,
    ConflictError,
    NotFoundError,
)
from app.models.catalog_item import CatalogItem
from app.models.catalog_item_unit import CatalogItemUnit
from app.models.unit import Unit
from app.schemas.catalog_item_unit import (
    CatalogItemUnitCreate,
    CatalogItemUnitUpdate,
)

MAX_BASE_QUANTITY = 2_147_483_647


def lock_catalog_item(
    db: Session,
    item_id: UUID,
) -> CatalogItem:
    statement = select(CatalogItem).where(CatalogItem.id == item_id).with_for_update()

    item = db.scalar(statement)

    if item is None:
        raise NotFoundError("Catalogue item not found.")

    return item


def list_item_units(
    db: Session,
    item_id: UUID,
    include_inactive: bool = False,
) -> list[CatalogItemUnit]:
    if db.get(CatalogItem, item_id) is None:
        raise NotFoundError("Catalogue item not found.")

    statement = select(CatalogItemUnit).where(
        CatalogItemUnit.catalog_item_id == item_id
    )

    if not include_inactive:
        statement = statement.where(CatalogItemUnit.is_active.is_(True))

    statement = statement.order_by(
        CatalogItemUnit.base_quantity,
        CatalogItemUnit.packaging_code,
    )

    return list(db.scalars(statement).all())


def get_item_unit(
    db: Session,
    item_id: UUID,
    item_unit_id: UUID,
) -> CatalogItemUnit:
    statement = select(CatalogItemUnit).where(
        CatalogItemUnit.id == item_unit_id,
        CatalogItemUnit.catalog_item_id == item_id,
    )

    item_unit = db.scalar(statement)

    if item_unit is None:
        raise NotFoundError("Packaging unit not found.")

    return item_unit


def validate_unit_definition(
    db: Session,
    unit_id: UUID,
) -> None:
    unit = db.get(Unit, unit_id)

    if unit is None:
        raise BusinessValidationError("The selected unit does not exist.")

    if not unit.is_active:
        raise BusinessValidationError("The selected unit is inactive.")


def validate_packaging(
    item: CatalogItem,
    item_units: list[CatalogItemUnit],
) -> dict[UUID, int]:
    units_by_id = {item_unit.id: item_unit for item_unit in item_units}

    codes = [item_unit.packaging_code for item_unit in item_units]

    if len(codes) != len(set(codes)):
        raise ConflictError("Packaging codes must be unique within an item.")

    roots = [
        item_unit for item_unit in item_units if item_unit.parent_item_unit_id is None
    ]

    if len(roots) != 1:
        raise BusinessValidationError("An item must have exactly one base unit.")

    if item.item_type == "service" and len(item_units) != 1:
        raise BusinessValidationError("Services support only one base unit.")

    calculated: dict[UUID, int] = {}
    visiting: set[UUID] = set()

    def calculate(unit_id: UUID) -> int:
        if unit_id in calculated:
            return calculated[unit_id]

        if unit_id in visiting:
            raise BusinessValidationError(
                "Circular packaging references are not allowed."
            )

        item_unit = units_by_id.get(unit_id)

        if item_unit is None:
            raise BusinessValidationError(
                "The parent packaging unit must belong to the same catalogue item."
            )

        visiting.add(unit_id)

        if item_unit.quantity_per_parent < 1:
            raise BusinessValidationError("Packaging quantity must be positive.")

        if item_unit.parent_item_unit_id is None:
            if item_unit.quantity_per_parent != 1:
                raise BusinessValidationError(
                    "The base unit must have a quantity of 1."
                )

            base_quantity = 1

        else:
            parent = units_by_id.get(item_unit.parent_item_unit_id)

            if parent is None:
                raise BusinessValidationError("The parent packaging unit is invalid.")

            if item_unit.is_active and not parent.is_active:
                raise BusinessValidationError(
                    "An active packaging unit cannot reference an inactive parent."
                )

            base_quantity = calculate(parent.id) * item_unit.quantity_per_parent

        if base_quantity > MAX_BASE_QUANTITY:
            raise BusinessValidationError(
                "The calculated packaging quantity is too large."
            )

        if (
            item.item_type == "product"
            and item_unit.is_active
            and item_unit.is_sellable
            and item_unit.selling_price is None
        ):
            raise BusinessValidationError(
                "Sellable product units require a selling price."
            )

        if item_unit.selling_price is not None and item_unit.selling_price < 0:
            raise BusinessValidationError("Selling prices cannot be negative.")

        visiting.remove(unit_id)
        calculated[unit_id] = base_quantity

        return base_quantity

    for item_unit in item_units:
        calculate(item_unit.id)

    return calculated


def recalculate_packaging(
    item: CatalogItem,
    item_units: list[CatalogItemUnit],
) -> None:
    quantities = validate_packaging(item, item_units)

    for item_unit in item_units:
        item_unit.base_quantity = quantities[item_unit.id]


def create_item_unit(
    db: Session,
    item_id: UUID,
    data: CatalogItemUnitCreate,
    *,
    commit: bool = True,
) -> CatalogItemUnit:
    try:
        item = lock_catalog_item(db, item_id)

        if not item.is_active:
            raise BusinessValidationError("Cannot add packaging to an inactive item.")

        validate_unit_definition(db, data.unit_id)

        existing_units = list_item_units(
            db,
            item_id,
            include_inactive=True,
        )

        item_unit = CatalogItemUnit(
            id=uuid4(),
            catalog_item_id=item_id,
            base_quantity=1,
            is_active=True,
            **data.model_dump(),
        )

        all_units = [*existing_units, item_unit]

        recalculate_packaging(item, all_units)

        db.add(item_unit)
        db.flush()

        if commit:
            db.commit()
            db.refresh(item_unit)

        return item_unit

    except IntegrityError as exc:
        if commit:
            db.rollback()

        raise ConflictError("Unable to save the packaging unit.") from exc

    except Exception:
        if commit:
            db.rollback()
        raise


def update_item_unit(
    db: Session,
    item_id: UUID,
    item_unit_id: UUID,
    data: CatalogItemUnitUpdate,
) -> CatalogItemUnit:
    try:
        item = lock_catalog_item(db, item_id)

        item_units = list_item_units(
            db,
            item_id,
            include_inactive=True,
        )

        item_unit = next(
            (unit for unit in item_units if unit.id == item_unit_id),
            None,
        )

        if item_unit is None:
            raise NotFoundError("Packaging unit not found.")

        changes = data.model_dump(exclude_unset=True)

        if "unit_id" in changes:
            validate_unit_definition(
                db,
                changes["unit_id"],
            )

        for field, value in changes.items():
            setattr(item_unit, field, value)

        if item_unit.is_active:
            validate_unit_definition(db, item_unit.unit_id)

        recalculate_packaging(item, item_units)

        db.commit()
        db.refresh(item_unit)

        return item_unit

    except IntegrityError as exc:
        db.rollback()

        raise ConflictError("Unable to update the packaging unit.") from exc

    except Exception:
        db.rollback()
        raise


def deactivate_item_unit(
    db: Session,
    item_id: UUID,
    item_unit_id: UUID,
) -> CatalogItemUnit:
    return update_item_unit(
        db,
        item_id,
        item_unit_id,
        CatalogItemUnitUpdate(is_active=False),
    )


def activate_item_unit(
    db: Session,
    item_id: UUID,
    item_unit_id: UUID,
) -> CatalogItemUnit:
    return update_item_unit(
        db,
        item_id,
        item_unit_id,
        CatalogItemUnitUpdate(is_active=True),
    )
