from conftest import register
from test_workflows import checkout

API = "/api/v1"


def test_request_id_correlates_audit_and_retry_without_personal_data(client, shop):
    h, *_ = shop
    buyer = client.post(API + "/customers", headers=h, json={"name": "Private buyer"}).json()
    r = client.post(
        API + "/consents",
        headers={**h, "X-Request-ID": "untrusted-id"},
        json={
            "customer_id": buyer["id"],
            "purpose": "marketing",
            "granted": False,
            "policy_version": "1",
        },
    )
    assert r.is_success
    correlation = r.headers["x-request-id"]
    assert len(correlation) == 24 and correlation != "untrusted-id"
    audit = API + "/audit?request_id=" + correlation
    first = client.get(audit, headers=h).json()
    assert len(first) == 1 and first[0]["request_id"] == correlation
    assert first[0]["action"] == "consent.recorded" and "Private buyer" not in str(first)
    assert client.get(API + "/audit?request_id=secret", headers=h).status_code == 422
    other = register(client, "second@example.test")
    assert client.get(audit, headers=other).json() == []
    changes = client.post(API + "/events/pull", headers=h).json()
    matching = [e for e in changes if e["request_id"] == correlation]
    assert len(matching) == 1 and matching[0]["topic"] == "consent.changed"
    assert changes == client.post(API + "/events/pull", headers=h).json()
    ack = client.post(API + "/events/" + matching[0]["event_id"] + "/ack", headers=h)
    assert ack.status_code == 200
    assert matching[0] not in client.post(API + "/events/pull", headers=h).json()
    assert client.get(audit, headers=h).json() == first


def test_admin_scope_excludes_people_and_cross_tenant_settings(client, shop):
    h, store, *_ = shop
    status = API + "/admin/status"
    settings = API + "/admin/modules/services"
    initial = client.get(status, headers=h).json()
    assert initial["stores"] == 1 and initial["members"] == 1 and initial["latest_schema"]
    assert not initial["external_dispatch"] and "@" not in str(initial)
    assert "owner" not in str(initial) and store["id"] not in str(initial)
    staff = register(client, "team@example.test", None)
    assert client.get(status, headers=staff).status_code == 403
    invite = client.post(
        API + "/invitations",
        headers=h,
        json={"email": "team@example.test", "role": "manager", "store_ids": [store["id"]]},
    ).json()
    assert client.post(
        API + "/memberships/join", headers=staff, json={"token": invite["token"]}
    ).is_success
    assert client.get(status, headers=staff).status_code == 403
    data = {"enabled": True, "revision": 0}
    assert client.put(settings, headers=staff, json=data).status_code == 403
    assert client.put(settings, headers=h, json=data).json()["revision"] == 1
    assert client.put(settings, headers=h, json=data).status_code == 409
    assert client.get(status, headers=h).json()["members"] == 2
    assert client.get(status, headers={**h, "X-Tenant": "not-a-member"}).status_code == 403
    other = register(client, "other@example.test")
    assert client.get(status, headers=other).json()["modules"] == initial["modules"]


def test_optional_modules_never_post_financial_history(client, shop):
    h, store, _, sale = shop
    admin = API + "/admin/modules/"
    assert (
        client.put(
            admin + "unsupported", headers=h, json={"revision": 0, "enabled": True}
        ).status_code
        == 422
    )
    modules = client.get(API + "/modules", headers=h).json()
    assert modules["enabled"] == ["restaurant"]
    listing = API + "/verticals"

    def switch(kind, enabled):
        nonlocal modules
        response = client.put(
            admin + kind, headers=h, json={"enabled": enabled, "revision": modules["revision"]}
        )
        assert response.status_code == 200
        modules = response.json()

    for kind in modules["available"]:
        payload = {"kind": kind, "reference": "fixture-" + kind, "details": {"fixture": True}}
        if kind != "restaurant":
            assert client.post(listing, headers=h, json=payload).status_code == 409
            switch(kind, True)
        assert client.post(listing, headers=h, json=payload).status_code == 201
        assert [row["kind"] for row in client.get(listing, headers=h).json()] == [kind]
        switch(kind, False)
        assert client.get(listing, headers=h).json() == []
    assert client.get(API + "/accounting/journals", headers=h).json() == []
    kitchen = API + "/kitchen/tickets"
    params = {"store_id": store["id"]}
    assert client.get(kitchen, params=params, headers=h).status_code == 409
    switch("restaurant", True)
    r = client.post(
        kitchen,
        headers={**h, "Idempotency-Key": "table-owner-1"},
        json={**sale, "table": "T1", "place_of_supply": "36"},
    )
    assert r.status_code == 201
    assert (
        client.put(
            admin + "restaurant",
            headers=h,
            json={"enabled": False, "revision": modules["revision"]},
        ).status_code
        == 409
    )
    assert client.post(
        kitchen + "/" + r.json()["id"] + "/state?state=cancelled", headers=h
    ).is_success
    switch("restaurant", False)
    assert client.get(API + "/accounting/journals", headers=h).json() == []
    invoice = checkout(client, h, sale)
    assert invoice["total_minor"] == 11801 and invoice["tax_minor"] == 1800
    assert client.get(API + "/accounting/trial-balance", headers=h).json()["balanced"]
