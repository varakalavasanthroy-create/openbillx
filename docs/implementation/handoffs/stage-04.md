# Stage 04 · Identity and APIs

Gate is PARTIAL.

## Implemented or recorded

Argon2 passwords, opaque revocable sessions, merchant memberships, role checks, invitations, consent, privacy requests, audit and validated image uploads are implemented. Core PostgreSQL tenant tables have RLS policies and invoice/history triggers.

## Remaining work

OIDC/PKCE, MFA, account recovery, store-scoped permissions, complete database ownership constraints, encrypted storage, privacy request fulfillment, malware scanning and platform-admin tooling remain. RLS is verified for core product scope only.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
