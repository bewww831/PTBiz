"""Confirmed customer receipts and their invoice-level allocations.

Each payment belongs to one customer. The payment service must ensure that
all allocated invoices belong to that customer and that the allocations
sum to the receipt total. Those cross-row checks belong in the same
transaction as payment creation, using the shared invoice row locks.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin


class Payment(UUIDMixin, TimestampMixin, Base):
    """One confirmed receipt, retained for audit even if cancelled."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('issued', 'cancelled')",
            name="ck_payments_status",
        ),
        CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'cheque', 'other')",
            name="ck_payments_method",
        ),
        CheckConstraint(
            "total_amount > 0",
            name="ck_payments_positive_amount",
        ),
        CheckConstraint(
            "(status = 'issued' AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL) OR "
            "(status = 'cancelled' AND cancelled_at IS NOT NULL "
            "AND cancellation_reason IS NOT NULL "
            "AND length(trim(cancellation_reason)) > 0)",
            name="ck_payments_cancellation",
        ),
    )

    payment_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # Reuse this UUID if the original confirmation response is lost.
    request_id: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Identity must be copied at issuance to keep reprinted receipts stable.
    customer_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    company_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    # Optional transfer/cheque reference; not a replacement for request_id.
    reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(10), default="issued", server_default="issued", nullable=False
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class PaymentAllocation(UUIDMixin, TimestampMixin, Base):
    """Amount of a receipt applied to one original invoice."""

    __tablename__ = "payment_allocations"
    __table_args__ = (
        UniqueConstraint(
            "payment_id",
            "invoice_id",
            name="uq_payment_allocations_payment_invoice",
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_payment_allocations_positive_amount",
        ),
    )

    payment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
