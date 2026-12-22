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
