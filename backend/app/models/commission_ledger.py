"""Append-only commission events; legacy review is separate from payments."""

import sqlalchemy as sa

from app.db.base import Base

commission_entries = sa.Table(
    "commission_entries",
    Base.metadata,
    sa.Column("event_key", sa.String(100), primary_key=True),
    sa.Column(
        "invoice_id",
        sa.Uuid(),
        sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    ),
    sa.Column("event_type", sa.String(24), nullable=False),
    sa.Column("event_date", sa.Date(), nullable=False, index=True),
    sa.Column("net_delta", sa.Numeric(20, 2), nullable=False),
    sa.Column("commission_delta", sa.Numeric(20, 2), nullable=False),
    sa.Column("rate", sa.Numeric(7, 4), nullable=False),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.CheckConstraint(
        "event_type IN ('sale','legacy','return','return_cancel','invoice_cancel')",
        name="ck_commission_event_type",
    ),
    sa.CheckConstraint("rate >= 0 AND rate <= 100", name="ck_commission_rate"),
)
commission_baselines = sa.Table(
    "commission_baselines",
    Base.metadata,
    sa.Column(
        "invoice_id",
        sa.Uuid(),
        sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    sa.Column("decision", sa.String(20), nullable=True),
    sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "(decision IS NULL AND reviewed_at IS NULL) OR "
        "(decision IS NOT NULL AND decision IN ('include','already_accounted') "
        "AND reviewed_at IS NOT NULL)",
        name="ck_commission_baseline_review",
    ),
)
