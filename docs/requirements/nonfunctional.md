# Quality requirements

Financial changes must be atomic and idempotent. Tenant and consumer reads must be scoped on the server. Issued snapshots and movement ledgers must preserve history. Private API responses use no-store. Cookie-authenticated mutations require an allowlisted origin. Uploads have size and pixel limits and are decoded before processing. OCR output requires review. Recovery must restore database and private documents from a consistent backup. Hardware, app stores, localization, load and external provider claims require recorded tests.
