"""Opt into perpetual valuation at SKU creation. Preserve historical unknown costs."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column(
        "products", sa.Column("track_cost", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("stock_movements", sa.Column("value_minor", sa.BigInteger(), nullable=True))


def downgrade():
    raise RuntimeError("Restore a verified backup to retain inventory values.")
