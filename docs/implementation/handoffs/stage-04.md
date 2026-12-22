# Stage 04 · Identity and APIs

Gate is PARTIAL.

## Implemented or recorded

Argon2 passwords, opaque revocable sessions, merchant memberships, role checks, invitations, consent, privacy requests, audit and validated image uploads are implemented. Core PostgreSQL tenant tables have RLS policies and invoice/history triggers.

Migration 0007 adds staff store lists, invitation scope, provider events and refund events. Tests cover branch restrictions, revocation, cross-store transfers and checkout replay.

## Remaining work

OIDC/PKCE, MFA, account recovery, broader database ownership constraints, privacy fulfillment, malware scanning and platform administration remain. Customer and supplier directories are tenant-wide.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
