"""Confirmed billing runs, their salesman/direct batches and frozen balances."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin


class BillingRun(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "billing_runs"
    __table_args__ = (
        sa.CheckConstraint(
            "period_start <= period_end AND period_start <= billing_date",
            name="ck_billing_run_period",
        ),
        sa.CheckConstraint(
            "scope IN ('salesman', 'all_salesmen', 'direct', 'company')",
            name="ck_billing_run_scope",
        ),
    )

    request_id: Mapped[UUID] = mapped_column(sa.Uuid, unique=True)
    preview_token: Mapped[str] = mapped_column(sa.String(64))
    scope: Mapped[str] = mapped_column(sa.String(20))
    period_start: Mapped[date] = mapped_column(sa.Date)
    period_end: Mapped[date] = mapped_column(sa.Date)
    billing_date: Mapped[date] = mapped_column(sa.Date)
    include_older: Mapped[bool] = mapped_column(sa.Boolean)
    confirmed_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class BillingBatch(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "billing_batches"
    __table_args__ = (
        sa.UniqueConstraint("run_id", "salesman_id", name="uq_batch_run_salesman"),
        sa.Index(
            "uq_batch_run_direct",
            "run_id",
            unique=True,
            postgresql_where=sa.text("salesman_id IS NULL"),
            sqlite_where=sa.text("salesman_id IS NULL"),
        ),
        sa.CheckConstraint(
            "total_amount > 0 AND customer_count > 0 "
            "AND invoice_count >= customer_count",
            name="ck_batch_totals",
        ),
        sa.CheckConstraint(
            "(salesman_id IS NULL AND salesman_snapshot IS NULL) OR "
            "(salesman_id IS NOT NULL AND salesman_snapshot IS NOT NULL)",
            name="ck_batch_owner",
        ),
    )

    run_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("billing_runs.id", ondelete="RESTRICT")
    )
    batch_number: Mapped[str] = mapped_column(sa.String(50), unique=True)
    salesman_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("salesmen.id", ondelete="RESTRICT"), index=True
    )
    salesman_snapshot: Mapped[dict | None] = mapped_column(sa.JSON(none_as_null=True))
    total_amount: Mapped[Decimal] = mapped_column(sa.Numeric(30, 2))
    customer_count: Mapped[int] = mapped_column(sa.Integer)
    invoice_count: Mapped[int] = mapped_column(sa.Integer)


class BillingBatchItem(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "billing_batch_items"
    __table_args__ = (
        sa.UniqueConstraint("batch_id", "invoice_id", name="uq_batch_invoice"),
        sa.ForeignKeyConstraint(
            ["billing_statement_id", "invoice_id"],
            [
                "billing_statement_items.billing_statement_id",
                "billing_statement_items.invoice_id",
            ],
            name="fk_batch_statement_line",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "kind IN ('new', 'carry_forward')", name="ck_batch_item_kind"
        ),
        sa.CheckConstraint(
            "outstanding_amount > 0 AND returned_amount >= 0 AND paid_amount >= 0 "
            "AND outstanding_amount = original_amount - returned_amount - paid_amount",
            name="ck_batch_item_amounts",
        ),
    )

    batch_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("billing_batches.id", ondelete="RESTRICT")
    )
    invoice_id: Mapped[UUID] = mapped_column(sa.Uuid, index=True)
    billing_statement_id: Mapped[UUID] = mapped_column(sa.Uuid, index=True)
    kind: Mapped[str] = mapped_column(sa.String(16))
    original_amount: Mapped[Decimal] = mapped_column(sa.Numeric(20, 2))
    returned_amount: Mapped[Decimal] = mapped_column(sa.Numeric(20, 2))
    paid_amount: Mapped[Decimal] = mapped_column(sa.Numeric(20, 2))
    outstanding_amount: Mapped[Decimal] = mapped_column(sa.Numeric(20, 2))
