"""Owner-linked rewards, support history and consent-checked local campaigns."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"


def field(name, kind, nullable=False, **kwargs):
    return sa.Column(name, kind, nullable=nullable, **kwargs)


def ref(name, target, nullable=False, **kwargs):
    return sa.Column(
        name, sa.String(32), sa.ForeignKey(target + ".id"), nullable=nullable, **kwargs
    )


def table(name, *fields, immutable=False):
    op.create_table(
        name,
        field("id", sa.String(32), primary_key=True),
        field("created_at", sa.DateTime(timezone=True)),
        ref("tenant_id", "tenants"),
        *fields,
    )
    if name == "work_ticks":
        return
    op.create_index("ix_" + name + "_tenant_id", name, ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY tenant_access ON {name}
            USING (tenant_id=current_setting('grove.tenant_id',true))
            WITH CHECK (tenant_id=current_setting('grove.tenant_id',true))""")
        if name == "reward_links":
            op.execute("""CREATE POLICY own_rewards ON reward_links FOR SELECT
                USING (user_id=current_setting('grove.user_id',true))""")
        if immutable:
            op.execute(f"""CREATE TRIGGER {name}_immutable BEFORE UPDATE OR DELETE
               ON {name} FOR EACH ROW EXECUTE FUNCTION grove_append_only()""")
    elif immutable:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER {name}_{action.lower()} BEFORE {action} ON {name}
                 BEGIN SELECT RAISE(ABORT,'append-only history'); END""")


def upgrade():
    table(
        "contact_channels",
        ref("customer_id", "customers", index=True),
        field("kind", sa.String(12)),
        field("address", sa.String(254)),
        sa.UniqueConstraint("customer_id", "kind"),
    )
    table(
        "customer_events",
        ref("customer_id", "customers", index=True),
        field("resource_id", sa.String(32), index=True),
        field("kind", sa.String(40)),
        ref("actor_id", "users", True),
        field("data", sa.JSON()),
        immutable=True,
    )
    table(
        "reward_links",
        ref("customer_id", "customers", unique=True),
        ref("user_id", "users", True, index=True),
        field("token_hash", sa.String(64), True, unique=True),
        field("expires", sa.BigInteger()),
        sa.UniqueConstraint("tenant_id", "user_id"),
    )
    table(
        "conversations",
        ref("customer_id", "customers", index=True),
        field("channel", sa.String(20)),
        field("subject", sa.String(120)),
        ref("assignee", "users", True),
        field("closed", sa.Boolean()),
    )
    table(
        "campaign_reviews",
        ref("campaign_id", "campaigns", unique=True),
        ref("reviewer", "users"),
        field("budget_minor", sa.BigInteger()),
        field("unit_minor", sa.Integer()),
        field("snapshot", sa.JSON()),
        immutable=True,
    )
    table(
        "local_deliveries",
        ref("customer_id", "customers", index=True),
        ref("campaign_id", "campaigns", True, index=True),
        ref("invoice_id", "invoices", True),
        ref("consent_id", "consents"),
        field("channel", sa.String(20)),
        field("dedup", sa.String(128)),
        field("state", sa.String(20)),
        field("attempts", sa.Integer()),
        field("finished_at", sa.BigInteger(), True),
        sa.UniqueConstraint("tenant_id", "dedup"),
    )
    table(
        "work_ticks",
        ref("delivery_id", "local_deliveries", unique=True),
        field("due_at", sa.BigInteger(), index=True),
    )
    table(
        "integration_status",
        field("provider", sa.String(40)),
        field("state", sa.String(20)),
        field("last_sync", sa.BigInteger(), True),
        field("version", sa.Integer()),
        sa.UniqueConstraint("tenant_id", "provider"),
    )
    op.create_index(
        "ix_customer_history", "customer_events", ["tenant_id", "customer_id", "kind", "created_at"]
    )
    op.create_index(
        "ix_recent_messages",
        "local_deliveries",
        ["tenant_id", "customer_id", "state", "finished_at"],
    )


def downgrade():
    raise RuntimeError("Restore the matching database and files before rollback")
