# Stage 12 of 14 — Advanced competitor gaps and industry-specific modules

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Close remaining relevant market gaps across all 68 competitors, including authorized POS bridges, vertical workflows, wallet passes and interoperability.

**Inputs:** Stages 1–11 traceability and backlog; report sections 4, 7, 9, 12, 22, 25. Approved adapter and consent policies.

**Prerequisite:** Stage 11 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Coverage reconciliation
- Re-run 68-competitor validator; inspect every unimplemented/partial requirement and all 15 gap priorities. Produce a delta list by stage, feature, affected platforms, dependency and blocker. Avoid duplicating earlier modules. Build all feasible remaining requirements, including capabilities omitted from grouped competitor summaries after evidence review. Keep unrelated or regulated functions documented with rationale rather than claiming they were implemented.
- Prioritize remaining P0/P1 issues before P2/P3. Verify the difference between product parity, differentiated feature and unsupported marketing claim. Add specific acceptance tests for each remaining gap.

### 2. Authorized POS bridge and universal receipt capture
- Implement local opt-in agent for merchant-owned Windows/Linux/macOS environments as applicable. Use supported printer/ERP SDK, documented export, virtual printer or merchant-configured spool workflow only with authorization. Do not intercept unrelated traffic or install hidden drivers. Prefer explicit test print input, CSV and file-drop adapters; actual OS driver integration requires admin approval and OS-specific signing/testing.
- Agent lifecycle: pair via short-lived scoped token, device registration, configuration, input validation, local queue, canonical receipt parsing, duplicate fingerprint, status, retry/backoff, quarantine failed parse, manual correction and revocation/uninstall. Use local encrypted storage as appropriate, no raw customer data in logs. Support ESC/POS or PDF fixtures and real printer only when available. Ensure print failures do not block original merchant workflow by default.
- Create vendor adapter contract and capability/test matrix for Tally/Marg/Petpooja/GoFrugal/other authorized connectors. Implement generic import first; never advertise universal compatibility without tests. Document supported formats, versions, operating systems and installation permissions.

### 3. Vertical workflows
- Kirana/supermarket: fast SKU lookup, weighed items with explicit units, promotions, barcode variants, low-stock and supplier returns. Restaurant: table/orders, kitchen order tickets, split checks, order modifications and cancellations, service charge/tax configuration under reviewed rules. Pharmacy: batch/expiry, authorized prescription-related fields only when necessary, restricted access, applicable legal retention and opt-in refill reminders; no clinical advice or disclosure in notification previews. Electronics: serial numbers, warranty proof and return workflow. Clothing: size/color variants and exchanges. Services: appointments or job references and recurring invoices where relevant.
- Keep optional vertical modules configurable; shared tax, ledger and inventory rules remain authoritative. Add fixtures per vertical and document regulatory gaps requiring review.

### 4. Differentiators and optional partner features
- Implement retail media slots and consent-based attribution, offer eligibility and transparent sponsored labels; no third-party tracking without lawful basis and consent. Use merchant approval and privacy-preserving reports. Add referral/gamification and offer analytics only if not completed earlier.
- Implement Google/Apple Wallet pass adapters for receipt/warranty/loyalty with minimal data, pass update/revocation and signatures where provider credentials exist; provide local QR/PDF fallback. Do not claim pass issuance without authorized issuer/certificate and device test.
- Account Aggregator reconciliation: research official consent and licensed partner requirements; implement provider-independent data interface and synthetic sandbox only until lawful partnership/approval exists. No bank credential scraping or unauthorized account access. Keep receipt wallet fully usable without AA.
- Finish on-device AI, accessibility, regional localization, mobile feature parity and consumer import/export gaps wherever tested feasible. Explicitly distinguish web-only capabilities and hardware-dependent features.

### 5. End-to-end traceability closure
- Run per-competitor feature matrix report, ensure every required feature maps to code/test or concrete blocker. Generate platform coverage, gap priority and dependency dashboards from traceability data. Require justification for not_applicable and evidence for tested. No fabricated 100% completion.

## Required deliverables

- `services/pos-agent/, integrations/pos/{generic,vendor-adapters}/`
- `services/api/modules/verticals/, retail-media/, wallet-passes/`
- `integrations/account-aggregator/ and docs/partner-requirements.md`
- `docs/integrations/pos-compatibility.csv, vertical-compliance.md`
- `docs/requirements/coverage-report.md, scripts/report_coverage.py`

## Mandatory verification cases

- POS agent duplicate replay, malformed input, revoked device, network outage, safe uninstall; actual device tests separately.
- Run restaurant kitchen/split, pharmacy expiry/consent, supermarket stock and electronics warranty workflows.
- Validate sponsored offer disclosures and privacy controls; pass adapter sandbox and AA synthetic tests clearly labeled.
- All 68 competitor IDs and all 15 priorities have disposition; reject any tested status without passing evidence.

## Stage acceptance gate

Remaining feasible gaps are implemented and tested, with a transparent platform-specific coverage report and explicit partner/hardware/legal blockers. No claim of universal POS or bank integration without evidence.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
