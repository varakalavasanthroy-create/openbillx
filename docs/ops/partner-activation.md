# Provider activation boundaries

Every production integration below is **EXTERNAL_GATE_BLOCKED**. The [configuration inventory](../../.env.production.example) names the operator inputs. Only variables explicitly mapped by Compose reach the runtime. Blank placeholders document missing inputs. They do not enable a provider. Store per-merchant credentials in a managed secret store, never in source, logs, mobile apps or tickets. Use separate test and production accounts, retain the authorization record and designate a revocation owner before enabling a transport.

## Identity and privacy

Register exact HTTPS redirects at the issuer. Review OIDC_ISSUER, OIDC_CLIENT_ID and OIDC_REDIRECT_URI against discovery metadata. Inject a signature-verifying SDK into [the login trial](../../integrations/provider_trials/identity.py). Test state, nonce, S256, issuer, audience, stale responses, refresh rotation and revocation. Do not turn returned subjects into accounts based on email or provider roles. Keep the current login until platform and identity reviews pass. Provision KMS_KEY_ID and rehearse key rotation and recovery on a disposable encrypted copy. Obtain a lawful-basis, age, retention, hold and processor review before automating erasure.

## Receipt delivery

Run the [local delivery tests](../../tests/test_engagement.py) before connecting the approved utility template. Verify opt-in, template purpose, destination binding, opt-out and expiry immediately before dispatch. The WhatsApp adapter requires the version, phone ID, utility template and access token. Keep WHATSAPP_ENABLED false until the merchant approves a provider test recipient. Use a distinct WHATSAPP_APP_SECRET for X-Hub-Signature-256. The [status inbox](../../integrations/provider_trials/delivery.py) accepts only authenticated batches matching the configured sender and previously bound message IDs. It enforces a five-minute timestamp window, ignores repeated and regressive states and rolls back mixed-invalid batches. A failed status requires review before sending a new message. A receipt link is never an advertising opt-in.

Validate approved DLT entity and template IDs and the provider's authentication scheme before replacing the SMS sink. Review SMTP routing, sender verification and bounces separately. Test FCM project ownership and an APNs team, key and topic on opt-in devices. Verify sign-out, rejection, token change and permission withdrawal on both platforms. No live SMS, push or email transport is wired by these settings. Failed testing requires disabling dispatch, revoking test credentials and reconciling ambiguous provider responses before retry.

## Tax and money

Obtain qualified review of seller registration, place of supply, classifications, effective dates, applicability, turnover and correction deadlines. Link the merchant's authorized GSTIN and client credentials to the IRP sandbox. Test failure, lookup after loss, cancellation, unrecognized replies and corrections with the [registration trial](../../integrations/provider_trials/registration.py). A correction request cannot change an issued invoice. No local code generates an IRN.

Verify separate Razorpay or Cashfree merchant accounts and webhook keys. Check the raw signature before decoding payment data. Reconcile signed candidates to a provider report before treating a payment as confirmed. The [review book](../../integrations/provider_trials/settlement.py) stores no payment credentials. Use a private file per merchant. Confirm the VPA directly with the merchant and acquiring bank before constructing a UPI payment link. A scanned QR or opened app never constitutes settlement. Check mismatched paise, stale callbacks, duplicated bank references and refund timeouts. Reconcile held reservations manually. Never retry ambiguous refunds automatically. No payment, gift value or payout is authorized by these trials.

## Passes and aggregators

Enable [pass signing](../../integrations/wallet_passes/README.md) only after issuer onboarding, protected certificate storage and physical update and revocation trials. Verify vendor-specific versions, direction, scopes and conflict ownership before enabling any [data exchange](../../integrations/README.md). Validate the regulated partner, consent scope, expiry and revocation with the [synthetic AA workflow](../../integrations/account-aggregator/README.md). Revoke integrations separately from merchant sessions. Retain only authorized reconciliation evidence.
