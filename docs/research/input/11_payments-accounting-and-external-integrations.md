# Stage 11 of 14 — Payments, accounting and external integrations

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Implement trustworthy payment reconciliation and accounting with optional licensed-provider adapters and interoperable APIs.

**Inputs:** Stages 4–10, invoice/payment states, consent and approved integrations; report sections 3.2–3.3, 12, 18–20, 25.

**Prerequisite:** Stage 10 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Payment model and external rails
- Define payment intent, attempt, external transaction reference, settlement, refund, reconciliation record, tender allocation and webhook event. Separate sale from payment authorization/capture/settlement. Use exact amounts/currency, idempotency and unique provider references. Never store card PAN/CVV, UPI PIN or banking credentials; never pool customer funds or act as unlicensed payment intermediary.
- Verify current RBI/NPCI, gateway and app-store policies. Integrate merchant-owned UPI QR and official gateway sandbox via provider interface (create intent, status, refund, reconcile). Generate correct QR payload from validated merchant configuration; displaying QR or launching UPI intent is not proof of payment. Use authoritative verified server callback or clearly labeled manual recording with audit.
- Implement signed webhook verification using provider-specific raw body rules, replay prevention, dedup, out-of-order event handling, idempotent transitions and dead-letter/reconciliation. Provide timeout/cancel/partial payment/refund paths, mismatch review and settlement report imports. Protect credentials with secret store and rotation; never log raw sensitive payloads.
- Add bill split payment links/settlement records only through permitted integrations; support UPI intent where officially supported and sandbox/manual fallback. Do not generate unsupported collect flows. Subscription metering and invoicing for merchant SaaS are separate from checkout payments. Keep no-paid-service core.

### 2. Accounting correctness
- Design chart of accounts, journal entry/lines, accounting periods, opening balance, tax liabilities, receivables, payables, cash/bank, inventory cost and sales/refunds. Use double-entry posting with balanced debits and credits per currency and immutable journal entries. Reversals instead of edits. Define posting rules for invoice, tender, return, discount, tax, supplier receipt, payment and refund; review with accountant where available.
- Build transactional event posting with idempotency; test partial payments, credit/debit notes, accrued vs cash basis display, period lock, corrections, settlement fee and chargeback. Do not claim full statutory accounting certification. Provide trial balance, ledger detail, P&L and balance sheet with defined accounting basis, report cutoff and export. Reconcile reports to billing and stock ledgers.
- Implement B2B invoice customer GSTIN request and official IRP sandbox where applicable; verify thresholds and correction rules; do not generate fake IRNs or signed QR codes. Record authorization status, error code, retry eligibility and explicit pending/failed state.

### 3. Interoperability and integrations
- Implement adapter contracts for ERPNext/Odoo/Tally/Marg/Petpooja/Shopify or other verified public/authorized integration routes. Start with documented CSV/JSON import/export and approved API sandbox; map identifiers, units, taxes, currency, versioning and conflict ownership. Never silently assume every vendor exposes free APIs. Maintain capability matrix by connector, supported version, credentials, scopes and sync direction.
- Add public OpenAPI docs, scoped API keys/service accounts, key rotation, pagination, quotas and signed outbound webhooks with event IDs, replay window, retry schedule and subscription management. Prevent SSRF for configurable callback URLs (validate destinations and DNS/IP policy). Provide SDK examples and test harness. Optional MCP server only with explicit tool scopes, read-only default and approval for writes; no unrestricted financial execution.
- Add integration settings dashboard showing configured/disabled/sandbox/live/error state, last sync and reauth. No real transactions, messages or connected-account changes without authorization. Record external fee/approval dependencies distinctly.

## Required deliverables

- `services/api/modules/payments/, ledger/, accounting/, reconciliation/, integrations/`
- `integrations/{upi,gateway,irp,erp,webhooks}/`
- `apps/web/features/accounting/, payment-settings/, integrations/`
- `docs/architecture/payment-state-machine.md, accounting-posting-rules.md, webhook-contract.md`
- `docs/integrations/provider-matrix.csv, API examples and sandbox instructions`

## Mandatory verification cases

- Duplicate/out-of-order/forged webhook, mismatched amount, refund and partial settlement do not double post or falsely mark paid.
- Every journal entry balances; trial balance and reports reconcile with deterministic fixtures; period locks and reversals work.
- Connector import is idempotent with validation and conflict reporting; outbound webhooks reject unsafe destinations.
- Test provider sandbox if authorized; record credentials/approval blockers and never count sandbox as live verification.

## Stage acceptance gate

Core accounting and reconciliation pass deterministic tests. Each external rail is independently classified as local, sandbox-tested, live-verified or blocked; no false payment or compliance claims.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
