"""Exercise the recorded entry guard of each operation in the disposable test app."""

import csv
import re
from pathlib import Path

from conftest import register
from grove.main import app

TABLE = Path(__file__).resolve().parents[1] / "docs/architecture/endpoint-access.csv"
NON_SESSION = {
    ("GET", "/health/live"): "liveness",
    ("GET", "/health/ready"): "readiness",
    ("POST", "/api/v1/auth/login"): "login",
    ("POST", "/api/v1/auth/register"): "registration",
    ("POST", "/api/v1/auth/recover"): "recovery_key",
    ("POST", "/api/v1/auth/password-reset"): "recovery_key",
    ("POST", "/api/v1/auth/accept-invitation"): "invitation",
    ("POST", "/api/v1/auth/device"): "pairing_token",
    ("GET", "/api/v1/device/store"): "store_device",
    ("POST", "/api/v1/receipts/verify"): "receipt_token",
    ("GET", "/api/v1/receipts/{token}"): "receipt_token",
    ("GET", "/api/v1/receipts/{token}/qr"): "receipt_token",
    ("GET", "/api/v1/receipts/{token}/pdf"): "receipt_token",
    ("POST", "/api/v1/receipts/{token}/corrections"): "receipt_token",
}


def rules():
    with TABLE.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_every_operation_has_an_explicit_entry_guard():
    rows = rules()
    actual = {
        (method.upper(), path): spec
        for path, item in app.openapi()["paths"].items()
        for method, spec in item.items()
        if method in {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    }
    assert len(rows) == len(actual)
    assert {(r["method"], r["path"]) for r in rows} == set(actual)
    assert NON_SESSION.keys() <= actual.keys()
    for r in rows:
        key = r["method"], r["path"]
        spec = actual[key]
        assert r["operation_id"] == spec["operationId"]
        tenant_header = any(
            p.get("in") == "header" and p["name"].lower() == "x-tenant"
            for p in spec.get("parameters", [])
        )
        fallback = "merchant_session" if tenant_header else "account_session"
        assert r["entry_guard"] == NON_SESSION.get(key, fallback), key


def call(client, row, code, detail, headers=None):
    # No external HTTP. Only the FastAPI TestClient fixture can enter this path.
    method, path = row["method"], row["path"]
    url = re.sub(r"\{[^}]+\}", "0" * 32, path)
    response = client.request(method, url, headers=headers or {}, follow_redirects=False)
    assert response.status_code == code, (method, path, response.status_code)
    assert response.json()["detail"] == detail, (method, path)
    assert "no-store" in response.headers["cache-control"]


def test_all_account_and_device_routes_require_authentication(client):
    for row in rules():
        if row["entry_guard"] in {"merchant_session", "account_session"}:
            call(client, row, 401, "Sign in required")
        elif row["entry_guard"] in {"pairing_token", "store_device"}:
            call(client, row, 401, "Device authorization required")


def test_merchant_routes_reject_an_account_without_membership(client):
    guest = register(client, "wallet@example.test", None)
    client.cookies.clear()
    for row in rules():
        if row["entry_guard"] == "merchant_session":
            call(client, row, 403, "Merchant membership required", guest)


def test_cookie_writes_require_an_approved_origin(client):
    register(client, "operator@example.test")
    assert client.cookies.get("grove_session")
    for row in rules():
        if row["method"] in {"POST", "PUT", "PATCH", "DELETE"}:
            call(client, row, 403, "Origin rejected", {"Origin": "https://untrusted.example.test"})
