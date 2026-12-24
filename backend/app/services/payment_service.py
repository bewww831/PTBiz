"""Preview, issue and cancel confirmed customer payments transactionally."""

from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from hashlib import sha256
from json import dumps
from secrets import compare_digest
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.company_identity import get_company_snapshot
from app.core.exceptions import ConflictError, NotFoundError
from app.models.customer import Customer
from app.models.payment import Payment, PaymentAllocation
from app.models.sales import Invoice
from app.schemas.payment import (
    PaymentAllocationRead,
    PaymentCancel,
    PaymentCreate,
    PaymentFullRead,
    PaymentPreview,
    PaymentPreviewAllocation,
    PaymentPreviewRequest,
    PaymentRead,
)
from app.services.document_number_service import next_document_number
from app.services.receivable_calculation import (
    ReceivableBalance,
    calculate_allocation_remaining,
)
from app.services.receivable_service import get_receivables_by_ids

CUSTOMER_FIELDS = (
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


def _lock_customer(db: Session, customer_id: UUID) -> Customer:
    # Serialize receipts with the same customer/reference, even when their
    # invoice sets differ. Other payment operations use invoice locks only.
    customer = db.scalar(
        select(Customer)
        .where(Customer.id == customer_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if customer is None:
        raise NotFoundError("Customer not found")
    return customer


def _lock_invoices(db: Session, ids: list[UUID]) -> dict[UUID, Invoice]:
    # Same row locks as sales returns, and deterministic ordering when a
    # receipt covers many invoices. PostgreSQL READ COMMITTED is required.
    rows = db.scalars(
        select(Invoice)
        .where(Invoice.id.in_(ids))
        .order_by(Invoice.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    found = {row.id: row for row in rows}
    if set(found) != set(ids):
        raise NotFoundError("One or more invoices were not found")
    return found


def _preview(
    db: Session,
    data: PaymentPreviewRequest,
    customer: Customer,
    invoices: dict[UUID, Invoice],
) -> PaymentPreview:
    allocations = []
    positions = get_receivables_by_ids(db, list(invoices))
    for requested in data.allocations:
        invoice = invoices[requested.invoice_id]
        if invoice.customer_id != customer.id:
            raise ValueError("All invoices must belong to the selected customer")
        if invoice.status != "issued":
            raise ConflictError("Only issued invoices may receive payments")
        if data.payment_date < invoice.invoice_date:
            raise ValueError("Payment date cannot be before the invoice date")
        position = positions[invoice.id]
        # ReceivableRead supplies the balance fields needed by the pure engine.
        balance = ReceivableBalance(
            **position.model_dump(
                include={
                    "invoice_status",
                    "original_total_amount",
                    "total_returned_amount",
                    "adjusted_invoice_amount",
                    "total_paid_amount",
                    "outstanding_amount",
                    "payment_status",
                    "is_overdue",
                }
            )
        )
        try:
            remaining = calculate_allocation_remaining(balance, requested.amount)
        except ValueError as exc:
            raise ConflictError(str(exc)) from exc
        allocations.append(
            PaymentPreviewAllocation(
                invoice_id=invoice.id,
                invoice_number=invoice.invoice_number,
                invoice_date=invoice.invoice_date,
                due_date=invoice.due_date,
                original_total_amount=position.original_total_amount,
                total_returned_amount=position.total_returned_amount,
                adjusted_invoice_amount=position.adjusted_invoice_amount,
                total_paid_amount=position.total_paid_amount,
                outstanding_before=position.outstanding_amount,
                amount=requested.amount,
                outstanding_after=remaining,
            )
        )
    result = PaymentPreview(
        customer_id=customer.id,
        customer_code=customer.code,
        customer_name=customer.name,
        payment_date=data.payment_date,
        payment_method=data.payment_method,
        reference=data.reference,
        notes=data.notes,
        total_amount=data.total_amount,
        allocations=allocations,
        preview_token="0" * 64,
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


def preview_payment(db: Session, data: PaymentPreviewRequest) -> PaymentPreview:
    customer = _lock_customer(db, data.customer_id)
    invoices = _lock_invoices(db, [a.invoice_id for a in data.allocations])
    return _preview(db, data, customer, invoices)


def _full_read(db: Session, record: Payment) -> PaymentFullRead:
    rows = db.execute(
        select(PaymentAllocation, Invoice)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.payment_id == record.id)
        .order_by(Invoice.invoice_date, Invoice.invoice_number, Invoice.id)
    ).all()
    allocations = []
    for allocation, invoice in rows:
        if invoice.customer_id != record.customer_id:
            raise ConflictError("Payment contains an unrelated customer invoice")
        allocations.append(
            PaymentAllocationRead(
                id=allocation.id,
                created_at=allocation.created_at,
                updated_at=allocation.updated_at,
                payment_id=record.id,
                invoice_id=invoice.id,
                invoice_number=invoice.invoice_number,
                invoice_date=invoice.invoice_date,
                amount=allocation.amount,
            )
        )
    with localcontext() as ctx:
        ctx.prec = 50
        total = sum((a.amount for a in allocations), Decimal("0"))
    if not allocations or total != record.total_amount:
        raise ConflictError("Payment allocations do not reconcile")
    return PaymentFullRead(
        **PaymentRead.model_validate(record).model_dump(),
        allocations=allocations,
    )


def get_payment(db: Session, payment_id: UUID) -> PaymentFullRead:
    record = db.get(Payment, payment_id, populate_existing=True)
    if record is None:
        raise NotFoundError("Payment not found")
    return _full_read(db, record)


def list_payments(
    db: Session,
    *,
    customer_id: UUID | None = None,
    invoice_id: UUID | None = None,
    search: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[PaymentRead]:
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    stmt = select(Payment)
    if customer_id is not None:
        stmt = stmt.where(Payment.customer_id == customer_id)
    if invoice_id is not None:
        stmt = stmt.where(
            Payment.id.in_(
                select(PaymentAllocation.payment_id).where(
                    PaymentAllocation.invoice_id == invoice_id
                )
            )
        )
    if status is not None:
        stmt = stmt.where(Payment.status == status)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                Payment.payment_number.icontains(term, autoescape=True),
                Payment.reference.icontains(term, autoescape=True),
                Payment.customer_snapshot["name"]
                .as_string()
                .icontains(term, autoescape=True),
                Payment.customer_snapshot["code"]
                .as_string()
                .icontains(term, autoescape=True),
            )
        )
    if date_from:
        stmt = stmt.where(Payment.payment_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.payment_date <= date_to)
    stmt = (
        stmt.order_by(
            Payment.payment_date.desc(), Payment.created_at.desc(), Payment.id.desc()
        )
        .offset(skip)
        .limit(limit)
    )
    return [PaymentRead.model_validate(row) for row in db.scalars(stmt)]


def _request_record(db: Session, request_id: UUID) -> Payment | None:
    return db.scalar(
        select(Payment)
        .where(Payment.request_id == request_id)
        .execution_options(populate_existing=True)
    )


def _replay(db: Session, record: Payment, data: PaymentCreate) -> PaymentFullRead:
    for key in (
        "customer_id",
        "payment_date",
        "payment_method",
        "reference",
        "notes",
        "total_amount",
    ):
        if getattr(record, key) != getattr(data, key):
            raise ConflictError("Request ID already belongs to a different payment")
    result = _full_read(db, record)
    if {a.invoice_id: a.amount for a in result.allocations} != {
        a.invoice_id: a.amount for a in data.allocations
    }:
        raise ConflictError("Request ID already belongs to a different payment")
    return result


def create_payment(db: Session, data: PaymentCreate) -> PaymentFullRead:
    try:
        customer = _lock_customer(db, data.customer_id)
        invoices = _lock_invoices(db, [a.invoice_id for a in data.allocations])
        existing = _request_record(db, data.request_id)
        if existing is not None:
            result = _replay(db, existing, data)
            db.commit()
            return result

        # A nonempty transfer/cheque reference is an additional duplicate
        # safeguard, scoped to customer and method. Blank references cannot
        # establish that two independently created payments are duplicates.
        if data.reference and data.payment_method in ("bank_transfer", "cheque"):
            duplicate = db.scalar(
                select(Payment.id)
                .where(
                    Payment.customer_id == customer.id,
                    Payment.payment_method == data.payment_method,
                    Payment.reference == data.reference,
                    Payment.status == "issued",
                )
                .limit(1)
            )
            if duplicate is not None:
                raise ConflictError("An active payment already uses this reference")
        preview = _preview(db, data, customer, invoices)
        if not compare_digest(data.preview_token, preview.preview_token):
            raise ConflictError("Invoice balances changed; preview the payment again")
        record = Payment(
            payment_number=next_document_number(db, "PAY", data.payment_date),
            request_id=data.request_id,
            customer_id=customer.id,
            customer_snapshot={
                key: getattr(customer, key, None) for key in CUSTOMER_FIELDS
            },
            company_snapshot=get_company_snapshot(),
            payment_date=data.payment_date,
            payment_method=data.payment_method,
            reference=data.reference,
            notes=data.notes,
            total_amount=preview.total_amount,
            status="issued",
            issued_at=datetime.now(UTC),
        )
        db.add(record)
        db.flush()
        for allocation in preview.allocations:
            db.add(
                PaymentAllocation(
                    payment_id=record.id,
                    invoice_id=allocation.invoice_id,
                    amount=allocation.amount,
                )
            )
        db.flush()
        result = _full_read(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        try:
            existing = _request_record(db, data.request_id)
            if existing is not None:
                return _replay(db, existing, data)
        finally:
            db.rollback()
        raise ConflictError("Payment creation conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise


def cancel_payment(
    db: Session, payment_id: UUID, data: PaymentCancel
) -> PaymentFullRead:
    try:
        ids = list(
            db.scalars(
                select(PaymentAllocation.invoice_id).where(
                    PaymentAllocation.payment_id == payment_id
                )
            )
        )
        if not ids:
            # Distinguish corruption from an unknown payment.
            if db.get(Payment, payment_id) is None:
                raise NotFoundError("Payment not found")
            raise ConflictError("Payment has no allocations")
        _lock_invoices(db, ids)
        record = db.scalar(
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if record is None:
            raise NotFoundError("Payment not found")
        if record.status == "cancelled":
            if record.cancellation_reason != data.reason:
                raise ConflictError("Payment already cancelled")
            result = _full_read(db, record)
            db.commit()
            return result
        # Future billing statement settlement must use the same lock protocol.
        _full_read(db, record)
        record.status = "cancelled"
        record.cancelled_at = datetime.now(UTC)
        record.cancellation_reason = data.reason
        db.flush()
        get_receivables_by_ids(db, ids)
        result = _full_read(db, record)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
