# Stage 01 of 14 — Requirements extraction and all 68 competitor assessments

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Transform the entire Gemini report into a deduplicated, evidence-based product requirements system and implementation backlog. Do not build product features yet.

**Inputs:** Report sections 2–7, 12, 15–17, 20, 22 and 25; optional `competitor_seed.csv` from this pack. No prior stage required.

**Prerequisite:** None. Work within the available workspace; do not discard earlier work.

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

### 1. Establish source provenance
- Hash and inventory the research report. Parse every section, table and URL. Preserve the original numbering 1–68; assign C001–C068 in the same order. Assign B000 to Billbox, the benchmark, separately. Preserve compound entries such as Crater / InvoiceShelf as one report entry with sub-entities. Do not confuse Billbox with unrelated apps of the same name.
- Verify competitor official site, product documentation, app-store developer identity, public pricing, API docs, product status, and relevant customer feedback. Record primary vs secondary evidence, observed date, exact URL, quotation/paraphrase, country and plan restrictions. A missing public page is not proof of absence. Distinguish demonstrated available, advertised, partial, not documented, confirmed unavailable, discontinued, and unverified.
- Review defunct/stalled platforms as product lessons rather than active competitors. Where blocked by paywall or lack of evidence, record the limitation and an explicit validation task. Do not assert globally unique functionality solely from a search.

### 2. Individual coverage for every competitor
- Create one structured assessment per C-ID. For each record: identity, category, core features, differentiators, supported platforms, APIs, pricing model, documented limitations, attributed customer pain points, evidence links, open-source status and candidate gaps. If no reliable limitation is found, retain the row and say so.
- Distinguish three relationships: `parity` (expected benchmark feature), `adopt` (useful competitor capability), `address` (supported gap). Exclude unrelated lending, crypto, card issuing or regulated banking functions unless required as explicit optional partner integrations. Document rationale instead of silently omitting.
- Cross-check all 29 Billbox capability areas; separately distinguish report's app availability claim from independently verified evidence. Map each relevant capability to requirement IDs and all affected platforms.

### 3. Normalize gaps and product requirements
- Define stable IDs: REQ-BILL, POS, GST, INV, CRM, MKT, LOY, WAL, EXP, PAY, ACC, AI, I18N, ADM, INT, SEC, OPS, WEB, MOB, VERT with numeric suffixes; GAP-001 etc.; TEST-IDs. Many competitors may map to one requirement. Avoid duplicate tasks for common capabilities.
- Preserve all 15 report priorities (P0–P3). P0: POS integration, offline GST POS, WhatsApp + QR, consent. P1: wallet/warranty, Indic OCR, GSTIN correction, languages, verticals. P2: split bills, voice/on-device AI, forecasting, retail media. P3: Wallet passes, regulated AA reconciliation. Add further verified gaps; prioritize by user impact, evidence strength, feasibility, risk, cost, dependencies.
- Write detailed user stories with persona, trigger, preconditions, happy path, alternative paths, error/offline states, access control, data and retention, accessibility, acceptance examples and platform coverage. Include merchant owner, cashier, accountant, manager, consumer, support, admin and integrator.
- Define full scope vs intermediate MVP: no deletion of P2/P3 just because deferred. Make external approval/credentials items explicit. Add original requirements for correctness, availability, performance, privacy and recovery as design requirements, not falsely attributed competitor gaps.

### 4. Research-backed requirements package
- Define initial bounded contexts and feature ownership; list cross-context events and glossary (invoice vs receipt vs payment vs consumer copy, merchant tenant vs consumer identity). Define source-of-truth semantics and legal questions to verify in later stages.
- Create a traceability validation script that checks 68 unique C-IDs, B000 coverage, valid links/foreign keys, at least one assessment and documented disposition per entry, priority, platform applicability and test references. Generate a summary of counts and unverified claims. Do not require every competitor to have a fabricated gap.
- Produce a prioritized milestone backlog with dependencies, acceptance criteria and stage 1–14 mappings. Include a separate risk register covering technology, licensing, GST/DPDP, app stores, payments, privacy and external service costs.

## Required deliverables

- `docs/research/competitors.csv`
- `docs/research/competitors/C001.md through C068.md; B000.md`
- `docs/research/evidence.csv and source-verification.md`
- `docs/requirements/prd.md, glossary.md, personas.md, gap-matrix.csv, traceability.csv`
- `docs/requirements/user-stories/ and nonfunctional.md`
- `docs/implementation/backlog.md, risk-register.md`
- `scripts/validate_traceability.py`

## Mandatory verification cases

- Verify all 68 unique report entries and separate B000. Reject duplicate IDs, orphan gaps, missing evidence status, unknown stage IDs.
- Sample at least one direct receipt competitor, one GST POS, one CRM, one consumer wallet and one ERP; demonstrate raw evidence-to-requirement chain.
- Validate each of 15 report opportunities has a disposition, owner stage and acceptance criteria; all platforms represented.

## Stage acceptance gate

All 68 competitor assessments exist with evidence or explicit unverified status, the benchmark is separate, scope is deduplicated and traceable, and remaining source gaps are recorded. No coding claims.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
