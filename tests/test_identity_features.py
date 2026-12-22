from conftest import register

ORIGIN = "http://localhost:3000"
PASSWORD = "Test-unique-passphrase-932"
NEW_PASSWORD = "A-new-synthetic-password-843"


def login(client, email, password=PASSWORD):
    return client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN},
        json={"email": email, "password": password},
    )


def bearer(response):
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_password_change_replaces_session_and_revokes_all_old_tokens(client):
    email = "security@example.test"
    original = register(client, email=email, business=None)
    another = bearer(login(client, email))
    wrong = client.post(
        "/api/v1/auth/change-password",
        headers=original,
        json={"current_password": NEW_PASSWORD, "new_password": PASSWORD},
    )
    assert wrong.status_code == 403
    assert client.get("/api/v1/me", headers=another).status_code == 200
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=original,
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    replacement = bearer(changed)
    assert changed.json()["password_changed"] is True
    assert "HttpOnly" in changed.headers["set-cookie"]
    for former in (original, another):
        assert client.get("/api/v1/me", headers=former).status_code == 401
    assert client.get("/api/v1/me", headers=replacement).json()["user"]["email"] == email
    assert login(client, email).status_code == 401
    bearer(login(client, email, NEW_PASSWORD))


def test_session_controls_are_account_scoped_and_check_cookie_origin(client):
    email = "sessions@example.test"
    first = register(client, email=email)
    second = bearer(login(client, email))
    other = register(client, email="other-sessions@example.test", business=None)
    own = client.get("/api/v1/auth/sessions", headers=first).json()
    assert len(own) == 2
    assert all(set(row) == {"id", "created_at", "expires_at", "current"} for row in own)
    assert sum(row["current"] for row in own) == 1
    other_id = client.get("/api/v1/auth/sessions", headers=other).json()[0]["id"]
    target_id = next(row["id"] for row in own if not row["current"])
    assert client.delete(f"/api/v1/auth/sessions/{other_id}", headers=first).status_code == 404
    assert client.delete(f"/api/v1/auth/sessions/{other_id}").status_code == 403
    assert client.delete(f"/api/v1/auth/sessions/{target_id}", headers=first).json() == {
        "revoked": True,
        "current": False,
    }
    assert client.get("/api/v1/me", headers=second).status_code == 401
    assert client.get("/api/v1/me", headers=other).status_code == 200
    third = bearer(login(client, email))
    assert client.post("/api/v1/auth/revoke-other-sessions", headers=first).status_code == 200
    assert client.get("/api/v1/me", headers=third).status_code == 401
    assert client.get("/api/v1/me", headers=first).status_code == 200
    current = next(row["id"] for row in own if row["current"])
    assert client.delete(f"/api/v1/auth/sessions/{current}", headers=first).json()["current"]
    assert client.get("/api/v1/me", headers=first).status_code == 401


def test_portable_export_omits_credentials_and_other_accounts(client):
    shopper = register(client, email="export-shopper@example.test", business=None)
    peer = register(client, email="export-peer@example.test")
    for headers, merchant in ((shopper, "Shopper private receipt"), (peer, "Peer private receipt")):
        response = client.post(
            "/api/v1/wallet",
            headers=headers,
            json={"merchant": merchant, "purchased_on": "2026-01-01", "amount_minor": 765},
        )
        assert response.status_code == 201, response.text
    result = client.get("/api/v1/account/export", headers=shopper)
    assert result.status_code == 200, result.text
    assert result.headers["content-disposition"].startswith("attachment;")
    assert result.headers["cache-control"] == "no-store"
    data = result.json()
    assert data["schema"] == "openbillx.account-export.v1"
    assert data["account"]["email"] == "export-shopper@example.test"
    assert data["memberships"] == []
    assert [row["merchant"] for row in data["receipts"]] == ["Shopper private receipt"]
    for sensitive in ("export-peer@example.test", "password_hash", "token_hash", "access_token"):
        assert sensitive not in result.text
    client.cookies.clear()
    assert client.get("/api/v1/account/export").status_code == 401
