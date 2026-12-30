"""Verify API and background boundaries with a non-owner on a disposable database."""

import time
from contextlib import contextmanager

import pytest
from conftest import PASSWORD, register
from grove import care
from grove import db as m
from grove.access import bind_scope
from grove.auth import database
from grove.engagement import process_due
from grove.main import app
from grove.private_files import purge
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from test_engagement import link, person, prepare, request, setup


@pytest.fixture
def scoped(client):
    source = app.dependency_overrides[database]
    owner = contextmanager(source)
    with owner() as db:
        if db.get_bind().dialect.name != "postgresql":
            pytest.skip("PostgreSQL role required")
        db.execute(
            text("""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='grove_scope_test')
                    THEN CREATE ROLE grove_scope_test NOLOGIN; END IF; END $$""")
        )
        db.execute(text("GRANT USAGE ON SCHEMA public TO grove_scope_test"))
        db.execute(
            text(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO grove_scope_test"
            )
        )

    def restricted():
        with owner() as db:
            db.execute(text("SET LOCAL ROLE grove_scope_test"))
            yield db

    app.dependency_overrides[database] = restricted
    try:
        yield owner, contextmanager(restricted)
    finally:
        app.dependency_overrides[database] = source


def test_runtime_registration_invitation_and_session_isolation(client, scoped):
    owner, runtime = scoped
    first = register(client)
    outsider = register(client, "outside@example.test", "Other store")
    profile = request(client, first, "me")
    uid, tenant = profile["user"]["id"], profile["memberships"][0]["tenant_id"]
    other = request(client, outsider, "me")["memberships"][0]["tenant_id"]
    assert request(client, {**first, "X-Tenant": other}, "stores", status=403)
    with runtime() as db:
        for table in (
            "users",
            "tenants",
            "memberships",
            "sessions",
            "invitations",
            "documents",
            "delivery_clock",
            "work_ticks",
        ):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        bind_scope(db, "user_id", uid)
        assert db.scalar(text("SELECT count(*) FROM sessions")) == 1
        assert db.scalar(text("SELECT count(*) FROM users")) == 1
        assert db.scalar(text("SELECT id FROM tenants")) == tenant
        assert db.scalar(text("SELECT count(*) FROM memberships")) == 1
        bind_scope(db, "tenant_id", tenant)
        assert not db.scalar(text("SELECT id FROM tenants WHERE id=:other"), {"other": other})
        with pytest.raises(ProgrammingError), db.begin_nested():
            db.execute(text("UPDATE memberships SET tenant_id=:other"), {"other": other})
    # Transaction-local state must not remain on the next pool checkout.
    with runtime() as db:
        assert db.scalar(text("SELECT count(*) FROM sessions")) == 0
        assert db.scalar(text("SELECT count(*) FROM users")) == 0
    invitation = request(
        client, first, "invitations", {"email": "staff@example.test", "role": "cashier"}, 201
    )
    data = {
        "token": invitation["token"],
        "name": "Cashier",
        "email": "staff@example.test",
        "password": PASSWORD,
    }
    origin = {"Origin": "http://localhost:3000"}
    accepted = request(client, origin, "auth/accept-invitation", data)
    request(client, origin, "auth/accept-invitation", data, 400)
    staff = {"Authorization": "Bearer " + accepted["access_token"]}
    assert request(client, staff, "me")["memberships"][0]["role"] == "cashier"
    assert len(request(client, first, "memberships")) == 2
    token = request(
        client, first, "invitations", {"email": "outside@example.test", "role": "support"}, 201
    )["token"]
    request(client, staff, "memberships/join", {"token": token}, 400)
    request(client, outsider, "memberships/join", {"token": token}, 201)
    assert len(request(client, outsider, "me")["memberships"]) == 2
    assert len(request(client, first, "memberships")) == 3
    request(client, staff, "auth/logout", {})
    request(client, staff, "me", status=401)
    credentials = {"email": "staff@example.test", "password": PASSWORD}
    renewed = request(client, origin, "auth/login", credentials)
    assert (
        request(client, {"Authorization": "Bearer " + renewed["access_token"]}, "me")[
            "memberships"
        ][0]["tenant_id"]
        == tenant
    )
    with owner() as db:
        assert db.scalar(text("SELECT count(*) FROM users")) == 3


