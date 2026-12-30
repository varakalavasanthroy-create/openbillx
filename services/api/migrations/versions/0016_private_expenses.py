"""Owner allocations and explicit, revocable wallet group snapshots."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"


def field(name, typ, *args, **kw):
    return sa.Column(name, typ, *args, nullable=kw.pop("nullable", False), **kw)


def ref(name, table, **kw):
    return field(name, sa.String(32), sa.ForeignKey(table + ".id"), **kw)


USER = "current_setting('grove.user_id',true)"


def create(table, owner, *fields):
    op.create_table(
        table,
        field("id", sa.String(32), primary_key=True),
        field("created_at", sa.DateTime(timezone=True)),
        ref(owner, "users", index=True),
        *fields,
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_access ON {table} USING ({owner}={USER}) WITH CHECK ({owner}={USER})"
        )


def upgrade():
    create(
        "expense_rules",
        "user_id",
        field("merchant_key", sa.String(600)),
        field("merchant", sa.String(200)),
        field("currency", sa.String(3)),
        field("category", sa.String(60)),
        sa.UniqueConstraint("user_id", "merchant_key", "currency"),
    )
    create(
        "expense_allocations",
        "user_id",
        ref("receipt_id", "wallet_receipts", unique=True),
        field("net_minor", sa.BigInteger()),
        field("mode", sa.String(16)),
        field("item_digest", sa.String(64), nullable=True),
        field("parts", sa.JSON()),
    )
    create(
        "wallet_members",
        "owner_id",
        ref("recipient_id", "users", nullable=True, index=True),
        field("group_name", sa.String(60)),
        field("label", sa.String(60)),
        field("token_hash", sa.String(64), nullable=True, unique=True),
        field("expires_at", sa.BigInteger()),
        field("state", sa.String(12)),
    )
    create(
        "wallet_grants",
        "owner_id",
        ref("recipient_id", "users", index=True),
        ref("member_id", "wallet_members"),
        ref("receipt_id", "wallet_receipts"),
        field("snapshot", sa.JSON()),
        sa.UniqueConstraint("member_id", "receipt_id"),
    )
    op.create_index(
        "ix_wallet_owner_period", "wallet_receipts", ["user_id", "currency", "purchased_on"]
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"""CREATE POLICY participant ON wallet_members USING (
             recipient_id={USER} OR (state='pending' AND token_hash=current_setting('grove.wallet_invite',true)))
             WITH CHECK (recipient_id={USER} AND token_hash IS NULL AND state IN ('active','revoked'))""")
        op.execute("""CREATE POLICY recipient_read ON wallet_grants FOR SELECT
            USING (recipient_id=current_setting('grove.user_id',true) AND EXISTS (SELECT 1 FROM wallet_members member
            WHERE member.id=wallet_grants.member_id AND member.owner_id=wallet_grants.owner_id
            AND member.recipient_id=current_setting('grove.user_id',true) AND member.state='active'))""")
        op.execute(
            f"CREATE POLICY recipient_remove ON wallet_grants FOR DELETE USING (recipient_id={USER})"
        )


def downgrade():
    raise RuntimeError("Restore a verified backup including the private documents.")
