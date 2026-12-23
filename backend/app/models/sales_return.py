"""Return documents and their original invoice line references."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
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


class SalesReturn(UUIDMixin, TimestampMixin, Base):
    """An issued return against one invoice, retained even if cancelled."""

    __tablename__ = "sales_returns"
    __table_args__ = (
        CheckConstraint(
            "status IN ('issued', 'cancelled')",
            name="ck_sales_returns_status",
        ),
        CheckConstraint(
            "(status = 'issued' AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL) OR "
            "(status = 'cancelled' AND cancelled_at IS NOT NULL "
            "AND cancellation_reason IS NOT NULL)",
            name="ck_sales_returns_cancellation",
        ),
        CheckConstraint(
            "length(trim(reason)) > 0",
            name="ck_sales_returns_reason",
        ),
        CheckConstraint(
            "subtotal >= 0 AND discount_amount >= 0 "
            "AND discount_amount <= subtotal AND tax_amount >= 0",
            name="ck_sales_returns_amounts",
        ),
        CheckConstraint(
            "total_amount = subtotal - discount_amount + tax_amount",
            name="ck_sales_returns_total",
        ),
    )

    return_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # The client sends the same request ID when retrying confirmation.
    request_id: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    return_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(10), default="issued", server_default="issued", nullable=False
    )

    subtotal: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)

    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class SalesReturnItem(UUIDMixin, TimestampMixin, Base):
    """One returned quantity, valued using the immutable original line."""

    __tablename__ = "sales_return_items"
    __table_args__ = (
        UniqueConstraint(
            "sales_return_id",
            "invoice_item_id",
            name="uq_sales_return_items_invoice_line",
        ),
        UniqueConstraint(
            "sales_return_id",
            "line_number",
            name="uq_sales_return_items_line_number",
        ),
        CheckConstraint(
            "quantity > 0 AND line_number > 0",
            name="ck_sales_return_items_quantity",
        ),
        CheckConstraint(
            "line_subtotal >= 0 AND allocated_discount >= 0 "
            "AND allocated_discount <= line_subtotal AND allocated_tax >= 0",
            name="ck_sales_return_items_amounts",
        ),
        CheckConstraint(
            "line_total = line_subtotal - allocated_discount + allocated_tax",
            name="ck_sales_return_items_total",
        ),
    )

    sales_return_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("sales_returns.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invoice_item_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("invoice_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Always measured in the unit of the original invoice item.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    allocated_discount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    allocated_tax: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
