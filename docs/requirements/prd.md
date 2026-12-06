# Receipt Grove product requirements

Receipt Grove is an independent retail workspace with merchant billing and private consumer receipts. The final requested scope is the full 14-stage pack. The runnable developer build is one checkpoint. All remaining obligations are preserved in traceability.csv and the supplied prompts.

Merchant contexts include catalog, stores, stock, sales, returns, customers, consent, loyalty, messages and accounting. Consumer contexts include receipt claims, personal purchases, warranty notes, budgets, private sharing and portability. Integration contexts include POS file imports, provider callbacks and reviewed OCR.

Money uses integer minor units and quantities use fixed precision decimals. Current checkout is INR and tax exclusive. A line rounds base and tax to the nearest paise using half-up. For intra-state tax, an odd paise residual is allocated to SGST. Issued snapshots are immutable. Corrections require a separate document and review. Offline checkout stores a provisional sale and requests server issuance after reconnection. A consumer wallet entry retains issuer provenance and separate user annotations.

Acceptance for the full product is defined by the supplied stage prompts. No market-uniqueness, legal certification, universal POS compatibility or AI-accuracy claim has been established. Store-specific authorization, account recovery, MFA, effective tax rule management, partial refunds and the unimplemented workflows in the backlog remain release conditions.
