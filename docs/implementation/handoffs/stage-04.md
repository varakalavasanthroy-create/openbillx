# Stage 04 · Identity and APIs

Gate is PARTIAL.

## Implemented or recorded

Argon2 passwords, opaque revocable sessions, merchant memberships, role checks, invitations, consent, privacy requests, audit and validated image uploads are implemented. Core PostgreSQL tenant tables have RLS policies and invoice/history triggers.

Migration 0007 adds staff store lists, invitation scope, provider events and refund events. Tests cover branch restrictions, revocation, cross-store transfers and checkout replay.

## Current revision

The [paired checkout endpoint](../../ops/tenant-devices.md) requires both the operator and the current device. The restricted-role tests exercise revocation, wrong-store rejection and duplicate suppression after a lost response.

REQ-S04-001 and REQ-S04-005 have local evidence for the [business and device workflow](../../ops/tenant-devices.md). Migration 0018 backfills one organization profile per tenant. It adds composite tenant and store references for devices, a one-to-one service credential and account-bound retry records. User sessions and receipt tokens remain separate. Owners manage names, device enrollment and revocation in Settings. The device itself can read a single assigned store identity.

The [ten PostgreSQL cases](../../quality/provisioning-tests.xml) cover unauthorized or stale requests, two simultaneous attempts to consume one pairing code, cross-store restrictions, stale assignments, expired and revoked credentials, secret handling, conflicting payloads and private request pagination. Eight shared cases passed on SQLite. A [browser test](../../../tests/e2e/provisioning.spec.ts) creates and switches between businesses and checks that the old device bearer fails after rotation. Use the [operator procedure](../../ops/deploy.md) before deploying. The [36-table restore](../../quality/postgres-restore.txt) includes paired credential records.

This evidence excludes OIDC, physical terminals, order posting by a device, signed mobile clients and external provider or legal review. Legacy routes accept optional retry keys for compatibility. The owner and device APIs are distinct from the broader service account and webhook requirements. The gate remains PARTIAL.

## Earlier identity checks

[Migration permissions](../../ops/deploy.md) now protect the Alembic version table in the production profile. The restricted staging account can read the current version and has no write access to migration history. Session expiry and logout are rechecked after the account lock. The [0017 policy review](../../security/database-boundaries.md) covers access to sessions, accounts, tenants, staff, invitations, documents and work queues. The production API and worker check effective role privileges on connection. [Twenty-two PostgreSQL checks](../../quality/identity-scope-tests.xml) exercise membership changes, ownership, job isolation and the five-read checkout replay. Use the [upgrade procedure](../../ops/deploy.md) and restore the matching services, PostgreSQL dump and documents together for rollback. Independent review, physical device enrollment and identity provider approval remain open.

The [private receipt store](../../ops/private-receipts.md) saves a resampled or re-encoded image for the signed-in owner. A short-lived ticket and the same authenticated account are required for viewing it. File events have an append-only history. An API cleanup job retries interrupted removals. Malware scanning infrastructure, encrypted deployment volumes and privacy fulfillment still need operator review.

Migration 0013 adds request correlation to new audit and lifecycle records. HTTP request IDs are server-generated. [Access and retention](../../compliance/retention-policy-draft.md) and [delivery semantics](../../../integrations/README.md) document restrictions, retries and acknowledgement. Sensitive identifiers remain private.

Migration 0012 adds encrypted TOTP enrollment, replay protection, one-use backup codes, password recovery and owner-scoped policies. An existing account can accept a matching invitation to a second business. The [operator guide](../../ops/account-security.md) covers the key and revocation rules.

## Earlier work

Mutation requests using a session cookie check the browser origin. Validation errors omit raw submitted values. Migration 0010 adds PostgreSQL wallet, share, budget, request and import policies. Recipient summaries omit private annotations. See the [permission matrix](../../architecture/permissions-matrix.csv).

## Remaining work

OIDC with PKCE, lost-factor support, privacy fulfillment, broader ownership constraints, production malware scanning and platform administration remain. Directories are tenant-wide. Review the complete runtime role and storage boundary.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
