# Stage 02 of 14 — License verification and open-source component selection

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Select a maintainable, legally reusable component stack through reproducible evaluation, not repository popularity.

**Inputs:** Stage 1 artifacts; report sections 8–14, 18, 19, 24; all 105 repository entries, 46 tools, 25 models and 15 datasets as reported (reconcile actual counts).

**Prerequisite:** Stage 1 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Inventory and legal review
- Parse actual repository, tool, model and dataset rows; preserve source IDs and reconcile claimed vs actual counts, duplicate forks, missing URLs and dead projects. Capture official URL, pinned commit/release, latest meaningful maintenance signal, supported versions, dependency graph, release signatures and known security advisories. Do not fabricate metrics or assume the latest version is available.
- Read license files, NOTICE, subdirectory/enterprise exceptions, SDK terms, trademark restrictions, model cards, weight licenses and dataset terms. Distinguish OSI open-source, open-weight, source-available, noncommercial and proprietary. Review redistribution, modification, network copyleft, patent and mobile-store compatibility. Treat legal conclusions as preliminary pending qualified review when needed.
- Audit commercial and self-host capabilities independently. Examples needing scrutiny: Invoice Ninja, n8n, RudderStack, enterprise modules of Chatwoot/Novu/Dittofeed, PowerSync version/license, IndicOCR model terms and dataset privacy. Avoid source-available restrictions in core; isolate optional connectors by independently defined API without assuming separation eliminates obligations.

### 2. Candidate selection by workload
- Compare Next.js web vs alternatives, Flutter vs React Native/native, FastAPI vs alternative backend, PostgreSQL/SQLite, sync options, auth, queues, rendering, storage, search, analytics, messaging, commerce, OCR, payments and deployment. Use weighted criteria: license 25%, fit 25%, security 20%, maintainability 15%, portability 10%, cost 5% (proposed weights; document changes). Apply hard gates for incompatible licenses and critical unmitigated security issues.
- Evaluate actual minimal integrations: PostgreSQL tenant policies; mobile local DB and sync; PDF with Indian currency and Indic fonts; QR decoding; OCR sample; authorization; storage; notification stub; printer support. Measure installation, CPU/RAM, cold start, latency and failure recovery on available environment; do not invent benchmark data.
- Prefer standard library/simple implementation when adequate. Select one authentication authority, one primary queue, one invoice renderer, one migration tool, one mobile sync protocol. Make heavyweight services optional behind interface. Keep self-hosted no-paid-API core.

### 3. Reverse engineering and AI evaluation
- Rank software analysis tools by lawful use case: Playwright/Lighthouse/axe for public UI/performance; tree-sitter/Repomix for authorized repo analysis; JADX/MobSF for own test apps. Use isolated test fixtures to verify tool results. Do not inspect protected systems or infer private source code.
- Evaluate each AI candidate against data licenses, language scripts, accuracy metrics, resource budget, offline inference and structured output. Select a baseline CPU OCR and optional stronger models only after reproducible trials. Separate required components from optional research; flag restricted datasets and prohibit training/redistribution without rights.

### 4. Lock architecture decisions
- Write ADRs explaining accepted/rejected candidates and alternatives, pin compatible versions, document minimum hardware and estimated service costs as estimates. Build a license policy and allowlist with exceptions approved explicitly. Define build/dependency update strategy, automated vulnerability scanning and SBOM generation. Create a component-to-requirement map distinguishing reuse, adapter, original development and paid rails.

## Required deliverables

- `docs/research/components.csv, analysis-tools.csv, models.csv, datasets.csv`
- `docs/architecture/adr/0001-stack.md, 0002-license.md, 0003-offline-sync.md`
- `docs/architecture/component-matrix.csv, dependency-audit.md`
- `docs/compliance/license-policy.md, external-services.md`
- `LICENSE (only if authorized for original code), NOTICE, THIRD_PARTY_LICENSES.md`
- `experiments/component-spikes/ with scripts and results`

## Mandatory verification cases

- Reproduce each selected critical component spike or document runtime blocker.
- Check license classification, version pin, evidence, known CVE decision and requirement mapping for each core dependency.
- Verify local stack can run without paid credentials; optional adapter disabled by default.

## Stage acceptance gate

A pinned, justified architecture and dependency register exists, critical license/security decisions are resolved or blocked, and no incompatible candidate is silently selected.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
