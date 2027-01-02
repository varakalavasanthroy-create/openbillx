"""Verify a release tree. Regenerate only after reviewing all tracked files."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
manifest = root / "release/source-manifest.json"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--write", action="store_true")
args = parser.parse_args()
tracked = None
if (root / ".git").exists():
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    tracked = set(raw.decode().split("\0")) - {"", manifest.relative_to(root).as_posix()}
if args.write:
    if not tracked:
        raise SystemExit("Generate the manifest from a Git checkout.")
    rows = [
        {"path": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}
        for name in sorted(tracked)
    ]
    manifest.write_text(json.dumps(rows, indent=2) + "\n")
records = json.loads(manifest.read_text())
names = {record["path"] for record in records}
if not records or len(names) != len(records) or (tracked is not None and names != tracked):
    raise SystemExit("Manifest must cover each tracked source file once.")
for record in records:
    path = root / record["path"]
    if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
        raise SystemExit("Invalid source path")
    if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
        raise SystemExit("Checksum mismatch for " + record["path"])
print(f"Validated {len(records)} source checksums.")
