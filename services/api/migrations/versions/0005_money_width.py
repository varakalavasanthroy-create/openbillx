"""Use 64-bit storage for all supported monetary totals."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    columns = {
        "tenants": ["sequence"],
        "products": ["price_minor"],
        "invoices": ["total_minor", "subtotal_minor", "tax_minor", "refunded_minor"],
        "refunds": ["amount_minor"],
        "wallet_receipts": ["amount_minor"],
        "budgets": ["limit_minor"],
        "sandbox_payments": ["amount_minor"],
    }
    for table, fields in columns.items():
        for field in fields:
            op.alter_column(table, field, existing_type=sa.Integer(), type_=sa.BigInteger())


def downgrade():
    raise RuntimeError("Narrowing money columns could lose data. Use isolated restore.")
