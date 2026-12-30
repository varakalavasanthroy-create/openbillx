"""Use the isolated PostgreSQL test database to verify the production migration grants."""

import importlib.util
from pathlib import Path

import pytest
from grove.auth import database
from grove.main import app
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

spec = importlib.util.spec_from_file_location(
    "migrate_runtime", Path(__file__).resolve().parents[1] / "scripts/migrate_runtime.py"
)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


@pytest.fixture
def connection(client):
    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        if db.get_bind().dialect.name != "postgresql":
            pytest.skip("PostgreSQL runtime grants")
        conn = db.connection()
        if conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = 'grove_runtime'")):
            pytest.skip("Use a disposable test cluster without an existing application role")
        # All test roles and grants disappear on rollback, even after a failed assertion.
        conn.execute(text("CREATE ROLE grove_runtime NOLOGIN"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO grove_runtime"))
        conn.execute(text("GRANT SELECT,INSERT,UPDATE,DELETE ON alembic_version TO grove_runtime"))
        yield conn
    finally:
        db.rollback()
        handle.close()


def test_runtime_can_read_but_cannot_change_schema_version(connection):
    migration.upgrade(connection)
    migration.upgrade(connection)
    connection.execute(text("SET LOCAL ROLE grove_runtime"))
    assert connection.scalar(text("SELECT version_num FROM public.alembic_version"))
    for command in (
        "UPDATE public.alembic_version SET version_num=version_num WHERE false",
        "INSERT INTO public.alembic_version SELECT version_num FROM public.alembic_version WHERE false",
        "DELETE FROM public.alembic_version WHERE false",
    ):
        with pytest.raises(ProgrammingError) as failure, connection.begin_nested():
            connection.execute(text(command))
        assert failure.value.orig.sqlstate == "42501"


def test_runtime_migration_rejects_inherited_writes(connection):
    connection.execute(text("CREATE ROLE test_metadata_writer NOLOGIN"))
    connection.execute(text("GRANT UPDATE ON alembic_version TO test_metadata_writer"))
    connection.execute(text("GRANT test_metadata_writer TO grove_runtime"))
    with pytest.raises(RuntimeError, match="effective runtime grants"):
        migration.upgrade(connection)


def test_runtime_migration_rejects_row_security_bypass(connection):
    connection.execute(text("ALTER ROLE grove_runtime BYPASSRLS"))
    with pytest.raises(RuntimeError, match="separate restricted"):
        migration.upgrade(connection)


def test_production_guard_and_runtime_ownership(connection):
    from grove.access import RUNTIME_CHECK

    migration.upgrade(connection)
    assert not connection.scalar(text(RUNTIME_CHECK))
    connection.execute(text("SET LOCAL ROLE grove_runtime"))
    assert connection.scalar(text(RUNTIME_CHECK))
    connection.execute(text("RESET ROLE"))
    connection.execute(text("ALTER TABLE invitations DISABLE ROW LEVEL SECURITY"))
    with pytest.raises(RuntimeError, match="without row security"):
        migration.upgrade(connection)
    connection.execute(text("ALTER TABLE invitations ENABLE ROW LEVEL SECURITY"))
    connection.execute(text("CREATE ROLE test_privileged NOLOGIN BYPASSRLS"))
    connection.execute(text("GRANT test_privileged TO grove_runtime"))
    with pytest.raises(RuntimeError, match="inherited privileged"):
        migration.upgrade(connection)
