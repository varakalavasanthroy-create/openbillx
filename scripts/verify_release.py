"""Verify source manifest checksums without modifying project data."""

import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
manifest = root / "release/source-manifest.json"
records = json.loads(manifest.read_text())
for record in records:
    path = root / record["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
        raise SystemExit("Checksum mismatch for " + record["path"])
print(f"Validated {len(records)} source checksums.")
