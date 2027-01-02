"""Immutable manual collections and bank refunds, independent of sandbox payments."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade():
    op.create_table(
        "bank_entries",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(32), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reference", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("fee_minor", sa.BigInteger(), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.UniqueConstraint("tenant_id", "request_key"),
        sa.UniqueConstraint("tenant_id", "reference"),
        sa.CheckConstraint("amount_minor>0 AND fee_minor>=0 AND fee_minor<=amount_minor"),
        sa.CheckConstraint("kind='collection' OR (kind='refund' AND fee_minor=0)"),
    )
    for field in ("tenant_id", "invoice_id"):
        op.create_index("ix_bank_entries_" + field, "bank_entries", [field])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE bank_entries ENABLE ROW LEVEL SECURITY")
        op.execute("""CREATE POLICY tenant_scope ON bank_entries
              USING (tenant_id=current_setting('grove.tenant_id', true))
              WITH CHECK (tenant_id=current_setting('grove.tenant_id', true))""")
        op.execute("""CREATE TRIGGER bank_entries_immutable BEFORE UPDATE OR DELETE
             ON bank_entries FOR EACH ROW EXECUTE FUNCTION grove_append_only()""")
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER bank_entries_{action.lower()} BEFORE {action}
                ON bank_entries BEGIN SELECT RAISE(ABORT, 'append-only history'); END""")


def downgrade():
    raise RuntimeError("Restore a verified backup to retain posting history.")
