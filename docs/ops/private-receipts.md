# Operating the private receipt store

## Upload and retrieval

A signed-in account owns its proofs, even for purchases from a merchant in the same installation. Staff roles confer no access to another account's proofs. Use a separate private volume outside the web root. Only the API needs write access. The worker reads from the same mount. Keep the files and database encrypted and back them up at the same cutoff. Never serve a directory listing or put the files behind a public cache.

The 5 MiB limit applies to input and output. JPEG and PNG images have a 16 megapixel limit. One unencrypted PDF page can be converted with Poppler. The PDF path uses fixed commands, standard input, a private temporary directory and Linux resource limits. The API needs writable temporary storage, util-linux and poppler-utils. Keep libvips, its codecs, Poppler and Tesseract patched. Set ingress limits for multipart overhead and monitor memory and temp space under concurrent load.

The default inspection hook rejects malformed envelopes and evidence of selected active PDF features. It cannot detect all malware or parser attacks. For public uploads, integrate a maintained scanner at the inspection dependency, reject scanner errors and test it with the deployment's sandbox and traffic limits. Do not transfer private documents to an external scanner without approval. Only the new, metadata-stripped raster is stored for new uploads. The SHA-256 of the original supports exact duplicate lookup within one account. The stored digest validates the raster. Older rows can still reference an original image and use its checksum until removed.

Preview requires authentication and two POSTs. Request access to one document, then present the ticket in the preview body under the same account within 60 seconds. Keep logs free of request bodies, cookies, raw receipt text and tickets. The signing key is process-local. A restart invalidates earlier tickets. Use one API process or sticky routing until a managed shared key and rotation procedure have been reviewed. Ask for a fresh ticket after expiry.

## Deletion and recovery

Deleting a document removes it from lists, proof references and exports, clears extraction data and marks the object for deletion. The API periodically retries removal in batches. Look for a growing delete_pending count and file removal warnings. Check the API mount, free space and permissions before restarting it. Keep the worker mount read-only. A missing file is safe to retry. The tombstone, action record and any separately confirmed purchase remain. The deletion job does not remove backup copies. Define retention, legal holds and a way to reapply deletions after point-in-time recovery before taking live records.

Use the [backup procedure](backup-restore.md). Verify the digest of each active object against storage_digest or the legacy checksum. A missing active file or mismatch blocks recovery. Keep restored services isolated until the database and documents agree, removals are reconciled and the restricted runtime role has been checked. Never test a restore against the active volume.

## In-app reminders

The OCR worker also dispatches committed alert jobs, including when no new scan is present. Each alarm has a private account record and a separate queue entry containing an opaque ID and times. Check for due, undelivered entries after restarting the worker. A committed delivery makes one item visible in the owner's inbox. Time zone data must stay current. In-app delivery cannot guarantee the owner has opened the app or seen a reminder. No SMS, push, bank instruction or merchant claim is sent.
