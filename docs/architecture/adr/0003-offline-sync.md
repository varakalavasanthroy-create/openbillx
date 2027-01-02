# Architecture decision 0003

An offline checkout creates a provisional request. The server validates membership, current product price, stock, totals and period locks before issuance. Invoice numbers are tenant-wide with a fiscal-year prefix and monotonic merchant sequence. Issuance uses Asia/Kolkata. A retry reuses its key and rejects payload changes. Conflicts remain visible. The web and Flutter clients include the unit price, tax rate and inclusion flag on each queued line. Reject a changed quote before writing an invoice. Replaying a completed request returns its original invoice even if the catalog later changes. Older lines without a quote continue to use current prices. Review these before syncing a legacy device.

A replay with a lost response omits the original private token. Rotate the link in Invoices to provide a new buyer copy. If the catalog changed before issuance, keep the conflict visible for operator review. A dedicated re-quote workflow and legal issuance on disconnected devices remain open.

## Browser storage

The browser encrypts sale payloads and the catalog with AES-GCM using a fresh IV per write and a non-exportable Web Crypto key stored in IndexedDB. The record ID or catalog key is authenticated. An isolated copy of a record lacks the key. An unlocked profile or script in the same origin can invoke decryption. Managed devices still need OS disk protection and separate user profiles. Clearing browser data can destroy unsynced sales.

Legacy outbox rows are encrypted on first read. Legacy plaintext catalogs are removed and require fresh online enrollment. Catalogs expire after 24 hours. Pending sales have no silent time-based deletion. Successful sync removes a sale. Sign-out prompts before clearing the user's queue. The Flutter SQLite queue is separate.
