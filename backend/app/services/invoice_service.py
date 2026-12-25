"""Issue immutable invoices from saved draft orders in one transaction."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.company_identity import get_company_snapshot
from app.core.exceptions import ConflictError, NotFoundError
from app.core.invoice_logo_snapshot import capture_invoice_logo
from app.models.customer import Customer
from app.models.sales import Invoice, InvoiceItem, SalesOrder, SalesOrderItem
from app.models.salesman import Salesman
from app.schemas.sales import (
    InvoiceFullRead,
    InvoiceIssue,
    InvoiceItemRead,
    InvoiceRead,
    TotalsRead,
)
from app.services.document_number_service import next_document_number
from app.services.sales_calculation import PricedLine, calculate_sale

THAILAND_TIME = timezone(timedelta(hours=7))


def list_invoices(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Invoice]:
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    stmt = select(Invoice)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                Invoice.invoice_number.icontains(term, autoescape=True),
                Invoice.customer_snapshot["name"]
                .as_string()
                .icontains(term, autoescape=True),
                Invoice.customer_snapshot["code"]
                .as_string()
                .icontains(term, autoescape=True),
            )
        )
    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    if customer_id is not None:
        stmt = stmt.where(Invoice.customer_id == customer_id)
    if date_from is not None:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    stmt = (
        stmt.order_by(
            Invoice.invoice_date.desc(), Invoice.created_at.desc(), Invoice.id.desc()
        )
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def _full_read(db: Session, invoice: Invoice) -> InvoiceFullRead:
    rows = db.scalars(
        select(InvoiceItem)
        .where(InvoiceItem.invoice_id == invoice.id)
        .order_by(InvoiceItem.line_number)
    ).all()
    return InvoiceFullRead(
        **InvoiceRead.model_validate(invoice).model_dump(),
        items=[InvoiceItemRead.model_validate(item) for item in rows],
    )


def get_invoice(db: Session, invoice_id: UUID) -> InvoiceFullRead:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise NotFoundError("Invoice not found")
    return _full_read(db, invoice)


def _customer_snapshot(customer: Customer) -> dict:
    keys = (
        "code",
        "name",
        "contact_name",
        "phone",
        "email",
        "tax_id",
        "branch_code",
        "billing_address",
        "shipping_address",
        "province",
        "postal_code",
    )
    return {key: getattr(customer, key) for key in keys}


def _salesman_snapshot(salesman: Salesman) -> dict:
    return {
        "code": salesman.code,
        "name": salesman.name,
        "nickname": salesman.nickname,
        "region": salesman.region,
        "commission_rate": str(salesman.commission_rate),
    }


def _line_snapshot(row: SalesOrderItem) -> dict:
    keys = (
        "line_number",
        "catalog_item_id",
        "catalog_item_unit_id",
        "item_type",
        "item_code",
        "item_name",
        "unit_name",
        "packaging_code",
        "base_quantity",
        "quantity",
        "unit_price",
        "line_subtotal",
    )
    return {key: getattr(row, key) for key in keys}


def issue_invoice(db: Session, order_id: UUID, data: InvoiceIssue) -> InvoiceFullRead:
    try:
        # Matches the lock used by draft update/delete operations.
        order = db.scalar(
            select(SalesOrder).where(SalesOrder.id == order_id).with_for_update()
        )
        if order is None:
            raise NotFoundError("Sales order not found")

        existing = db.scalar(select(Invoice).where(Invoice.sales_order_id == order.id))
        if existing is not None:
            if existing.status != "issued":
                raise ConflictError("This order already has a cancelled invoice")
            result = _full_read(db, existing)
            db.commit()
            return result
        if order.status != "draft":
            raise ConflictError("Only draft orders can be issued")

        issue_time = datetime.now(UTC)
        invoice_date = data.invoice_date or issue_time.astimezone(THAILAND_TIME).date()
        if invoice_date < order.order_date:
            raise ValueError("Invoice date cannot be before the order date")
        try:
            due_date = (
                data.due_date
                or order.due_date
                or invoice_date + timedelta(days=order.credit_days)
            )
        except OverflowError as exc:
            raise ValueError("Invalid payment due date") from exc
        if due_date < invoice_date:
            raise ValueError("Choose a due date on or after the invoice date")

        customer = db.get(Customer, order.customer_id)
        if customer is None or not customer.is_active:
            raise ValueError("The order customer must be active")
        salesman = None
        if order.salesman_id is not None:
            salesman = db.get(Salesman, order.salesman_id)
            if salesman is None or not salesman.is_active:
                raise ValueError("The selected salesman must be active")
        company = capture_invoice_logo(get_company_snapshot())
        rows = list(
            db.scalars(
                select(SalesOrderItem)
                .where(SalesOrderItem.sales_order_id == order.id)
                .order_by(SalesOrderItem.line_number)
            ).all()
        )

        # Use the saved selling prices and quantities, not current catalogue prices.
        totals = calculate_sale(
            [PricedLine(row.quantity, row.unit_price) for row in rows],
            discount_type=order.discount_type,
            discount_value=order.discount_value,
            vat_enabled=order.vat_enabled,
            vat_rate=order.vat_rate,
        )
        expected = TotalsRead.model_validate(order, from_attributes=True)
        if any(
            getattr(totals, key) != value
            for key, value in expected.model_dump().items()
        ):
            raise ConflictError("Draft totals changed; reopen and save the draft")
        if any(
            row.line_subtotal != line.line_subtotal
            for row, line in zip(rows, totals.lines, strict=True)
        ):
            raise ConflictError("Draft line totals changed; reopen and save the draft")

        invoice = Invoice(
            invoice_number=next_document_number(db, "INV", invoice_date),
            sales_order_id=order.id,
            customer_id=customer.id,
            salesman_id=salesman.id if salesman is not None else None,
            customer_snapshot=_customer_snapshot(customer),
            salesman_snapshot=_salesman_snapshot(salesman) if salesman else None,
            company_snapshot=company,
            commission_rate=salesman.commission_rate if salesman else Decimal("0"),
            invoice_date=invoice_date,
            due_date=due_date,
            credit_days=(due_date - invoice_date).days,
            status="issued",
            notes=order.notes,
            issued_at=issue_time,
            **expected.model_dump(),
        )
        db.add(invoice)
        db.flush()
        for row, calculated in zip(rows, totals.lines, strict=True):
            db.add(
                InvoiceItem(
                    invoice_id=invoice.id,
                    sales_order_item_id=row.id,
                    **_line_snapshot(row),
                    allocated_discount=calculated.allocated_discount,
                    allocated_tax=calculated.allocated_tax,
                    line_total=calculated.line_total,
                )
            )
        order.status = "issued"
        db.flush()
        result = _full_read(db, invoice)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Invoice issuance conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise
