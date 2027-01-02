"""Separate private receipt details, consented reminders and delivery clocks."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def create(name, *fields, private=True):
    ownership = (
        [sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False)]
        if private
        else []
    )
    op.create_table(
        name,
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        *ownership,
        *fields,
    )
    if not private:
        return
    op.create_index(f"ix_{name}_user_id", name, ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY owner_access ON {name}
              USING (user_id = current_setting('grove.user_id',true))
              WITH CHECK (user_id = current_setting('grove.user_id',true))""")


def upgrade():
    op.add_column("documents", sa.Column("storage_digest", sa.String(64)))
    op.add_column("documents", sa.Column("size_bytes", sa.Integer()))
    op.create_index("ix_document_lookup", "documents", ["user_id", "checksum"])
    create(
        "wallet_profiles",
        sa.Column(
            "receipt_id",
            sa.String(32),
            sa.ForeignKey("wallet_receipts.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("proofs", sa.JSON(), nullable=False),
        sa.Column("returned_on", sa.String(10)),
    )
    create(
        "care_records",
        sa.Column("receipt_id", sa.String(32), sa.ForeignKey("wallet_receipts.id")),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("user_id", "request_key"),
    )
    op.create_index("ix_care_records_receipt_id", "care_records", ["receipt_id"])
    create(
        "delivery_clock",
        sa.Column("due_at", sa.BigInteger(), nullable=False),
        sa.Column("delivered_at", sa.BigInteger()),
        private=False,
    )
    op.create_index("ix_due_jobs", "delivery_clock", ["delivered_at", "due_at", "id"])
    create(
        "wallet_alerts",
        sa.Column(
            "clock_id",
            sa.String(32),
            sa.ForeignKey("delivery_clock.id"),
            unique=True,
            nullable=False,
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("resource_id", sa.String(32), nullable=False),
        sa.Column("deadline", sa.String(10), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("opened_at", sa.BigInteger()),
        sa.UniqueConstraint("user_id", "kind", "resource_id"),
    )
    create(
        "private_actions",
        sa.Column("resource_id", sa.String(32), nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("request_id", sa.String(24)),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE TRIGGER private_actions_immutable BEFORE UPDATE OR DELETE
            ON private_actions FOR EACH ROW EXECUTE FUNCTION grove_append_only()""")
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER private_actions_{action.lower()} BEFORE {action}
            ON private_actions BEGIN SELECT RAISE(ABORT,'append-only history'); END""")
    # Keep existing opt-ins. Never infer new alerts from purchase dates alone.
    conn = op.get_bind()
    records = conn.execute(
        sa.text("""SELECT r.user_id,r.receipt_id,r.kind,r.timezone,r.days_before,
          w.return_until,w.warranty_until FROM reminders r JOIN wallet_receipts w
          ON w.id=r.receipt_id AND w.user_id=r.user_id""")
    ).mappings()
    stamp = datetime.now(UTC)
    for record in records:
        end = record[record["kind"] + "_until"]
        if not end:
            continue
        zone = ZoneInfo(record["timezone"])
        day = date.fromisoformat(end)
        if day < stamp.astimezone(zone).date():
            continue
        due = int(
            datetime.combine(day - timedelta(days=record["days_before"]), time(9), zone).timestamp()
        )
        clock = uuid4().hex
        conn.execute(
            sa.text("INSERT INTO delivery_clock (id,created_at,due_at) VALUES (:id,:stamp,:due)"),
            dict(id=clock, stamp=stamp, due=due),
        )
        conn.execute(
            sa.text("""INSERT INTO wallet_alerts
           (id,created_at,user_id,clock_id,kind,resource_id,deadline,timezone)
           VALUES (:id,:stamp,:owner,:clock,:kind,:resource,:end,:tz)"""),
            dict(
                id=uuid4().hex,
                stamp=stamp,
                owner=record["user_id"],
                clock=clock,
                kind="receipt_" + record["kind"],
                resource=record["receipt_id"],
                end=end,
                tz=record["timezone"],
            ),
        )


def downgrade():
    raise RuntimeError(
        "Restore the matched database and private documents from the pre-upgrade backup."
    )
