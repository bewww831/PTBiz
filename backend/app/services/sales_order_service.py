"""Draft order workflows. No invoice or receivable is created here."""

from datetime import date, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog_item import CatalogItem
from app.models.catalog_item_unit import CatalogItemUnit
from app.models.customer import Customer
from app.models.sales import SalesOrder, SalesOrderItem
from app.models.salesman import Salesman
from app.models.unit import Unit
from app.schemas.sales import (
    SalesOrderCreate,
    SalesOrderFullRead,
    SalesOrderItemCreate,
    SalesOrderItemRead,
    SalesOrderRead,
    TotalsRead,
)
from app.schemas.sales_order_preview import SalesOrderPreview, SalesOrderPreviewItem
from app.services.sales_calculation import PricedLine, calculate_sale


def _resolve_line(db: Session, data: SalesOrderItemCreate, number: int) -> dict:
    """Resolve the selling unit and snapshot fields from trusted catalogue data."""
    if data.catalog_item_id is None:
        if data.item_name is None or data.unit_name is None or data.unit_price is None:
            raise ValueError(f"Line {number}: manual service details required")
        return {
            "line_number": number,
            "catalog_item_id": None,
            "catalog_item_unit_id": None,
            "item_type": "service",
            "item_code": None,
            "item_name": data.item_name,
            "unit_name": data.unit_name,
            "packaging_code": None,
            "base_quantity": 1,
            "quantity": data.quantity,
            "unit_price": data.unit_price,
        }

    item = db.get(CatalogItem, data.catalog_item_id)
    if item is None or not item.is_active:
        raise ValueError(f"Line {number}: select an active catalogue item")
    package = db.get(CatalogItemUnit, data.catalog_item_unit_id)
    if (
        package is None
        or package.catalog_item_id != item.id
        or not package.is_active
        or not package.is_sellable
    ):
        raise ValueError(f"Line {number}: select a sellable unit for this item")
    unit = db.get(Unit, package.unit_id)
    if unit is None or not unit.is_active:
        raise ValueError(f"Line {number}: unit definition is inactive or missing")
    price = data.unit_price if data.unit_price is not None else package.selling_price
    if price is None:
        raise ValueError(f"Line {number}: a negotiated price is required")
    item_type = getattr(item.item_type, "value", item.item_type)
    return {
        "line_number": number,
        "catalog_item_id": item.id,
        "catalog_item_unit_id": package.id,
        "item_type": item_type,
        "item_code": item.code,
        "item_name": item.name,
        "unit_name": unit.name_th,
        "packaging_code": package.packaging_code,
        "base_quantity": package.base_quantity,
        "quantity": data.quantity,
        "unit_price": price,
    }


def preview_order(db: Session, data: SalesOrderCreate) -> SalesOrderPreview:
    customer = db.get(Customer, data.customer_id)
    if customer is None or not customer.is_active:
        raise ValueError("Select an active customer")
    if data.salesman_id is not None:
        salesman = db.get(Salesman, data.salesman_id)
        if salesman is None or not salesman.is_active:
            raise ValueError("Select an active salesman or a direct company sale")

    credit_days = customer.credit_days if data.credit_days is None else data.credit_days
    if data.due_date is not None:
        due_date = data.due_date
        credit_days = (due_date - data.order_date).days
    else:
        try:
            due_date = data.order_date + timedelta(days=credit_days)
        except OverflowError as exc:
            raise ValueError("Credit days result in an invalid due date") from exc

    resolved = [
        _resolve_line(db, item, number)
        for number, item in enumerate(data.items, start=1)
    ]
    totals = calculate_sale(
        [PricedLine(x["quantity"], x["unit_price"]) for x in resolved],
        discount_type=data.discount_type,
        discount_value=data.discount_value,
        vat_enabled=data.vat_enabled,
        vat_rate=data.vat_rate,
    )

    items = [
        SalesOrderPreviewItem(
            **fields,
            line_subtotal=amount.line_subtotal,
            allocated_discount=amount.allocated_discount,
            allocated_tax=amount.allocated_tax,
            line_total=amount.line_total,
        )
        for fields, amount in zip(resolved, totals.lines, strict=True)
    ]
    return SalesOrderPreview(
        customer_id=data.customer_id,
        salesman_id=data.salesman_id,
        order_date=data.order_date,
        due_date=due_date,
        credit_days=credit_days,
        notes=data.notes,
        subtotal=totals.subtotal,
        discount_type=totals.discount_type,
        discount_value=totals.discount_value,
        discount_amount=totals.discount_amount,
        vat_enabled=totals.vat_enabled,
        vat_rate=totals.vat_rate,
        tax_amount=totals.tax_amount,
        total_amount=totals.total_amount,
        items=items,
    )


