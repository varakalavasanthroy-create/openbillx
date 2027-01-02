"""Allow manual chargeback postings without changing historical entries."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"

KINDS = "kind='collection' OR (kind IN ('refund','chargeback') AND fee_minor=0)"


def upgrade():
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        # The original unnamed check has a server-assigned name.
        (original,) = [
            item
            for item in sa.inspect(connection).get_check_constraints("bank_entries")
            if "collection" in item["sqltext"] and "refund" in item["sqltext"]
        ]
        op.drop_constraint(original["name"], "bank_entries", type_="check")
        op.create_check_constraint("bank_kind", "bank_entries", KINDS)
        return
    # SQLite batch reflection omits both unnamed checks and table triggers.
    with op.batch_alter_table("bank_entries", recreate="always") as batch:
        batch.create_check_constraint("bank_kind", KINDS)
        batch.create_check_constraint(
            "bank_amount", "amount_minor>0 AND fee_minor>=0 AND fee_minor<=amount_minor"
        )
    for action in ("UPDATE", "DELETE"):
        op.execute(f"""CREATE TRIGGER bank_entries_{action.lower()} BEFORE {action}
                ON bank_entries BEGIN SELECT RAISE(ABORT, 'append-only history'); END""")


def downgrade():
    raise RuntimeError("Restore a verified backup to retain posting history.")
