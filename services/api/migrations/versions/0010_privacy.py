"""Private wallet policies, reviewed scan imports and campaign targeting."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.add_column(
        "campaigns", sa.Column("audience", sa.String(20), server_default="all", nullable=False)
    )
    op.create_table(
        "document_imports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "document_id", sa.String(32), sa.ForeignKey("documents.id"), unique=True, nullable=False
        ),
        sa.Column(
            "receipt_id",
            sa.String(32),
            sa.ForeignKey("wallet_receipts.id"),
            unique=True,
            nullable=False,
        ),
        sa.Column("request_hash", sa.String(64), nullable=False),
    )
    op.create_index("ix_document_imports_user_id", "document_imports", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        owner = "current_setting('grove.user_id',true)"
        for table in (
            "document_imports",
            "privacy_requests",
            "budgets",
            "wallet_receipts",
            "shares",
        ):
            field = "owner_id" if table == "shares" else "user_id"
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"""CREATE POLICY owner_access ON {table}
               USING ({field}={owner}) WITH CHECK ({field}={owner})""")
        op.execute(f"""CREATE POLICY recipient_read ON shares FOR SELECT
            USING (recipient_id={owner} AND NOT revoked)""")
        op.execute("""CREATE POLICY shared_read ON wallet_receipts FOR SELECT
            USING (EXISTS (SELECT 1 FROM shares WHERE receipt_id=wallet_receipts.id
            AND owner_id=wallet_receipts.user_id AND recipient_id=current_setting('grove.user_id',true) AND NOT revoked))""")


def downgrade():
    raise RuntimeError("Restore a verified backup including the private documents.")
