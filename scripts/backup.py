"""Consistent SQLite backup to a new destination. Use pg_dump for PostgreSQL."""

import argparse
import hashlib
import sqlite3
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument("destination", type=Path)
args = parser.parse_args()
if not args.source.is_file() or args.destination.exists():
    raise SystemExit("Source must exist and destination must be new.")
with sqlite3.connect(f"file:{args.source.resolve()}?mode=ro", uri=True) as source:
    with sqlite3.connect(args.destination) as destination:
        source.backup(destination)
        if destination.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Backup integrity check failed")
args.destination.chmod(0o600)
print(hashlib.sha256(args.destination.read_bytes()).hexdigest(), args.destination.name)
