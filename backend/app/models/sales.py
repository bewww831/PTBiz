"""Sales order and invoice persistence models for PTBiz."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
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


class TransactionTotalsMixin:
    """Amounts in THB, calculated by the backend calculation service."""

    subtotal: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    discount_type: Mapped[str] = mapped_column(
        String(12), nullable=False, default="none", server_default="none"
    )
    discount_value: Mapped[Decimal] = mapped_column(
        Numeric(20, 4), nullable=False, default=Decimal("0"), server_default="0"
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    vat_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    vat_rate: Mapped[Decimal] = mapped_column(
        Numeric(7, 4), nullable=False, default=Decimal("0"), server_default="0"
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)


def header_constraints(prefix: str) -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint(
            "subtotal >= 0 AND discount_amount >= 0 "
            "AND discount_amount <= subtotal AND tax_amount >= 0",
            name=f"ck_{prefix}_amounts",
        ),
        CheckConstraint(
            "discount_type IN ('none', 'amount', 'percentage') "
            "AND discount_value >= 0 "
            "AND (discount_type <> 'percentage' OR discount_value <= 100) "
            "AND (discount_type <> 'none' OR "
            "(discount_value = 0 AND discount_amount = 0)) "
            "AND (discount_type <> 'amount' OR "
            "discount_value = discount_amount)",
            name=f"ck_{prefix}_discount",
        ),
        CheckConstraint(
            "vat_rate >= 0 AND vat_rate <= 100 "
            "AND (vat_enabled OR (vat_rate = 0 AND tax_amount = 0)) "
            "AND (vat_rate > 0 OR tax_amount = 0)",
            name=f"ck_{prefix}_vat",
        ),
        CheckConstraint(
            "total_amount = subtotal - discount_amount + tax_amount",
            name=f"ck_{prefix}_total",
        ),
    )


class TransactionLineMixin:
    """Historical selling-unit values; the catalogue is not a price source."""

    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    catalog_item_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("catalog_items.id", ondelete="RESTRICT"), nullable=True
    )
    catalog_item_unit_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("catalog_item_units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    item_type: Mapped[str] = mapped_column(String(10), nullable=False)
    item_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_name: Mapped[str] = mapped_column(String(100), nullable=False)
    packaging_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    base_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)


def line_constraints(prefix: str) -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint(
            "line_number > 0 AND quantity > 0 AND base_quantity > 0",
            name=f"ck_{prefix}_quantities",
        ),
        CheckConstraint(
            "unit_price >= 0 AND line_subtotal >= 0",
            name=f"ck_{prefix}_amounts",
        ),
        CheckConstraint(
            "item_type IN ('product', 'service')",
            name=f"ck_{prefix}_item_type",
        ),
        CheckConstraint(
            "(catalog_item_id IS NOT NULL AND catalog_item_unit_id IS NOT NULL) "
            "OR (item_type = 'service' AND catalog_item_id IS NULL "
            "AND catalog_item_unit_id IS NULL)",
            name=f"ck_{prefix}_catalog_refs",
        ),
    )


class SalesOrder(UUIDMixin, TimestampMixin, TransactionTotalsMixin, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (
        *header_constraints("sales_orders"),
        CheckConstraint(
            "status IN ('draft', 'issued')",
            name="ck_sales_orders_status",
        ),
        CheckConstraint(
            "credit_days >= 0",
            name="ck_sales_orders_credit_days",
        ),
        CheckConstraint(
            "due_date IS NULL OR due_date >= order_date",
            name="ck_sales_orders_due_date",
        ),
    )

    order_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    salesman_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("salesmen.id", ondelete="RESTRICT"), index=True
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    credit_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="draft", server_default="draft"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class SalesOrderItem(UUIDMixin, TimestampMixin, TransactionLineMixin, Base):
    __tablename__ = "sales_order_items"
    __table_args__ = (
        *line_constraints("sales_order_items"),
        UniqueConstraint("sales_order_id", "line_number", name="uq_order_line_number"),
    )

    sales_order_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("sales_orders.id", ondelete="RESTRICT"), index=True
    )


class Invoice(UUIDMixin, TimestampMixin, TransactionTotalsMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        *header_constraints("invoices"),
        CheckConstraint(
            "status IN ('issued', 'cancelled')",
            name="ck_invoices_status",
        ),
        CheckConstraint(
            "credit_days >= 0 AND due_date >= invoice_date",
            name="ck_invoices_payment_terms",
        ),
        CheckConstraint(
            "commission_rate >= 0 AND commission_rate <= 100 "
            "AND (salesman_id IS NOT NULL OR commission_rate = 0)",
            name="ck_invoices_commission",
        ),
        CheckConstraint(
            "(status = 'issued' AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL) "
            "OR (status = 'cancelled' AND cancelled_at IS NOT NULL "
            "AND cancellation_reason IS NOT NULL)",
            name="ck_invoices_cancellation",
        ),
    )

    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    sales_order_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("sales_orders.id", ondelete="RESTRICT"), unique=True
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    salesman_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("salesmen.id", ondelete="RESTRICT"), index=True
    )
    customer_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    salesman_snapshot: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    company_snapshot: Mapped[dict] = mapped_column(
        JSON(none_as_null=True), nullable=False
    )
    commission_rate: Mapped[Decimal] = mapped_column(
        Numeric(7, 4), nullable=False, default=Decimal("0"), server_default="0"
    )
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    credit_days: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="issued", server_default="issued"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class InvoiceItem(UUIDMixin, TimestampMixin, TransactionLineMixin, Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        *line_constraints("invoice_items"),
        UniqueConstraint("invoice_id", "line_number", name="uq_invoice_line_number"),
        CheckConstraint(
            "allocated_discount >= 0 AND allocated_discount <= line_subtotal "
            "AND allocated_tax >= 0 AND "
            "line_total = line_subtotal - allocated_discount + allocated_tax",
            name="ck_invoice_items_allocated_amounts",
        ),
    )

    invoice_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("invoices.id", ondelete="RESTRICT"), index=True
    )
    sales_order_item_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("sales_order_items.id", ondelete="RESTRICT"),
        unique=True,
    )
    allocated_discount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    allocated_tax: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
