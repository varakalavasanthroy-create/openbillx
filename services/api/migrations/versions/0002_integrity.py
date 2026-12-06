"""Append-only financial history and PostgreSQL tenant isolation."""

from alembic import op

revision = "0002"
down_revision = "0001"

APPEND_ONLY = ["stock_movements", "journals", "points", "consents", "audit_events"]
TENANT_TABLES = [
    "products",
    "stock_movements",
    "customers",
    "consents",
    "journals",
    "points",
    "campaigns",
    "outbox",
    "corrections",
    "suppliers",
    "purchases",
    "vertical_records",
    "audit_events",
    "refunds",
    "stores",
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        for table in APPEND_ONLY:
            for action in ["UPDATE", "DELETE"]:
                op.execute(
                    f"CREATE TRIGGER {table}_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT, 'append-only history'); END"
                )
        op.execute(
            "CREATE TRIGGER invoice_snapshot_immutable BEFORE UPDATE OF snapshot,total_minor,tax_minor,subtotal_minor,number,tenant_id,store_id,actor_id ON invoices BEGIN SELECT RAISE(ABORT, 'issued invoice is immutable'); END"
        )
    elif bind.dialect.name == "postgresql":
        op.execute(
            """CREATE OR REPLACE FUNCTION grove_append_only() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'append-only history'; END; $$"""
        )
        for table in APPEND_ONLY:
            op.execute(
                f"CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION grove_append_only()"
            )
        op.execute("""CREATE OR REPLACE FUNCTION grove_invoice_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF (NEW.snapshot::jsonb,NEW.total_minor,NEW.tax_minor,NEW.subtotal_minor,NEW.number,NEW.tenant_id,NEW.store_id,NEW.actor_id)
             IS DISTINCT FROM (OLD.snapshot::jsonb,OLD.total_minor,OLD.tax_minor,OLD.subtotal_minor,OLD.number,OLD.tenant_id,OLD.store_id,OLD.actor_id)
          THEN RAISE EXCEPTION 'issued invoice is immutable'; END IF; RETURN NEW; END; $$""")
        op.execute(
            "CREATE TRIGGER invoice_immutable BEFORE UPDATE ON invoices FOR EACH ROW EXECUTE FUNCTION grove_invoice_immutable()"
        )
        for table in TENANT_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(
                f"CREATE POLICY tenant_scope ON {table} USING (tenant_id = current_setting('grove.tenant_id', true)) WITH CHECK (tenant_id = current_setting('grove.tenant_id', true))"
            )
        op.execute("ALTER TABLE invoices ENABLE ROW LEVEL SECURITY")
        op.execute("""CREATE POLICY invoice_read ON invoices FOR SELECT USING (
           tenant_id = current_setting('grove.tenant_id', true)
           OR receipt_token_hash = current_setting('grove.receipt_hash', true)
           OR claimed_by = current_setting('grove.user_id', true))""")
        op.execute(
            "CREATE POLICY invoice_insert ON invoices FOR INSERT WITH CHECK (tenant_id = current_setting('grove.tenant_id', true))"
        )
        op.execute("""CREATE POLICY invoice_update ON invoices FOR UPDATE USING (
          tenant_id = current_setting('grove.tenant_id', true) OR receipt_token_hash = current_setting('grove.receipt_hash', true)) WITH CHECK (
          tenant_id = current_setting('grove.tenant_id', true) OR claimed_by = current_setting('grove.user_id', true))""")


def downgrade():
    raise RuntimeError("Use the documented isolated backup restore procedure.")
