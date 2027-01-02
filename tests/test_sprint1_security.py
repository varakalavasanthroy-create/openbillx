"""Exercise the auth boundary on SQLite and a disposable PostgreSQL 17 instance."""

import importlib.util
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import register
from grove import db as m
from grove import rate_limit
from grove.access import bind_scope
from grove.main import app
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from test_workflows import checkout


def test_origin_and_proxy_configuration():
    assert rate_limit.normalize_origins(" , https://a.test/ , ,https://b.test/// ") == [
        "https://a.test", "https://b.test"
    ]
    assert rate_limit.parse_trusted_proxies(None) == ()
    with pytest.raises(ValueError):
        rate_limit.parse_trusted_proxies("invalid")
    proxies = rate_limit.parse_trusted_proxies("10.2.0.1/16, 2001:db8:1::/48")
    resolve = rate_limit.resolve_client_ip
    assert resolve("192.0.2.1", "198.51.100.1", proxies) == "192.0.2.1"
    assert resolve("10.2.1.1", "192.0.2.1, 198.51.100.1, 10.2.0.2", proxies) == "198.51.100.1"
    assert resolve("2001:db8:1::1", "2001:db8:2::2, 10.2.0.2", proxies) == "2001:db8:2::2"
    assert resolve("10.2.1.1", "192.0.2.1, unknown", proxies) == "10.2.1.1"
    assert resolve("::ffff:10.2.0.1", "192.0.2.1", proxies) == "192.0.2.1"


def test_auth_window_counts_failures_and_rejects_spoofing(client, monkeypatch):
    class Clock:
        @staticmethod
        def time():
            return 6007

    monkeypatch.setattr(rate_limit, "time", Clock)
    for n in range(21):
        r = client.post("/api/v1/auth/login", json={}, headers={"X-Forwarded-For": f"192.0.2.{n}"})
        assert r.status_code == (422 if n < 20 else 429)
    assert r.headers["retry-after"] == "53"
    with app.state.auth_sessions() as db:
        row = db.scalars(select(m.AuthRateLimit)).one()
        assert row.attempts == 21 and len(row.bucket_key) == 64
    monkeypatch.setattr(Clock, "time", staticmethod(lambda: 6060))
    assert client.post("/api/v1/auth/login", json={}).status_code == 422
    monkeypatch.setattr(Clock, "time", staticmethod(lambda: 6420))
    assert client.post("/api/v1/auth/login", json={}).status_code == 422
    with app.state.auth_sessions() as db:
        assert db.scalars(select(m.AuthRateLimit.window_epoch)).all() == [107]


def test_concurrent_limit_is_atomic_across_connections(client, monkeypatch):
    class Clock:
        @staticmethod
        def time():
            return 101010

    monkeypatch.setattr(rate_limit, "time", Clock)
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(
            lambda _: rate_limit.record(app.state.auth_sessions, "192.0.2.9"), range(30)
        ))
    assert sum(allowed for allowed, _ in results) == 20
    assert rate_limit.record(app.state.auth_sessions, "192.0.2.10")[0]


