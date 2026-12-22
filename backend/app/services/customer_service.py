from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.customer import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate


def list_customers(
    db: Session,
    *,
    search: str | None = None,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[Customer]:
    stmt = select(Customer)
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                Customer.code.icontains(term, autoescape=True),
                Customer.name.icontains(term, autoescape=True),
                Customer.phone.icontains(term, autoescape=True),
            )
        )
    stmt = stmt.order_by(Customer.code).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def get_customer(db: Session, record_id: UUID) -> Customer:
    record = db.get(Customer, record_id)
    if record is None:
        raise NotFoundError("Customer not found")
    return record


def create_customer(db: Session, data: CustomerCreate) -> Customer:
    record = Customer(**data.model_dump())
    db.add(record)
    return _save(db, record)


def update_customer(db: Session, record_id: UUID, data: CustomerUpdate) -> Customer:
    record = get_customer(db, record_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    return _save(db, record)


def _save(db: Session, record: Customer) -> Customer:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Customer code already exists or data conflicts") from exc
    db.refresh(record)
    return record
