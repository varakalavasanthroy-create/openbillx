# Stage 05 of 14 — Digital receipts, GST billing and POS

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Deliver the working billing engine, native POS checkout, offline-safe invoice issuance and private digital receipt delivery.

**Inputs:** Stage 4 core APIs; report sections 2, 7, 12, 15, 20, 25. Stage 2 approved renderer and sync design.

**Prerequisite:** Stage 4 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Financial domain model and rules
- Model product/SKU, tax category, HSN/SAC, unit, price list, cart, discount, invoice, invoice line, tax breakdown, tender, receipt version, credit/debit note and return. Snapshot product descriptions/prices/rates at issuance. Store money in minor units or Decimal and document rounding policy with examples for line vs invoice rounding, inclusive/exclusive taxes and discounts.
- Verify official GST rules, registration/turnover/category applicability, invoice numbering and mandatory fields, place of supply, reverse charge, tax exemptions, HSN/SAC and e-invoicing applicability. Store versioned effective-dated tax rules rather than fixed universal rates. Build fixtures for intra-state, inter-state, mixed tax, exempt, zero-rated, partial refund, rounding boundaries and invalid GSTIN. Do not promise legal compliance before qualified review.
- Define draft → validated → issued → partially refunded/refunded/voided transitions. Lock issued contents and assign immutable numbers; corrections use legally permitted documents and audit trail. Implement idempotent issuance, concurrent checkout protection, fiscal-year store/device sequence policy and duplicate prevention. Separate invoice and payment status; a QR display does not prove settlement.

### 2. Checkout and offline operation
- Implement catalog search, barcode mapping, quantity edits, discounts with permission, tax preview, tender selection (cash, recorded external, sandbox), receipt confirmation, shift context and return selection. Build web POS UI with keyboard shortcuts, accessible totals and clear online/offline state. Use API authoritative validation and shared golden test vectors for Dart/TS/Python.
- Use local SQLite with transactional outbox and per-device idempotency, stock conflict handling, sync cursors, retry with jitter and server acknowledgments. Avoid last-write-wins for issued invoices or financial ledgers. If offline legal issuance cannot be established, show provisional sale/draft and finalize online under documented policy. Distinguish local print from server-issued receipt.
- Implement QR receipt claims: high entropy, scoped opaque token, configurable expiry, revocation, no phone requirement, no sensitive details encoded directly. Display claim link only for authorized receipt delivery. For offline use, clearly show when server receipt is not yet reachable; provide a safe local copy fallback. Prevent enumeration, cache leakage and cross-user claim theft.

### 3. Receipt engine and communication adapters
- Generate immutable PDF/HTML receipt snapshots with GST fields as applicable, currency, localized fonts, 58/80mm templates and accessible mobile view. Validate fonts and layout with long names, Indic scripts, discounts, totals and multi-page bills. Provide authenticated merchant reprint and public token-scoped view; no public list endpoints.
- Implement delivery preference and consent check, durable notification outbox, WhatsApp utility template adapter (official Meta API), email and SMS interfaces, delivery status, retry limits and duplicate suppression. Use local mail/test sink, no real dispatch without approved credentials. Separate promotion from transactional messages. Add app-free QR fallback independent of paid services.
- Build buyer GSTIN request flow as a merchant-reviewed, legally compliant correction request; never silently convert an issued B2C invoice into B2B. Integrate IRP interface with sandbox/test contracts and explicit pending status if real credentials unavailable. Version API contracts and webhooks (`invoice.issued`, `receipt.claimed`, `invoice.corrected`).

## Required deliverables

- `services/api/modules/billing/, tax/, receipts/, pos/, notifications/`
- `packages/tax-engine/ and golden monetary fixtures; packages/receipt-engine/`
- `apps/web/routes/pos/, receipts/, invoices/; packages/mobile-core/sync/`
- `integrations/whatsapp/, email/, sms/, irp/`
- `docs/compliance/gst-rule-matrix.md, invoice-lifecycle.md, offline-numbering.md`

## Mandatory verification cases

- Run exact tax/rounding golden vectors; verify no duplicate invoice numbers under concurrency and replay.
- Offline sale, reconnect twice, server conflict, crash recovery and outbox retry preserve totals and no duplicate documents.
- Test expired/revoked QR, unauthorized receipt access, PDF snapshot integrity, and safe correction/refund state transitions.
- Confirm missing provider credentials cause explicit pending/disabled states, never delivered/paid.

## Stage acceptance gate

Core checkout, invoice, receipt PDF/web viewer and QR work end to end locally with accurate audited totals. Offline/legal issuance and paid rails have separate tested or blocked states.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
