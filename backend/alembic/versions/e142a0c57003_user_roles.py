"""Explicit owner authorization; existing accounts remain staff until promoted."""

import sqlalchemy as sa

from alembic import op

revision = "e142a0c57003"
down_revision = "e122a0c57002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "auth_users",
        sa.Column("is_owner", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade():
    op.drop_column("auth_users", "is_owner")
