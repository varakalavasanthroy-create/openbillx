# Master execution guide — independent open-source Billbox alternative

This pack contains 14 sequential implementation prompts, using the 14-stage development plan established in the conversation. The attached Gemini report itself has 13 stages (section 22); this pack separates requirements, component selection and repository setup, combines Android/iOS into one stage and separates payments/accounting. No report feature is intentionally removed. The scope includes relevant capabilities and identified gaps from all 68 competitor entries, not a guarantee of duplicating unrelated or regulated products.

## How to execute

1. Extract the ZIP into a dedicated development workspace. Keep the supplied research report and `competitor_seed.csv` available to the coding agent. The seed includes B000 (benchmark) and all 68 numbered entries as originally reported; it is not independent verification.
2. Start with Stage 01. Copy its entire Markdown text into Codex or Claude Code (or instruct the agent to read the file). Give it access to the intended repository, not unrelated personal files. Gemini can use the prompts for research/planning, but actual implementation requires a coding environment.
3. Run the stage and inspect `docs/implementation/handoffs/stage-XX.md`, test logs, and traceability. Resolve or explicitly accept blockers before beginning dependent work. Use the next prompt in the same workspace. Never discard the tracker or reinitialize an existing repository.
4. For a new coding session, ask the agent to read the master guide, report, current stage prompt, previous handoff and Git status. Continue the stage rather than restarting the whole project.
5. Keep external services disabled or sandboxed until credentials, license and permissions are approved. Do not push public repositories, submit apps, provision paid infrastructure, send messages or transact without explicit approval.

## Stage index

| Stage | Prompt file | Outcome |
|---|---|---|
| 01 | [Requirements extraction and all 68 competitor assessments](01_requirements-extraction-and-all-68-competitor-assessments.md) | Transform the entire Gemini report into a deduplicated, evidence-based product requirements system and implementation backlog. Do not build product features yet. |
| 02 | [License verification and open-source component selection](02_license-verification-and-open-source-component-selection.md) | Select a maintainable, legally reusable component stack through reproducible evaluation, not repository popularity. |
| 03 | [Repository setup and development environment](03_repository-setup-and-development-environment.md) | Create the actual monorepo, repeatable local environment and baseline CI. Deliver running skeletal web, mobile and API apps with health checks. |
| 04 | [Database, authentication and core APIs](04_database-authentication-and-core-apis.md) | Implement secure tenant-aware persistence, identity, authorization, consent, audit and versioned API foundation. |
| 05 | [Digital receipts, GST billing and POS](05_digital-receipts-gst-billing-and-pos.md) | Deliver the working billing engine, native POS checkout, offline-safe invoice issuance and private digital receipt delivery. |
| 06 | [Merchant dashboard and inventory](06_merchant-dashboard-and-inventory.md) | Implement merchant operations from onboarding to stock management, multi-store analytics and administrative settings. |
| 07 | [CRM, marketing and loyalty](07_crm-marketing-and-loyalty.md) | Build consent-aware customer engagement, segmentation, rewards and campaign workflows without paid-service lock-in. |
| 08 | [Consumer receipt and warranty wallet](08_consumer-receipt-and-warranty-wallet.md) | Create a private cross-store receipt, warranty, expense and family sharing system accessible on web and later mobile. |
| 09 | [Android and iOS applications](09_android-and-ios-applications.md) | Deliver two shared-code Flutter applications on both mobile platforms, with reliable local data, device features and real API integration. |
| 10 | [OCR, AI and multilingual functionality](10_ocr-ai-and-multilingual-functionality.md) | Implement auditable receipt extraction, multilingual support, safe forecasting and AI assistance using verified open-source components. |
| 11 | [Payments, accounting and external integrations](11_payments-accounting-and-external-integrations.md) | Implement trustworthy payment reconciliation and accounting with optional licensed-provider adapters and interoperable APIs. |
| 12 | [Advanced competitor gaps and industry-specific modules](12_advanced-competitor-gaps-and-industry-specific-modules.md) | Close remaining relevant market gaps across all 68 competitors, including authorized POS bridges, vertical workflows, wallet passes and interoperability. |
| 13 | [Security testing, performance optimization and deployment](13_security-testing-performance-optimization-and-deployment.md) | Harden the full system, verify correctness and recovery, and prepare reproducible self-hosted and production deployments. |
| 14 | [Documentation, distribution and public open-source release](14_documentation-distribution-and-public-open-source-release.md) | Package a verifiable open-source release with complete documentation, reproducible builds, contributor workflow and final coverage audit. |

## Report-to-plan mapping

| Gemini report stage (section 22) | Prompt stage(s) |
|---|---|
| 1 Research & Specs | 01 |
| 2 OSS Selection & Repo Setup | 02–03 |
| 3 Core Architecture | 04 |
| 4 Billing & Digital Receipts | 05, 11 |
| 5 Merchant Dashboard | 06–07 |
| 6 Consumer Receipt Wallet | 08 |
| 7 OCR & AI Integration | 10 |
| 8 Android Application | 09 |
| 9 Apple iOS Application | 09 |
| 10 Market-Gap Differentiators | 11–12 |
| 11 Security & QA | 13 (also tested throughout) |
| 12 Production Deployment | 13 |
| 13 Public Open-Source Release | 14 |

## All 15 report gap priorities

| Report opportunity | Priority | Primary prompt stages |
|---|---|---|
| POS print-spooler / integration | P0 | 05, 12 |
| Offline-first GST billing | P0 | 05, 09 |
| WhatsApp utility + app-free QR | P0 | 05, 07 |
| Consent and data ownership | P0 | 04, 07, 08, 13 |
| Cross-store receipt and warranty wallet | P1 | 08, 09 |
| Multilingual/Indic OCR | P1 | 10 |
| Buyer GSTIN correction workflow | P1 | 05, 11 |
| Regional-language UI | P1 | 09, 10 |
| Pharmacy and restaurant automation | P1 | 12 |
| Bill split + UPI | P2 | 08, 11 |
| On-device AI and voice billing | P2 | 10, 12 |
| Forecasting and NL analytics | P2 | 10 |
| Retail media | P2 | 12 |
| Google/Apple Wallet passes | P3 | 12 |
| Account Aggregator reconciliation | P3 | 12 (authorized partner required) |

## Resume prompt (copy when returning to a partially completed stage)

Read the full research report, master guide, current stage file, AGENTS.md, previous stage handoff and traceability CSV. Inspect Git status and existing code. Compare implemented functionality against the current stage acceptance gate. Resume only incomplete requirements, preserve user changes, verify tests before claiming completion, and update the status and handoff files. Do not restart or advance automatically. Report blockers and exact commands.

## Scope and verification notes

The prompts are implementation instructions, not completed code. The report's claims about competitors, licenses, releases, laws, pricing, models and availability have not been independently audited here. Each prompt requires source checking before relying on them. Technology choices (Next.js, Flutter, FastAPI, PostgreSQL, Apache-2.0 candidate) are provisional until Stage 02. Some hardware, paid providers, government integrations, payment partners and iOS signing require separate access/approval. Keep the core self-hostable with local fallbacks. Never label an untested or blocked feature complete.
