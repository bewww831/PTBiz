"""Issue and cancel return documents against immutable invoice lines."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from json import dumps
from secrets import compare_digest
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.sales import Invoice, InvoiceItem
from app.models.sales_return import SalesReturn, SalesReturnItem
from app.schemas.sales_return import (
    ReturnAvailability,
    ReturnAvailabilityItem,
    ReturnPreview,
    ReturnPreviewItem,
    ReturnPreviewRequest,
    SalesReturnCancel,
    SalesReturnCreate,
    SalesReturnFullRead,
    SalesReturnItemRead,
    SalesReturnRead,
)
from app.services.document_number_service import next_document_number
from app.services.receivable_calculation import validate_additional_return
from app.services.receivable_service import get_invoice_balance
from app.services.return_calculation import ReturnLineInput, calculate_return

ZERO = Decimal("0.00")
THAILAND_TIME = timezone(timedelta(hours=7))


@dataclass(frozen=True)
class Credits:
    quantity: int = 0
    subtotal: Decimal = ZERO
    discount: Decimal = ZERO
    tax: Decimal = ZERO

    @property
    def total(self) -> Decimal:
        return self.subtotal - self.discount + self.tax


def _invoice(db: Session, invoice_id: UUID) -> Invoice:
    # All mutations for one invoice acquire this same lock first. PostgreSQL's
    # default READ COMMITTED isolation then sees the latest committed returns.
    invoice = db.scalar(
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if invoice is None:
        raise NotFoundError("Invoice not found")
    return invoice


def _source(line: InvoiceItem) -> dict:
    return {
        "invoice_item_id": line.id,
        "original_line_number": line.line_number,
        "item_type": line.item_type,
        "item_code": line.item_code,
        "item_name": line.item_name,
        "unit_name": line.unit_name,
        "packaging_code": line.packaging_code,
        "base_quantity": line.base_quantity,
        "original_quantity": line.quantity,
        "unit_price": line.unit_price,
    }


def _customer_name(invoice: Invoice) -> str:
    return str(invoice.customer_snapshot.get("name") or "")


def _state(
    db: Session, invoice: Invoice
) -> tuple[dict[UUID, InvoiceItem], dict[UUID, Credits], Decimal]:
    lines = list(
        db.scalars(
            select(InvoiceItem)
            .where(InvoiceItem.invoice_id == invoice.id)
            .order_by(InvoiceItem.line_number)
        ).all()
    )
    sources = {line.id: line for line in lines}
    if not sources:
        raise ConflictError("Invoice has no items")

    rows = db.execute(
        select(
            SalesReturnItem.invoice_item_id,
            func.sum(SalesReturnItem.quantity),
            func.sum(SalesReturnItem.line_subtotal),
            func.sum(SalesReturnItem.allocated_discount),
            func.sum(SalesReturnItem.allocated_tax),
        )
        .join(SalesReturn, SalesReturn.id == SalesReturnItem.sales_return_id)
        .where(SalesReturn.invoice_id == invoice.id, SalesReturn.status == "issued")
        .group_by(SalesReturnItem.invoice_item_id)
    ).all()
    credits = {
        item_id: Credits(int(qty), subtotal, discount, tax)
        for item_id, qty, subtotal, discount, tax in rows
    }

    if set(credits) - set(sources):
        raise ConflictError("Return history contains unrelated invoice items")
    if any(
        sum((getattr(line, field) for line in lines), ZERO)
        != getattr(invoice, invoice_field)
        for field, invoice_field in (
            ("line_subtotal", "subtotal"),
            ("allocated_discount", "discount_amount"),
            ("allocated_tax", "tax_amount"),
            ("line_total", "total_amount"),
        )
    ):
        raise ConflictError("Original invoice amounts do not reconcile")

    for line_id, old in credits.items():
        source = sources[line_id]
        net = source.line_subtotal - source.allocated_discount
        old_net = old.subtotal - old.discount
        if (
            not 0 < old.quantity <= source.quantity
            or not ZERO <= old_net <= net
            or not ZERO <= old.discount <= source.allocated_discount
            or not ZERO <= old.tax <= source.allocated_tax
        ):
            raise ConflictError("Return history exceeds original invoice amounts")
        if old.quantity == source.quantity and (
            old.subtotal != source.line_subtotal
            or old.discount != source.allocated_discount
            or old.tax != source.allocated_tax
        ):
            raise ConflictError("Fully returned item amounts do not reconcile")

    total_credit = sum((credit.total for credit in credits.values()), ZERO)
    header_amounts = db.execute(
        select(
            func.sum(SalesReturn.subtotal),
            func.sum(SalesReturn.discount_amount),
            func.sum(SalesReturn.tax_amount),
            func.sum(SalesReturn.total_amount),
        ).where(SalesReturn.invoice_id == invoice.id, SalesReturn.status == "issued")
    ).one()
    expected_amounts = (
        sum((credit.subtotal for credit in credits.values()), ZERO),
        sum((credit.discount for credit in credits.values()), ZERO),
        sum((credit.tax for credit in credits.values()), ZERO),
        total_credit,
    )
    if tuple(value if value is not None else ZERO for value in header_amounts) != (
        expected_amounts
    ):
        raise ConflictError("Return document amounts do not reconcile")
    if not ZERO <= total_credit <= invoice.total_amount:
        raise ConflictError("Return credits exceed the invoice total")

    return sources, credits, total_credit


def get_availability(db: Session, invoice_id: UUID) -> ReturnAvailability:
    invoice = _invoice(db, invoice_id)
    sources, credits, total_credit = _state(db, invoice)
    items = []
    for line in sources.values():
        old = credits.get(line.id, Credits())
        items.append(
            ReturnAvailabilityItem(
                **_source(line),
                returned_quantity=old.quantity,
                remaining_quantity=line.quantity - old.quantity,
                original_line_subtotal=line.line_subtotal,
                original_allocated_discount=line.allocated_discount,
                original_allocated_tax=line.allocated_tax,
                original_line_total=line.line_total,
            )
        )
    return ReturnAvailability(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        customer_id=invoice.customer_id,
        customer_name=_customer_name(invoice),
        invoice_status=invoice.status,
        original_total_amount=invoice.total_amount,
        total_returned_amount=total_credit,
        adjusted_invoice_amount=invoice.total_amount - total_credit,
        items=items,
    )


def _preview(
    db: Session, invoice: Invoice, data: ReturnPreviewRequest
) -> ReturnPreview:
    if invoice.status != "issued":
        raise ConflictError("Only issued invoices can be returned")
    today = datetime.now(THAILAND_TIME).date()
    if not invoice.invoice_date <= data.return_date <= today:
        raise ValueError("Return date must be between invoice date and today")

    sources, credits, total_credit = _state(db, invoice)
    inputs = []
    for requested in data.items:
        source = sources.get(requested.invoice_item_id)
        if source is None:
            raise ValueError("Selected item does not belong to this invoice")
        old = credits.get(source.id, Credits())
        inputs.append(
            ReturnLineInput(
                invoice_item_id=source.id,
                original_quantity=source.quantity,
                original_subtotal=source.line_subtotal,
                original_discount=source.allocated_discount,
                original_tax=source.allocated_tax,
                quantity=requested.quantity,
                returned_quantity=old.quantity,
                returned_subtotal=old.subtotal,
                returned_discount=old.discount,
                returned_tax=old.tax,
            )
        )
    calculated = calculate_return(inputs)
    # _invoice acquired the same invoice row lock used by payment creation.
    # Recheck during confirmation as well as preview to prevent an overcredit.
    balance = get_invoice_balance(db, invoice.id)
    try:
        validate_additional_return(balance, calculated.total_amount)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    items = []
    for index, line in enumerate(calculated.lines, start=1):
        values = asdict(line)
        values.pop("invoice_item_id")
        items.append(
            ReturnPreviewItem(
                **_source(sources[line.invoice_item_id]),
                line_number=index,
                **values,
            )
        )
    remaining = invoice.total_amount - total_credit - calculated.total_amount
    if remaining < ZERO:
        raise ConflictError("Return exceeds the adjusted invoice value")
    result = ReturnPreview(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        customer_id=invoice.customer_id,
        customer_name=_customer_name(invoice),
        return_date=data.return_date,
        reason=data.reason,
        notes=data.notes,
        subtotal=calculated.subtotal,
        discount_amount=calculated.discount_amount,
        tax_amount=calculated.tax_amount,
        total_amount=calculated.total_amount,
        adjusted_invoice_amount_after=remaining,
        preview_token="0" * 64,
        items=items,
    )
    serialized = dumps(
        result.model_dump(mode="json", exclude={"preview_token"}),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return result.model_copy(
        update={"preview_token": sha256(serialized.encode("utf-8")).hexdigest()}
    )


def preview_return(db: Session, data: ReturnPreviewRequest) -> ReturnPreview:
    return _preview(db, _invoice(db, data.invoice_id), data)


def _read_header(record: SalesReturn, invoice: Invoice) -> SalesReturnRead:
    fields = {
        key: getattr(record, key)
        for key in (
            "id",
            "created_at",
            "updated_at",
            "return_number",
            "request_id",
            "invoice_id",
            "return_date",
            "reason",
            "notes",
            "status",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "total_amount",
            "issued_at",
            "cancelled_at",
            "cancellation_reason",
        )
    }
    return SalesReturnRead(
        **fields,
        invoice_number=invoice.invoice_number,
        customer_id=invoice.customer_id,
        customer_code=invoice.customer_snapshot.get("code"),
        customer_name=_customer_name(invoice),
    )


def _full_read(
    db: Session, record: SalesReturn, invoice: Invoice
) -> SalesReturnFullRead:
    rows = db.execute(
        select(SalesReturnItem, InvoiceItem)
        .join(InvoiceItem, InvoiceItem.id == SalesReturnItem.invoice_item_id)
        .where(SalesReturnItem.sales_return_id == record.id)
        .order_by(SalesReturnItem.line_number)
    ).all()
    items = []
    for item, source in rows:
        if source.invoice_id != record.invoice_id:
            raise ConflictError("Return contains unrelated invoice items")
        fields = {
            key: getattr(item, key)
            for key in (
                "id",
                "created_at",
                "updated_at",
                "sales_return_id",
                "line_number",
                "quantity",
                "line_subtotal",
                "allocated_discount",
                "allocated_tax",
                "line_total",
            )
        }
        items.append(SalesReturnItemRead(**_source(source), **fields))
    return SalesReturnFullRead(
        **_read_header(record, invoice).model_dump(), items=items
    )


def list_returns(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    invoice_id: UUID | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[SalesReturnRead]:
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    stmt = select(SalesReturn, Invoice).join(
        Invoice, Invoice.id == SalesReturn.invoice_id
    )
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                SalesReturn.return_number.icontains(term, autoescape=True),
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
        stmt = stmt.where(SalesReturn.status == status)
    if invoice_id is not None:
        stmt = stmt.where(SalesReturn.invoice_id == invoice_id)
    if customer_id is not None:
        stmt = stmt.where(Invoice.customer_id == customer_id)
    if date_from is not None:
        stmt = stmt.where(SalesReturn.return_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(SalesReturn.return_date <= date_to)
    stmt = (
        stmt.order_by(
            SalesReturn.return_date.desc(),
            SalesReturn.created_at.desc(),
            SalesReturn.id.desc(),
        )
        .offset(skip)
        .limit(limit)
    )
    return [_read_header(record, invoice) for record, invoice in db.execute(stmt)]


def get_return(db: Session, return_id: UUID) -> SalesReturnFullRead:
    row = db.execute(
        select(SalesReturn, Invoice)
        .join(Invoice, Invoice.id == SalesReturn.invoice_id)
        .where(SalesReturn.id == return_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Return not found")
    return _full_read(db, row[0], row[1])


def _request_record(db: Session, request_id: UUID) -> SalesReturn | None:
    return db.scalar(select(SalesReturn).where(SalesReturn.request_id == request_id))


def _replay(
    db: Session, record: SalesReturn, data: SalesReturnCreate
) -> SalesReturnFullRead:
    # A reused UUID must represent exactly the same document content.
    if (
        record.invoice_id != data.invoice_id
        or record.return_date != data.return_date
        or record.reason != data.reason
        or record.notes != data.notes
    ):
        raise ConflictError("Request ID already belongs to a different return")
    result = get_return(db, record.id)
    if [(i.invoice_item_id, i.quantity) for i in result.items] != [
        (i.invoice_item_id, i.quantity) for i in data.items
    ]:
        raise ConflictError("Request ID already belongs to a different return")
    return result


def create_return(db: Session, data: SalesReturnCreate) -> SalesReturnFullRead:
    try:
        invoice = _invoice(db, data.invoice_id)
        existing = _request_record(db, data.request_id)
        if existing is not None:
            result = _replay(db, existing, data)
            db.commit()
            return result

        preview = _preview(db, invoice, data)
        if data.preview_token is not None and not compare_digest(
            data.preview_token, preview.preview_token
        ):
            raise ConflictError("Return values changed; preview the return again")

        record = SalesReturn(
            return_number=next_document_number(db, "RET", data.return_date),
            request_id=data.request_id,
            invoice_id=invoice.id,
            return_date=data.return_date,
            reason=data.reason,
            notes=data.notes,
            status="issued",
            subtotal=preview.subtotal,
            discount_amount=preview.discount_amount,
            tax_amount=preview.tax_amount,
            total_amount=preview.total_amount,
            issued_at=datetime.now(UTC),
        )
        db.add(record)
        db.flush()
        for item in preview.items:
            db.add(
                SalesReturnItem(
                    sales_return_id=record.id,
                    invoice_item_id=item.invoice_item_id,
                    line_number=item.line_number,
                    quantity=item.quantity,
                    line_subtotal=item.line_subtotal,
                    allocated_discount=item.allocated_discount,
                    allocated_tax=item.allocated_tax,
                    line_total=item.line_total,
                )
            )
        db.flush()
        result = _full_read(db, record, invoice)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        # Handles request-ID collisions across concurrent invoice transactions.
        try:
            existing = _request_record(db, data.request_id)
            if existing is not None:
                result = _replay(db, existing, data)
                db.rollback()
                return result
        finally:
            db.rollback()
        raise ConflictError("Return creation conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise


def cancel_return(
    db: Session, return_id: UUID, data: SalesReturnCancel
) -> SalesReturnFullRead:
    try:
        invoice_id = db.scalar(
            select(SalesReturn.invoice_id).where(SalesReturn.id == return_id)
        )
        if invoice_id is None:
            raise NotFoundError("Return not found")
        invoice = _invoice(db, invoice_id)
        record = db.scalar(
            select(SalesReturn)
            .where(SalesReturn.id == return_id)
            .execution_options(populate_existing=True)
        )
        if record is None:
            raise NotFoundError("Return not found")
        if record.status == "cancelled":
            if record.cancellation_reason != data.reason:
                raise ConflictError("Return already cancelled")
            result = _full_read(db, record, invoice)
            db.commit()
            return result
        if invoice.status != "issued" or record.status != "issued":
            raise ConflictError(
                "Only issued returns of issued invoices can be cancelled"
            )
        # Future payment and billing phases must block cancellation where a
        # settlement or confirmed billing statement depends on this credit.
        record.status = "cancelled"
        record.cancelled_at = datetime.now(UTC)
        record.cancellation_reason = data.reason
        db.flush()
        _state(db, invoice)
        result = _full_read(db, record, invoice)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