def test_hsts_only_on_secure_installations(client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    assert "strict-transport-security" not in client.get("/health/live").headers
    monkeypatch.setenv("COOKIE_SECURE", "true")
    for path in ("/health/live", "/api/v1/me"):
        assert client.get(path).headers["strict-transport-security"] == (
            "max-age=31536000; includeSubDomains"
        )


def test_runtime_private_tables_and_ocr_scope(client):
    sessions = app.state.auth_sessions
    with sessions() as db:
        if db.get_bind().dialect.name != "postgresql":
            pytest.skip("PostgreSQL RLS required")
    first, second, third = [
        register(client, f"person{n}@example.test", f"Shop {n}") for n in range(3)
    ]
    a, b, c = [
        client.get("/api/v1/me", headers=h).json()["user"]["id"] for h in (first, second, third)
    ]
    with sessions.begin() as db:
        db.execute(text("""DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='grove_test_runtime') THEN
                CREATE ROLE grove_test_runtime NOLOGIN NOBYPASSRLS;
            END IF; END $$"""))
        db.execute(text("GRANT USAGE ON SCHEMA public TO grove_test_runtime"))
        db.execute(text("""GRANT SELECT, INSERT, UPDATE, DELETE ON wallet_receipts, budgets,
            privacy_requests, shares, documents, memberships, auth_rate_limits
            TO grove_test_runtime"""))
        rid = m.uid()
        db.add(m.WalletReceipt(id=rid, user_id=a, merchant="Fixture",
                               purchased_on="2026-01-01", amount_minor=1))
        db.flush()
        db.add(m.Share(owner_id=a, receipt_id=rid, recipient_id=b))
        db.add(m.Budget(user_id=a, month="2026-01", category="Tea", limit_minor=20))
        db.add(m.PrivacyRequest(user_id=a, kind="delete"))
        for i, state in enumerate(("pending", "review_required")):
            db.add(m.Document(user_id=a, mime="image/png", checksum=str(i) * 64, state=state))

    for identity in (a, b, c):
        with sessions.begin() as db:
            db.execute(text("SET LOCAL ROLE grove_test_runtime"))
            bind_scope(db, "user_id", identity)
            assert db.scalars(select(m.Membership.user_id)).all() == [identity]
            assert db.scalars(select(m.Share.owner_id)).all() == ([a] if identity != c else [])
            assert db.scalars(select(m.WalletReceipt.id)).all() == ([rid] if identity != c else [])
            for model in (m.Budget, m.PrivacyRequest):
                assert db.scalars(select(model.user_id)).all() == ([a] if identity == a else [])
            assert len(db.scalars(select(m.Document.id)).all()) == (2 if identity == a else 0)
            if identity != a:
                assert db.execute(text("UPDATE wallet_receipts SET notes='changed'")).rowcount == 0
                with pytest.raises(ProgrammingError), db.begin_nested():
                    db.execute(text("""INSERT INTO privacy_requests
                        (id, user_id, created_at, kind, status)
                        VALUES (:id, :owner, now(), 'delete', 'review_pending')"""),
                        {"id": m.uid(), "owner": a})
    with sessions.begin() as db:
        db.execute(text("UPDATE shares SET revoked=true"))
    with sessions.begin() as db:
        db.execute(text("SET LOCAL ROLE grove_test_runtime"))
        bind_scope(db, "user_id", b)
        assert not db.scalars(select(m.WalletReceipt.id)).all()
    with sessions.begin() as db:
        db.execute(text("SET LOCAL ROLE grove_test_runtime"))
        bind_scope(db, "worker", "ocr")
        bind_scope(db, "task", "ocr")
        assert db.scalars(select(m.Document.state)).all() == ["pending"]
        assert rate_limit.check_and_record_auth_attempt(db, "192.0.2.1")[0]
        document_id = db.scalar(select(m.Document.id))
        bind_scope(db, "document_batch", document_id)
        assert db.execute(text("""UPDATE documents SET state='failed',
            attempts=1, next_retry_at=4102444800 WHERE id=:id"""), {"id": document_id}).rowcount == 1

    for due in (False, True):
        if due:
            with sessions.begin() as db:
                db.execute(text("UPDATE documents SET next_retry_at=1 WHERE id=:id"),
                           {"id": document_id})
        with sessions.begin() as db:
            db.execute(text("SET LOCAL ROLE grove_test_runtime"))
            bind_scope(db, "worker", "ocr")
            bind_scope(db, "task", "ocr")
            assert db.scalars(select(m.Document.id)).all() == ([document_id] if due else [])
            if due:
                bind_scope(db, "document_batch", document_id)
                assert db.execute(text("""UPDATE documents SET state='dead_letter', attempts=3
                    WHERE id=:id"""), {"id": document_id}).rowcount == 1
    with sessions.begin() as db:
        db.execute(text("SET LOCAL ROLE grove_test_runtime"))
        bind_scope(db, "worker", "ocr")
        bind_scope(db, "task", "ocr")
        assert not db.scalars(select(m.Document.id)).all()



def test_consistent_four_table_restore_drill(client, shop):
    url = os.getenv("TEST_DATABASE_URL")
    if not url or not shutil.which("pg_dump") or not shutil.which("pg_restore"):
        pytest.skip("Requires a disposable PostgreSQL cluster with client tools")
    h, _, _, sale = shop
    draft = client.post("/api/v1/pos/drafts", json=sale,
                        headers={**h, "Idempotency-Key": "restore-draft-001"})
    assert draft.status_code == 201
    checkout(client, h, sale)
    path = Path(__file__).resolve().parents[1] / "scripts/restore_drill_postgres.py"
    spec = importlib.util.spec_from_file_location("restore_drill", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.drill(url)
    assert set(result) == {"invoices", "journals", "stock_movements", "inventory_events"}
    assert result["invoices"]["rows"] == 1
    assert all(len(row["sha256"]) == 64 for row in result.values())
