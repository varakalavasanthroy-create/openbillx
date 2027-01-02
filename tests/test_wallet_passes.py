"""Exercise pass requests against the disposable API with ephemeral test signers."""

import base64
import hashlib
import io
import json
import secrets
import struct
import subprocess
import sys
import zipfile
import zlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import register
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import Encoding
from test_engagement import person, request
from test_workflows import checkout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations"))
try:
    from wallet_passes.apple import AppleWallet
    from wallet_passes.google import GoogleWallet
    from wallet_passes.registry import Registry
finally:
    sys.path.pop(0)


class Session:
    base_url = "https://api.example.test"

    def __init__(self, client, headers):
        self.client = client
        self.headers = headers

    def get(self, path, **options):
        return self.client.get(path, headers=self.headers, **options)


@pytest.fixture
def wallet(client, shop, tmp_path):
    h, _, _, sale = shop
    token = checkout(client, h, sale)["receipt_token"]
    owner = register(client, "recipient@example.test", None)
    rid = request(client, owner, "wallet/claim", {"token": token}, 201)["id"]
    path = tmp_path / "private.db"
    book = Registry(path, secrets.token_bytes(32), Session.base_url)
    return book, Session(client, owner), rid, token


def test_passes_require_current_ownership_and_explicit_opt_in(client, shop, wallet, tmp_path):
    book, owner, rid, token = wallet
    other = Session(client, shop[0])
    with pytest.raises(PermissionError):
        book.prepare(owner, "google", "receipt", rid)
    with pytest.raises(PermissionError):
        book.prepare(other, "google", "receipt", rid, opt_in=True)
    with pytest.raises(PermissionError):
        book.prepare(owner, "google", "warranty", rid, opt_in=True)
    with pytest.raises(ValueError):
        Registry(tmp_path / "private.db", secrets.token_bytes(32), Session.base_url)
    with pytest.raises(ValueError):
        book.prepare(owner, "google", "receipt", "../me", opt_in=True)
    other.base_url = "https://another.example.test"
    with pytest.raises(PermissionError):
        book.prepare(other, "apple", "receipt", rid, opt_in=True)
    manual = request(
        client,
        owner.headers,
        "wallet",
        {
            "merchant": "Shop",
            "purchased_on": "2025-04-01",
            "amount_minor": 100,
        },
        201,
    )
    with pytest.raises(PermissionError):
        book.prepare(owner, "apple", "receipt", manual["id"], opt_in=True)
    for suffix, magic in [("qr", b"\x89PNG"), ("pdf", b"%PDF")]:
        r = client.get(f"/api/v1/receipts/{token}/{suffix}")
        assert r.status_code == 200 and r.content.startswith(magic)


def decode(blob):
    return base64.urlsafe_b64decode(blob + b"=" * (-len(blob) % 4))


def test_google_pass_signature_update_and_revocation(client, shop, wallet, tmp_path):
    book, owner, rid, token = wallet
    adapter = GoogleWallet(
        book, "12345.openbillx", "demo@fixture.iam.gserviceaccount.com", "example.test"
    )
    first = book.prepare(owner, "google", "receipt", rid, opt_in=True)
    method, url, obj = adapter.operation(first, exists=False)
    assert method == "POST" and url.endswith("/genericObject")
    assert obj["state"] == "ACTIVE" and obj["id"].endswith(first.serial)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(PermissionError):
        adapter.save_url(first, {**obj, "id": "12345.other"}, key)
    link = adapter.save_url(first, obj, key)
    assert link.startswith("https://pay.google.com/gp/v/save/")
    head, body, sig = link.rsplit("/", 1)[1].encode().split(b".")
    key.public_key().verify(decode(sig), head + b"." + body, padding.PKCS1v15(), hashes.SHA256())
    claims = json.loads(decode(body))
    assert json.loads(decode(head))["alg"] == "RS256"
    assert claims["typ"] == "savetowallet" and claims["aud"] == "google"
    assert claims["payload"] == {"genericObjects": [{"id": obj["id"]}]}
    assert 0 < claims["exp"] - claims["iat"] <= 300
    for text in (token, rid, "recipient@example.test", "Test shop", "amount_minor"):
        assert text.encode() not in decode(body) + json.dumps(obj).encode()
        assert text.encode() not in (tmp_path / "private.db").read_bytes()
    second = book.prepare(owner, "google", "receipt", rid, opt_in=True)
    assert second.serial == first.serial and second.revision == 2
    assert adapter.operation(second, exists=True)[:2] == ("PATCH", url + "/" + obj["id"])
    with pytest.raises(PermissionError):
        adapter.operation(first, exists=True)
    with pytest.raises(PermissionError):
        adapter.operation(replace(second, kind="warranty"), exists=True)
    with pytest.raises(PermissionError):
        book.prepare(Session(client, shop[0]), "google", "receipt", rid, revoke=True)
    revoked = book.prepare(owner, "google", "receipt", rid, revoke=True)
    assert book.prepare(owner, "google", "receipt", rid, revoke=True) == revoked
    assert adapter.operation(revoked, exists=True)[2] == {"state": "EXPIRED"}
    with pytest.raises(PermissionError):
        adapter.save_url(revoked, obj, key)
    with pytest.raises(PermissionError):
        book.prepare(owner, "google", "receipt", rid, opt_in=True)


