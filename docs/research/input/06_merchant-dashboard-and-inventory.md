# Stage 06 of 14 — Merchant dashboard and inventory

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Implement merchant operations from onboarding to stock management, multi-store analytics and administrative settings.

**Inputs:** Stage 5 billing/receipt APIs; report sections 3.2, 5, 7, 15, 25. Identity and tenant policies.

**Prerequisite:** Stage 5 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Merchant experience and store setup
- Build original responsive public landing site and merchant dashboard navigation: overview, sales, invoices, products, inventory, suppliers, purchases, customers, reports, staff, settings, integrations. Add first-run onboarding for business/store profile, tax registration, currency, invoice series, receipt branding, device pairing and staff invitations. Validate every setting; record changes in audit.
- Implement accessible forms, keyboard navigation, loading/empty/error/offline states, pagination and filters. No decorative dummy KPIs. Use server-side authorization and scoped queries. Expose store and date selection with timezone-aware financial periods. Add export jobs for CSV/JSON/PDF with authorization and retention controls.

### 2. Inventory and purchasing
- Model product variants, SKU, barcode, stock location, unit conversion, supplier, purchase order, goods receipt, batch/lot, expiry, stock movement, stocktake and transfer. Use append-only stock ledger with derived balances, adjustments with reason/approval, reservation policy and atomic sale deduction. Define cost method (e.g. weighted average or FIFO) in ADR and label estimates accurately.
- Add catalog CSV import with preview, schema validation, duplicate policy, row error report and safe rollback. Implement supplier creation, purchase order draft/approve/receive/cancel, partial receipt, batch expiry, low stock threshold, multi-store transfer dispatch/receive and stock count reconciliation. Avoid negative stock unless explicit controlled configuration. Implement inventory history and traceability per batch.
- Integrate invoice/return events exactly once with stock changes; test concurrency on last unit and retry. Define refunds with restock vs damaged/not restocked. Expose inventory reports by location, category, expiry and valuation. Keep cost data restricted to permitted roles.

### 3. Real analytics and business operations
- Define revenue vs collected cash vs refunds vs net sales, average order value, product margin, new/returning customers, daily and hourly sales, store comparison and top SKU. Compute from authoritative financial/stock ledgers; specify metric semantics and date boundaries. Use SQL or approved analytics engine with tenant isolation; use preaggregation only when measured necessary.
- Implement dashboard filters, charts with accessible data table equivalents, drill-down to permitted invoices, report exports, and error/retry. Add shift open/close, cash count discrepancy, manager review and per-device session tracking. Avoid exposing unrelated tenant/customer identities in reports.
- Implement merchant settings for receipt templates, roles, notification preferences, locale, tax configuration and integration health. Create admin skeleton connected to safe tenant status endpoints, without universal PII access. Track operations and UI requirements for all relevant POS/GST/ERP competitors.

## Required deliverables

- `apps/web/features/merchant/, inventory/, purchasing/, reports/, staff/`
- `services/api/modules/catalog/, inventory/, procurement/, shifts/, reporting/`
- `migrations for stock ledger, supplier, purchase order, batch and transfers`
- `docs/architecture/metric-dictionary.md, inventory-ledger.md, import-schema.md`
- `tests/e2e/merchant-inventory.*`

## Mandatory verification cases

- Stock receipt → sale → refund → transfer → stocktake ledger reconciles; test duplicate event and concurrent last-unit sale.
- Verify imports reject malformed rows and cross-tenant suppliers, rollback partial errors as designed.
- Verify dashboard metrics match seeded invoice/payment/refund data across date/time boundaries and store roles.
- Run keyboard/accessibility checks, responsive viewport tests and export authorization tests.

## Stage acceptance gate

Merchant can onboard, manage inventory and purchases, operate POS and see real data-driven reports; tenant and staff restrictions pass tests.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
