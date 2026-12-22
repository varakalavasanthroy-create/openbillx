# Backup and restore

## SQLite and private images

Pause writes, uploads and OCR. Use an existing private document directory and a new, private destination on encrypted storage. These commands apply to migration 0007 or later. For older databases take the database-only backup below and preserve the entire documents directory under the same write freeze before upgrading.

```sh
.venv/bin/python scripts/recovery.py snapshot grove.db data/documents /secure/backup-01
.venv/bin/python scripts/recovery.py restore /secure/backup-01 /secure/restore-01
```

Both commands refuse to overwrite a directory. They check SQLite integrity and foreign keys, then copy every referenced document after validating its ID, size and checksum. Unreferenced files are excluded. A failed copy has no completion manifest and must stay isolated. Keep the source, manifest and backups protected from modification. The checksums detect corruption and do not authenticate a malicious replacement.

Compare the printed counts, journal balances, stock and invoice samples. Start an isolated instance with DATABASE_URL and DOCUMENT_DIR pointing at the restored files. Confirm private document access, then select the restored instance. Keep the old deployment available for rollback. Rehearse on synthetic data with `.venv/bin/pytest tests/test_recovery.py`.

The legacy `.venv/bin/python scripts/backup.py grove.db NEW_BACKUP_PATH` copies SQLite only.

## PostgreSQL

Freeze writes and use pg_dump and pg_restore with restricted backup credentials. Preserve roles, migration state, triggers, RLS and private image checksums. Restore to a new database and isolated document volume. Validate balances and role boundaries before cutover. Hosted recovery objectives and encrypted offsite restore remain unverified.

## Practice a PostgreSQL upgrade and restore

Run `bash scripts/check_postgres_recovery.sh` from a bootstrapped Linux checkout with Docker. It starts its own disposable PostgreSQL 17 container with a random password and loopback port. The check uses a synthetic database at migration 0009, seeds it, upgrades to head, posts a receivable sale and a bank collection with a fee, checks trial balance, and streams a custom dump into a second database. It compares ordered row digests across products, invoices, journals, stock movements and bank entries. These digests detect differences in the exercise only. Authenticate actual backups, protect keys separately and restore private files alongside the database.

Stop application and worker writes before an upgrade. Save a matched database, document tree and application revision. To roll back 0010 or 0011, restore that set into an isolated environment and verify the ledger before switching traffic. Account for all later transactions before reopening writes.
