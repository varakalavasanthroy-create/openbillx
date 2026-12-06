"""Sandbox-only payment protocol."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "sandbox_payments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(32), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("event_hash", sa.String(64), nullable=True),
        sa.UniqueConstraint("tenant_id", "request_key"),
    )
    op.create_index("ix_sandbox_payments_tenant_id", "sandbox_payments", ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE sandbox_payments ENABLE ROW LEVEL SECURITY")
        op.execute(
            "CREATE POLICY tenant_scope ON sandbox_payments USING (tenant_id=current_setting('grove.tenant_id',true)) WITH CHECK (tenant_id=current_setting('grove.tenant_id',true))"
        )


def downgrade():
    raise RuntimeError("Use the isolated restore procedure.")
