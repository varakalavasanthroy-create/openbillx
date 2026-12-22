"""Record immutable purchasing and inventory operations."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_table(
        "inventory_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(32), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("resource_id", sa.String(32), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("tenant_id", "request_key"),
    )
    op.create_index("ix_inventory_events_tenant_id", "inventory_events", ["tenant_id"])
    op.create_index("ix_inventory_events_resource_id", "inventory_events", ["resource_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE inventory_events ENABLE ROW LEVEL SECURITY")
        op.execute(
            """CREATE POLICY tenant_scope ON inventory_events
            USING (tenant_id=current_setting('grove.tenant_id',true))
            WITH CHECK (tenant_id=current_setting('grove.tenant_id',true))"""
        )
        op.execute(
            """CREATE TRIGGER inventory_events_immutable BEFORE UPDATE OR DELETE
            ON inventory_events FOR EACH ROW EXECUTE FUNCTION grove_append_only()"""
        )
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(
                f"""CREATE TRIGGER inventory_events_{action.lower()} BEFORE {action}
                ON inventory_events BEGIN SELECT RAISE(ABORT, 'append-only history'); END"""
            )


def downgrade():
    raise RuntimeError("Restore an isolated verified backup to downgrade inventory history.")
