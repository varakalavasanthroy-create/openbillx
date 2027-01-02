"""Bind the minimum lookup context for one PostgreSQL transaction."""

from sqlalchemy import text


def bind_scope(db, key: str, value: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config(:key, :value, true)"), {"key": "grove." + key, "value": value}
        )


# One check per physical connection. API and worker connections must never be
# owners, able to assume an owner role, or able to skip row security.
RUNTIME_CHECK = """
SELECT current_user = 'grove_runtime'
 AND NOT EXISTS (
    SELECT 1 FROM pg_roles r
    WHERE (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
      AND pg_has_role(current_user,r.oid,'MEMBER'))
 AND NOT has_schema_privilege(current_user,'public','CREATE')
 AND NOT has_table_privilege(current_user,'public.alembic_version',
                              'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
 AND NOT has_any_column_privilege(current_user,'public.alembic_version','INSERT,UPDATE,REFERENCES')
 AND NOT EXISTS (
    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p')
      AND (pg_has_role(current_user,c.relowner,'MEMBER')
           OR (c.relname <> 'alembic_version' AND NOT row_security_active(c.oid))))
"""


def guard_runtime(engine):
    """Install before the production API or worker first uses its connection pool."""
    from sqlalchemy import event

    if engine.dialect.name != "postgresql":
        raise RuntimeError("PostgreSQL is required for the production runtime")

    @event.listens_for(engine, "connect")
    def verify(connection, _):
        try:
            with connection.cursor() as cursor:
                cursor.execute(RUNTIME_CHECK)
                if not cursor.fetchone()[0]:
                    raise RuntimeError(
                        "Production connection requires a restricted grove_runtime role"
                    )
        finally:
            connection.rollback()
