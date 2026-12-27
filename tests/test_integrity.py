import pytest
from conftest import PASSWORD, register
from grove.auth import database
from grove.main import app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_workflows import checkout


def test_database_blocks_issued_invoice_tampering(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    factory = app.dependency_overrides[database]
    generator = factory()
    db = next(generator)
    try:
        with pytest.raises(DBAPIError):
            db.execute(
                text("UPDATE invoices SET total_minor=1 WHERE id=:id"),
                {"id": invoice["id"]},
            )
        db.rollback()
        with pytest.raises(DBAPIError):
            db.execute(text("DELETE FROM journals"))
        db.rollback()
    finally:
        generator.close()
    assert (
        client.get("/api/v1/invoices/" + invoice["id"], headers=headers).json()["total_minor"]
        == invoice["total_minor"]
    )


def test_postgres_rls_without_owner_bypass(client, shop):
    headers, _, _, _ = shop
    factory = app.dependency_overrides[database]
    generator = factory()
    db = next(generator)
    if db.bind.dialect.name != "postgresql":
        generator.close()
        pytest.skip("PostgreSQL-specific RLS test")
    tenant = client.get("/api/v1/me", headers=headers).json()["memberships"][0]["tenant_id"]
    try:
        db.execute(
            text(
                "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='grove_test_runtime') THEN CREATE ROLE grove_test_runtime NOLOGIN; END IF; END $$"
            )
        )
        db.execute(text("GRANT USAGE ON SCHEMA public TO grove_test_runtime"))
        db.execute(text("GRANT SELECT ON products TO grove_test_runtime"))
        db.execute(text("SET LOCAL ROLE grove_test_runtime"))
        assert db.scalar(text("SELECT count(*) FROM products")) == 0
        db.execute(
            text("SELECT set_config('grove.tenant_id', :tenant, true)"),
            {"tenant": tenant},
        )
        assert db.scalar(text("SELECT count(*) FROM products")) == 1
        db.execute(text("SELECT set_config('grove.tenant_id', 'forged-tenant', true)"))
        assert db.scalar(text("SELECT count(*) FROM products")) == 0
    finally:
        db.rollback()
        generator.close()


def test_runtime_role_checkout_and_consumer_claim(client, shop):
    factory = app.dependency_overrides[database]
    setup = factory()
    db = next(setup)
    if db.bind.dialect.name != "postgresql":
        setup.close()
        pytest.skip("PostgreSQL runtime role integration")
    db.execute(
        text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='grove_workflow_runtime') THEN CREATE ROLE grove_workflow_runtime NOLOGIN; END IF; END $$"
        )
    )
    db.execute(text("GRANT USAGE ON SCHEMA public TO grove_workflow_runtime"))
    db.execute(
        text(
            "GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO grove_workflow_runtime"
        )
    )
    try:
        next(setup)
    except StopIteration:
        pass

    def restricted():
        generator = factory()
        session = next(generator)
        try:
            session.execute(text("SET LOCAL ROLE grove_workflow_runtime"))
            yield session
            try:
                next(generator)
            except StopIteration:
                pass
        finally:
            generator.close()

    app.dependency_overrides[database] = restricted
    try:
        headers = register(client, "runtime@example.test", "Runtime Shop")
        store = client.get("/api/v1/stores", headers=headers).json()[0]
        product = client.post(
            "/api/v1/products",
            headers=headers,
            json={"sku": "RUNTIME", "name": "Runtime item", "price_minor": 100},
        ).json()
        response = client.post(
            "/api/v1/inventory/adjust",
            headers=headers,
            json={
                "store_id": store["id"],
                "product_id": product["id"],
                "quantity": "2",
                "reason": "Runtime opening stock",
            },
        )
        assert response.status_code == 201, response.text
        invoice = checkout(
            client,
            headers,
            {"store_id": store["id"], "lines": [{"product_id": product["id"], "quantity": "1"}]},
            key="runtime-sale-0001",
        )
        consumer = register(client, "runtime-consumer@example.test", None)
        token = invoice["receipt_token"]
        assert client.get("/api/v1/receipts/" + token).status_code == 200
        claim = client.post("/api/v1/wallet/claim", headers=consumer, json={"token": token})
        assert claim.status_code == 201, claim.text
        rid = claim.json()["id"]
        profile = f"/api/v1/wallet/{rid}/personal"
        view = client.get(profile, headers=consumer).json()
        assert view["immutable_items"] and view["items"][0]["amount_minor"] == 100
        assert (
            client.put(
                profile, headers=consumer, json={"revision": 0, "tags": ["Work"]}
            ).status_code
            == 200
        )
        assert client.get(profile, headers=headers).status_code == 404
        care = "/api/v1/wallet/care"
        saved = client.post(
            care,
            headers={**consumer, "Idempotency-Key": "runtime-warranty"},
            json={
                "kind": "warranty",
                "source": "user",
                "confidence": "reported",
                "line": 0,
                "receipt_id": rid,
                "end": "2035-04-01",
                "confirmed": True,
            },
        )
        assert saved.status_code == 201, saved.text
        assert client.get(care, headers=headers).json() == []
        path = "/api/v1/wallet/" + claim.json()["id"] + "/plan"
        plan = client.post(
            path,
            headers={**consumer, "Idempotency-Key": "runtime-plan"},
            json={
                "expected_minor": invoice["total_minor"],
                "people": [{"name": "One"}, {"name": "Two"}],
            },
        )
        assert plan.status_code == 201, plan.text
        assert client.get(path, headers=headers).status_code == 404
        key = client.post(
            "/api/v1/auth/recovery-key",
            headers=consumer,
            json={"current_password": PASSWORD},
        )
        assert key.status_code == 200, key.text
        assert client.post(
            "/api/v1/auth/recover",
            headers={"Origin": "http://localhost:3000"},
            json={
                "recovery_key": key.json()["recovery_key"],
                "email": "runtime-consumer@example.test",
                "password": "Synthetic-new-passphrase",
            },
        ).is_success
        assert client.get(path, headers=consumer).status_code == 401
        restricted_session = restricted()
        try:
            db = next(restricted_session)
            assert db.scalar(text("SELECT count(*) FROM account_security")) == 0
            assert db.scalar(text("SELECT count(*) FROM split_plans")) == 0
        finally:
            restricted_session.close()
    finally:
        app.dependency_overrides[database] = factory
