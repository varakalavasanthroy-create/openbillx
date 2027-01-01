# Open release requirements

The [post-0cbc259 review](../release/post-checkpoint.md) records 95 of 141 original instructions verified locally. The [checkpoint register](../requirements/post-0cbc259.csv) identifies 46 remaining rows with EXTERNAL_GATE_BLOCKED dependencies and outstanding engineering work. No stage has independent production approval.

The [candidate checks](../release/post-checkpoint.md#candidate-verification) cover 47 operations twice on private staging and on a separate clean Compose runner. [Trivy](../quality/container-scan.json) reported zero High or Critical package findings in each of the three rebuilt runtime images. The [download runbook](../release/downloads.md) covers previews and signing. Public distribution remains EXTERNAL_GATE_BLOCKED.

The [deployment checks](../release/operations-review.md) record the MFA and recovery aliases, optional scanner, metrics, offline payment contracts, benchmark and notice generation. Private staging passed 47 checks twice and both browser groups on schema 0024 at 07ac8a1. At e0fcba2 all 47 service checks passed before and after restart. Both Chromium groups passed again, covering 17 tests. The [partner trials](../../integrations/provider_trials/README.md) add limited evidence for stages 04, 07, 09 and 11. [Mobile capture](../mobile/capture.md) records the scanner, receipt link, printer simulation and connected client results. The historical image scan has been superseded by the [three-image review](../quality/container-scan.json). Commercial and device approvals remain open.

## Container and device review

**PARTIAL** · The [e0fcba2 image review](../quality/container-review.json) found no high or critical findings with a fix version, but 140 high or critical package/advisory rows without a listed fix. Production remains blocked. The [operations review](operations-review.md) details the scope. [Mobile capture](../mobile/capture.md) remains EXTERNAL_GATE_BLOCKED for physical testing and trusted link association.

## Receipt renderer

**PARTIAL** · The [isolated package audit](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110442141/job/164462945175) found CVE-2026-137940 in Pillow 13.0.0, a dependency in the requested ReportLab configuration. No fixed version was listed. Keep Cairo in the application lock. Recheck the advisory and run `pip-audit -r requirements.lock` with a corrected candidate in an isolated branch before changing renderers. Require PDF text, page-size and physical printer checks. No vulnerability waiver is recorded.

## Local shop readiness

The [Sprint 3 record](sprint-3.md) covers the fixed export profiles, synthetic print stream, opt-in recognition adapter and local restore. Vendor compatibility, physical printing and regional accuracy remain EXTERNAL_GATE_BLOCKED. Test jobs must never dispatch production messages or submit real sales. A hardware reviewer must verify printer status, reconnects, encoding and reprints on the target model before switching a live print path.

## External verification by stage

A passing synthetic test does not satisfy an external gate. Retain the evidence owner, target revision, scope and test date before changing any status.

| Stage | Status | Evidence still required |
|---|---|---|
| 01 | EXTERNAL_GATE_BLOCKED | Merchant interviews and current third-party price checks |
| 02 | EXTERNAL_GATE_BLOCKED | Licensed regional receipts, multilingual accuracy and redistribution review |
| 03 | EXTERNAL_GATE_BLOCKED | Confirm runner capacity and clean Android, iOS and Docker artifacts for the release candidate |
| 04 | EXTERNAL_GATE_BLOCKED | Authorized OIDC identity provider, managed keys and rotation rehearsal |
| 05 | EXTERNAL_GATE_BLOCKED | Authorized GST IRP credentials and qualified Rule 46 review |
| 06 | EXTERNAL_GATE_BLOCKED | Physical barcode scanner and stock acceptance |
| 07 | EXTERNAL_GATE_BLOCKED | Approved WhatsApp utility templates, WABA and DLT sender identity |
| 08 | EXTERNAL_GATE_BLOCKED | FCM and APNs devices, consent and revocation evidence |
| 09 | EXTERNAL_GATE_BLOCKED | Physical Android and iOS, Bluetooth printers, release identities and signing |
| 10 | EXTERNAL_GATE_BLOCKED | Regional holdout corpus, permissions and optional model budget |
| 11 | EXTERNAL_GATE_BLOCKED | Gateway onboarding, approved accounts and reconciliation tests |
| 12 | EXTERNAL_GATE_BLOCKED | Vendor POS licenses, wallet issuer certificates and Account Aggregator authorization |
| 13 | EXTERNAL_GATE_BLOCKED | Approved production host, DNS, TLS and encrypted offsite restores |
| 14 | EXTERNAL_GATE_BLOCKED | Independent release approval, signed artifacts, publication authorization and pilot acceptance |

Read the [acceptance report](acceptance-report.md) alongside the full [stage backlog](../implementation/backlog.md).

The [generated completion plan](../requirements/completion-plan.md) lists the current count by stage. Filter the [requirement register](../requirements/review-matrix.csv) by in_progress to see each next action. A locally tested instruction still requires independent stage approval. Read the [source register](../requirements/source-matrix.csv) for partner and evidence limits. The production check also blocks on one web notice awaiting review for client-only 0.0.1.

## Stage 01 · Research and requirements

Several prices, app identities, product limitations and complaint claims remain unverified. Recheck the observation log before relying on them. Confirm country and plan restrictions. These are research limits after the inventory gate.

## Stage 02 · Component selection

Finish implementation spikes and review individual model and dataset terms, redistribution of native libraries, platform SDK terms and representative device and multilingual trials. The API image installs Debian Tesseract language packs. The repository contains no trained weights or external training data.

## Stage 03 · Development environment

Verify first-run behavior on other developer platforms and unattended failover. Confirm the SDK and runner setup before device work.

## Stage 04 · Identity and APIs

OIDC with PKCE, lost-factor support, privacy fulfillment, broader ownership constraints, production malware scanning and platform administration remain. Directories are tenant-wide. Review the complete runtime role and storage boundary.

## Stage 05 · Billing and receipts

Effective-dated tax rules, cess, reverse charge, full statutory particulars, correction documents, printer tests, Indic shaping and conflict resolution UI remain. IRP access and qualified tax review are required for statutory use.

## Stage 06 · Merchant and inventory

Legacy cost conversion, purchase invoice matching, batch, serial and expiry tracking, shifts, advanced reporting and broader administration remain.

## Stage 07 · CRM and loyalty

Verify provider callbacks, rate limits, remote receipts and approved templates in a provider sandbox. Gift cards and referrals still need a closed-loop ledger, accounting review and abuse controls. No real dispatch is enabled.

## Stage 08 · Consumer wallet

All nine original wallet instructions have local evidence. Eight gained that evidence since e4a581a. Signed device acceptance, upload malware screening, reliable offline startup, privacy request fulfillment and an independent review of sharing and retention are still required. Notifications use the in-app inbox.

## Stage 09 · Android and iOS

The shared scanner, receipt link review and print transport interface have local checks. Camera and printer hardware, domain association, push, complete translations, offline device acceptance and production signing remain. Native build results are separate from physical device acceptance.

## Stage 10 · OCR and AI

Extend the synthetic language trial to representative receipts, handwriting and item extraction. Model and dataset trials, calibrated quality metrics, voice billing, on-device runtimes and native translation reviews remain.

## Stage 11 · Payments and accounting

Live gateway, IRP and bank access, external refunds, supplier invoice matching, full period statements, automated settlement feeds, outbound webhooks and ERP adapters remain. Manual recording cannot move funds.

## Stage 12 · Advanced integrations and verticals

Managed workstation installation, key custody, kitchen-to-invoice reconciliation, food-service compliance, pharmacy consent and batch tracking, electronics serials, apparel exchanges, recurring services, offers, signed wallet passes, live Account Aggregator approval and authorized vendor or printer integrations remain.

## Stage 13 · Security and deployment

Complete mobile and container security review, independent application-role review, dedicated multi-store load and recovery validation, TLS ingress, offsite encrypted backups and monitoring remain. Production deployment requires operator approval.

## Stage 14 · Documentation and release

Full acceptance depends on the other gates, verified redistribution rights, signing, device and store review, support ownership and production evidence. Only private staging with synthetic data is authorized.
