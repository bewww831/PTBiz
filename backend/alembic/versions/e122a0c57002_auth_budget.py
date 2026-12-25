"""Persist the shared local credential attempt limit."""

import sqlalchemy as sa

from alembic import op

revision = "e122a0c57002"
down_revision = "e121a0c57001"
branch_labels = None
depends_on = None


def upgrade():
    table = op.create_table(
        "auth_credential_budget",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("window_started", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_auth_budget_singleton"),
        sa.CheckConstraint("attempts >= 0", name="ck_auth_budget_attempts"),
    )
    op.bulk_insert(table, [{"id": 1, "window_started": 0, "attempts": 0}])


def downgrade():
    op.drop_table("auth_credential_budget")
