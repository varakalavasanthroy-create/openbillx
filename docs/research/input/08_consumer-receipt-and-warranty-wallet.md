# Stage 08 of 14 — Consumer receipt and warranty wallet

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Create a private cross-store receipt, warranty, expense and family sharing system accessible on web and later mobile.

**Inputs:** Stages 4–7; report sections 3.1, 3.3, 7, 12, 15, 25. Secure receipt claim protocol and file storage.

**Prerequisite:** Stage 7 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Consumer identity and receipt collection
- Model consumer-owned wallet, wallet receipt copy, original issuer reference, uploaded document, receipt line, category, tag, attachment and source provenance. A merchant-issued receipt is immutable and distinguishable from user-entered or OCR-derived records. Do not allow merchant edits to unrelated consumer notes. Create secure token claim flow with explicit user action and deduplication; prevent claiming another consumer’s private receipt.
- Implement manual entry, camera/file upload endpoint, PDF/image validation, secure object storage and import review. Restrict file size/type and scan or quarantine suspicious uploads. Stage 10 adds AI; here provide manual correction and typed extraction interface. Generate SHA-256 exact duplicate check and tentative normalized fingerprint; never automatically discard distinct purchases based on fuzzy match.
- Build receipt list, search by merchant/date/amount/item/category, filters, sorting, detail, download and user annotations. Use tenant/consumer scoped search indexes or PostgreSQL full text with authorization. Add offline cache policy, revocation and sync contracts for mobile. Do not request blanket SMS/email access; user-initiated imports only unless a separately approved consent integration exists.

### 2. Warranty, return and subscriptions
- Model warranty record linked to receipt line, product serial, purchase date, duration, end date, source, confidence, proof attachment, retailer contact and claim status. Distinguish warranty vs return window; allow user confirmation, edit, snooze, reminder settings and export. Never infer a guaranteed coverage period without evidence.
- Implement reminders with timezone, calendar rules, durable jobs, idempotent send and notification preferences. Track return deadline and completed returns. Add subscription records with merchant, renewal date, recurrence, amount and confirmation; flag inferred subscriptions rather than auto-create obligations.

### 3. Expenses, budgets and family
- Build expense categories, rules, splits by item/percentage/amount, monthly budgets, transaction filters, charts and CSV export. Handle refunds, multiple currencies and unknown exchange rates explicitly; no sum across currencies without labeled conversion. Support family/group membership invitations and granular receipt sharing; default private, revoke access, audit sharing. No public discoverability.
- Build split bill expense obligations and settlement status (not money movement). Support rounding residuals, unequal shares, tax/tip distribution and reconciliation. Payment integration comes in Stage 11; mark pending until verified.
- Provide consumer rewards view based on merchant-specific loyalty, preference management, export and deletion. PWA installability, accessibility, responsive layouts and service worker cache rules: no shared-cache sensitive receipt data. Clear private local data on logout according to documented policy. Support receipt import without merchant participation.

### 4. Interoperability and trust
- Define canonical JSON schema for portable receipts with issuer provenance, line totals, taxes and signature/verification metadata. Export data in documented format; distinguish user edits and issuer-authenticated data. Implement QR verification endpoint with minimal disclosure. Stage 12 handles Wallet passes as optional provider integrations.

## Required deliverables

- `services/api/modules/wallet/, expense/, warranties/, sharing/, reminders/`
- `apps/web/features/wallet/, expenses/, warranties/, groups/`
- `packages/receipt-schema/ and packages/mobile-core/wallet/`
- `docs/architecture/receipt-provenance.md, consumer-sharing.md, export-schema.md`
- `tests/e2e/consumer-wallet.*`

## Mandatory verification cases

- Claim same receipt twice; cross-consumer token misuse, expired claim, invalid upload and revoked family membership rejected.
- Budget/split/refund calculations use exact totals; verify multi-currency separation and rounding residuals.
- Warranty reminders respect timezone, user edits, opt-out and duplicate job replay.
- Export/deletion tests, PWA cache isolation, wallet search authorization and upload quarantine.

## Stage acceptance gate

Consumer can claim, upload, organize, search and export receipts, track warranties and budgets, and securely share/split bills; OCR and payment rails are pending their designated stages.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
