# Stage 03 of 14 — Repository setup and development environment

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Create the actual monorepo, repeatable local environment and baseline CI. Deliver running skeletal web, mobile and API apps with health checks.

**Inputs:** Stages 1–2; report sections 13–14, 18–19, 22. Approved ADRs and dependency list.

**Prerequisite:** Stage 2 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Workspace and tooling
- Inspect existing repo; if empty initialize only local repository when permitted. Create `apps/web`, `apps/mobile-merchant`, `apps/mobile-consumer`, `apps/admin` (or admin route group), `services/api`, `services/ai-worker`, `services/pos-agent`, `packages`, `integrations`, `infra`, `tests`, `docs`. Keep a shared Flutter package for network client, localization, design tokens and local persistence. Use a package manager lockfile and pinned Python toolchain. Set up `.editorconfig`, formatters, linters and typed code checks.
- Create root README, AGENTS.md with commands and conventions, CONTRIBUTING, SECURITY, license/notice files consistent with Stage 2; gitignore secrets, build artifacts, model caches and user data. Add `.env.example` with placeholders only and configuration validation on startup. Provide cross-platform dev commands (PowerShell and Bash where possible).
- Scaffold Next.js landing page and private route shells with accessible navigation; FastAPI versioned routes `/health/live`, `/health/ready`, `/api/v1`; Flutter merchant and consumer app entry points and smoke widget tests. Use unique temporary app IDs and independent original branding. Do not represent placeholder screens as working financial modules.

### 2. Local infrastructure
- Docker Compose for API, web, Postgres, object storage or filesystem adapter, and optional worker/cache profiles. Bind dev ports deliberately; use least-privilege DB roles, healthchecks, volumes, explicit networks, non-root service users where practical. No production secrets or exposed database by default.
- Add migration runner, synthetic seed runner, deterministic reset command limited to local/test DB, CI service containers and test isolation. Ensure migrations are idempotent at the runner level; never wipe existing data. Configure CORS allowlist, structured redacted logs, request correlation IDs, environment-specific settings and simple service readiness checks.
- Add API contract generation and generated typed clients; fail CI if generated contracts drift. Establish versioning and API error envelope. Create design tokens, theme and accessible primitives; initialize localization keys for English/Telugu/Hindi/Tamil without inventing completed translations.

### 3. Baseline CI and developer experience
- Configure CI jobs for web lint/typecheck/unit/build, Python lint/typecheck/unit, Flutter analyze/test, API schema diff, license/SBOM, secret and dependency scanning. Pin action versions securely. Gate privileged workflows; never expose secrets to untrusted pull requests. Make iOS jobs conditional on available macOS runner. Document emulator and simulator setup.
- Add scripts to bootstrap, start/stop, healthcheck, test, generate schema, seed synthetic records and backup/restore dev. Use sample data only. Provide `make` or equivalent task runner; document actual working commands rather than assumed commands.
- Validate clean installation in separate workspace or containers when possible. Record actual versions and environmental constraints. Ensure all scaffolds communicate with API using local base URL, and errors are visible, not silently swallowed.

## Required deliverables

- `apps/web/, apps/mobile-merchant/, apps/mobile-consumer/, packages/mobile-core/`
- `services/api/, services/ai-worker/, services/pos-agent/`
- `compose.yaml, .env.example, .gitignore, README.md, AGENTS.md`
- `infra/docker/, scripts/bootstrap.*, scripts/dev.*, .github/workflows/ci.yml`
- `docs/development/setup.md, docs/architecture/api-contracts.md, docs/development/test-strategy.md`

## Mandatory verification cases

- Start Compose and check API readiness and web render; restart services and verify persistent DB.
- Run web build, API smoke tests, Flutter analyze and widget tests; check generated OpenAPI client.
- Check no committed secrets, no unintended publicly bound DB, and documented clean setup commands.

## Stage acceptance gate

A fresh developer can follow documented commands to start the local baseline, health checks pass, and unavailable SDKs/runners are explicitly recorded; no placeholders are labeled complete features.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
