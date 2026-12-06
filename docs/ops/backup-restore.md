# Backup and restore

Coordinate a maintenance interval with document storage. Run .venv/bin/python scripts/backup.py grove.db NEW_BACKUP_PATH for a consistent SQLite database backup. The command preserves existing destinations, checks integrity and reports a checksum. Copy private documents at the same consistent point and encrypt offsite backups with operator-managed keys.

Restore into a new isolated path. Verify integrity, issued snapshots, stock and journals before selecting the restored database. The recorded drill compares all three row sets. Keep the old deployment and data until validation finishes. PostgreSQL operators should use pg_dump and pg_restore with restricted backup credentials. Preserve roles, RLS, triggers, migration state and document checksums. Hosted recovery objectives remain to be measured.
