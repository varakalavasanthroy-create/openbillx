# POS adapter compatibility

The only implemented input is a merchant-selected export. A vendor name identifies an investigation target. No vendor application has been certified.

| Source | Input and contract version | OS exercised | Permission | Decision and next test |
|---|---|---|---|---|
| Generic export | Local CSV or JSON as defined in [import schema](../architecture/import-schema.md), v1 | Linux | Read the selected file and write a private queue | Exercise invalid data, replay and tenant selection before import |
| Tally | No native version verified | None | Owner-approved export required | Compare tax components and credit note references to a licensed fixture |
| Marg | No native version verified | None | Owner-approved export required | Map pack size, expiry and batch returns with a licensed fixture |
| Petpooja | No native version verified | None | Official export authorization required | Compare order splits, voids and service amounts |
| GoFrugal | No native version verified | None | Store-approved export required | Verify outlet identifiers and offline replay |
| Other vendors | Disabled until a documented version is supplied | None | Explicit operator opt-in | Record format, account scope, OS, permissions and sample hash before adding a parser |

An adapter declares format, revision, original sale ID, authorized tenant and store. Map catalog references to known products, normalize decimal quantities, preserve original line prices and tax semantics, then obtain an operator preview. Reject missing fields, unsupported taxes, unmapped items and changed duplicates. Replay the same idempotency key only with identical input and original scope. Keep the source intact. Without validated mapping, use manual checkout. Windows and macOS installation, printer interception, driver access and unattended pairing remain unverified. No administrator privilege or spooler interception is needed to select a local export.

Each proposed connector must pass the generic fixture tests, a two-store denial case, offline retry and a vendor-specific comparison of line amounts, returns, invoice totals and journal balances. Record vendor release, OS, configuration and reviewer with the fixture. Never use production customer records in CI.
