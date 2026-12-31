# POS adapter compatibility

The [agent](../../services/pos-agent/README.md) imports only merchant-selected files. Its test print preview is isolated from the queue. A vendor name identifies an investigation target. No vendor application has been certified.

| Source | Input and contract version | OS exercised | Permission | Decision and next test |
|---|---|---|---|---|
| Generic export | Local CSV or JSON as defined in [import schema](../architecture/import-schema.md), v1 | Windows, Linux and macOS | Read the selected file or dedicated folder and write a private queue | Synthetic input passed. Verify merchant mapping before import |
| Print fixture | OpenBillX test sale v1 | Windows, Linux and macOS | Read one selected file | Preview only. No printer interaction |
| Tally | No native version verified | None | Owner-approved export required | Compare tax components and credit note references to a licensed fixture |
| Marg | No native version verified | None | Owner-approved export required | Map pack size, expiry and batch returns with a licensed fixture |
| Petpooja | No native version verified | None | Official export authorization required | Compare order splits, voids and service amounts |
| GoFrugal | No native version verified | None | Store-approved export required | Verify outlet identifiers and offline replay |
| Other vendors | Disabled until a documented version is supplied | None | Explicit operator opt-in | Record format, account scope, OS, permissions and sample hash before adding a parser |

An adapter declares format, revision, original sale ID, authorized tenant and store. Map catalog references to known products, normalize decimal quantities, preserve original line prices and tax semantics, then obtain an operator preview. Reject missing fields, unsupported taxes, unmapped items and changed duplicates. Replay the same idempotency key only with identical input and original scope. Keep the source intact. Without validated mapping, use manual checkout. Windows and macOS installation, printer interception, driver access and unattended pairing remain unverified. No administrator privilege or spooler interception is needed to select a local export.

Each proposed connector must pass the generic fixture tests, a two-store denial case, offline retry and a vendor-specific comparison of line amounts, returns, invoice totals and journal balances. Record vendor release, OS, configuration and reviewer with the fixture. Never use production customer records in CI.

## Hosted platform checks

At cdd0f13, five CLI tests passed on each hosted runner. The [test cases](../../tests/test_pos_files.py) create isolated temporary files, validate strict input, replay a drop, reject linked inputs and a shared queue, preview two synthetic print lines and verify the output omits fixture identifiers. Windows used hard links. Linux and macOS also used symbolic links.

[POS files (ubuntu-latest)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52770890553/job/163335077108) · [POS files (windows-latest)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52770890553/job/163335077165) · [POS files (macos-latest)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52770890553/job/163335077168)

The [API test](../../tests/test_pos_checkout.py) on Linux verifies one invoice, two sale movements, the same idempotency key on retry and a pending queue after session revocation. There is no printer driver, native application installer or tested integration with a real device. A hosted runner does not establish permissions or physical compatibility at a merchant site.

## Hosted runner availability

The [PR run at cf1ab92](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52819799458) passed on all three platforms. GitHub canceled the [branch macOS job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52819790896/job/163502312733) before any step ran and reported hosted Apple silicon capacity constraints. The Python file tests now use the standard macOS 26 Intel runner alongside Ubuntu and Windows. The runner selection does not change the file formats or grant physical device access.

## Paired file workflow

The [paired CLI](../../services/pos-agent/README.md) accepts one selected JSON or CSV export. The [local test record](../quality/paired-tests.xml) covers encrypted disk state, corrupt ciphertext, digest-based correction, retry limits, one-use registration, store checks, lost responses and device revocation. The desktop file cases use temporary directories and a loopback service. The API cases use synthetic shops and include the restricted PostgreSQL role. The optional ESC/POS fixture preview remains offline and independent of checkout. Workstation key management, printer hardware, installer behavior and vendor authorization require field checks.
