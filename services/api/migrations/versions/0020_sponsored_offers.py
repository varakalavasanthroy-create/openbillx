"""Optional, approved offers with aggregate counters and no per-account campaign history."""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade():
    op.add_column("reward_links", sa.Column("sponsored_day", sa.String(10)))
    op.create_table(
        "sponsored_offers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("tenant_id", sa.String(32), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sponsor", sa.String(60), nullable=False),
        sa.Column("terms", sa.String(180), nullable=False),
        sa.Column("through", sa.String(10), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("served", sa.BigInteger(), nullable=False),
        sa.Column("referred", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_sponsored_offers_tenant_id", "sponsored_offers", ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE sponsored_offers ENABLE ROW LEVEL SECURITY")
        op.execute("""CREATE POLICY merchant_offer ON sponsored_offers
            USING (tenant_id=NULLIF(current_setting('grove.tenant_id',true),''))
            WITH CHECK (tenant_id=NULLIF(current_setting('grove.tenant_id',true),''))""")


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup and matching application.")
