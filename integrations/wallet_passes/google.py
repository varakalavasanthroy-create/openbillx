"""Google Wallet generic object operations for an existing issuer class."""

import base64
import re
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from .registry import KINDS, canonical


def _label(value):
    return {"defaultValue": {"language": "en-US", "value": value}}


def _encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


class GoogleWallet:
    def __init__(self, registry, class_id, account, domain):
        if not re.fullmatch(r"[0-9]{1,24}\.[A-Za-z0-9_-]{1,64}", class_id):
            raise ValueError("Expected a configured generic pass class")
        if not re.fullmatch(r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com", account):
            raise ValueError("Service account identity required")
        if len(domain) > 253 or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain
        ):
            raise ValueError("Expected the approved website hostname")
        self.registry = registry
        self.class_id = class_id
        self.account = account
        self.domain = domain

    def object_id(self, snapshot):
        return self.class_id.split(".")[0] + ".obx_" + snapshot.serial

    def operation(self, snapshot, *, exists):
        """Return the REST operation only. The caller owns provider authorization."""
        self.registry.check(snapshot, "google")
        if type(exists) is not bool:
            raise ValueError("Check the provider object first")
        root = "https://walletobjects.googleapis.com/walletobjects/v1/genericObject"
        oid = self.object_id(snapshot)
        if snapshot.revoked:
            if not exists:
                raise ValueError("No provider object to expire")
            return "PATCH", root + "/" + oid, {"state": "EXPIRED"}
        fields = {
            "state": "ACTIVE",
            "cardTitle": _label("OpenBillX"),
            "header": _label(KINDS[snapshot.kind]),
            "validTimeInterval": {"end": {"date": snapshot.end}},
        }
        if exists:
            return "PATCH", root + "/" + oid, fields
        return "POST", root, {"id": oid, "classId": self.class_id, **fields}

    def save_url(self, snapshot, confirmed, key):
        """Sign only an existing active object confirmed by a trusted API response."""
        self.registry.check(snapshot, "google")
        oid = self.object_id(snapshot)
        if (snapshot.revoked or confirmed.get("id") != oid
                or confirmed.get("classId") != self.class_id or confirmed.get("state") != "ACTIVE"):
            raise PermissionError("Confirm the active provider object before signing")
        if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise ValueError("Use the issuer service account RSA signing key")
        now = int(time.time())
        claims = {
            "iss": self.account, "aud": "google", "typ": "savetowallet",
            "iat": now, "exp": min(now + 300, snapshot.expires), "origins": [self.domain],
            "payload": {"genericObjects": [{"id": oid}]},
        }
        signed = _encode(canonical({"alg": "RS256", "typ": "JWT"})) + b"." + _encode(canonical(claims))
        signature = key.sign(signed, padding.PKCS1v15(), hashes.SHA256())
        self.registry.check(snapshot, "google")
        return "https://pay.google.com/gp/v/save/" + (signed + b"." + _encode(signature)).decode()
