from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryUpdate


def list_categories(
    db: Session,
    include_inactive: bool = False,
) -> list[Category]:
    statement = select(Category)

    if not include_inactive:
        statement = statement.where(Category.is_active.is_(True))

    statement = statement.order_by(Category.name)

    return list(db.scalars(statement).all())


def get_category(
    db: Session,
    category_id: UUID,
) -> Category:
    category = db.get(Category, category_id)

    if category is None:
        raise NotFoundError("Category not found.")

    return category


def create_category(
    db: Session,
    data: CategoryCreate,
) -> Category:
    category = Category(**data.model_dump())

    db.add(category)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A category with this name already exists.") from exc

    db.refresh(category)

    return category


def update_category(
    db: Session,
    category_id: UUID,
    data: CategoryUpdate,
) -> Category:
    category = get_category(db, category_id)

    changes = data.model_dump(exclude_unset=True)

    for field, value in changes.items():
        setattr(category, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A category with this name already exists.") from exc

    db.refresh(category)

    return category


def deactivate_category(
    db: Session,
    category_id: UUID,
) -> Category:
    return update_category(
        db,
        category_id,
        CategoryUpdate(is_active=False),
    )


def activate_category(
    db: Session,
    category_id: UUID,
) -> Category:
    return update_category(
        db,
        category_id,
        CategoryUpdate(is_active=True),
    )
