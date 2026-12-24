"""Billing documents are collection requests, not new receivable entries.

Only issue/cancel services may insert/delete active reservations. All selected
invoices must be locked in deterministic order before confirmation; read their
balances from the shared receivable service, never from another statement.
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
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin


class BillingStatement(UUIDMixin, TimestampMixin, Base):
    """Editable draft or historical issued/cancelled collection document."""

    __tablename__ = "billing_statements"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'issued', 'cancelled')",
            name="ck_billing_statements_status",
        ),
        CheckConstraint(
            "period_start <= period_end AND billing_date <= due_date",
            name="ck_billing_statements_dates",
        ),
        CheckConstraint(
            "total_amount > 0 AND revision >= 1",
            name="ck_billing_statements_total_revision",
        ),
        CheckConstraint(
            "(status = 'draft' AND billing_statement_number IS NULL "
            "AND issued_at IS NULL AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL) OR "
            "(status = 'issued' AND billing_statement_number IS NOT NULL "
            "AND issued_at IS NOT NULL AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL) OR "
            "(status = 'cancelled' AND billing_statement_number IS NOT NULL "
            "AND issued_at IS NOT NULL AND cancelled_at IS NOT NULL "
            "AND cancellation_reason IS NOT NULL "
            "AND length(trim(cancellation_reason)) > 0)",
            name="ck_billing_statements_lifecycle",
        ),
    )

    # Assigned only at issue. Drafts do not consume document numbers.
    billing_statement_number: Mapped[str | None] = mapped_column(
        String(50), unique=True, nullable=True
    )
    request_id: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    company_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    billing_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Sum of the line snapshots. Not a live balance and never a ledger entry.
    total_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(10), default="draft", server_default="draft", nullable=False
    )
    # Require expected revision when editing/issuing, then increment it.
    revision: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    issued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class BillingStatementItem(UUIDMixin, TimestampMixin, Base):
    """Invoice snapshot at billing issue; drafts may refresh their snapshots."""

    __tablename__ = "billing_statement_items"
    __table_args__ = (
        UniqueConstraint(
            "billing_statement_id",
            "invoice_id",
            name="uq_billing_statement_items_invoice",
        ),
        UniqueConstraint(
            "billing_statement_id",
            "line_number",
            name="uq_billing_statement_items_line",
        ),
        CheckConstraint(
            "line_number > 0",
            name="ck_billing_statement_items_line",
        ),
        CheckConstraint(
            "original_total_amount >= 0 "
            "AND total_returned_amount >= 0 "
            "AND total_paid_amount >= 0 "
            "AND outstanding_amount > 0 "
            "AND outstanding_amount = original_total_amount "
            "- total_returned_amount - total_paid_amount",
            name="ck_billing_statement_items_amounts",
        ),
    )

    billing_statement_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("billing_statements.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    original_total_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False
    )
    total_returned_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False
    )
    total_paid_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)


class BillingStatementReservation(TimestampMixin, Base):
    """Unique active claim for one invoice, created only on statement issue.

    Retain claims even when fully settled, because a cancelled payment may
    reopen that invoice. Cancelling the statement releases its claims but
    never deletes the historical statement or changes invoice balances.
    """

    __tablename__ = "billing_statement_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["billing_statement_id", "invoice_id"],
            [
                "billing_statement_items.billing_statement_id",
                "billing_statement_items.invoice_id",
            ],
            name="fk_billing_statement_reservations_item",
            ondelete="RESTRICT",
        ),
    )

    # The primary key enforces one claim across all issued statements,
    # including concurrent confirmations on different office computers.
    invoice_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    billing_statement_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
