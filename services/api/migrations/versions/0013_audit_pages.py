"""Correlate new audit/outbox records and bound tenant and wallet lookups."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"

INDEXES = {
    "wallet_receipts": [
        ("user_id", "purchased_on", "id"),
        ("user_id", "currency", "amount_minor", "id"),
    ],
    "invoices": [("tenant_id", "store_id", "created_at", "id")],
    "stock_movements": [("tenant_id", "store_id", "product_id")],
    "audit_events": [("tenant_id", "request_id"), ("tenant_id", "created_at", "id")],
    "outbox": [("tenant_id", "state", "created_at", "id")],
}


def upgrade():
    for table in ("audit_events", "outbox"):
        # Historical records predate correlation. Never rewrite them with invented IDs.
        op.add_column(table, sa.Column("request_id", sa.String(24), nullable=True))
    for table, groups in INDEXES.items():
        for fields in groups:
            op.create_index("ix_" + "_".join((table, *fields)), table, list(fields))
    # Preserve access to record types already in use when adding owner switches.
    history = sa.table(
        "vertical_records",
        sa.column("id", sa.String),
        sa.column("tenant_id", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("kind", sa.String),
        sa.column("reference", sa.String),
        sa.column("details", sa.JSON),
        sa.column("status", sa.String),
    )
    existing = op.get_bind().execute(
        sa.select(history.c.tenant_id, history.c.kind)
        .where(
            history.c.kind.in_(["pharmacy", "electronics", "services", "clothing", "retail_media"])
        )
        .distinct()
    )
    enabled = {}
    for tenant_id, kind in existing:
        enabled.setdefault(tenant_id, {"restaurant"}).add(kind)
    for tenant_id, kinds in enabled.items():
        op.get_bind().execute(
            history.insert().values(
                id=uuid4().hex,
                tenant_id=tenant_id,
                created_at=sa.func.now(),
                kind="module_config",
                reference="modules",
                status="open",
                details={"enabled": sorted(kinds), "revision": 0},
            )
        )
    config = sa.text("kind = 'module_config'")
    op.create_index(
        "uq_module_config",
        "vertical_records",
        ["tenant_id"],
        unique=True,
        sqlite_where=config,
        postgresql_where=config,
    )


def downgrade():
    raise RuntimeError("Restore the pre-upgrade snapshot to preserve audit evidence.")
