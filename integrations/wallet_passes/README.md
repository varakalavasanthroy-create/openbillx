# Opt-in Wallet pass adapters

Use this optional library only in a protected operator process. It reads from a configured OpenBillX API. It does not call Wallet providers, register devices, expose a signing endpoint or send push notifications. The hosted applications have no pass credentials. Keep the existing private receipt QR and PDF available without a Wallet account.

## Record ownership

Initialize one `Registry(private_path, deployment_key, origin)` per deployment in a restricted directory. Use an independently generated secret of at least 32 bytes and a fixed HTTPS API origin. Keep the registry and key together through backups and recovery. Changing the key requires a controlled migration. An empty replacement registry cannot enforce previous withdrawals.

Use a separate authenticated HTTP client per user with a fixed base URL, TLS verification enabled and a short timeout. Neither the destination nor the credentials come from the pass request. The trusted application obtains the user's separate request for each pass. It must enforce session binding, CSRF protection, rate limits and auditable consent before calling this library.

```python
from wallet_passes.registry import Registry
from wallet_passes.google import GoogleWallet

book = Registry(private_path, deployment_key, api_origin)
item = book.prepare(client, "google", "receipt", wallet_record_id, opt_in=consented)
adapter = GoogleWallet(book, approved_class_id, service_account_email, website_hostname)
method, url, payload = adapter.operation(item, exists=object_exists)
```

An existing receipt must be issuer-linked. A warranty pass indicates a reminder on that receipt and provides no warranty guarantee. A loyalty pass requires a rewards link owned by the current user. None of these passes can spend points, transfer value, verify a purchase or claim another user's receipt. Public fields contain a generic category, brand, expiry and an opaque identifier. The category and update time can still reveal information. Include that disclosure in the consent screen. Do not store receipts, bearer tokens, balances, signing keys or save links in logs.

Use `prepare` again for a user-requested refresh. To withdraw, call it with the same provider, kind and record ID and `revoke=True`. The original owner can withdraw after a source disappears. A later refresh is denied. Each existing pass has a stable serial and each operation has a revision. The registry rejects stale snapshots. Serialize downstream submissions per pass, recheck the revision before submission, retain an audited retry queue and reconcile provider state after an interruption. A local revision records requested state only. A production integration also needs source deletion and account closure propagation.

## Google Wallet

Use a previously provisioned generic class and approved origins. Obtain existence and ownership from a trusted Wallet Objects response. Confirm issuer and class before applying the returned operation. After the object is active, `adapter.save_url(item, confirmed_object, signing_key)` creates a short-lived RS256 save assertion for its ID. Use a protected signing environment. Never accept provider confirmations from a browser. The revocation operation sets the object to EXPIRED. Check provider behavior on a registered device. The JWT lifetime alone cannot retract a previously saved object.

The [official Google Wallet Python example](https://github.com/google-wallet/rest-samples/blob/04ef778e7f805f5df46ec124415fabc0f53be556/python/demo_generic.py) and [generic object reference](https://developers.google.com/wallet/generic/rest/v1/genericobject) describe the API. The sample repository uses Apache-2.0. This adapter uses the project's existing Python dependencies.

## Apple Wallet

Configure `AppleWallet(book, pass_type, team, icons)` with three reviewed PNG assets named icon.png, icon@2x.png and icon@3x.png at 29, 58 and 87 pixels square. Call `package(item, key, signer, intermediate, trusted_fingerprint)` for a snapshot prepared with provider apple. Supply an RSA Pass Type ID key and its X.509 certificate, the correct WWDR intermediate and an independently verified SHA-256 fingerprint as bytes. Validate Apple trust, entitlement, certificate purpose and revocation independently. Only use approved assets without metadata. The library checks icon headers and dimensions.

The pass archive includes a detached CMS signature. A replacement reuses the serial. A revoked replacement sets voided and an expired date. Active packages have a lifetime of at most one day. Replacements require an authorized delivery channel. No PassKit web service or remote removal is enabled. See [Apple's package guidance](https://developer.apple.com/documentation/walletpasses/building-a-pass) and the [MIT-licensed package format reference](https://github.com/alexandercerutti/passkit-generator/blob/428074f870451c892371bf4daf52e9fc13776663/src/Signature.ts). No upstream code or new SDK is bundled.

## Rehearsal

With the locked Python environment and OpenSSL available, run `PYTHONPATH=services/api pytest -q tests/test_wallet_passes.py` from the repository root against the disposable test database. The suite creates temporary keys and certificates, verifies the detached signature with OpenSSL, verifies Google assertions with the generated public key, and exercises both ownership and the QR and PDF fallback. No provider account or network access to a Wallet service is necessary. Synthetic signature verification cannot establish provider acceptance, policy approval or physical device behavior.
