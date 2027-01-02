"""No provider credentials. All partner calls terminate inside the test process."""

import base64
import hashlib
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from test_workflows import checkout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations"))
try:
    from provider_trials.identity import SignInTrial, VerifiedIdentity
    from provider_trials.notifications import Device, DeviceTrial, MockPush
    from provider_trials.registration import Decision, RegistrationTrial, ReviewRequest
finally:
    sys.path.pop(0)

ISSUER = "https://id.invalid"
CLIENT = "test-client"
REDIRECT = "https://consumer.invalid/login"


def login(sdk):
    attempt = SignInTrial(ISSUER, ISSUER + "/authorize", CLIENT, REDIRECT, sdk)
    query = parse_qs(urlsplit(attempt.start()).query)
    return attempt, {k: v[0] for k, v in query.items()}


def test_provider_pkce_nonce_binding_logout_and_one_use():
    sdk = Mock()
    attempt, q = login(sdk)
    assert q["code_challenge_method"] == "S256" and "verifier" not in q
    assert q["redirect_uri"] == REDIRECT and q["scope"] == "openid"
    args = dict(state=q["state"], code="one-use", issuer=ISSUER)
    for invalid in ({"state": "unknown"}, {"issuer": "https://other.invalid"}, {"code": ""}):
        with pytest.raises(PermissionError):
            attempt.finish(**{**args, **invalid})
    sdk.exchange_verified.assert_not_called()
    sdk.exchange_verified.return_value = VerifiedIdentity(
        ISSUER, "sub", CLIENT, q["nonce"], int(time.time()) + 15
    )
    assert attempt.finish(**args) == (ISSUER, "sub")
    verifier = sdk.exchange_verified.call_args.kwargs["verifier"]
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert digest.decode().rstrip("=") == q["code_challenge"]
    with pytest.raises(PermissionError):
        attempt.finish(**args)
    sdk.exchange_verified.assert_called_once()
    attempt.logout("test-handle")
    sdk.revoke.assert_called_once_with("test-handle")


def test_provider_wrong_claims_pending_expiry_or_unsigned_identity(monkeypatch):
    sdk = Mock()
    with pytest.raises(ValueError):
        SignInTrial(ISSUER, "https://different.invalid/auth", CLIENT, REDIRECT, sdk)
    for broken in (
        {"subject": ""},
        {"issuer": "other"},
        {"nonce": "other"},
        {"expires_at": 0},
        {"audience": "other"},
        None,
    ):
        attempt, q = login(sdk)
        valid = VerifiedIdentity(ISSUER, "subject", CLIENT, q["nonce"], int(time.time()) + 60)
        sdk.exchange_verified.return_value = replace(valid, **broken) if broken else {}
        with pytest.raises(PermissionError):
            attempt.finish(state=q["state"], issuer=ISSUER, code="sample")
    attempt, q = login(sdk)
    with monkeypatch.context() as patch:
        patch.setattr(time, "monotonic", lambda: float("inf"))
        with pytest.raises(PermissionError):
            attempt.finish(state=q["state"], issuer=ISSUER, code="sample")


def test_content_free_push_opt_in_rotation_owner_boundary_and_withdrawal():
    seen = []

    def record(request):
        seen.append(json.loads(request.content))
        assert request.url.host == "fcm.invalid"
        assert "authorization" not in request.headers and "owner" not in request.content.decode()
        return httpx.Response(200)

    with pytest.raises(TypeError):
        MockPush(None)
    trial = DeviceTrial(MockPush(httpx.MockTransport(record)))
    first = Device("owner", "fcm", "fcm-synthetic-one")
    rotated = replace(first, token="fcm-synthetic-two")
    with pytest.raises(PermissionError):
        trial.register(first, opted_in=False)
    trial.register(first, opted_in=True)
    with pytest.raises(PermissionError):
        trial.register(replace(first, owner="stranger"), opted_in=True)
    trial.register(rotated, opted_in=True)
    assert rotated.token not in repr(rotated)
    assert trial.wake("stranger") == "disabled"
    trial.remove("stranger")
    assert trial.wake("owner") == "accepted"
    trial.remove("owner")
    assert trial.wake("owner") == "disabled"
    assert seen == [
        {
            "message": {
                "token": rotated.token,
                "data": {"action": "refresh"},
                "android": {"ttl": "0s"},
            }
        }
    ]


