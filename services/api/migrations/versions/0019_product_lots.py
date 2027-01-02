"""Optional variants and per-lot movement history with quantity-only legacy stock."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade():
    for name, size in (("category", 80), ("variant_group", 80), ("variant", 80), ("pack_unit", 12)):
        op.add_column(
            "products", sa.Column(name, sa.String(size), nullable=False, server_default="")
        )
    op.add_column(
        "products", sa.Column("pack_size", sa.Numeric(12, 3), nullable=False, server_default="1")
    )
    op.add_column(
        "products",
        sa.Column("batch_tracking", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("products", sa.Column("barcode", sa.String(64)))
    op.create_index("uq_product_barcode", "products", ["tenant_id", "barcode"], unique=True)
    op.add_column("stock_movements", sa.Column("batch", sa.String(64)))
    op.add_column("stock_movements", sa.Column("expires_on", sa.String(10)))
    op.create_index(
        "ix_store_lot", "stock_movements", ["tenant_id", "product_id", "batch", "store_id"]
    )
    op.create_index(
        "ix_inventory_events_kind", "inventory_events", ["tenant_id", "kind", "created_at"]
    )


def downgrade():
    bind = op.get_bind()
    if bind.scalar(
        sa.text(
            "SELECT count(*) FROM products WHERE batch_tracking OR barcode IS NOT NULL OR category<>'' OR variant_group<>'' OR pack_unit<>''"
        )
    ):
        raise RuntimeError("Restore a pre-upgrade backup to preserve product and lot history")
    for name, table in (
        ("ix_inventory_events_kind", "inventory_events"),
        ("ix_store_lot", "stock_movements"),
        ("uq_product_barcode", "products"),
    ):
        op.drop_index(name, table_name=table)
    for column in ("batch", "expires_on"):
        op.drop_column("stock_movements", column)
    for column in (
        "category",
        "variant_group",
        "variant",
        "pack_unit",
        "pack_size",
        "batch_tracking",
        "barcode",
    ):
        op.drop_column("products", column)
