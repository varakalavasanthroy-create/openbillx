# OpenBillX product requirements

OpenBillX is an independent retail workspace with merchant billing and private consumer receipts. The final requested scope is the full 14-stage pack. The runnable developer build is one checkpoint. All remaining obligations are preserved in traceability.csv and the supplied prompts.

Merchant contexts include catalog, stores, stock, sales, returns, customers, consent, loyalty, messages and accounting. Consumer contexts include receipt claims, personal purchases, warranty notes, budgets, private sharing and portability. Integration contexts include POS file imports, provider callbacks and reviewed OCR.

Money uses integer minor units and quantities use fixed precision decimals. Current checkout is INR with inclusive or exclusive pricing per item. A line rounds base and tax to the nearest paise using half-up. For intra-state tax, an odd paise residual is allocated to SGST. Issued snapshots are immutable. Corrections require a separate document and review. Offline checkout stores a provisional sale and requests server issuance after reconnection. A consumer wallet entry retains issuer provenance and separate user annotations.

Acceptance for the full product is defined by the supplied stage prompts. No market-uniqueness, legal certification, universal POS compatibility or AI-accuracy claim has been established. Account recovery, MFA, effective tax rule management and the unimplemented workflows in the backlog remain release conditions.

## Sources of truth

The merchant ledger owns issued amounts. An invoice issuance records stock, points when eligible, journal and local outbox in one transaction. Returns append reversals. A separate cash handover releases the refund payable. Wallet claims link private annotations to the issuer copy. Sharing conveys no ownership or marketing consent. The latest consent for the individual purpose governs a local preview. Pending OCR and offline requests carry no accounting authority.

Start with the four P0 opportunities and [risk controls](../implementation/risk-register.md). Keep P1–P3 in the full product. Confirm invoice particulars, rates, tax correction routes, age, retention, deletion and breach rules with qualified advisers before live use.

## Delivery boundaries

The initial field trial covers a synthetic store with an owner, one cashier, a limited catalog, cash sales, retry, printable receipt, private claim, manual expense entry, a return, and daily reconciliation. User interviews, local acceptance and statutory review precede a commercial rollout. The [milestones](../implementation/milestones.csv) set the dependency order. All original obligations remain in the [tracker](traceability.csv).

Use **parity** for a benchmark expectation, **adopt** for an observed pattern worth implementing independently, and **address** for a supported pain point with an explicit acceptance example. A **lesson** flags a historical or uncertain lifecycle, with a dated revalidation task. Research priorities are hypotheses until verified. A price page alone says nothing about missing features. Lending, cryptocurrency, card issuance and bank operation are excluded from the merchant application because they require a different regulatory and funding model. Regulated consent-based data exchange belongs to an approved partner only.

| Context and owner | Authoritative record | Consumption and limits |
|---|---|---|
| Identity team | Account, merchant membership and store grants | tenant.created provisions a business. membership.revoked removes store access. Consumer ownership survives staff changes. |
| Privacy team | Timestamped purpose grants and withdrawals | consent.changed invalidates outdated audience decisions. Read the latest ledger before sending. |
| Billing team | Tax snapshot and linked credits | invoice.issued changes stock and posts the journal in the issuing transaction. A subsequent refund appends reversals. |
| Inventory team | Quantity and cost movements | Rebuild stock from movements. Reconcile counts with an append-only adjustment. |
| Finance team | Collection evidence and balanced entries | A gateway preview has no settlement authority. Confirm money and payouts separately. |
| Wallet team | Consumer purchase link, annotations, sharing and deadlines | An export carries issuer data separately. Revoke a share independently of the invoice. |
| Data team | Uploaded file digest and reviewed text | Computed values and suggestions need confirmation and never modify an issued document. |
| Integrations team | Approved device and source event | Replay through checkout with its original idempotency key. No second invoice writer. |

The initial release excludes live messaging, external settlement, IRP, digital passes and regulated bank access. See [service prerequisites](../compliance/external-services.md). Before launch, counsel and the accountant must determine retention periods, withdrawal and deletion conflicts, lawful basis, fiscal-year numbering, required invoice particulars and applicability of cancellation and reissue rules.

The [scenario register](acceptance-cases.csv) gives each priority a setup, action, expected outcome and platform. Run P0 cases first, then P1, P2 and P3. Record evidence per surface. The existence of a case does not imply execution. Parity means matching a verified benchmark behavior in the tested context. A proposed differentiator such as offline confirmation plus a verifiable wallet export requires user evidence and comparison under the same conditions. Never describe a feature as unique solely because a public competitor page did not mention it.
