"""Store assignments and immutable provider and refund events."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def history(name, *columns):
    op.create_table(
        name,
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(32), sa.ForeignKey("tenants.id"), nullable=False),
        *columns,
    )
    op.create_index("ix_" + name + "_tenant_id", name, ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY tenant_scope ON {name}
            USING (tenant_id=current_setting('grove.tenant_id',true))
            WITH CHECK (tenant_id=current_setting('grove.tenant_id',true))""")
        op.execute(f"""CREATE TRIGGER {name}_immutable BEFORE UPDATE OR DELETE
            ON {name} FOR EACH ROW EXECUTE FUNCTION grove_append_only()""")
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER {name}_{action.lower()} BEFORE {action}
                ON {name} BEGIN SELECT RAISE(ABORT, 'append-only history'); END""")


def upgrade():
    for table in ("memberships", "invitations"):
        op.add_column(table, sa.Column("store_ids", sa.JSON(), nullable=True))
    history(
        "provider_events",
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("event_hash", sa.String(64), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column(
            "payment_id", sa.String(32), sa.ForeignKey("sandbox_payments.id"), nullable=False
        ),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.UniqueConstraint("provider", "event_hash"),
    )
    history(
        "refund_events",
        sa.Column("refund_id", sa.String(32), sa.ForeignKey("refunds.id"), nullable=False),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(100)),
        sa.UniqueConstraint("refund_id", "state"),
    )


def downgrade():
    raise RuntimeError("Restore a verified backup to retain financial history.")