def test_push_provider_invalid_token_and_backoff():
    for platform, token, refusal in [
        ("apns", "a" * 64, httpx.Response(410, json={"reason": "Unregistered"})),
        (
            "fcm",
            "fcm-synthetic-one",
            httpx.Response(404, json={"error": {"details": [{"errorCode": "UNREGISTERED"}]}}),
        ),
    ]:

        def send(request):
            if platform == "apns":
                assert request.headers["apns-priority"] == "5"
                assert json.loads(request.content) == {"aps": {"content-available": 1}}
            return next(responses)

        responses = iter([httpx.Response(404), httpx.Response(429), refusal])
        trial = DeviceTrial(MockPush(httpx.MockTransport(send)))
        trial.register(Device("owner", platform, token), opted_in=True)
        assert [trial.wake("owner") for _ in range(4)] == [
            "review",
            "retry",
            "unregistered",
            "disabled",
        ]


def test_invoice_review_lost_response_cancellation_and_immutable_snapshot(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    original = invoice["snapshot"]
    snapshot = {**original, "gstin": "36ABCDE1234F1Z1"}
    buyer = "36ABCDE1234F2Z0"
    review = ReviewRequest.from_snapshot(snapshot, buyer)
    assert review.total_minor == 11801 and buyer not in repr(review)
    provider = Mock()
    register = RegistrationTrial(provider, review.seller)
    assert register.check(review, authorized=False).status == "blocked"
    assert register.check(replace(review, seller=buyer), authorized=True).status == "blocked"
    assert register.check(review, authorized=True, cancel_reason="duplicate").status == "blocked"
    provider.submit.assert_not_called()
    provider.submit.side_effect = TimeoutError
    assert register.check(review, authorized=True) == Decision("pending", "LOOKUP_REQUIRED", True)
    with pytest.raises(ValueError):
        register.check(replace(review, fingerprint="changed"), authorized=True)
    provider.lookup.return_value = Decision("acknowledged", "REVIEWED")
    assert register.check(review, authorized=True).status == "acknowledged"
    assert register.check(review, authorized=True).status == "acknowledged"
    provider.submit.assert_called_once()
    provider.lookup.assert_called_once()
    provider.cancel.return_value = Decision("cancelled", "REVIEWED")
    for _ in range(2):
        assert (
            register.check(review, authorized=True, cancel_reason="duplicate").status == "cancelled"
        )
    provider.cancel.assert_called_once()
    assert checkout(client, headers, sale)["snapshot"] == original
    for bad in [
        dict(total_minor=11800),
        dict(gstin="36ABCDE1234F1Z2"),
        dict(lines=[dict(snapshot["lines"][0], cgst_minor=899)]),
        dict(lines=[dict(snapshot["lines"][0], reverse_charge=True)]),
    ]:
        with pytest.raises(ValueError):
            ReviewRequest.from_snapshot({**snapshot, **bad}, buyer)


def test_logout_during_provider_response_invalidates_the_attempt():
    sdk = Mock()
    attempt, q = login(sdk)

    def interrupted(**kwargs):
        attempt.logout("current")
        return VerifiedIdentity(ISSUER, "sub", CLIENT, kwargs["nonce"], int(time.time()) + 60)

    sdk.exchange_verified.side_effect = interrupted
    with pytest.raises(PermissionError):
        attempt.finish(issuer=ISSUER, code="sample", state=q["state"])


def test_invoice_review_no_repeat_on_permanent_failure_or_unrecognized_reply():
    provider = Mock()
    review = ReviewRequest(
        "36ABCDE1234F1Z1",
        "36ABCDE1234F2Z0",
        "A1",
        "2026-04-01",
        "36",
        10000,
        1800,
        11800,
        "synthetic",
    )
    register = RegistrationTrial(provider, review.seller)
    provider.submit.return_value = Decision("failed", "NOT_ELIGIBLE")
    for _ in range(2):
        assert register.check(review, authorized=True).status == "failed"
    provider.submit.assert_called_once()
    with pytest.raises(ValueError):
        register.check(replace(review, issued_on="2027-03-31"), authorized=True)
    later = replace(review, issued_on="2027-04-01")
    provider.submit.return_value = {"untrusted": "response"}
    with pytest.raises(ValueError):
        register.check(later, authorized=True)
    provider.lookup.return_value = Decision("failed", "UNAVAILABLE")
    assert register.check(later, authorized=True) == Decision("pending", "UNAVAILABLE", True)
    assert provider.submit.call_count == 2
