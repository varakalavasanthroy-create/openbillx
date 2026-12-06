# Stage 13 of 14 — Security testing, performance optimization and deployment

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Harden the full system, verify correctness and recovery, and prepare reproducible self-hosted and production deployments.

**Inputs:** Stages 1–12, implementation tracker, threat assumptions, report sections 19–22. Deployment target and credentials only when authorized.

**Prerequisite:** Stage 12 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Threat model and security review
- Create data-flow and trust-boundary diagrams for merchant web, consumer wallet, mobile, local POS agent, APIs, database, file store, AI worker and external webhooks. Identify abuse cases: tenant escape, IDOR, receipt token leaks, account takeover, privilege escalation, coupon abuse, malicious uploads, SSRF, webhook forgery, invoice tampering, offline replay, model prompt injection and secret leakage. Rank likelihood/impact and remediation owner.
- Review auth/session settings, authorization at every endpoint, RLS/database roles, encryption and key rotation, CSRF/XSS/CORS/CSP, secure cookies, input validation, query parameterization, upload isolation, rate limits, token revocation, secure mobile storage, logs and backup permissions. Apply least privilege and redact telemetry. Verify app dependency licenses and native SDK privacy requirements.
- Run SAST, secret scan, dependency/container vulnerability scan and SBOM generation with approved tools (e.g. Semgrep, Gitleaks, Trivy, Syft/Grype). Run OWASP ZAP against authorized local/staging only; mobile static/dynamic analysis with MobSF/JADX for own builds only. Never test competitor infrastructure. Record findings with severity, reproduction, affected version, fix, retest and exception expiry; no unsupported security guarantees.

### 2. Full regression and load testing
- Build end-to-end tests: tenant onboarding → offline sale → receipt → QR claim → wallet → loyalty → refund → stock/accounting reconciliation → export/deletion. Cover merchant and consumer web, Android and iOS separately where runners exist. Include negative tests from all stages and regression suite for every P0/P1 requirement. Verify synthetic fixture isolation, accessibility, translations and error states.
- Benchmark representative workload on documented hardware: checkout, receipt render, search, sync backlog, webhook burst, OCR queue and dashboard. Record throughput, error %, p50/p95/p99 latency, CPU/RAM/DB IO, dataset size, and bottleneck. Set realistic target SLOs and iterate after measurement. Use pagination, indexes, query plans, caches with tenant-scoped keys and bounded jobs; avoid optimizing by dropping authorization or correctness.
- Test outage/recovery: database restart, worker failure, provider unavailable, duplicate jobs, offline device reconnection, storage unavailable, failed migration and backup restore. Define RPO/RTO targets and measure actual recovery with synthetic data. Verify no data loss or duplicate invoice/payment/points beyond documented limits.

### 3. Deployment architecture and runbooks
- Provide production Compose profile with pinned images, non-root runtime, healthchecks, private networks, secrets injection, TLS ingress, rate limits, backups and optional AI/analytics services. Supply small single-host deployment path and scalable alternative only if justified. Document supported resource requirements from measured usage, not report estimates alone.
- Provide configuration and optional infrastructure-as-code (OpenTofu/Coolify/Caddy if approved). Choose region based on user requirements and data residency review, not assumption. Document database migrations, rolling upgrade/rollback, object storage, certificate renewal, encrypted offsite backups, restore verification, logging and alerting. No cloud provisioning or DNS changes without approval.
- Instrument OpenTelemetry/metrics and structured logs with redaction; dashboards for errors, latency, queue lag, DB, sync, message cost and backup status. Avoid logging raw receipts or identifiers. Define incident response, breach response and privacy request runbooks; verify current legal obligations before asserting compliance.
- Prepare staging and production deployment checklists, environment-specific secrets and provider onboarding; real external tests require explicit authorization. Produce local install verification and deployment dry run; actual live environment must be separately identified.

### 4. Release gates
- Require no unresolved critical vulnerabilities, documented handling of high findings, passing core correctness and tenant-isolation tests, successful restore drill, current SBOM and traceability. Record all blocked platforms and external integrations. Do not label a partial test suite production-ready.

## Required deliverables

- `docs/security/threat-model.md, findings.csv, remediation.md`
- `tests/security/, tests/load/, tests/e2e/; test-result artifacts (redacted)`
- `infra/production/, compose.production.yaml, deployment and backup scripts`
- `docs/ops/{deploy,rollback,backup-restore,monitoring,incident-response}.md`
- `docs/quality/release-gates.md, performance-results.md, SBOM files`

## Mandatory verification cases

- Run security scans and verify fixes; tests cannot access external targets except expressly authorized ones.
- Run full local end-to-end suite, load benchmark and crash/recovery drill; report measurements and limitations.
- Restore backup into isolated environment and compare ledger/receipt checksums; validate rollback instructions.
- Install from clean checkout and production-profile dry run; record live deployment status separately.

## Stage acceptance gate

Security and QA gates pass for tested scope, self-hosted deployment and restoration are reproducible, and live deployment or app-platform blockers remain explicit. Do not deploy without approval.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
