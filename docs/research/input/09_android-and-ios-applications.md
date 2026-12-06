# Stage 09 of 14 — Android and iOS applications

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Deliver two shared-code Flutter applications on both mobile platforms, with reliable local data, device features and real API integration.

**Inputs:** Stages 4–8, especially sync API, billing and wallet contracts; report sections 16–17, 20, 22. Stage 2 license audit.

**Prerequisite:** Stage 8 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Shared mobile architecture
- Create/extend merchant and consumer Flutter apps with shared packages for API client, OIDC/PKCE, secure token storage, theme, navigation, localization, domain models, sync and device adapters. Keep permissions and app sizes role-specific. Choose unique bundle/application IDs, build flavors dev/staging/prod, environment validation and no embedded secrets.
- Implement typed repositories with remote/local source abstraction, transactional SQLite (Drift or approved equivalent), schema migrations, durable outbox, retry/backoff, connectivity indicator, sync cursor, tombstones, deduplication and conflict UI. Define per-domain merge rules; financial records immutable after issuance. Encrypt sensitive local data where feasible and clear tokens/caches on logout or device revocation. Test airplane mode, intermittent connection and app termination.

### 2. Merchant app
- Implement login, tenant/store switch, product lookup, barcode scan, cart, tax/discount preview, checkout, cash/external payment record, receipt QR/display, reprint, returns, shifts, inventory counts, stock lookup, customer search, loyalty redemption and dashboard. Respect cashier/manager permissions server-side. Offline operations follow Stage 5 legal policy; show pending sync and provisional states.
- Build printer abstraction: ESC/POS supported hardware, Bluetooth/USB where OS and device permit, 58/80mm, rasterized currency/Indic text fallback, connection timeout, retries without double issuance, manual reprint and test receipt. Maintain verified hardware matrix; do not claim all printers supported. Test barcode permissions, scan duplicates and unknown SKU.

### 3. Consumer app
- Implement receipt claim deep links and app links/universal links, wallet list/search, camera/import, image preview, manual receipt entry, categories, warranty reminders, budgets, groups, splits, rewards, preferences, export/deletion. Stage 10 AI capture hooks with manual fallback. Request camera/photos only when user initiates. Avoid broad SMS, storage or background permissions. Support accessibility text scaling and screen readers.
- Implement secure notification registration with opt-in, device token rotation/removal, local reminders where appropriate, authenticated deep link routing and safe fallback when logged out. Never embed private receipt content in lock-screen notifications by default.

### 4. Android-specific tasks
- Verify current target SDK, Play account/testing requirements, Data Safety, deletion and payment policy directly from official docs. Implement runtime camera, notification, Bluetooth scan/connect permissions according to API level. Handle denied/permanently denied permission; use scoped file access. Test physical devices/emulator, low-memory and low-bandwidth cases. Produce debug APK and release AAB only if signing is configured; protect keystore and signing secrets.

### 5. iOS-specific tasks
- Verify current Xcode/iOS SDK, app review, privacy manifest, required reason APIs, usage descriptions, account deletion, in-app purchases and distribution rules. Configure entitlements and universal links; use Keychain; implement CoreBluetooth/approved accessory protocols (not generic Bluetooth Classic assumptions). Avoid incompatible copyleft binary dependencies; audit native SDKs.
- Build/test on macOS simulator when available. Archive/sign for TestFlight only with authorized Apple credentials, provisioning and user approval. On Windows/Linux, run shared Flutter tests and document exact Mac/Xcode commands and missing signing access. Do not claim an iOS build from an Android-only run.

### 6. Quality and packaging
- Implement localization infrastructure and reviewed strings in English/Telugu/Hindi/Tamil, font fallback, pluralization, date/currency and RTL-ready layout where applicable. Run widget/integration tests, API contract checks, offline recovery, crash and app lifecycle tests, permission and accessibility checks. Produce app-specific screenshots only from actual running builds, not generated mockups. Create privacy/permission inventories and build instructions.

## Required deliverables

- `apps/mobile-merchant/, apps/mobile-consumer/, packages/mobile-core/`
- `packages/mobile-core/{auth,api,db,sync,printer,scanner,localization}/`
- `Android manifests, iOS Info.plist/entitlements/privacy manifests where applicable`
- `docs/mobile/build-android.md, build-ios.md, device-matrix.md, permissions.md`
- `tests/mobile/ and CI mobile jobs`

## Mandatory verification cases

- Two-app login, receipt creation/claim, offline reconnect, token expiry, device revocation and local DB migration.
- Printer simulator and actual printer only when available; record hardware evidence, QR/barcode scan and permission denial.
- Run Flutter analyze/test and platform builds separately; record exact artifact paths and signing status.
- Validate deep links, inaccessible cross-tenant records, logout data cleanup, font scaling and localization.

## Stage acceptance gate

Merchant and consumer apps are implemented against real APIs with offline tests. Android/iOS artifacts and store readiness are reported separately; missing Mac, devices or signing are explicit blockers.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
