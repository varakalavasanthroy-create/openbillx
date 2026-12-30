"""Make sure authentication changes cannot authorize a waiting checkout after logout."""

import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from grove import auth
from grove.main import app
from sqlalchemy import text


def test_checkout_expiry_during_account_lock(client, shop, monkeypatch):
    owner, _, _, sale = shop
    times = iter((time.time(), time.time() + 2 * 86400))
    with monkeypatch.context() as patch:
        patch.setattr(auth, "time", SimpleNamespace(time=lambda: next(times)))
        response = client.post(
            "/api/v1/pos/checkout",
            headers={**owner, "Idempotency-Key": "expiry-during-lock"},
            json=sale,
        )
        assert response.status_code == 401
    assert client.get("/api/v1/reports/summary", headers=owner).json()["invoice_count"] == 0


def test_postgres_rechecks_revoked_session_after_user_lock(client, shop):
    owner, _, _, sale = shop
    handle = app.dependency_overrides[auth.database]()
    db = next(handle)
    try:
        if db.get_bind().dialect.name != "postgresql":
            pytest.skip("Requires PostgreSQL row locks")
        # This isolated database has one owner. Hold the same lock taken by logout.
        user_id = db.execute(text("SELECT id FROM users FOR UPDATE")).scalar_one()
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                checkout = pool.submit(
                    client.post,
                    "/api/v1/pos/checkout",
                    headers={**owner, "Idempotency-Key": "logout-during-lock"},
                    json=sale,
                )
                deadline = time.monotonic() + 10
                while not db.scalar(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM pg_locks "
                        "WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
                    )
                ):
                    assert time.monotonic() < deadline, "The checkout never waited for logout"
                    time.sleep(0.01)
                db.execute(text("DELETE FROM sessions WHERE user_id = :user"), {"user": user_id})
                db.commit()
            finally:
                db.rollback()
            assert checkout.result().status_code == 401
        assert db.scalar(text("SELECT count(*) FROM invoices")) == 0
    finally:
        handle.close()
