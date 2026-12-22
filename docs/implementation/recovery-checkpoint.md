# OpenBillX workspace recovery

The previous Cloud workspace was unavailable when work resumed. The private GitHub repository contained the renamed developer checkpoint `790565c`. The later unpushed source, test reports and local archives were absent from the resumed workspace. This checkout was rebuilt from the private repository. Results below apply to the recovered source.

- The original Gemini report and all 14 prompts are preserved. A fresh primary-source pass covers the benchmark and all 68 competitors, with 96 recorded retrievals, evidence limits and exact license references. [Research supplement](../research/verification-recovery.md)
- Account Settings supports password rotation, session inspection and revocation, and private export. Browser requests from a prior account are discarded. In-memory sign-out state is cleared across tabs. Provisional sales include the expected account on submission.
- The inventory screen supports keyed order creation and partial receipts, transfers with explicit dispatch and receipt, and stock counts that reject stale quantities. Revision 0006 adds the inventory event ledger.
- Invoices use the Asia/Kolkata business date. The invoice screen shows remaining quantities and supports selective returns. Wallet budgets and equal split previews use the amount net of recorded issuer refunds.
- A device can opt in to caching one store catalog for offline checkout. Offline reload restores a provisional workspace and requires server session verification before synchronizing. Browser tests cover reload, persisted sales and one issued invoice after reconnect.
- The API rejects oversized requests before multipart processing and writes private uploads with owner-only permissions. Transaction rollback removes newly created files.
- A private GitHub Actions workflow builds test Android and iOS simulator artifacts and checks developer containers. Runner outcomes depend on GitHub availability. Signing and store publication are separate.

The fresh local checkpoint passed 31 SQLite cases with two PostgreSQL-only skips, all 33 PostgreSQL cases, and two Chromium walkthroughs. Test outputs are under `docs/quality`. The project still has open work across the 14 stage gates. Local tests and build automation do not establish full parity, provider connectivity, hardware compatibility, regulatory acceptance or production readiness. [Stage gates](status.md) · [Requirements](../requirements/traceability.csv)
