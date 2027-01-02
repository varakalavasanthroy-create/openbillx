"""Add shared authentication windows after 0021 without reopening legacy RLS access."""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade():
    op.create_table(
        "auth_rate_limits",
        sa.Column("bucket_key", sa.String(128), primary_key=True),
        sa.Column("window_epoch", sa.BigInteger, primary_key=True),
        sa.Column("attempts", sa.Integer, nullable=False, server_default=sa.text("1")),
    )
    op.create_index("ix_auth_rate_limits_window_epoch", "auth_rate_limits", ["window_epoch"])
    if op.get_bind().dialect.name != "postgresql":
        return
    # Existing 0010 and 0017 policies are narrower than granting all operations to
    # a receipt recipient, a new member or a background process. Preserve them.
    for table in ("wallet_receipts", "budgets", "privacy_requests", "shares",
                  "documents", "memberships"):
        active = op.get_bind().scalar(
            sa.text("""SELECT c.relrowsecurity AND EXISTS (
                SELECT 1 FROM pg_policy p WHERE p.polrelid=c.oid)
                FROM pg_class c WHERE c.oid=to_regclass(:name)"""),
            {"name": "public." + table},
        )
        if not active:
            raise RuntimeError("Restore the required 0010/0017 row policies for " + table)
    op.execute("ALTER TABLE auth_rate_limits ENABLE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY rate_bucket ON auth_rate_limits FOR ALL
        USING (bucket_key = current_setting('grove.rate_bucket', true))
        WITH CHECK (bucket_key = current_setting('grove.rate_bucket', true))""")
    # A separate transaction-local scope allows only the expiry sweep across buckets.
    op.execute("""CREATE POLICY rate_stale_read ON auth_rate_limits FOR SELECT
        USING (window_epoch < NULLIF(current_setting('grove.rate_cutoff', true),'')::bigint)""")
    op.execute("""CREATE POLICY rate_stale_delete ON auth_rate_limits FOR DELETE
        USING (window_epoch < NULLIF(current_setting('grove.rate_cutoff', true),'')::bigint)""")


def downgrade():
    raise RuntimeError("Restore an isolated backup from before the authentication migration.")