def list_orders(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[SalesOrder]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    stmt = select(SalesOrder)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.join(Customer, Customer.id == SalesOrder.customer_id).where(
            or_(
                SalesOrder.order_number.icontains(term, autoescape=True),
                Customer.name.icontains(term, autoescape=True),
                Customer.code.icontains(term, autoescape=True),
            )
        )
    if status is not None:
        stmt = stmt.where(SalesOrder.status == status)
    if customer_id is not None:
        stmt = stmt.where(SalesOrder.customer_id == customer_id)
    if date_from is not None:
        stmt = stmt.where(SalesOrder.order_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(SalesOrder.order_date <= date_to)
    stmt = (
        stmt.order_by(
            SalesOrder.order_date.desc(),
            SalesOrder.created_at.desc(),
            SalesOrder.id.desc(),
        )
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def _get_order_row(db: Session, order_id: UUID, *, lock: bool = False) -> SalesOrder:
    stmt = select(SalesOrder).where(SalesOrder.id == order_id)
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise NotFoundError("Sales order not found")
    return order


def _full_read(db: Session, order: SalesOrder) -> SalesOrderFullRead:
    rows = db.scalars(
        select(SalesOrderItem)
        .where(SalesOrderItem.sales_order_id == order.id)
        .order_by(SalesOrderItem.line_number)
    ).all()
    return SalesOrderFullRead(
        **SalesOrderRead.model_validate(order).model_dump(),
        items=[SalesOrderItemRead.model_validate(row) for row in rows],
    )


def get_order(db: Session, order_id: UUID) -> SalesOrderFullRead:
    return _full_read(db, _get_order_row(db, order_id))


def _header_fields(preview: SalesOrderPreview) -> dict:
    return {
        "customer_id": preview.customer_id,
        "salesman_id": preview.salesman_id,
        "order_date": preview.order_date,
        "due_date": preview.due_date,
        "credit_days": preview.credit_days,
        "notes": preview.notes,
        **TotalsRead.model_validate(preview.model_dump()).model_dump(),
    }


def _insert_lines(db: Session, order: SalesOrder, preview: SalesOrderPreview):
    for item in preview.items:
        values = item.model_dump(
            exclude={"allocated_discount", "allocated_tax", "line_total"}
        )
        db.add(SalesOrderItem(sales_order_id=order.id, **values))


def create_order(db: Session, data: SalesOrderCreate) -> SalesOrderFullRead:
    try:
        preview = preview_order(db, data)
        # Temporary draft reference, distinct from the future invoice number.
        number = f"ORD-{data.order_date:%Y%m%d}-{uuid4().hex[:12].upper()}"
        order = SalesOrder(
            order_number=number, status="draft", **_header_fields(preview)
        )
        db.add(order)
        db.flush()
        _insert_lines(db, order, preview)
        db.flush()
        result = _full_read(db, order)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Sales order conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise


def _require_draft(order: SalesOrder):
    if order.status != "draft":
        raise ConflictError("An issued sales order cannot be edited or deleted")


def update_order(
    db: Session, order_id: UUID, data: SalesOrderCreate
) -> SalesOrderFullRead:
    try:
        # Invoice issuance must acquire this same row lock in the next phase.
        order = _get_order_row(db, order_id, lock=True)
        _require_draft(order)
        preview = preview_order(db, data)
        for key, value in _header_fields(preview).items():
            setattr(order, key, value)
        db.execute(
            delete(SalesOrderItem).where(SalesOrderItem.sales_order_id == order.id)
        )
        _insert_lines(db, order, preview)
        db.flush()
        result = _full_read(db, order)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Sales order conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise


def delete_order(db: Session, order_id: UUID) -> None:
    try:
        order = _get_order_row(db, order_id, lock=True)
        _require_draft(order)
        db.execute(
            delete(SalesOrderItem).where(SalesOrderItem.sales_order_id == order.id)
        )
        db.delete(order)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Sales order is referenced by another record") from exc
    except Exception:
        db.rollback()
        raise
