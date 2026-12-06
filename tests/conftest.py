import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/api"))
from grove import db as m
from grove.auth import database
from grove.main import app, login_attempts


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = m.make_engine(os.getenv("TEST_DATABASE_URL", f"sqlite:///{tmp_path}/test.db"))
    m.Base.metadata.drop_all(engine)
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    factory = sessionmaker(engine, expire_on_commit=False)

    def override():
        with factory() as db:
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise

    app.dependency_overrides[database] = override
    login_attempts.clear()
    import grove.main

    monkeypatch.setattr(grove.main, "FILES", tmp_path / "documents")
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def register(client, email="owner@example.test", business="Test shop"):
    data = dict(
        email=email,
        password="Test-unique-passphrase-932",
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
