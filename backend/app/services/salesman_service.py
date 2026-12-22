from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.salesman import Salesman
from app.schemas.salesman import SalesmanCreate, SalesmanUpdate


def list_salesmen(
    db: Session,
    *,
    search: str | None = None,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[Salesman]:
    stmt = select(Salesman)
    if not include_inactive:
        stmt = stmt.where(Salesman.is_active.is_(True))
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                Salesman.code.icontains(term, autoescape=True),
                Salesman.name.icontains(term, autoescape=True),
                Salesman.phone.icontains(term, autoescape=True),
            )
        )
    stmt = stmt.order_by(Salesman.code).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def get_salesman(db: Session, record_id: UUID) -> Salesman:
    record = db.get(Salesman, record_id)
    if record is None:
        raise NotFoundError("Salesman not found")
    return record


def create_salesman(db: Session, data: SalesmanCreate) -> Salesman:
    record = Salesman(**data.model_dump())
    db.add(record)
    return _save(db, record)


def update_salesman(db: Session, record_id: UUID, data: SalesmanUpdate) -> Salesman:
    record = get_salesman(db, record_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    return _save(db, record)


def _save(db: Session, record: Salesman) -> Salesman:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Salesman code already exists or data conflicts") from exc
    db.refresh(record)
    return record
