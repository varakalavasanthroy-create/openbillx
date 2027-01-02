# Implementation status

The [post-0cbc259 review](../release/post-checkpoint.md) records 95 of 141 original instructions verified locally. The [checkpoint register](../requirements/post-0cbc259.csv) identifies 46 remaining rows with EXTERNAL_GATE_BLOCKED dependencies and outstanding engineering work. No stage has independent production approval.

The [candidate checks](../release/post-checkpoint.md#candidate-verification) cover 47 operations twice on private staging and on a separate clean Compose runner. [Trivy](../quality/container-scan.json) reported zero High or Critical package findings in each of the three rebuilt runtime images. The [download runbook](../release/downloads.md) covers previews and signing. Public distribution remains EXTERNAL_GATE_BLOCKED.

The [deployment checks](../release/operations-review.md) record the MFA and recovery aliases, optional scanner, metrics, offline payment contracts, benchmark and notice generation. Private staging passed 47 checks twice and both browser groups on schema 0024 at 07ac8a1. At e0fcba2 all 47 service checks passed before and after restart. Both Chromium groups passed again, covering 17 tests. The [partner trials](../../integrations/provider_trials/README.md) add limited evidence for stages 04, 07, 09 and 11. [Mobile capture](../mobile/capture.md) records the scanner, receipt link, printer simulation and connected client results. The historical image scan has been superseded by the [three-image review](../quality/container-scan.json). Commercial and device approvals remain open.

The [Sprint 2 report](../release/sprint-2.md) records the modular split and migration 0023 receipt checks at a8ceceb. Hosted checks passed. A private staging run exposed a catalog form race. See the [Sprint 3 record](../release/sprint-3.md) for the correction, OCR and local POS tests.

The [Sprint 1 report](../release/sprint-1.md) records hosted verification for migration 0022 and the [security procedure](../ops/sprint-1.md). Independent approval and deployment evidence remain separate.

OpenBillX is a developer build. The table records the work verified or documented in each stage. PASS applies only to the named local acceptance scope in that handoff. Each stage retains its full backlog. PARTIAL means that checks or features in the acceptance gate remain open. See the [acceptance report](../release/acceptance-report.md), [open requirements](../release/blockers.md), [risk register](risk-register.md) and [historical checkpoint](recovery-checkpoint.md).

The [private staging exercise](../quality/staging-0018.json) passed 42 checks before and after a full service restart at schema 0018. Both extended runs exceeded the checkout retry latency target. A [restore and migration rehearsal](../quality/tenant-recovery.json) preserved 10,332 rows and verified 46 document files before moving to schema 0018. The [source and platform summary](../requirements/evidence-summary.md) covers 91 locally evidenced instructions and 50 open ones. Use the [complete register](../requirements/review-matrix.csv) for the next verification step in each row.

The [completion plan](../requirements/completion-plan.md) links each remaining instruction to its stage, owner, dependencies, deliverables and required tests. The release check compares the original prompts with the tracker before it evaluates approvals.

| Stage | Area | Latest work | Local acceptance |
|---|---|---|---|
| [01](handoffs/stage-01.md) | Research and requirements | Index source claims, priorities, uncertainty and dependencies | PASS for inventory |
| [02](handoffs/stage-02.md) | Component selection | Review weighted alternatives and verify software inventories | PARTIAL |
| [03](handoffs/stage-03.md) | Development environment | Check contract drift, disposable seeds and isolated recovery | PASS for local development |
| [04](handoffs/stage-04.md) | Identity and APIs | Provision an organization and its first store, pair read-only devices and verify cross-business restrictions | PARTIAL |
| [05](handoffs/stage-05.md) | Billing and receipts | Price 200-line carts, reconcile stock and retry a completed sale with both locks held | PASS for local checkout and receipts |
| [06](handoffs/stage-06.md) | Merchant and inventory | Trace stock by store and batch, review cash shifts and configure receipt settings | PASS for core merchant workflow |
| [07](handoffs/stage-07.md) | CRM and loyalty | Review audience and consent, manage support, issue coupons and check customer rewards | PARTIAL |
| [08](handoffs/stage-08.md) | Consumer wallet | Verify receipt claims, corrections, budgets, allocations and revocable group sharing | PASS for the local web wallet |
| [09](handoffs/stage-09.md) | Android and iOS | Check Android debug bundles and launch each iOS app twice on a fresh simulator | PARTIAL |
| [10](handoffs/stage-10.md) | OCR and AI | Check straightening, bounded retries, structured amounts and user confirmation before saving receipts | PARTIAL |
| [11](handoffs/stage-11.md) | Payments and accounting | Document settlement identities and verify retry-safe accounting | PASS for manual accounting and matching |
| [12](handoffs/stage-12.md) | Advanced integrations and verticals | Review optional wallet offers and verify encrypted POS queues, store revocation and export replay on three operating systems and review synthetic deposits with expiring consent | PARTIAL |
| [13](handoffs/stage-13.md) | Security and deployment | Measure restricted database workloads and test redacted monitoring, revocation and recovery | PARTIAL |
| [14](handoffs/stage-14.md) | Documentation and release | Publish a test and dependency register and enforce release checks | PARTIAL |
