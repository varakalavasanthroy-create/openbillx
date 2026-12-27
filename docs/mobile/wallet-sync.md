# Mobile receipt access

A consumer explicitly claims a receipt or submits a manual purchase or a scan for review. The app has no inbox watcher and requests no SMS or email permission. The account token uses platform secure storage. Wallet contents have a stricter cache policy than the merchant's opt-in offline register.

* While the account is foregrounded, keep one page of up to 20 rows in memory. Fetch 21 to decide whether to offer another page. Each query supplies the search string and offset to the authenticated wallet endpoint. Concurrent changes can shift offset pages. Refresh from the beginning after changes.
* Clear the visible page before loading, on sign-out, when leaving the foreground and after expired authorization. Ignore late responses for a previous generation. A connection failure leaves no stale page. A device without a connection cannot search or change consumer records. There is no disk replica, background fetch or offline mutation queue for this wallet.
* On return, read from the server with the current account. Ownership is checked on every read. Revoked shared access is rechecked online through the separate shared-receipt endpoint. Receipt-link revocation invalidates future verification or claims. It does not recall an already claimed purchase or copies a recipient has downloaded. No remote device wipe is implied.
* Filter dates inclusively by purchase date and amounts by original minor units in a single currency. Amounts after a return appear separately during reconciliation. The web client supplies the complete filter controls and portable download. The mobile page uses free text. No cache snapshot authorizes access.

The Flutter window tests cover overlap, page edges, invalidation and failed refresh. Validate OS task previews, account changes, background termination and platform storage on each supported physical device before release.
