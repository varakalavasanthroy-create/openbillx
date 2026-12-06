# Stage 04 of 14 — Database, authentication and core APIs

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Implement secure tenant-aware persistence, identity, authorization, consent, audit and versioned API foundation.

**Inputs:** Stage 3 running baseline; Stage 1 personas and requirements; report sections 14, 19 and 20.

**Prerequisite:** Stage 3 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

## Operating contract — applies to this stage

Act as a principal software engineer, product architect, security engineer, QA lead and open-source maintainer working directly in the project workspace. Build an independent, original Billbox-inspired retail ecosystem, not a copy of proprietary code, branding or protected assets. The final scope includes web/PWA, merchant and consumer Android/iOS apps, admin, POS bridge, APIs and self-hosting, with traceability to all 68 entries in the research report. An MVP is only a checkpoint, not the final product.

### Before changing code
- Read `Open_Source_Billbox_Alternative_Research_Report.md` in full (including sections 3, 4, 7, 8–12, 18–20, 22 and 25). Treat it as research input, not verified truth. Compare with the master guide and previous stage handoff. If the report is missing, record the blocker, use available requirements and do not fabricate competitor evidence.
- Inspect working directory, Git status, branch, existing files, lockfiles, runtime versions, available tools, OS and previous test logs. Do not overwrite user changes or reset history. Use the existing architecture unless a documented ADR establishes a need to change it.
- Read `AGENTS.md`, `docs/implementation/status.md`, `docs/requirements/traceability.csv`, `docs/architecture/adr/`, and `docs/implementation/handoffs/` if present. Create missing tracking files as needed. Reconcile actual code with previous claims, including failed tests.
- Define a task plan with requirement IDs, affected modules, dependencies, migration impact, security risks, tests and rollback. Resolve dependencies before implementation; do not silently remove any final-scope requirement.
- Check official documentation and actual LICENSE files at pinned versions before adding packages, models or datasets. Log URL, version/commit, date checked, SPDX/license terms, redistribution and SaaS/mobile constraints. Do not hard-code time-sensitive legal thresholds or unverified model/version claims. Record unverified facts explicitly.

### Engineering rules
- Prefer a modular monolith, PostgreSQL, versioned REST/OpenAPI contracts, Next.js/TypeScript web and shared Flutter/Dart apps. Apache-2.0 is the proposed core license, subject to compatibility. Use adapters for external systems; choose one viable solution per job. Optional integrations must not be required for local operation.
- Preserve precise monetary calculations (integer minor units or fixed precision decimal; never binary float for money), currency, timezone, tenant and authorization boundaries. Use migrations; never silently rewrite issued financial records. Model exceptions and failure states explicitly. Do not use real customer records for tests.
- Enforce tenant isolation server-side, least privilege, parameterized queries, safe uploads, data minimization, appropriate consent and retention, secret redaction and accessible UI. Use synthetic fixtures. For AI, treat documents and model outputs as untrusted, validate structured results and require user confirmation before financial changes.
- Use lawful public research, authorized test environments, official APIs and open-source code. No authentication bypass, private API extraction, credential harvesting, copying competitors' protected source or assets, or unsolicited marketing. Only test security on systems owned by or explicitly authorized for this project.
- No fake production success. Implement local/test adapters with conspicuous sandbox labels; real external services require credentials, approval and separate end-to-end verification. Never publish, deploy, send real messages, charge money or upload private data without authorization. Do not commit secrets or generated private keys.
- Write actual code and tests for implementation stages. Do not stop at architecture or scaffolding if functional work is possible. If an environment capability is missing, implement testable portions and record exact commands and blockers; do not claim a build or test passed when it did not run.

### Required end-of-stage evidence and handoff
1. Run affected formatting, lint, typecheck, unit, integration and end-to-end checks using actual repository commands. Record command, exit status, tool version, environment, and summarized results. Include negative cases, permission checks and regression tests. Fix failures attributable to this work; report unrelated failures separately.
2. Update `docs/requirements/traceability.csv` with requirement ID, competitor IDs, source evidence, module, platform, implementation paths, test IDs, license/dependency, status and blocker. Status values: not_started, in_progress, implemented, tested, external_credentials, regulatory_approval, blocked, not_applicable (justified). `tested` requires recorded passing evidence; platform status must be separate.
3. Update `docs/implementation/status.md` and create `docs/implementation/handoffs/stage-XX.md` with changes, design decisions, migrations, test evidence, verified vs unverified findings, open risks, external setup, exact reproduction commands and next-stage prerequisites. Update ADRs, README, API docs, SBOM/license records as affected. Preserve unresolved scope in the backlog.
4. Give a concise final report: completed requirement IDs, changed paths, tests passed/failed/not run, remaining gaps, external dependencies, and whether the stage gate is PASS, PARTIAL or BLOCKED. Do not automatically advance to the next stage or claim production readiness. Make a local commit only if explicitly authorized; do not push without approval.