def test_wallet_link_scope_and_warranty_reminder(client, shop, wallet):
    book, owner, rid, _ = wallet
    until = (datetime.now(UTC) + timedelta(days=60)).date().isoformat()
    request(client, owner.headers, "wallet/" + rid, {"warranty_until": until}, method="PATCH")
    warranty = book.prepare(owner, "google", "warranty", rid, opt_in=True)
    assert warranty.serial != book.prepare(owner, "google", "receipt", rid, opt_in=True).serial
    h = shop[0]
    cid = person(client, h)
    code = request(client, h, "rewards/issue/" + cid, {"verified_in_person": True})
    lid = request(client, owner.headers, "rewards/claim", {"code": code["code"]})["id"]
    with pytest.raises(PermissionError):
        book.prepare(Session(client, h), "apple", "loyalty", lid, opt_in=True)
    assert book.prepare(owner, "apple", "loyalty", lid, opt_in=True).revision == 1


def fixture_icon(side):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    pixels = (b"\x00" + b"\x21\x69\x5c" * side) * side
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


def certificate(subject, key, issuer=None, parent_key=None):
    now = datetime.now(UTC)
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer.subject if issuer else subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), critical=True)
        .sign(parent_key or key, hashes.SHA256())
    )


def test_apple_pass_signed_manifest_and_voided_replacement(wallet, tmp_path):
    book, owner, rid, token = wallet
    kind, team = "pass.test.example", "0000TEST00"
    icons = {
        "icon.png": fixture_icon(29),
        "icon@2x.png": fixture_icon(58),
        "icon@3x.png": fixture_icon(87),
    }
    adapter = AppleWallet(book, kind, team, icons)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer = certificate(
        x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Fixture")]), ca_key
    )
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name(
        [
            x509.NameAttribute(x509.NameOID.USER_ID, kind),
            x509.NameAttribute(x509.NameOID.ORGANIZATIONAL_UNIT_NAME, team),
        ]
    )
    signer = certificate(subject, key, issuer, ca_key)
    pin = issuer.fingerprint(hashes.SHA256())
    first = book.prepare(owner, "apple", "receipt", rid, opt_in=True)
    with pytest.raises(ValueError):
        adapter.package(first, key, signer, issuer, secrets.token_bytes(32))
    with pytest.raises(ValueError):
        adapter.package(first, ca_key, signer, issuer, pin)
    with pytest.raises(ValueError):
        AppleWallet(book, kind, "OTHERTEAM1", icons).package(first, key, signer, issuer, pin)
    (tmp_path / "fixture.pem").write_bytes(issuer.public_bytes(Encoding.PEM))
    for revoke in (False, True):
        current = book.prepare(owner, "apple", "receipt", rid, revoke=True) if revoke else first
        archive = adapter.package(current, key, signer, issuer, pin)
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            assert set(package.namelist()) == {*icons, "pass.json", "manifest.json", "signature"}
            raw = package.read("pass.json")
            data = json.loads(raw)
            assert data["voided"] is revoke and data["serialNumber"] == first.serial
            assert rid.encode() not in raw and token.encode() not in raw
            manifest = package.read("manifest.json")
            assert json.loads(manifest) == {
                name: hashlib.sha1(package.read(name), usedforsecurity=False).hexdigest()
                for name in [*icons, "pass.json"]
            }
            (tmp_path / "manifest.json").write_bytes(manifest)
            (tmp_path / "signature").write_bytes(package.read("signature"))
            verified = subprocess.run(
                [
                    "openssl",
                    "cms",
                    "-verify",
                    "-binary",
                    "-inform",
                    "DER",
                    "-in",
                    "signature",
                    "-content",
                    "manifest.json",
                    "-CAfile",
                    "fixture.pem",
                ],
                cwd=tmp_path,
                check=True,
                capture_output=True,
                timeout=10,
            )
            assert verified.stdout == manifest
    with pytest.raises(PermissionError):
        adapter.package(first, key, signer, issuer, pin)


def test_owner_withdrawal_invalidates_all_passes_before_provider_retry(wallet):
    book, session, rid, _ = wallet
    passes = [
        book.prepare(session, provider, "receipt", rid, opt_in=True)
        for provider in ("apple", "google")
    ]
    attempts = []

    def send(change, key):
        assert change.revoked
        for old in passes:
            with pytest.raises(PermissionError):
                book.check(old, old.provider)
        attempts.append(key)
        if len(attempts) == 1:
            raise TimeoutError
        return key

    assert book.withdraw(session, rid, ["receipt", "warranty"], send) == {
        "pending": 1,
        "confirmed": 1,
    }
    assert book.withdraw(session, rid, ["receipt"], send) == {"pending": 0, "confirmed": 1}
    assert attempts[0] == attempts[2] and attempts[1] != attempts[0]
    assert book.withdraw(session, rid, ["receipt"], send) == {"pending": 0, "confirmed": 0}
    with pytest.raises(PermissionError):
        book.prepare(session, "apple", "receipt", rid, opt_in=True)
