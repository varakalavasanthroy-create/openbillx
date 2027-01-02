"""Authenticator enrollment, campaign windows and owner-only wallet records."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def owned(name, *columns):
    op.create_table(
        name,
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        *columns,
    )
    if name != "account_security":
        op.create_index(f"ix_{name}_user_id", name, ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY owner_access ON {name}
            USING (user_id=current_setting('grove.user_id',true))
            WITH CHECK (user_id=current_setting('grove.user_id',true))""")


def upgrade():
    op.add_column("campaigns", sa.Column("scheduled_at", sa.BigInteger()))
    op.add_column(
        "campaigns", sa.Column("recipient_cap", sa.Integer(), nullable=False, server_default="1000")
    )
    owned(
        "account_security",
        sa.Column("encrypted_seed", sa.Text()),
        sa.Column("enrollment_expires", sa.BigInteger()),
        sa.Column("last_step", sa.BigInteger()),
        sa.Column("backup_hashes", sa.JSON(), nullable=False),
        sa.Column("recovery_hash", sa.String(64)),
        sa.Column("recovery_expires", sa.BigInteger()),
        sa.UniqueConstraint("user_id"),
    )
    owned(
        "reminders",
        sa.Column("receipt_id", sa.String(32), sa.ForeignKey("wallet_receipts.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("days_before", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "receipt_id", "kind"),
    )
    owned(
        "split_plans",
        sa.Column("receipt_id", sa.String(32), sa.ForeignKey("wallet_receipts.id"), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("obligations", sa.JSON(), nullable=False),
        sa.UniqueConstraint("user_id", "request_key"),
    )
    owned(
        "split_events",
        sa.Column("plan_id", sa.String(32), sa.ForeignKey("split_plans.id"), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("participant", sa.String(60), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.UniqueConstraint("user_id", "request_key"),
    )
    for table, key in (("split_plans", "receipt_id"), ("split_events", "plan_id")):
        op.create_index(f"ix_{table}_{key}", table, [key])
        if op.get_bind().dialect.name == "postgresql":
            op.execute(f"""CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE
                  ON {table} FOR EACH ROW EXECUTE FUNCTION grove_append_only()""")
        else:
            for action in ("UPDATE", "DELETE"):
                op.execute(f"""CREATE TRIGGER {table}_{action.lower()} BEFORE {action}
                    ON {table} BEGIN SELECT RAISE(ABORT, 'append-only history'); END""")


def downgrade():
    raise RuntimeError("Restore a verified backup including account security and split records.")
