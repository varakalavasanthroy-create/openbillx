"""Identity, retry and revocation checks against isolated databases."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from conftest import PASSWORD, register
from grove import db as m
from grove.access import bind_scope
from grove.auth import database
from grove.main import app
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from test_engagement import request
from test_identity_scope import scoped as scoped

SETUP = {"business": "Second business", "organization": "Town stores", "store": {"name": "North"}}


def keyed(h, key):
    return {**h, "Idempotency-Key": "proof-" + key}


def bearer(token):
    return {"Authorization": "Bearer " + token}


def prepare(client):
    h = register(client, business=None)
    assert request(client, h, "tenants") == []
    t = request(client, keyed(h, "start"), "tenants", SETUP, 201)
    header = {**h, "X-Tenant": t["tenant_id"]}
    (store,) = request(client, header, "stores")
    return header, store["id"], t


def enroll(client, h, store):
    result = request(
        client, keyed(h, "enroll"), "devices", {"store_id": store, "label": "Counter A"}, 201
    )
    assert result["device"]["state"] == "pairing"
    return result["device"]["id"], result["pairing_token"]


def exchange(client, pairing):
    r = client.post("/api/v1/auth/device", headers=bearer(pairing))
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store" and "set-cookie" not in r.headers
    assert r.json()["scope"] == "store:read"
    return r.json()["access_token"]


def test_tenant_provisioning_is_bound_to_account_and_request(client):
    h, store, t = prepare(client)
    auth = {"Authorization": h["Authorization"]}
    assert request(client, keyed(auth, "start"), "tenants", SETUP, 201) == t
    request(client, keyed(auth, "start"), "tenants", {**SETUP, "business": "changed"}, 409)
    request(client, keyed(h, "another"), "tenants", SETUP, 400)
    request(client, auth, "tenants", SETUP, 422)
    for extra in [
        {"role": "owner"},
        {"business": " "},
        {"organization": "bad\ninput"},
        {"store": {"name": ""}},
    ]:
        request(client, keyed(auth, "invalid"), "tenants", {**SETUP, **extra}, 422)
    other = request(client, keyed(auth, "different"), "tenants", SETUP, 201)
    assert other["organization_id"] != t["organization_id"]
    assert request(client, auth, "tenants?limit=1&offset=1")[0]["tenant_id"] == other["tenant_id"]
    assert request(client, h, "stores")[0]["id"] == store
    assert request(client, {**auth, "X-Tenant": other["tenant_id"]}, "stores")[0]["id"] != store
    assert len(request(client, h, "memberships")) == 1
    assert [e["topic"] for e in request(client, h, "events/pull", {})] == ["tenant.created"]
    path = "tenants/" + t["tenant_id"]
    assert request(client, h, path) == t
    request(client, h, "tenants/" + other["tenant_id"], status=403)
    changes = {"business": "Shop 2", "organization": "West group", "revision": 1}
    renamed = request(client, keyed(h, "name"), path, changes, method="PATCH")
    assert renamed["revision"] == 2 and renamed["business"] == "Shop 2"
    assert request(client, keyed(h, "name"), path, changes, method="PATCH") == renamed
    request(client, keyed(h, "stale"), path, changes, 409, method="PATCH")
    request(client, keyed(h, "name"), path, {**changes, "revision": 2}, 409, method="PATCH")
    assert request(client, h, "me")["memberships"]
    foreign = register(client, "outside@example.test", business=None)
    request(client, {**foreign, "X-Tenant": t["tenant_id"]}, path, status=403)
    fresh = request(client, keyed(foreign, "start"), "tenants", SETUP, 201)
    assert fresh["tenant_id"] not in {t["tenant_id"], other["tenant_id"]}


def lifecycle(client):
    h, store, t = prepare(client)
    device, pairing = enroll(client, h, store)
    base = "devices/" + device
    retry = request(
        client, keyed(h, "enroll"), "devices", {"store_id": store, "label": "Counter A"}, 201
    )
    assert retry["pairing_token"] is None and retry["device"]["id"] == device
    request(client, keyed(h, "enroll"), "devices", {"store_id": store, "label": "Counter B"}, 409)
    request(client, bearer(pairing), "device/store", status=401)
    access = exchange(client, pairing)
    machine = bearer(access)
    request(client, bearer(pairing), "auth/device", {}, 401)
    request(client, machine, "auth/device", {}, 401)
    assert request(client, machine, "device/store") == dict(
        device_id=device, tenant_id=t["tenant_id"], store_id=store, store_name="North"
    )
    request(client, {**machine, "X-Tenant": t["tenant_id"]}, "device/store", status=403)
    for path in ("me", "tenants", "stores", "memberships", "audit", "customers", "wallet"):
        request(client, machine, path, status=401)
    request(client, h, "device/store", status=403)
    request(client, {}, "device/store", status=401)
    assert request(client, h, base)["state"] == "active"
    rotated = request(client, keyed(h, "renew"), base + "/rotate", {})
    request(client, machine, "device/store", status=401)
    assert rotated["device"]["generation"] == 2
    assert request(client, keyed(h, "renew"), base + "/rotate", {})["pairing_token"] is None
    second = exchange(client, rotated["pairing_token"])
    assert request(client, bearer(second), "device/store")["store_id"] == store
    removed = request(client, keyed(h, "stop"), base, method="DELETE")
    assert removed["state"] == "revoked"
    assert request(client, keyed(h, "stop"), base, method="DELETE") == removed
    request(client, bearer(second), "device/store", status=401)
    request(client, keyed(h, "renew2"), base + "/rotate", {}, 409)
    assert request(client, h, "devices") == [removed]
    logs = request(client, h, "audit")
    assert sum(row["action"] == "device.revoked" for row in logs) == 1
    assert "Counter A" not in str([logs, request(client, h, "events/pull", {})])
    visible = str([logs, removed, request(client, h, "events/pull", {})])
    assert all(secret not in visible for secret in (pairing, access, second, "token_hash"))
    return h, store


def test_device_grants_are_single_use_store_only_and_revocable(client):
    lifecycle(client)


def test_restricted_provisioning_rejects_unscoped_access(client, scoped):
    owner, restricted = scoped
    h, store = lifecycle(client)
    with restricted() as db:
        for name in ("organizations", "devices", "service_credentials", "provision_actions"):
            assert db.scalar(text(f"SELECT count(*) FROM {name}")) == 0
        bind_scope(db, "tenant_id", h["X-Tenant"])
        assert db.scalar(select(m.Organization.id))
        assert not db.scalar(select(m.Device.id))
        assert not db.scalar(select(m.ServiceCredential.id))
    with owner() as db:
        grant = db.scalar(select(m.ServiceCredential))
        assert grant.phase == "revoked" and grant.token_hash is None


def test_scoped_registration_device_and_store_access(client):
    h, store, t = prepare(client)
    dev, pair = enroll(client, h, store)
    other = register(client, "next@example.test")
    branch = request(client, other, "stores")[0]
    other = {**other, "X-Tenant": branch["tenant_id"]}
    request(client, keyed(other, "register"), "devices", {"label": "Wrong", "store_id": store}, 404)
    request(client, other, "devices/" + dev, status=404)
    request(client, keyed(other, "remove"), "devices/" + dev, status=404, method="DELETE")
    request(client, keyed(other, "rotate"), "devices/" + dev + "/rotate", {}, 404)
    request(client, {"Authorization": h["Authorization"]}, "devices", status=422)
    request(client, h, "devices?limit=0", status=422)
    request(client, h, "devices?offset=-1", status=422)
    request(client, h, "devices?store_id=invalid", status=422)
    assert request(client, other, "devices?store_id=" + store) == []
    inv = request(client, h, "invitations", {"email": "staff@example.test", "role": "manager"}, 201)
    accepted = request(
        client,
        {"Origin": "http://localhost:3000"},
        "auth/accept-invitation",
        dict(token=inv["token"], name="Staff", email="staff@example.test", password=PASSWORD),
    )
    staff = {**bearer(accepted["access_token"]), "X-Tenant": t["tenant_id"]}
    request(client, staff, "devices", status=403)
    request(client, keyed(staff, "register"), "devices", {"label": "Wrong", "store_id": store}, 403)
    request(
        client,
        keyed(staff, "change"),
        "tenants/" + t["tenant_id"],
        {"business": "x", "organization": "y", "revision": 1},
        403,
        method="PATCH",
    )
    assert request(client, bearer(exchange(client, pair)), "device/store")["store_id"] == store


def test_expired_pairing_and_stale_credentials_never_authorize(client):
    h, store, _ = prepare(client)
    device, pairing = enroll(client, h, store)
    session = contextmanager(app.dependency_overrides[database])
    for phase in ("pairing", "active"):
        with session() as db:
            row = db.scalar(select(m.ServiceCredential))
            assert row.phase == phase and row.token_hash != pairing
            row.expires_at = 1
        assert request(client, h, "devices/" + device)["state"] == "expired"
        if phase == "pairing":
            request(client, bearer(pairing), "auth/device", {}, 401)
            next_pair = request(client, keyed(h, "replace"), "devices/" + device + "/rotate", {})[
                "pairing_token"
            ]
            paired = bearer(exchange(client, next_pair))
        else:
            request(client, paired, "device/store", status=401)


def test_device_enrollment_concurrency_and_composite_keys(client):
    h, store, t = prepare(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: enroll(client, h, store), range(2)))
    assert len({r[0] for r in results}) == 1
    (pair,) = [r[1] for r in results if r[1]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: client.post("/api/v1/auth/device", headers=bearer(pair)).status_code,
                range(2),
            )
        )
    assert sorted(results) == [200, 401]
    other = register(client, "foreign@example.test")
    branch = request(client, other, "stores")[0]
    actor = request(client, h, "me")["user"]["id"]
    with pytest.raises(IntegrityError), contextmanager(app.dependency_overrides[database])() as db:
        db.add(
            m.Device(
                tenant_id=branch["tenant_id"],
                store_id=store,
                registered_by=actor,
                label="Wrong branch",
            )
        )
        db.flush()


def retries(client):
    h = register(client)
    key = keyed(h, "branch")
    store = request(client, key, "stores", {"name": "South"}, 201)
    assert request(client, key, "stores", {"name": "South"}, 201)["id"] == store["id"]
    request(client, key, "stores", {"name": "North"}, 409)
    assert len(request(client, h, "stores?limit=1&offset=1")) == 1
    buyer = request(client, h, "customers", {"name": "Private customer"}, 201)
    body = {
        "customer_id": buyer["id"],
        "purpose": "marketing",
        "granted": False,
        "policy_version": "v1",
    }
    key = keyed(h, "opt-out")
    r = request(client, key, "consents", body, 201)
    assert request(client, key, "consents", body, 201)["id"] == r["id"]
    request(client, key, "consents", {**body, "granted": True}, 409)
    assert request(client, h, "consents?offset=1") == []
    assert sum(e["topic"] == "consent.changed" for e in request(client, h, "events/pull", {})) == 1
    key = keyed(h, "privacy")
    result = request(client, key, "privacy-requests?kind=export", {})
    assert request(client, key, "privacy-requests?kind=export", {})["id"] == result["id"]
    request(client, key, "privacy-requests?kind=delete", {}, 409)
    assert request(client, h, "privacy-requests?limit=1&offset=1") == []
    for path in ("stores", "memberships", "audit", "consents", "privacy-requests"):
        request(client, h, path + "?limit=0", status=422)
        request(client, h, path + "?offset=-1", status=422)
    assert request(client, h, "audit?limit=1")
    stranger = register(client, "other@example.test", business=None)
    assert request(client, stranger, "privacy-requests") == []
    assert (
        request(client, keyed(stranger, "privacy"), "privacy-requests?kind=export", {})["id"]
        != result["id"]
    )


def test_identity_migration_and_legacy_retry_headers(client):
    retries(client)


def test_restricted_identity_request_pages_and_conflicts(client, scoped):
    retries(client)


def test_revoked_stores_cannot_be_regranted_by_a_late_retry(client):
    h, store, t = prepare(client)
    staff = register(client, "new@example.test", business=None)
    invitation = request(
        client, h, "invitations", dict(email="new@example.test", role="cashier"), 201
    )
    member = request(client, staff, "memberships/join", {"token": invitation["token"]}, 201)
    url = "memberships/" + member["id"] + "/stores"
    request(client, keyed(h, "first"), url, {"store_ids": [store]}, method="PUT")
    request(client, keyed(h, "remove"), url, {"store_ids": []}, method="PUT")
    assert (
        request(client, keyed(h, "first"), url, {"store_ids": [store]}, method="PUT")["store_ids"]
        == []
    )
    request(client, keyed(h, "remove"), url, {"store_ids": [store]}, 409, method="PUT")
    request(client, staff, "tenants/" + t["tenant_id"], status=403)
    request(client, staff, "stores", status=403)
    request(client, h, "auth/logout", {})
    request(client, h, "devices", status=401)


def test_device_contract_and_cookie_origin(client):
    paths = app.openapi()["paths"]
    assert paths["/api/v1/auth/device"]["post"]["security"] == [{"PairingToken": []}]
    assert paths["/api/v1/device/store"]["get"]["security"] == [{"StoreDevice": []}]
    assert {"201", "403", "404", "409", "422"} <= set(paths["/api/v1/devices"]["post"]["responses"])
    _, store, t = prepare(client)
    headers = keyed({"X-Tenant": t["tenant_id"]}, "browser")
    data = {"label": "Browser", "store_id": store}
    request(client, headers, "devices", data, 403)
    headers["Origin"] = "http://localhost:3000"
    request(client, headers, "devices", data, 201)
    error = client.post(
        "/api/v1/devices", headers=headers, json={**data, "secret": "sensitive input"}
    )
    assert error.status_code == 422 and "sensitive input" not in error.text
