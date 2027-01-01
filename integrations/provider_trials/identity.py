"""One-use OIDC handoff. Only the external SDK verifies signed identity tokens."""

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Protocol
from urllib.parse import urlencode, urlsplit


@dataclass(frozen=True)
class VerifiedIdentity:
    """The SDK must validate signature, key, algorithm, claims and issuer metadata."""

    issuer: str
    subject: str
    audience: str
    nonce: str = field(repr=False)
    expires_at: int


class IdentityProvider(Protocol):
    def exchange_verified(
        self, *, code: str, verifier: str, redirect: str, nonce: str
    ) -> VerifiedIdentity: ...

    def revoke(self, handle: str) -> None: ...


def secure_url(value):
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or "\\" in value
        or any(c.isspace() for c in value)
    ):
        raise ValueError("Supply a pinned HTTPS location without query or fragment")
    return value


class SignInTrial:
    """A single browser session or app login attempt. Never returns OpenBillX credentials."""

    def __init__(self, issuer, authorization_endpoint, client_id, redirect, sdk: IdentityProvider):
        self.issuer = secure_url(issuer)
        self.endpoint = secure_url(authorization_endpoint)
        if urlsplit(self.endpoint).netloc != urlsplit(self.issuer).netloc or not client_id:
            raise ValueError("Check provider and client configuration")
        self.client_id = client_id
        self.redirect = secure_url(redirect)
        self.sdk = sdk
        self.pending = None
        self.lock = Lock()
        self.generation = 0

    def start(self):
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            self.generation += 1
            self.pending = (state, verifier, nonce, time.monotonic() + 300)
        return (
            self.endpoint
            + "?"
            + urlencode(
                {
                    "scope": "openid",
                    "response_type": "code",
                    "client_id": self.client_id,
                    "redirect_uri": self.redirect,
                    "nonce": nonce,
                    "state": state,
                    "code_challenge_method": "S256",
                    "code_challenge": challenge.rstrip(b"="),
                }
            )
        )

    def finish(self, *, state: str, code: str, issuer: str) -> tuple[str, str]:
        with self.lock:
            if (
                self.pending is None
                or issuer != self.issuer
                or not code
                or len(code) > 4096
                or not state.isascii()
                or not secrets.compare_digest(self.pending[0], state)
            ):
                raise PermissionError("Unrecognized login response")
            _, verifier, nonce, expires = self.pending
            generation = self.generation
            self.pending = None
        if time.monotonic() >= expires:
            raise PermissionError("Begin a new sign-in")
        claims = self.sdk.exchange_verified(
            code=code, verifier=verifier, redirect=self.redirect, nonce=nonce
        )
        if (
            not isinstance(claims, VerifiedIdentity)
            or claims.issuer != self.issuer
            or claims.audience != self.client_id
            or claims.nonce != nonce
            or type(claims.expires_at) is not int
            or claims.expires_at <= time.time()
            or not claims.subject
            or len(claims.subject) > 255
            or not claims.subject.isascii()
        ):
            raise PermissionError("Unusable provider identity")
        with self.lock:
            if generation != self.generation or time.monotonic() >= expires:
                raise PermissionError("Cancelled or expired sign-in")
            return claims.issuer, claims.subject

    def logout(self, handle: str):
        with self.lock:
            self.pending = None
            self.generation += 1
        if handle:
            self.sdk.revoke(handle)
