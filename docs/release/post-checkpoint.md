# Verification after 0cbc259

[The checkpoint register](../requirements/post-0cbc259.csv) retains all 50 original rows, P0 first. Group A has local evidence for three P0 instructions and one P1 instruction. Group B has 26 P0 and 20 P1 rows requiring outside evidence. The external dependency and the remaining engineering task are separate columns. A blocked gate does not imply that all associated code is complete. All 15 [priority stories](../requirements/gap-matrix.csv) retain a separate external gate.

| Original instruction | Local acceptance evidence | Limit |
|---|---|---|
| S01-004 | The [68 assessments](../research/assessments.csv) reconcile each C-ID with its source line, feature description, differentiator, pricing, API and license claims, platform mentions, dated observations and possible gaps. | Platform mentions and report descriptions are leads. Unattributed feedback stays unknown. Independent evidence collection is tracked in S01-002. |
| S04-010 | The connected API checks cover both app entries and the web client. Restricted PostgreSQL tests exercise registration, revoked access, actor and store isolation. Web and mobile each call the privacy API. | Physical shared-device recovery and native provider login require separate approval. |
| S05-005 | The v3 queue preserves v2 rows, blocks unsafe v1 upgrades, persists jittered retry delays and advances a per-deployment, person and tenant acknowledgement counter only in the transaction removing a matching sale. It checks invoice ID, store, actor, tenant and idempotency key. Older failed sales remain visible. | Payment and legal issuance still require server confirmation. The counter cannot replace the list of pending rows. No financial document is issued offline. |
| S11-009 | The [relay](../../integrations/event_relay/README.md) exposes an OpenAPI contract, scoped rotating keys, quota, cursor paging, subscriptions, signed retries, replay checks, destination restrictions and SDK examples. Tests exercised local delivery and recovery. | No external host was contacted. The dispatcher is disabled by default. |

## Regression evidence

The Flutter package reported `00:09 +23: All tests passed!`. Both applications passed their launch test. The connected run reported `00:10 +2: All tests passed!` and `Web client confirmed one mobile invoice, balanced journals and wallet isolation.` The restricted and sandbox suites recorded `16 passed, 1 warning in 29.76s` on PostgreSQL and `41 passed, 1 skipped, 2 warnings in 21.75s` on SQLite. The [PostgreSQL](../quality/checkpoint-contract.xml) and [SQLite](../quality/checkpoint-local.xml) reports omit hostnames. These are focused runs.

The lifecycle feed now projects existing issuance records into version 1 and exposes claim and correction invalidations without tokens, buyer data or wallet IDs. Claims use the tenant of the locked invoice only during the event write. Repeated checkout, claim and refund requests do not duplicate notifications. A GSTIN request is never a completed correction. Debit notes preserve cess and reverse-charge responsibilities. A qualified reviewer must still check each statutory case.

See the [activation guide](../ops/partner-activation.md) for missing service credentials, the WhatsApp status contract and the UPI and refund review boundaries. The local UPI intent never marks a payment successful. Refund loss keeps the reservation pending for reconciliation.

## Runtime image comparison

The [Trivy 0.77.0 and ZAP job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53175943639/job/164668459752) built three pinned Alpine images at 0053a3f. The [scan record](../quality/container-scan.json) binds the downloaded reports to the GitHub archive SHA-256, image IDs and source inputs. The [older report](../quality/container-review.json) counted the combined API and OCR image once. This comparison counts package/advisory rows. A different distribution changes the packages and advisory feed. It does not establish that each upstream vulnerability was patched.

| Runtime | Previous High + Critical | Current High + Critical | Current with fixes |
|---|---:|---:|---:|
| API | 128 including OCR | 0 | 0 |
| OCR worker | Included above | 0 | 0 |
| Standalone web | 12 | 0 | 0 |

Each report included OS and language package results. No advisory exclusions were added. The anonymous ZAP baseline recorded 60 passes, zero failures and two warnings for inline scripts and the need for modern web application coverage. Reassess authenticated flows independently. Rebuild and scan the actual release digests before distribution.

The regenerated Python, web and mobile notice files were unchanged. CycloneDX inventories include 74 Python and 114 web components. Screening found no direct GPL or AGPL declaration in the application inventories. A separate redistribution decision remains necessary for native binaries, system utilities including Poppler, PyInstaller and its bootloader exception, LGPL obligations and the missing client-only notice. The [policy](../compliance/license-policy.md) requires separate evidence for these items. No blanket distribution clearance is asserted.

## Candidate verification

The [clean container restart](../quality/split-restart.json) from [the isolated runner](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53175937336) verified 47 operations before and after restart, 93 row policies and a 200-line checkout with the split container definitions. Its separately built image IDs differ from the scan job's IDs. For private Cloud staging the application sources and standalone web output at 0053a3f were deployed onto retained runtime layers. PostgreSQL stayed on revision 0024. Both 47-check service runs passed, followed by Chromium shards of 10 and 7 tests. This verifies the application update in that environment. The new Alpine layers were tested separately on GitHub.

The [bc61774 API job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53177304395/job/164672747966) recorded `290 passed, 23 skipped, 2 warnings in 58.21s` on SQLite and `312 passed, 1 skipped, 1 warning in 86.18s (0:01:26)` on PostgreSQL. The full deployment preflight rejected mismatched proxy origins, public cookie settings, duplicate database secrets and a malformed key. A separate PostgreSQL 17 restore compared one invoice, one journal, one inventory event and two stock movements by ordered SHA-256 and row counts. The [package instructions](downloads.md) distinguish testing, signing and publication. The [Pages build](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53177308866) produced the reviewed HTML and CSS. The two packaged files were checked inside the archive. No public deployment ran on the pull request.

A subsequent [focused run](../quality/partner-recovery-tests.xml) recorded `12 passed, 2 warnings in 11.94s`. It covered the combined lost acknowledgement, private wallet, reward, processor withdrawal, refund, stock, accounting and erasure-request sequence. The [provider drills](../ops/partner-activation.md) tested isolated key rotation, replay, late settlement and cancellation. External gateways, signed devices and legal approval remain EXTERNAL_GATE_BLOCKED.
