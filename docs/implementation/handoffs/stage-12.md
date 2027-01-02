# Stage 12 · Advanced integrations and verticals

Gate is PARTIAL.

## Implemented or recorded

An explicit opt-in canonical JSON file agent has a durable local queue and duplicate fingerprint. Vertical records can be stored through an authenticated API.

The canonical POS adapter is covered by a duplicate import and changed-payload test. Real hardware and partner data remain unverified.

## Current revision

The [opt-in POS agent](../../../services/pos-agent/README.md) now accepts selected CSV and JSON files and a one-time drop folder, and checks ESC/POS fixtures offline. See the [OS evidence](../../integrations/pos-compatibility.md) and [lost acknowledgement test](../../../tests/test_pos_checkout.py). REQ-S12-004 adds [paired operation](../../quality/paired-tests.xml) with encrypted local state, digest-only quarantine, retry limits, correction and revocation. Field installations and real printers remain open.

The [synthetic Account Aggregator simulator](../../../integrations/account-aggregator/README.md) exercises account and date limits, withdrawal during retrieval, conflict quarantine, expiry and human review. [RBI research](../../integrations/account-aggregator.md) documents the unresolved live conditions. This is a separate loopback application. No bank or provider connection is configured.

The tenant owner can enable record types and disable the restaurant workflow after closing active tickets. [Module controls](../../ops/modules.md) list review gaps for each vertical. Enabling a record type never authorizes external or regulated activity.

The checkout kitchen panel sends a cart to a table, lists active tickets by store, advances their state and previews integer guest shares. Tickets do not reserve inventory. A cashier must complete the sale independently.

## Earlier work

The opt-in [file agent](../../../services/pos-agent/README.md) accepts validated CSV batches and guards queue scope on retry. The kitchen API keeps preparation, cancellation and split previews separate from posted stock and invoicing.

## Remaining work

Managed workstation installation, key custody, kitchen-to-invoice reconciliation, food-service compliance, pharmacy consent and batch tracking, electronics serials, apparel exchanges, recurring services, offers, signed wallet passes, live Account Aggregator approval and authorized vendor or printer integrations remain.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Optional wallet offers at 0020

In Campaigns, an owner or a manager with all-store access can draft one plain-text placement for rewards members. The owner explicitly approves it. Only one placement may be active, and it expires within 30 days. The public code is common to all recipients. Sharing a code carries no payment, referral reward or information about the referring person. Existing loyalty points remain separate. No external sponsor can access the system.

A linked customer can opt in under My rewards after granting marketing permission. A local channel block, a new marketing decision, unlinking or withdrawing the separate sponsored purpose prevents further delivery. The customer must request the placement online. It is never printed on an invoice. A day stamp on the active link enforces a daily limit in India. It contains no offer identifier. Each response increments a total served counter and, for a valid shared code, a referral counter. No purchase or customer IDs are sent to advertisers. Reports round down to groups of five and suppress smaller counts. These numbers measure successful requests, not verified human views or purchases.

See [the browser exercise](../../../tests/e2e/engagement.spec.ts) and [the API exercises](../../../tests/test_sponsored.py). This is web and API evidence for REQ-S12-008. Native placement, lawful-basis review, real sponsors and commercial terms remain outside this local acceptance.

## Billing and reporting update

The [delta](../../requirements/delta.csv) adds the 29 benchmark areas to the 68 competitor entries, 15 priority scenarios and open obligations. It preserves the primary test and points to the remaining owner and evidence limit. A local match does not determine price, reach, current availability or legal entitlement. Follow up on omissions and grouped claims before closing the analysis.

## Wallet pass rehearsal

The optional [pass library](../../../integrations/wallet_passes/README.md) prepares owner-requested receipt, reminder and rewards passes. [Adapter tests](../../../tests/test_wallet_passes.py) use ephemeral signers and the existing receipt QR and PDF endpoints. REQ-S12-009 remains open for provider credentials, update delivery, source withdrawal propagation, privacy review and device validation.
