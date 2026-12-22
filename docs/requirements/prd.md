# OpenBillX product requirements

OpenBillX is an independent retail workspace with merchant billing and private consumer receipts. The final requested scope is the full 14-stage pack. The runnable developer build is one checkpoint. All remaining obligations are preserved in traceability.csv and the supplied prompts.

Merchant contexts include catalog, stores, stock, sales, returns, customers, consent, loyalty, messages and accounting. Consumer contexts include receipt claims, personal purchases, warranty notes, budgets, private sharing and portability. Integration contexts include POS file imports, provider callbacks and reviewed OCR.

Money uses integer minor units and quantities use fixed precision decimals. Current checkout is INR with inclusive or exclusive pricing per item. A line rounds base and tax to the nearest paise using half-up. For intra-state tax, an odd paise residual is allocated to SGST. Issued snapshots are immutable. Corrections require a separate document and review. Offline checkout stores a provisional sale and requests server issuance after reconnection. A consumer wallet entry retains issuer provenance and separate user annotations.

Acceptance for the full product is defined by the supplied stage prompts. No market-uniqueness, legal certification, universal POS compatibility or AI-accuracy claim has been established. Account recovery, MFA, effective tax rule management and the unimplemented workflows in the backlog remain release conditions.

## Sources of truth

The merchant ledger owns issued amounts. An invoice issuance records stock, points when eligible, journal and local outbox in one transaction. Returns append reversals. A separate cash handover releases the refund payable. Wallet claims link private annotations to the issuer copy. Sharing conveys no ownership or marketing consent. The latest consent for the individual purpose governs a local preview. Pending OCR and offline requests carry no accounting authority.

Start with the four P0 opportunities and [risk controls](../implementation/risk-register.md). Keep P1–P3 in the full product. Confirm invoice particulars, rates, tax correction routes, age, retention, deletion and breach rules with qualified advisers before live use.
