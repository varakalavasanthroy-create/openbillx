"""Existing catalog prices were entered before tax."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade():
    op.add_column(
        "products",
        sa.Column("tax_inclusive", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    raise RuntimeError("Restore a verified backup to retain the pricing policy.")
