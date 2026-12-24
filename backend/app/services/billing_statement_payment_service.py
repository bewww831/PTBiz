"""Statement cancellation and payment operations using the existing ledger."""

from datetime import UTC, datetime
from decimal import Decimal, localcontext
from uuid import UUID

from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)
from app.models.payment import Payment, PaymentAllocation
from app.schemas.billing_statement import (
    BillingStatementCancel,
    BillingStatementFullRead,
)
from app.schemas.billing_statement_payment import (
    BillingStatementPaymentAllocation,
    BillingStatementPaymentRead,
)
from app.schemas.payment import (
    PaymentCreate,
    PaymentFullRead,
    PaymentPreview,
    PaymentPreviewRequest,
)
from app.services import payment_service
from app.services.billing_statement_payment_rules import (
    validate_reservations,
    validate_statement_payment_scope,
)
from app.services.billing_statement_preview_service import lock_billing_invoices
from app.services.billing_statement_service import (
    lock_statement,
    read_statement,
    statement_items,
)


def _verify_reservations(
    db: Session, record: BillingStatement, invoice_ids: list[UUID]
) -> None:
    reserved = list(
        db.scalars(
            select(BillingStatementReservation.invoice_id).where(
                BillingStatementReservation.billing_statement_id == record.id
            )
        ).all()
    )
    try:
        validate_reservations(invoice_ids, reserved)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc


def cancel_billing_statement(
    db: Session, statement_id: UUID, data: BillingStatementCancel
) -> BillingStatementFullRead:
    """Release claims, retain the historical statement and every receipt."""
    try:
        record = lock_statement(db, statement_id)
        if (
            record.status == "cancelled"
            and record.revision == data.expected_revision + 1
            and record.cancellation_reason == data.reason
        ):
            result = read_statement(db, record)
            db.commit()
            return result
        if record.status != "issued":
            raise ConflictError("Only issued billing statements may be cancelled")
        if record.revision != data.expected_revision:
            raise ConflictError(
                "Billing statement was changed; reload before cancelling"
            )
        if record.revision >= 2_147_483_647:
            raise ConflictError("Billing statement revision limit reached")

        ids = [row.invoice_id for row in statement_items(db, record.id)]
        # Statement first, then invoice locks, as in statement issue.
        lock_billing_invoices(db, ids)
        _verify_reservations(db, record, ids)
        db.execute(
            delete(BillingStatementReservation).where(
                BillingStatementReservation.billing_statement_id == record.id
            )
        )
        record.status = "cancelled"
        record.cancelled_at = datetime.now(UTC)
        record.cancellation_reason = data.reason
        record.revision += 1
        db.flush()
        result = read_statement(db, record)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def _check_scope(
    db: Session, statement_id: UUID, data: PaymentPreviewRequest
) -> BillingStatement:
    record = lock_statement(db, statement_id)
    ids = [row.invoice_id for row in statement_items(db, statement_id)]
    try:
        validate_statement_payment_scope(
            status=record.status,
            customer_id=record.customer_id,
            invoice_ids=ids,
            data=data,
        )
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    _verify_reservations(db, record, ids)
    return record


def preview_statement_payment(
    db: Session, statement_id: UUID, data: PaymentPreviewRequest
) -> PaymentPreview:
    # Statement lock then existing payment customer/invoice locks.
    # A cancelled statement cannot race a statement-scoped confirmation.
    _check_scope(db, statement_id, data)
    return payment_service.preview_payment(db, data)


def create_statement_payment(
    db: Session, statement_id: UUID, data: PaymentCreate
) -> PaymentFullRead:
    """Reuse payment issuance, including idempotency and preview validation."""
    try:
        _check_scope(db, statement_id, data)
        # The existing payment service commits or rolls back the transaction.
        # It creates one Payment and its invoice allocations, no billing ledger.
        return payment_service.create_payment(db, data)
    except Exception:
        db.rollback()
        raise


def list_statement_payments(
    db: Session,
    statement_id: UUID,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[BillingStatementPaymentRead]:
    """List receipts touching the statement's invoices, including cancelled ones.

    Paginate by receipt, not allocation. Show only the applicable part of
    each receipt separately from its original receipt total.
    """
    if skip < 0 or not 1 <= limit <= 500:
        raise ValueError("Invalid payment pagination")
    record = lock_statement(db, statement_id)

    invoice_ids = select(BillingStatementItem.invoice_id).where(
        BillingStatementItem.billing_statement_id == record.id
    )
    payment_ids = select(PaymentAllocation.payment_id).where(
        PaymentAllocation.invoice_id.in_(invoice_ids)
    )
    page_ids = (
        select(Payment.id)
        .where(Payment.id.in_(payment_ids))
        .order_by(
            Payment.payment_date.desc(), Payment.created_at.desc(), Payment.id.desc()
        )
        .offset(skip)
        .limit(limit)
    )
    rows = db.execute(
        select(Payment, PaymentAllocation, BillingStatementItem)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(
            BillingStatementItem,
            and_(
                BillingStatementItem.billing_statement_id == record.id,
                BillingStatementItem.invoice_id == PaymentAllocation.invoice_id,
            ),
        )
        .where(Payment.id.in_(page_ids))
        .order_by(
            Payment.payment_date.desc(),
            Payment.created_at.desc(),
            Payment.id.desc(),
            BillingStatementItem.line_number,
        )
        .execution_options(populate_existing=True)
    ).all()

    groups: dict[UUID, tuple[Payment, list[BillingStatementPaymentAllocation]]] = {}
    for payment, allocation, item in rows:
        if payment.customer_id != record.customer_id:
            raise ConflictError(
                "Billing history contains an unrelated customer payment"
            )
        if payment.id not in groups:
            groups[payment.id] = (payment, [])
        groups[payment.id][1].append(
            BillingStatementPaymentAllocation(
                invoice_id=item.invoice_id,
                invoice_number=item.invoice_number,
                amount=allocation.amount,
            )
        )

    result = []
    for payment, allocations in groups.values():
        with localcontext() as ctx:
            ctx.prec = 50
            applicable = sum((item.amount for item in allocations), Decimal("0.00"))
        result.append(
            BillingStatementPaymentRead(
                payment_id=payment.id,
                payment_number=payment.payment_number,
                payment_date=payment.payment_date,
                payment_method=payment.payment_method,
                reference=payment.reference,
                status=payment.status,
                issued_at=payment.issued_at,
                cancelled_at=payment.cancelled_at,
                total_payment_amount=payment.total_amount,
                statement_allocated_amount=applicable,
                recorded_before_statement_issue=(
                    None
                    if record.issued_at is None
                    else payment.issued_at < record.issued_at
                ),
                allocations=allocations,
            )
        )
    return result