## Stage-specific implementation instructions

### 1. Model identities and data boundaries
- Define merchant tenant, organization, store, user, membership, role, invitation, device and service credential; separate consumer identity from tenant membership. Use opaque IDs, unique constraints, UTC timestamps and tenant-scoped composite foreign keys. Define public receipt access as a narrowly scoped token, not a tenant login.
- Implement versioned migrations for tenant, store, membership, role/permissions, consent events, audit events, idempotency records and outbox. Plan invoice, inventory, customer, wallet and payment schemas without prematurely creating unneeded tables. Add indexes for tenant/store/time and efficient pagination. Use RLS or equivalent defense-in-depth with testable DB role setup; avoid bypass by owner/service accounts.
- Define role matrix for owner, manager, cashier, inventory clerk, accountant, support, consumer and platform admin. Admin access is separately controlled, audited and not a blanket cross-tenant bypass. Test invitation expiry, disabled users, membership switching and store-scoped access.

### 2. Authentication, authorization and API
- Integrate chosen OIDC/auth provider with PKCE for mobile, secure cookie/session for web where appropriate, token validation (issuer, audience, expiration), refresh/revocation and rate limits. Use provider-native recovery and MFA options. Do not implement insecure homemade password storage. Implement authenticated onboarding and invitation flow; no open role escalation.
- Build `/api/v1/tenants`, `/stores`, `/memberships`, `/me`, `/devices`, `/consents`, `/privacy-requests` and audit query endpoints as appropriate. Derive tenant context from validated membership, never trust arbitrary tenant headers. Use consistent pagination, typed errors, validation and OpenAPI. Add idempotency keys for retryable mutations bound to tenant, user and request hash; reject reuse with different payload.
- Add structured audit records for actor, action, resource, tenant, timestamp and redacted metadata. Append-only protections with documented retention and access; never store secrets or unnecessary raw PII. Add correlation IDs and transactional outbox with retry/replay semantics.

### 3. Privacy and storage
- Build consent ledger for purpose, lawful basis where applicable, policy version, channel, timestamp and withdrawal. Separate receipt delivery from marketing. Verify applicable child/privacy requirements from official sources and document unresolved interpretations. Provide export/deletion request lifecycle with identity verification and retention/legal hold exceptions. Do not claim legal certification.
- Implement private document object storage interface with tenant/consumer ownership, random object identifiers, MIME and size restrictions, checksum, short-lived signed retrieval, malware scanning hook, metadata and deletion jobs. Use local adapter for tests. Audit file access and prevent cross-tenant lookup.
- Define event schemas (`tenant.created`, `consent.changed`, `membership.revoked`) and reliable at-least-once delivery with deduplication. Avoid PII in telemetry. Define backup and migration rollback procedures.

### 4. Frontend connection
- Connect web and Flutter authentication, tenant/store switching, loading/error/expired session states and role-aware route guards. Server checks remain authoritative. Add account settings and privacy request scaffolds with real API calls. Use synthetic seeded tenant A/B and consumer fixtures to prove segregation.

## Required deliverables

- `services/api/modules/identity/, tenancy/, authorization/, consent/, audit/, storage/`
- `services/api/migrations/ and tests/`
- `packages/api-client/, packages/mobile-core/auth/`
- `docs/architecture/erd.md, permissions-matrix.csv, event-catalog.md`
- `docs/compliance/data-map.md, consent-design.md, retention-policy-draft.md`

## Mandatory verification cases

- Tenant A cannot read/write tenant B via API, DB, file URL, pagination, search or forged headers.
- Verify role escalation rejected, expired/revoked sessions, invitation replay, idempotent mutation and conflicting payloads.
- Verify consent withdrawal, export/deletion request flow, redacted audit, malicious upload rejection and signed URL expiry.
- Run migrations on empty and prior DB; test concurrent operations and rollback strategy.

## Stage acceptance gate

Identity, tenant isolation, core APIs and privacy controls have passing positive and negative tests. Any unconfigured identity provider or policy verification is explicitly blocked, not simulated as production-ready.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
