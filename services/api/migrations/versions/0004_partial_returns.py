"""Preserve item-level returns and their exact allocations."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.add_column("refunds", sa.Column("lines", sa.JSON(), nullable=True))
    op.add_column("refunds", sa.Column("request_hash", sa.String(64), nullable=True))


def downgrade():
    raise RuntimeError("Restore an isolated backup.")
