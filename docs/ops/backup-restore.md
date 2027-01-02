# Backup and restore

## SQLite and private images

Pause writes, uploads and OCR. Use an existing private document directory and a new, private destination on encrypted storage. These commands apply to migration 0007 or later. For older databases take the database-only backup below and preserve the entire documents directory under the same write freeze before upgrading.

```sh
.venv/bin/python scripts/recovery.py snapshot grove.db data/documents /secure/backup-01
.venv/bin/python scripts/recovery.py restore /secure/backup-01 /secure/restore-01
```

Both commands refuse to overwrite a directory. They check SQLite integrity and foreign keys, then copy every referenced document after validating its ID, size and checksum. Version 0014 uses the stored raster digest with a fallback to the original checksum for older records. Deleted and pending-deletion objects and unreferenced files are excluded. Allow the cleanup job to finish before a filesystem snapshot. See [private receipt operations](private-receipts.md). A failed copy has no completion manifest and must stay isolated. Keep the source, manifest and backups protected from modification. The checksums detect corruption and do not authenticate a malicious replacement.

Compare the printed counts, journal balances, stock and invoice samples. Start an isolated instance with DATABASE_URL and DOCUMENT_DIR pointing at the restored files. Confirm private document access, then select the restored instance. Keep the old deployment available for rollback. Rehearse on synthetic data with `.venv/bin/pytest tests/test_recovery.py`.

The legacy `.venv/bin/python scripts/backup.py grove.db NEW_BACKUP_PATH` copies SQLite only.

## PostgreSQL

Freeze writes and use pg_dump and pg_restore with restricted backup credentials. Preserve roles, migration state, triggers, RLS and private image checksums. Restore to a new database and isolated document volume. Validate balances and role boundaries before cutover. Hosted recovery objectives and encrypted offsite restore remain unverified.

## Practice a PostgreSQL upgrade and restore

Run `bash scripts/check_postgres_recovery.sh` from a bootstrapped Linux checkout with Docker. It starts its own disposable PostgreSQL 17 container with a random password and loopback port. The check uses a synthetic database at migration 0009, seeds it, upgrades to head, posts a receivable sale and a bank collection with a fee, checks trial balance, and streams a custom dump into a second database. It compares ordered row digests across products, invoices, journals, stock movements, bank entries, account protection, wallet receipts, reminders, split plans and settlement events. These digests detect differences in the exercise only. Authenticate actual backups, protect keys separately and restore private files alongside the database.

Stop application and worker writes before an upgrade. Save a matched database, document tree and application revision. To roll back 0010, 0011, 0012, 0013, 0014, 0015, 0016 or 0017, preserve the separate MFA key and restore that set into an isolated environment and verify the ledger before switching traffic. Account for all later transactions before reopening writes.

## Seal a completed backup file on Linux

Use a dedicated backup key created in a secret manager. Mount it as one operator-owned file containing 32 to 256 random printable ASCII characters with no spaces and at most one trailing newline. Limit access to its owner. Use an independent key for MFA. Keep plaintext and temporary files on encrypted operator storage. The utility uses system GnuPG with symmetric encryption, no symmetric key cache, private staging and integrity checks. The cleartext source stays in place.

```sh
python3 scripts/backup_envelope.py seal /secure/site.dump /secure/site.dump.gpg --key-file /run/secrets/backup
python3 scripts/backup_envelope.py open /secure/site.dump.gpg /secure/verification.dump --key-file /run/secrets/backup
cmp /secure/site.dump /secure/verification.dump
```

Both destinations must be new. The operator needs a filesystem supporting hard links. Use only trusted, access-controlled directories. The utility does not create a snapshot, transfer files offsite or verify the origin of an archive. Freeze writes, protect private uploads and preserve the matching database dump, document manifest and application version. Maintain independent custody of the key and backup inventory. Restore on an isolated host before relying on a backup. The [synthetic database drill](../quality/postgres-restore.txt) and the file encryption test are separate. Offsite recovery objectives and disaster exercises remain open.

The [0016 restore drill](../quality/postgres-restore-0016.txt) additionally compares the customer profiles, consent history, support inbox, pending campaign, durable queue, expense rules, receipt allocations, wallet members and field snapshots. It verifies 32 populated tables and 53 public schema policies. Reauthorize local testing only after checking restored jobs and the [recovery rules](customer-engagement.md).

## Rehearse a stopped-write upgrade

Use a disposable isolated PostgreSQL 17 cluster with the original owner and a separate restricted runtime role. Restore a copy of the custom archive with pg_restore and exit on the first error. Keep applications, outbound transport and the worker off. Check the old schema version against the saved release. Compare counts with the original stopped service. Verify every retained file against its stored digest and investigate extra files before migrating. Never print file keys or personal records.

On the isolated copy, collect the row counts and a SHA-256 digest of the ordered JSON rows for each existing data table. Exclude Alembic version metadata. Apply [the restricted migration](../../scripts/migrate_runtime.py) using the owner. For the additive 0016 upgrade, require identical row counts and digests on every existing table. Verify that the four new tables start empty and have row security under the runtime role. Check that this role can read migration history without writing it. A migration that intentionally transforms data will need a separate comparison plan.

The [private rehearsal](../quality/staging-restore.json) used synthetic staging data and local files. It does not establish offsite recovery time or custody of production keys.

## Upgrade from 0016 to 0017

The [clean upgrade](../quality/postgres-restore.txt) exercised an older seed and the [private rehearsal](../quality/identity-recovery.json) compared every data table and retained file. Use the [0017 deployment procedure](deploy.md) to verify identity policy counts, metadata access, worker startup and rollback. The restore rehearsal is local. Secure remote custody and recovery-time acceptance remain open.

## Upgrade from 0017 to 0018

The [36-table restore](../quality/postgres-restore.txt) includes paired credentials, devices, organization profiles and provisioning receipts. The [deployment procedure](deploy.md) covers the 57 protected application tables, backup isolation and post-restore credential checks. A credential digest can reappear after a restore. Do not reconnect a restored instance until revocation history has been verified.

## Four-table snapshot check at revision 0024

Freeze writes and retain the matching documents, configuration, image digests and key versions using the [deployment shell](deploy.md). Protect the backup directory on an encrypted volume. Select a fresh directory for every backup.

```bash
umask 077
backup=$(mktemp -d /var/backups/openbillx.XXXXXXXX) &&
stack stop web api worker &&
stack exec -T db pg_dump -U grove_owner -d grove -Fc > "$backup/ledger.dump" &&
stack exec -T db pg_restore --list < "$backup/ledger.dump" > "$backup/inventory" &&
stack cp api:/app/data/documents "$backup/documents" &&
(cd "$backup" && find ledger.dump documents -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
```

Keep writes stopped on failure. Verify the encrypted offsite copy by restoring to a separate network and volumes with PostgreSQL 17 and the restricted roles. Run `sha256sum --check SHA256SUMS` from the recovered directory. The following second check is a logical round trip of the isolated database. Set DRILL_DATABASE_URL privately to a local PostgreSQL rehearsal URL for a role with CREATEDB, read access to all rows and permission to restore the schema. Use the PostgreSQL 17 client tools on PATH.

```bash
.venv/bin/python scripts/restore_drill_postgres.py
```

Require nonempty invoices, journals, stock_movements and inventory_events. The script exports a repeatable-read snapshot, dumps that snapshot, restores into a new random database, checks row counts and ordered SHA-256 digests and drops only that temporary database. Record its output with recovery time, application reconciliation, private document reads and MFA recovery. This drill alone cannot certify offsite retention.
