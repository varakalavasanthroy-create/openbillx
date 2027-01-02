"""Add receipt calculations, per-device warranties and a durable OCR retry clock."""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"


def upgrade():
    op.add_column("products", sa.Column("cess_bps", sa.Integer(), nullable=False, server_default="0"))
    op.add_column(
        "products", sa.Column("reverse_charge", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column(
        "wallet_receipts",
        sa.Column("warranty_items", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "documents", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("documents", sa.Column("next_retry_at", sa.BigInteger(), nullable=True))
    op.create_index("ix_documents_retry", "documents", ["state", "next_retry_at", "created_at"])


def downgrade():
    raise RuntimeError("Forward only. Restore a verified backup into an isolated database.")
