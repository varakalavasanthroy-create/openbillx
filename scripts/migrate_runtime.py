"""Run the production migration and restrict access to Alembic metadata atomically."""

from alembic import command
from alembic.config import Config
from sqlalchemy import text


def upgrade(connection):
    if connection.dialect.name != "postgresql" or not connection.in_transaction():
        raise RuntimeError("Production migration requires a PostgreSQL transaction")
    if not connection.scalar(
        text(
            """SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
                         OR rolbypassrls OR pg_has_role(oid, current_user, 'MEMBER'))
               FROM pg_roles WHERE rolname = 'grove_runtime'"""
        )
    ):
        raise RuntimeError("Create a separate restricted grove_runtime role before migrating")
    config = Config("alembic.ini")
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    # Default grants for application tables must not include writes to schema history.
    connection.execute(text("REVOKE ALL ON TABLE public.alembic_version FROM grove_runtime"))
    connection.execute(text("GRANT SELECT ON TABLE public.alembic_version TO grove_runtime"))
    if not connection.scalar(
        text(
            """SELECT has_table_privilege('grove_runtime', 'public.alembic_version', 'SELECT')
                  AND NOT has_table_privilege('grove_runtime', 'public.alembic_version',
                                              'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  AND NOT has_any_column_privilege('grove_runtime', 'public.alembic_version',
                                                   'INSERT,UPDATE,REFERENCES')
                  AND NOT has_schema_privilege('grove_runtime', 'public', 'CREATE')"""
        )
    ):
        raise RuntimeError("Review effective runtime grants on the schema and migration table")


if __name__ == "__main__":
    from grove.db import engine

    with engine.begin() as connection:
        upgrade(connection)
