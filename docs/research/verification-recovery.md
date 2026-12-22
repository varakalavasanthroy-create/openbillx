# Recovered research verification

The preserved Gemini report is the source of the original 68 competitor entries and the separate Billbox benchmark. Its 149,682 bytes match the recorded SHA-256 `db0df49d5b22494455a3716b33cd4e462932febbe47a7fa247d2c804de2c7a10`. This supplement records a new verification pass after workspace restoration. View the [report](input/Open_Source_Billbox_Alternative_Research_Report.md) and [original provenance](provenance.json).

The recovery pass attempted a public primary source for every original ID and recorded 96 retrievals, including alternate pages, license documents and failures. Sixty-seven of the 69 representative responses were readable. Some responses exposed only publisher metadata or a historical record. KillBills identity and Lightspeed pricing remained unresolved. No competitor account, transaction or device was tested. The retrieval record also maps all 29 Billbox areas to existing OpenBillX requirements and identifies the limited claims visible in publisher metadata. [Competitor findings](verification-recovery.csv) · [Retrieval record with UTC timestamps and response hashes](verification-recovery-sources.json)

| ID | Finding that changes how to use the Gemini report | Source |
|---|---|---|
| B000 | Product page metadata advertises WhatsApp e-bills, analytics, campaigns and multi-store management. The retrieved homepage, signup and policy routes exposed the same client-rendered shell, so buyer eligibility, policy text and native app availability remain open. | [Billbox product page](https://dev.billboxai.com/products/ebill) |
| C002 | A 2019 bank-partner announcement verifies a historical Flux receipt experience at selected retailers. The original closure notice and current lifecycle were unavailable in this pass. | [Monzo](https://monzo.com/blog/2019/01/31/flux-monzo-launch) |
| C006 | Apple identifies ePOP AI Inc. as the publisher. The listing alone cannot establish support responsiveness, maintenance or uptime. | [US App Store](https://apps.apple.com/us/app/e-pop-digital-receipts/id1539447389) |
| C010 | refive describes WhatsApp access when enabled by the retailer and an SMS option. This rules out using a blanket lack of WhatsApp across EU providers as a gap claim. | [refive receipt options](https://www.refive.io/en/receipts/) |
| C014 | Shopify localized the retrieved POS price to INR. The cost comparison must preserve edition, term, location options and payment processing fees. | [Shopify POS pricing](https://www.shopify.com/pos/pricing) |
| C021 | The report’s Google Play package is QashierHQ, which advertises business reporting and transaction management. Standalone POS availability requires its own evidence. | [Google Play](https://play.google.com/store/apps/details?id=com.hq.qashier&hl=en) |
| C028 | Petpooja advertises GST billing and inventory for retail and B2B businesses. Its portfolio extends beyond restaurants. | [Petpooja](https://www.petpooja.com/) |
| C055 | BudgetBakers advertises both REST and MCP access. Permissions and plan limits remain untested. | [Wallet](https://budgetbakers.com/en/products/wallet/) |
| C059 | Ramp lists a team-size platform fee in addition to its per-user headline. | [Ramp pricing](https://ramp.com/pricing) |
| C066 | Akaunting master uses Business Source License terms with a restricted production grant and a release-specific four-year transition to GPLv3. Review the exact release before relying on GPL availability. | [Akaunting master license](https://github.com/akaunting/akaunting/blob/master/LICENSE.txt) |
| C068 | InvoiceShelf and Crater are distinct repository records. Both were unarchived at retrieval. The dates, repository flags and license metadata do not establish security, maintained release quality or support. | [InvoiceShelf](https://github.com/InvoiceShelf/InvoiceShelf) · [Crater](https://github.com/crater-invoice-inc/crater) |

## OpenBillX scope and source boundaries

OpenBillX retains documented receipt-link and offline-sale behaviors as parity goals. The primary sources describe the competitor workflows, while the project’s own tests establish local behavior. A separate version and legal review applies before adopting a tax rule, native SDK, payment rail or data provider. Start with the [requirements tracker](../requirements/traceability.csv), [recorded evidence](evidence.csv) and [stage gates](../implementation/status.md).

| Work area | Reference observation | Project requirement |
|---|---|---|
| Receipts | ReceiptHero documents QR, NFC and hyperlinks to browser receipts without registration, with explicit import. Square documents a receipt URL in the payment object. | `REQ-RECEIPT-001` |
| Offline POS | Vyapar advertises offline billing and reconnect sync. Conflict, stale catalog and last-unit cases need project-specific tests. | `REQ-POS-001` |
| Engagement | Wati documents account-scoped messaging APIs. Campaign consent, retries, fees and provider setup remain distinct acceptance requirements. | `REQ-MKT-001` |
| Wallet | Fold describes consent-based financial tracking, while Fetch describes receipt eligibility constraints. OpenBillX retains separate receipt ownership, export and revocation acceptance criteria. | `REQ-WAL-001` |
| Accounting | ERPNext documents immutable ledgers and traceable reversals. OpenBillX verifies equivalent bookkeeping invariants in its own code. | `REQ-ACC-001` |

## Component and license checks

The recovery pass read the exact release license text for Tesseract 5.5.0, tessdata_fast 4.1.0, PaddleOCR 3.0.0, ERPNext 15.0.0, Open Source Point of Sale 3.3.9 and Flutter 3.50.2. The retrieval record identifies the files, references and hashes. Source licenses alone do not cover trained weights, datasets, third-party native code or packaged binaries. [Release license evidence](verification-recovery-sources.json)

- Tesseract, tessdata_fast and PaddleOCR source license texts use Apache 2.0. Their separate installed binary and data versions need to be recorded for distribution.
- ERPNext 15.0.0 uses GPLv3 source terms. Odoo’s 19.0 branch license text describes LGPLv3 and separate bundled libraries. These supply reference workflows for independent integration.
- Invoice Ninja v5-stable uses Elastic License 2.0, including restrictions on hosted or managed access to substantial functionality. Akaunting’s master license includes its own additional production-use restrictions.
- The Open Source Point of Sale 3.3.9 file contains an MIT license text followed by a mandatory visible unmodified footer condition. A plain MIT label omits that condition.
- Flutter 3.50.2 carries BSD-style source license terms. Official SDK, native engine and app package dependencies still need release-specific notices.

The baseline Python, web and mobile dependency inventories record actual files reviewed in that checkpoint. Remaining work includes a candidate-by-candidate audit beyond this sample, release binary obligations, exact package and language-data closure, and representative multilingual model benchmarks. [License policy](../compliance/license-policy.md)

Stage 01 remains **PARTIAL**. Full verification of the 29 benchmark areas, commercial terms, developer identity across all stores, current lifecycle and independent complaints requires additional evidence. The original 68 rows and benchmark remain traceable through their existing IDs. Stage 02 remains **PARTIAL** until the release dependency, license and benchmark gates have passing evidence.
