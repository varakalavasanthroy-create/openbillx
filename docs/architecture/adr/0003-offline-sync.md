# Architecture decision 0003

An offline checkout creates a provisional request. The server validates membership, current product price, stock, totals and period locks before issuance. Invoice numbers are tenant-wide with a fiscal-year prefix and monotonic merchant sequence. Issuance uses Asia/Kolkata. A retry reuses its key and rejects payload changes. Conflicts remain visible. Full offline startup, price-change acknowledgement and per-device legal issuance require further work.
