import os
import secrets
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/api"))
from grove import db as m
from grove.auth import database, transactional_database
from grove.main import app


@pytest.fixture(scope="session")
def migrated_database(tmp_path_factory):
    # Migrate once per suite. Keep independent commits for concurrency and restore tests.
    template = tmp_path_factory.mktemp("migration") / "schema.db"
    engine = m.make_engine(os.getenv("TEST_DATABASE_URL", f"sqlite:///{template}"))
    if os.getenv("TEST_DATABASE_URL") and engine.dialect.name != "postgresql":
        raise RuntimeError("Use a disposable PostgreSQL TEST_DATABASE_URL or unset it for SQLite")
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    with engine.begin() as connection:
        # Remove cross-table dependencies before resetting this disposable database.
        if connection.dialect.name == "postgresql" and connection.scalar(
            text("SELECT to_regclass('wallet_receipts')")
        ):
            connection.execute(
                text("DROP FUNCTION IF EXISTS public.grove_session_account(text,boolean,bigint)")
            )
            for table, policy in connection.execute(
                text("SELECT tablename,policyname FROM pg_policies WHERE schemaname='public'")
            ).all():
                if table in m.Base.metadata.tables:
                    quote = connection.dialect.identifier_preparer.quote_identifier
                    connection.execute(
                        text(f"DROP POLICY {quote(policy)} ON public.{quote(table)}")
                    )
        m.Base.metadata.drop_all(connection)
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    engine.dispose()
    return template


@pytest.fixture
def client(tmp_path, monkeypatch, migrated_database):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        shutil.copyfile(migrated_database, tmp_path / "test.db")
    engine = m.make_engine(url or f"sqlite:///{tmp_path}/test.db")
    if url:
        # Only point TEST_DATABASE_URL at a disposable database.
        with engine.begin() as connection:
            tables = ", ".join(
                connection.dialect.identifier_preparer.format_table(table)
                for table in m.Base.metadata.sorted_tables
            )
            connection.exec_driver_sql("TRUNCATE TABLE " + tables)
    factory = sessionmaker(engine, expire_on_commit=False)

    def override():
        yield from transactional_database(factory)

    app.dependency_overrides[database] = override
    app.state.auth_sessions = factory
    import grove.main

    monkeypatch.setattr(grove.main, "FILES", tmp_path / "documents")
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.state.auth_sessions = m.Session
        app.dependency_overrides.clear()
        engine.dispose()


PASSWORD = secrets.token_urlsafe(24)


def register(client, email="owner@example.test", business="Test shop"):
    data = dict(
        email=email,
        password=PASSWORD,
        name="Example Person",
        business=business,
    )
    response = client.post(
        "/api/v1/auth/register", json=data, headers={"Origin": "http://localhost:3000"}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def shop(client):
    headers = register(client)
    store = client.get("/api/v1/stores", headers=headers).json()[0]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"sku": "TEA", "name": "Tea", "price_minor": 10001, "tax_bps": 1800},
    ).json()
    response = client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "store_id": store["id"],
            "product_id": product["id"],
            "quantity": "10",
            "reason": "Opening stock",
        },
    )
    assert response.status_code == 201, response.text
    sale = {
        "store_id": store["id"],
        "lines": [{"product_id": product["id"], "quantity": "1"}],
    }
    return headers, store, product, sale
