# Stage 07 of 14 — CRM, marketing and loyalty

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Build consent-aware customer engagement, segmentation, rewards and campaign workflows without paid-service lock-in.

**Inputs:** Stages 4–6; report sections 3.3, 4, 7, 12, 15, 25. Receipt events and consent ledger.

**Prerequisite:** Stage 6 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. CRM and customer intelligence
- Model tenant-specific customer profile, contact channels, merge candidates, consent, tags, notes and purchase aggregates. Do not join customer identities across merchants without explicit lawful permission. Implement search, profile detail, dedup review, import/export, purchase history and support notes with least-privilege access.
- Define RFM segmentation (recency, frequency, monetary value) with reproducible time windows, timezone, returns treatment and missing data. Implement dynamic segment rules using allowlisted fields/operators, saved segments, membership preview and refresh jobs. Separate inferred churn risk from fact; do not target sensitive attributes. Audit segment and export access.

### 2. Campaigns and omnichannel
- Model template, campaign, audience snapshot, schedule, channel, message attempt, delivery event, opt-out and cost estimate. Build draft → reviewed → scheduled → sending → completed/paused/cancelled states. Require approval for live campaign dispatch, clear preview, budget cap, frequency limits and consent eligibility at send time (not only when audience created).
- Implement adapters for official WhatsApp, email, SMS and push with local test sink. Verify provider webhook signature, timestamp/replay handling, status transitions, backoff and dead-letter queues. Do not retry permanent errors or bypass provider rate limits. Respect utility vs marketing category and template approval. No real messages without credentials and user authorization.
- Build omnichannel inbox with role-scoped conversations, assignment, notes, response templates and masked contact display for limited staff. Integrate Chatwoot/Novu/Temporal only if Stage 2 approved; otherwise implement minimal interfaces and local core. Capture campaign attribution transparently (click/order links, time window; avoid unsupported causal claims). Build feedback and review invitation that does not gate public review links by rating.

### 3. Loyalty and promotions
- Implement points ledger (earn, redeem, expire, reverse, adjust) with immutable events, campaign policy versions, balance constraints and idempotency. Define membership tiers, coupon eligibility, unique codes, single/multi-use rules, validity, stacking, store scope, redemption limits and audit. Process concurrent redemption atomically and reverse on returns using policy.
- Gift cards and referrals: model closed-loop merchant credits only after regulatory and accounting review; avoid operating stored-value/payment services without permission. Define fraud controls for repeated accounts/receipt replay, configurable caps and review workflow. Implement gamified offers (e.g. scratch reveal) as transparent merchant promotions, not wagering; verify eligibility and terms.
- Provide merchant campaign composer, calendar, loyalty dashboards, customer opt-out/preferences and simple consumer rewards page. Include export and self-hosted service operation. Record recurring jobs and their recovery semantics.

## Required deliverables

- `services/api/modules/crm/, segmentation/, campaigns/, loyalty/, feedback/`
- `integrations/notifications/, inbox/, webhook-verification/`
- `apps/web/features/crm/, marketing/, loyalty/; consumer preferences UI`
- `docs/architecture/loyalty-ledger.md, campaign-state-machine.md`
- `docs/compliance/messaging-consent.md, provider-setup.md`

## Mandatory verification cases

- Consent revoked after scheduling prevents send; duplicate webhook does not resend or double count.
- Campaign pause, budget cap, invalid recipient, failed provider and retry exhaustion show accurate state.
- Concurrent redemption cannot overspend points or reuse coupon; return reverses according to policy.
- Verify RFM output against hand-calculated fixtures; customer exports and conversations tenant-scoped.

## Stage acceptance gate

CRM, segments, campaigns in local test mode and loyalty work end to end; live channels remain explicitly unverified until credentials and approvals are available.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
