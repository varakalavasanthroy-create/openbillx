"""Snapshot or restore SQLite with its private documents during a write freeze."""

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot(database, documents, destination):
    if database.is_symlink() or not database.is_file():
        raise ValueError("Expected a regular database file")
    if documents.is_symlink() or not documents.is_dir():
        raise ValueError("Expected the private document directory")
    destination.mkdir(mode=0o700)
    target = destination / "grove.db"
    target.touch(mode=0o600, exist_ok=False)
    store = destination / "documents"
    store.mkdir(mode=0o700)
    with (
        closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(target)) as db,
    ):
        source.backup(db)
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Database integrity check failed")
        counts = {}
        for table in (
            "invoices",
            "stock_movements",
            "journals",
            "refunds",
            "refund_events",
            "provider_events",
            "documents",
        ):
            counts[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        fields = {row[1] for row in db.execute("PRAGMA table_info(documents)")}
        # Before 0014 the stored object was the original upload. After rendering
        # the upload hash remains useful for deduplication only.
        query = "SELECT id,checksum FROM documents"
        if "storage_digest" in fields:
            query = (
                "SELECT id,coalesce(storage_digest,checksum) FROM documents "
                "WHERE state NOT IN ('delete_pending','deleted')"
            )
        for key, expected in db.execute(query):
            if not re.fullmatch("[0-9a-f]{32}", key):
                raise ValueError("Unexpected document ID")
            path = documents / key
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 5 * 1024 * 1024:
                raise ValueError("Missing or invalid document")
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("Document checksum mismatch")
            out = store / key
            out.touch(mode=0o600, exist_ok=False)
            out.write_bytes(raw)
    manifest = {"sha256": checksum(target), "rows": counts}
    # A failed copy never receives a completion marker.
    with (destination / "manifest.json").open("x") as stream:
        json.dump(manifest, stream)
    return manifest


def restore(bundle, destination):
    database = bundle / "grove.db"
    manifest = json.loads((bundle / "manifest.json").read_text())
    if checksum(database) != manifest["sha256"]:
        raise ValueError("Database checksum mismatch")
    return snapshot(database, bundle / "documents", destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    backup = commands.add_parser("snapshot")
    backup.add_argument("database", type=Path)
    backup.add_argument("documents", type=Path)
    restore_parser = commands.add_parser("restore")
    restore_parser.add_argument("bundle", type=Path)
    for command in [backup, restore_parser]:
        command.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "snapshot":
        result = snapshot(args.database, args.documents, args.destination)
    else:
        result = restore(args.bundle, args.destination)
    print(json.dumps(result))
