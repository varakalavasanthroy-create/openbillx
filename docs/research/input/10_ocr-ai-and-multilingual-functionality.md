# Stage 10 of 14 — OCR, AI and multilingual functionality

**Copy this entire file into Codex or Claude Code as the execution prompt for this stage.**

**Project:** Independent open-source Billbox alternative, covering relevant capabilities and gaps across all 68 competitors from the supplied Gemini report.

**Objective:** Implement auditable receipt extraction, multilingual support, safe forecasting and AI assistance using verified open-source components.

**Inputs:** Stages 2, 5, 8, 9; report sections 10–13, 7, 25. Approved model/dataset licenses and document storage.

**Prerequisite:** Stage 9 handoff (plus all earlier dependencies referenced below). Work within the available workspace; do not discard earlier work.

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

### 1. Data and benchmark protocol
- Inventory report’s 25 model and 15 dataset entries; validate exact versions, licenses, model cards, access restrictions, weights, runtime and training permissions. Do not ingest unlicensed datasets or private merchant data. Create synthetic GST/retail receipt corpus with varied layouts, thermal fade, skew, blur, multilingual Telugu/Hindi/Tamil/English text and handwritten cases; keep train/validation/test separate. Track provenance and ground truth for every sample.
- Define metrics: CER/WER by script, field exact match and numeric tolerance, item extraction precision/recall/F1, total reconciliation, confidence calibration, latency p50/p95, memory and failure rates. Record hardware/model versions and sample size. Establish baseline and target thresholds with documented justification; avoid universal accuracy claims.

### 2. Secure OCR pipeline
- Build upload → validation/quarantine → preprocessing (rotation, crop, contrast) → OCR → structured extraction → schema validation → review → save pipeline. Apply file size/page limits, timeout, worker memory/CPU limits and safe temp cleanup. Treat PDF/image contents as untrusted data, not AI instructions; prevent arbitrary file/network/tool access from model outputs.
- Evaluate PaddleOCR/Tesseract/Docling as approved CPU baseline; compare Indic OCR, document VLM and mobile runtime candidates only when licenses and resources allow. Pin weights/checksums; expose offline model download procedure and optional GPU adapter. Implement queue, job status, progress, retry, cancel, dead-letter and idempotency; maintain input/output checksums and model provenance.
- Define schema: merchant, GSTIN, invoice number/date, currency, items, quantity, unit price, tax components, discount, total, payment text, warranty/serial evidence, confidence and bounding boxes. Normalize Indic digits and dates conservatively; no hallucinated fields. Missing/ambiguous values null with reasons. Compare line sum, tax and total; discrepancies flagged. Require review and confirmation before wallet save or financial posting; never auto-issue GST invoices from OCR.
- Add mobile capture quality hints and optional on-device OCR with server/manual fallback. Do not upload sensitive images without clear permission and user action. Implement WhatsApp receipt intake only via authorized official integration with explicit consent and local sandbox.

### 3. AI categorization and search
- Build deterministic category rules baseline and optional embedding/classifier for suggested labels; support user correction. Use scoped retrieval and isolate vector indexes per consumer/tenant. Implement duplicate candidates from normalized totals/date/merchant/hash with user decision. No cross-tenant training or retrieval by default.
- Add voice-to-cart in supported languages using approved ASR/translation, map utterance to allowed SKU and quantity candidates, confirm ambiguity and display editable draft. Never finalize payment or invoice on unconfirmed voice command. Include accessible manual workflow and microphone permission only when needed.

### 4. Forecasting and safe analytics
- Start with seasonal naive/moving average baseline for sales and demand, then test approved forecasting model (e.g. Chronos candidate) using rolling-origin holdout, no future leakage, MAE/WAPE where meaningful, uncertainty and sparse-data fallback. Record festival/calendar features and distinguish forecasts from facts. Provide SKU/store scopes and override/review; do not automatically order inventory.
- Implement natural-language analytics as constrained read-only metric/query interface. Use allowlisted tables/views/operations, server-derived tenant scope, row/time limits, parameterization, no arbitrary model SQL execution, no writes/DDL or sensitive columns. Return query interpretation, filters, data freshness and limitations. Test malicious prompts and tenant bypass attempts.
- Complete localized UI translations, receipt PDF and printer fonts; have native speaker review where available. Do not claim regional-language accuracy without test evidence. Track model/dataset redistribution in notices and allow AI disabled mode.

## Required deliverables

- `services/ai-worker/{ocr,preprocess,extract,categorize,forecast,voice}/`
- `services/api/modules/ai_jobs/, packages/receipt-schema/`
- `apps/web/features/ocr-review/, ai-analytics/; mobile capture/review UI`
- `tests/fixtures/synthetic-receipts/, scripts/evaluate_ocr.py, scripts/evaluate_forecast.py`
- `docs/ai/model-cards/, dataset-register.md, evaluation.md, privacy.md`

## Mandatory verification cases

- Run OCR benchmark by language/layout, schema and amount checks, low-confidence review, duplicate job replay, malformed PDF and prompt-injection tests.
- Verify model output cannot finalize financial mutation or access another tenant; test disabled/timeout/manual fallback.
- Forecast rolling backtest vs baseline; report uncertainty, sparse data and resource limits.
- Test voice ambiguity, permission denial, translation/font rendering and read-only analytics query limits.

## Stage acceptance gate

Functional OCR and review workflow plus evaluated AI features; each model/license/runtime/accuracy claim backed by actual evidence, with unverified or hardware-dependent items flagged.

**Execute this stage now.** Inspect the workspace first, implement the tasks in dependency order, run the verification cases, and write the handoff. Do not advance beyond this stage without recording its gate status.