def test_private_job_document_and_clock_boundaries(client, scoped):
    owner, runtime = scoped
    a = register(client)
    b = register(client, "reader@example.test", None)
    uid = request(client, a, "me")["user"]["id"]
    other = request(client, b, "me")["user"]["id"]
    with owner() as db:
        for n, (user, state) in enumerate(
            ((uid, "pending"), (other, "delete_pending"), (other, "review_required"))
        ):
            db.add(m.Document(user_id=user, mime="image/png", checksum=str(n) * 64, state=state))
        for user in (uid, other):
            clock = m.DeliveryClock(due_at=100)
            db.add(clock)
            db.flush()
            db.add(
                m.WalletAlert(
                    user_id=user,
                    clock_id=clock.id,
                    kind="warranty",
                    resource_id=m.uid(),
                    deadline="2027-01-01",
                    timezone="UTC",
                )
            )
    with runtime() as db:
        assert db.scalar(text("SELECT count(*) FROM documents")) == 0
        assert db.scalar(text("SELECT count(*) FROM delivery_clock")) == 0
        bind_scope(db, "user_id", uid)
        assert db.scalar(text("SELECT count(*) FROM delivery_clock")) == 1
        assert db.scalar(text("SELECT count(*) FROM documents")) == 1
        with pytest.raises(ProgrammingError), db.begin_nested():
            db.execute(text("UPDATE documents SET user_id=:other"), {"other": other})
    with runtime() as db:
        bind_scope(db, "task", "ocr")
        assert db.scalars(text("SELECT state FROM documents")).all() == ["pending"]
        assert db.scalar(text("SELECT count(*) FROM wallet_alerts")) == 0
        with pytest.raises(ProgrammingError), db.begin_nested():
            db.execute(text("UPDATE documents SET state='deleted'"))
        doc = db.scalar(text("SELECT id FROM documents"))
        bind_scope(db, "document_batch", doc)
        assert (
            db.execute(
                text("UPDATE documents SET state='review_required' WHERE id=:id"), {"id": doc}
            ).rowcount
            == 1
        )
        bind_scope(db, "document_batch", "")
        assert db.scalar(text("SELECT count(*) FROM documents")) == 0
    removed = []

    class Storage:
        def remove(self, key):
            removed.append(key)

    with runtime() as db:
        assert purge(db, Storage()) == 1
        assert len(removed) == 1
        assert db.scalar(text("SELECT count(*) FROM documents")) == 0
    with runtime() as db:
        assert care.deliver_due(db, 99) == 0
        assert care.deliver_due(db, 100) == 2
        assert care.deliver_due(db, 101) == 0
        assert db.scalar(text("SELECT count(*) FROM wallet_alerts")) == 0
    with runtime() as db:
        bind_scope(db, "user_id", uid)
        user = db.get(m.User, uid)
        resource = db.scalar(text("SELECT resource_id FROM wallet_alerts"))
        care.replace_alert(db, user, "warranty", resource, None, None)
        assert db.scalar(text("SELECT count(*) FROM delivery_clock")) == 0
    with owner() as db:
        assert db.scalar(text("SELECT count(*) FROM delivery_clock")) == 1
        assert sorted(db.scalars(text("SELECT state FROM documents"))) == [
            "deleted",
            "review_required",
            "review_required",
        ]


def test_runtime_dispatch_routing_and_consumer_link(client, scoped):
    owner, runtime = scoped
    h = register(client)
    user = register(client, "wallet@example.test", None)
    cid = person(client, h)
    setup(cid, client, h)
    link(client, h, cid, user)
    prepare(client, h)
    with owner() as db:
        assert db.scalar(text("SELECT count(*) FROM work_ticks")) == 1
    with runtime() as db:
        assert db.scalar(text("SELECT count(*) FROM work_ticks")) == 0
        assert db.scalar(text("SELECT count(*) FROM local_deliveries")) == 0
        assert process_due(db, int(time.time()) + 60)
    with runtime() as db:
        assert not process_due(db, int(time.time()) + 60)
        bind_scope(db, "task", "dispatch")
        assert db.scalar(text("SELECT count(*) FROM customers")) == 0
    assert request(client, user, "rewards")
    request(client, user, "stores", status=403)
