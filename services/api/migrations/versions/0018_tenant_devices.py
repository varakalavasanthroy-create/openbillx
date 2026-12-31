"""One organization per tenant and store-bound service credentials."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def field(name, typ, *args, **kw):
    return sa.Column(name, typ, *args, nullable=kw.pop("nullable", False), **kw)


def create(name, *fields):
    return op.create_table(
        name,
        field("id", sa.String(32), primary_key=True),
        field("created_at", sa.DateTime(timezone=True)),
        field(
            "tenant_id",
            sa.String(32),
            sa.ForeignKey("tenants.id"),
            index=True,
            nullable=name == "provision_actions",
        ),
        *fields,
    )


def upgrade():
    connection = op.get_bind()
    profiles = create(
        "organizations",
        field("name", sa.String(160)),
        field("revision", sa.Integer()),
        sa.UniqueConstraint("tenant_id"),
    )
    tenants = sa.table(
        "tenants",
        sa.column("id"),
        sa.column("name"),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    for page in connection.execute(sa.select(tenants)).mappings().partitions(500):
        connection.execute(
            profiles.insert(),
            [
                dict(
                    id=uuid4().hex,
                    created_at=r["created_at"],
                    tenant_id=r["id"],
                    name=r["name"],
                    revision=1,
                )
                for r in page
            ],
        )
    op.create_index("uq_store_tenant_id", "stores", ["tenant_id", "id"], unique=True)
    create(
        "devices",
        field("store_id", sa.String(32)),
        field("label", sa.String(80)),
        field("registered_by", sa.String(32), sa.ForeignKey("users.id")),
        field("revoked_at", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"]),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index("ix_devices_page", "devices", ["tenant_id", "created_at", "id"])
    create(
        "service_credentials",
        field("device_id", sa.String(32), unique=True),
        field("token_hash", sa.String(64), unique=True, nullable=True),
        field("phase", sa.String(12)),
        field("scope", sa.String(30)),
        field("expires_at", sa.BigInteger()),
        field("generation", sa.Integer()),
        sa.ForeignKeyConstraint(["tenant_id", "device_id"], ["devices.tenant_id", "devices.id"]),
        sa.CheckConstraint("scope='store:read'"),
        sa.CheckConstraint(
            "(phase='revoked' AND token_hash IS NULL) OR (phase IN ('pairing','active') AND token_hash IS NOT NULL)"
        ),
    )
    create(
        "provision_actions",
        field("actor_id", sa.String(32), sa.ForeignKey("users.id")),
        field("key_hash", sa.String(64), unique=True),
        field("request_hash", sa.String(64)),
        field("resource_id", sa.String(32)),
    )
    if connection.dialect.name != "postgresql":
        return

    tenant = "tenant_id=NULLIF(current_setting('grove.tenant_id',true),'')"
    actor = "NULLIF(current_setting('grove.user_id',true),'')"
    owner = f"""EXISTS (SELECT 1 FROM memberships m WHERE m.tenant_id=devices.tenant_id
        AND m.user_id={actor} AND m.role='owner')"""
    matched = """token_hash=NULLIF(current_setting('grove.device_hash',true),'')
        AND expires_at>extract(epoch FROM statement_timestamp())"""
    for name in ("organizations", "devices", "service_credentials", "provision_actions"):
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY organization ON organizations USING ({tenant}) WITH CHECK ({tenant})"
    )
    op.execute(
        f"CREATE POLICY manage_device ON devices USING ({tenant} AND {owner}) WITH CHECK ({tenant} AND {owner})"
    )
    op.execute(f"""CREATE POLICY paired_device ON devices FOR SELECT USING ({tenant} AND revoked_at IS NULL
        AND EXISTS (SELECT 1 FROM service_credentials c WHERE c.tenant_id=devices.tenant_id
            AND c.device_id=devices.id AND c.{matched}))""")
    op.execute(f"""CREATE POLICY manage_credential ON service_credentials USING ({tenant} AND
        {owner.replace("devices.", "service_credentials.")})""")
    op.execute(f"CREATE POLICY presenting ON service_credentials FOR SELECT USING ({matched})")
    op.execute(f"""CREATE POLICY replaced ON service_credentials FOR SELECT USING (
        {tenant} AND phase='active' AND token_hash=NULLIF(current_setting('grove.next_device_hash',true),''))""")
    # The server binds the tenant only after verifying the presented pairing token.
    op.execute(f"""CREATE POLICY consume ON service_credentials FOR UPDATE
        USING ({tenant} AND {matched} AND phase='pairing')
        WITH CHECK ({tenant} AND phase='active' AND scope='store:read')""")
    op.execute(f"CREATE POLICY read_own ON provision_actions FOR SELECT USING (actor_id={actor})")
    op.execute(
        f"CREATE POLICY remember ON provision_actions FOR INSERT WITH CHECK (actor_id={actor} AND (tenant_id IS NULL OR {tenant}))"
    )


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup and matching application.")
