"""Add billing runs, batches and references to existing statement lines."""

import sqlalchemy as sa

from alembic import op

revision = "b97d41a0c352"
down_revision = "c667ff937ead"
branch_labels = None
depends_on = None


def _base_columns():
    return (
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def upgrade():
    op.create_table(
        "billing_runs",
        *_base_columns(),
        sa.Column("request_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("preview_token", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("billing_date", sa.Date(), nullable=False),
        sa.Column("include_older", sa.Boolean(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "period_start <= period_end AND period_start <= billing_date",
            name="ck_billing_run_period",
        ),
        sa.CheckConstraint(
            "scope IN ('salesman', 'all_salesmen', 'direct', 'company')",
            name="ck_billing_run_scope",
        ),
    )
    op.create_table(
        "billing_batches",
        *_base_columns(),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.String(50), nullable=False, unique=True),
        sa.Column("salesman_id", sa.Uuid(), nullable=True),
        sa.Column("salesman_snapshot", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("total_amount", sa.Numeric(30, 2), nullable=False),
        sa.Column("customer_count", sa.Integer(), nullable=False),
        sa.Column("invoice_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["billing_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["salesman_id"], ["salesmen.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("run_id", "salesman_id", name="uq_batch_run_salesman"),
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
    op.create_index(
        "ix_billing_batches_salesman_id", "billing_batches", ["salesman_id"]
    )
    op.create_index(
        "uq_batch_run_direct",
        "billing_batches",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("salesman_id IS NULL"),
        sqlite_where=sa.text("salesman_id IS NULL"),
    )
    op.create_table(
        "billing_batch_items",
        *_base_columns(),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("billing_statement_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("original_amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("returned_amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("outstanding_amount", sa.Numeric(20, 2), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["billing_batches.id"], ondelete="RESTRICT"
        ),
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
    for key in ("invoice_id", "billing_statement_id"):
        op.create_index(f"ix_billing_batch_items_{key}", "billing_batch_items", [key])


def downgrade():
    op.drop_table("billing_batch_items")
    op.drop_table("billing_batches")
    op.drop_table("billing_runs")
