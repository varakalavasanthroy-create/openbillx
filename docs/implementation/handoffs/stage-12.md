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
