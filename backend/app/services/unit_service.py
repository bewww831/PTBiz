from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.unit import Unit
from app.schemas.unit import UnitCreate, UnitUpdate


def list_units(
    db: Session,
    include_inactive: bool = False,
) -> list[Unit]:
    statement = select(Unit)

    if not include_inactive:
        statement = statement.where(Unit.is_active.is_(True))

    statement = statement.order_by(Unit.code)

    return list(db.scalars(statement).all())


def get_unit(
    db: Session,
    unit_id: UUID,
) -> Unit:
    unit = db.get(Unit, unit_id)

    if unit is None:
        raise NotFoundError("Unit not found.")

    return unit


def create_unit(
    db: Session,
    data: UnitCreate,
) -> Unit:
    unit = Unit(**data.model_dump())

    db.add(unit)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A unit with this code already exists.") from exc

    db.refresh(unit)

    return unit


def update_unit(
    db: Session,
    unit_id: UUID,
    data: UnitUpdate,
) -> Unit:
    unit = get_unit(db, unit_id)

    changes = data.model_dump(exclude_unset=True)

    for field, value in changes.items():
        setattr(unit, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A unit with this code already exists.") from exc

    db.refresh(unit)

    return unit


def deactivate_unit(
    db: Session,
    unit_id: UUID,
) -> Unit:
    return update_unit(
        db,
        unit_id,
        UnitUpdate(is_active=False),
    )


def activate_unit(
    db: Session,
    unit_id: UUID,
) -> Unit:
    return update_unit(
        db,
        unit_id,
        UnitUpdate(is_active=True),
    )
