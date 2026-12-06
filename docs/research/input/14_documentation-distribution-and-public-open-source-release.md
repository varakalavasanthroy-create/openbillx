# Stage 14 of 14 — Documentation, distribution and public open-source release

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Package a verifiable open-source release with complete documentation, reproducible builds, contributor workflow and final coverage audit.

**Inputs:** Stages 1–13, final code and tests, SBOM, dependency review, app artifacts and handoffs; report sections 18, 22–25.

**Prerequisite:** Stage 13 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Final requirements audit
- Generate final coverage report from traceability: all 68 C-IDs, B000, each gap ID including 15 report priorities, requirement, code paths, tests, platform and status. Separate implemented from tested and live integration verified. Reconcile claimed source counts vs actual rows and preserve evidence links. Record unsupported competitor claims as unverified, not absent. Summarize original work vs reused components.
- Run clean-checkout install, migrations, synthetic seed, full test suites and self-host deployment guide. Confirm build artifacts are reproducible where tooling permits, and document exact versions, commands and checksums. Record Android APK/AAB and iOS simulator/archive/signing separately; do not claim app store acceptance before actual approval.
- Verify release contains no private data, secrets, copyrighted competitor assets, restricted model weights, unlicensed datasets or personal logs. Verify all dependency notices and license obligations including server vs mobile distributions. Use Apache-2.0 for original core only if approved; do not relicense third-party code without permission. Generate release SBOM, vulnerability summary and third-party notices.

### 2. Developer and user documentation
- Root README: product purpose, original brand, feature overview, supported/tested platforms, limitations, screenshots from actual app, quick start, architecture and documentation links. Include explicit paid external rails and self-host/no-paid-provider fallback. Explain product is independent and not affiliated with competitors.
- Write user guides: merchant onboarding, POS, digital receipt, inventory, CRM, campaigns, loyalty, wallet/warranties/expenses, mobile offline sync, payments/accounting and admin. Include realistic workflows, screenshots when available, error recovery, permission expectations, accessibility and localization.
- Write developer docs: setup on Linux/macOS/Windows, environment variables, module boundaries, migrations, OpenAPI, webhook signing, SDK examples, adapter/plugin guide, model/dataset setup, test commands, contribution workflow, license policy and design decisions. Document compatibility matrix for devices, printers, POS vendors and provider credentials. Include FAQ and troubleshooting for common failures.
- Write operator docs: production compose, upgrade, backup/restore, secrets rotation, monitoring, privacy requests and incident reporting. Publish privacy policy template for operators to adapt; do not claim legal certification. Provide sample data and local sandbox with clear fake-provider labels.

### 3. Community and release engineering
- Prepare CONTRIBUTING, CODE_OF_CONDUCT, GOVERNANCE, SECURITY.md with private disclosure contact placeholder if not supplied, issue/PR templates, release process and versioning. Define maintainer roles and review checklist, dependency update workflow, changelog and roadmap. Provide localization contribution instructions and license-compatible contributor terms.
- Prepare release artifacts and checksums, source archive, container build instructions, signed/reproducible artifact plan where supported, Android install docs and iOS build/TestFlight docs. Verify official Play/App Store rules before distribution. App store metadata, privacy labels and screenshots must reflect actual behavior; no store submission without explicit approval and credentials.
- Prepare GitHub repository publication checklist: review existing remotes, visibility, branch protection, CI permissions, release notes and tags. Do not publish or make repo public automatically; present exact commands and changes for approval. If user authorizes publication, confirm correct repository and scope before external write.

### 4. Final acceptance and handoff
- Produce release report with tested features, platform-specific artifacts, all remaining blockers, security findings, source verification caveats, external fees/approval requirements, and reproducible commands. Differentiate developer preview, release candidate and production-ready scope; do not inflate status. Keep incomplete work in backlog and specify what evidence resolves each blocker.
- Provide a final demo walkthrough using synthetic data: merchant bill → consumer receipt → expense/warranty → loyalty/refund → analytics/accounting, including offline path and provider sandbox. Preserve all stage handoffs for maintainers. The project is complete only to the extent demonstrated by working code, tests and authorized integrations.

## Required deliverables

- `README.md, CHANGELOG.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, GOVERNANCE.md, SECURITY.md`
- `docs/user/, docs/developer/, docs/ops/, docs/integrations/, docs/mobile/`
- `docs/requirements/final-coverage.md, docs/release/acceptance-report.md, blockers.md`
- `release/ artifact manifest, checksums, SBOM and notices; publication checklist`
- `scripts/verify_release.* and issue/PR templates`

## Mandatory verification cases

- Clean install, full regression, artifact checksum verification, license/secret scan, backup/restore and demo run.
- Validate every competitor and requirement disposition, no orphan or falsely tested records.
- Verify docs commands on available environment, broken links, API schema and version consistency.
- Confirm public release/store submission only if authorized; report unavailable signing or live providers separately.

## Stage acceptance gate

Release candidate is documented, reproducible and audited for tested scope. Public publishing and store acceptance are distinct authorized actions; all blockers remain visible and no untested functionality is declared complete.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
