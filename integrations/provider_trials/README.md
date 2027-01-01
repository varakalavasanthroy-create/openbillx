# Provider handoff tests

These optional modules are outside the application. They receive synthetic accounts and disposable provider doubles in [the test harness](../../tests/test_provider_trials.py). They have no public routes, account linking, persistent token store or production configuration. No destination has been authorized. All three live gates are **EXTERNAL_GATE_BLOCKED**.

```sh
PYTHONPATH=services/api .venv/bin/pytest -q tests/test_provider_trials.py tests/test_credit_rehearsal.py
```

## Sign-in and sign-out

Use one SignInTrial per application login attempt. The authorization endpoint, issuer, HTTPS callback and client ID come from fixed operator configuration. The trial creates independent state and nonce values, uses S256 PKCE, and consumes a matching callback once within five minutes. A newer login or logout invalidates an in-flight exchange. A successful trial returns only the issuer and subject. Email, permission claims and caller-supplied roles cannot create a session or grant merchant access.

The IdentityProvider implementation must verify signed tokens with an audited OIDC SDK against trusted discovery and key data. The SDK must enforce the allowed algorithms, audience, time bounds and nonce before constructing VerifiedIdentity. The tests supply a fake SDK and exercise the additional checks on its return value. Production requires a registered client, exact web and mobile redirects, encrypted platform storage, secure account linking, refresh rotation, revocation and rate-limit tests. Never deserialize arbitrary callback JSON as VerifiedIdentity.

## Device notifications

DeviceTrial models a single installation. Supply the account ID from the authenticated session, obtain consent, register the opaque token and replace it after rotation. Remove the binding before account changes, sign-out or permission withdrawal. The token formats are deliberately narrow test profiles. A permanent provider response indicating an unregistered token clears the binding. Throttling or a transport failure returns retry for a later attempt with a fresh consent check. A bare 404 requires review.

MockPush requires httpx.MockTransport. Both provider destinations use reserved test domains. FCM gets a data-only refresh request and APNs gets a background wakeup. Neither request contains receipt content, a receipt link, a device owner's identifier or a deadline. The wallet must reauthenticate and retrieve its own current inbox. The existing in-app deadline worker continues independently of these tests. Before enabling device delivery, provision each platform, validate endpoint and application ownership, store encrypted tokens with revocation timestamps and test an actual signed build with permission changes, retries and shared devices.

## GST registration review

ReviewRequest.from_snapshot checks a domestic INR example, both GSTIN checksums, seller state, item tax splits, cess and paise totals. It rejects reverse charge for specialist review. The buyer identifier stays outside the issued snapshot. A RegistrationTrial binds an authorized seller to the invoice number and Indian financial year. A changed request for that identity requires a separate correction process. An ambiguous submission requires a status lookup. A terminal failure or successful cancellation cannot trigger blind resubmission. The test verifies an actual synthetic POS checkout remains unchanged.

The local record is volatile. An acknowledged mock decision has no legal effect. The module generates no IRN, signed QR code, credit note or tax filing. An authorized tax specialist must review eligibility, series, dates, parties, HSN, addresses, permitted corrections, cancellations and applicable deadlines. The selected IRP adapter must map the official versioned document, verify signed responses, persist attempts and protect buyer data before live use. Provide the approved partner sandbox and complete cancellation, correction and recovery checks against that service.

## Separate accounting trial

The [closed-loop credit exercise](../../scripts/gift_credit_rehearsal.py) tests liability entries and rejects duplicate or excessive use in memory. It does not change customer balances, accept payments or issue redeemable credit. Obtain accounting and legal approval before implementing a merchant programme.
