"""Inventory installed distribution metadata and actual bundled license files."""

import csv
import hashlib
from importlib import metadata
from pathlib import Path

rows = []
notices = []
for package in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
    name = package.metadata["Name"]
    files = [
        f
        for f in package.files or []
        if f.name.lower().startswith(("license", "copying", "licence", "notice"))
        and f.suffix not in (".pyc", ".py", ".so")
    ]
    texts = []
    hashes = []
    for file in files:
        path = Path(str(package.locate_file(file)))
        if path.is_file() and path.stat().st_size < 300000:
            raw = path.read_bytes()
            hashes.append(hashlib.sha256(raw).hexdigest())
            texts.append(raw.decode(errors="replace"))
    fallback = Path("docs/compliance/notices") / f"{name}-{package.version}.txt"
    if not texts and fallback.is_file():
        texts.append(fallback.read_text())
        hashes.append(hashlib.sha256(fallback.read_bytes()).hexdigest())
    rows.append(
        dict(
            name=name,
            version=package.version,
            reported_license=package.metadata.get("License-Expression")
            or package.metadata.get("License", ""),
            source=package.metadata.get("Home-page", ""),
            license_file_count=len(files),
            license_sha256=" ".join(hashes),
            status="bundled_files_read"
            if files and texts
            else "upstream_notice"
            if texts
            else "manual_verification_needed",
        )
    )
    notices.append(f"\n## {name} {package.version}\n\n" + "\n\n".join(texts))
with open("docs/compliance/python-dependencies.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
Path("THIRD_PARTY_LICENSES.md").write_text(
    "# Installed Python third-party notices\n\nGenerated from installed distribution files. OpenBillX uses Apache-2.0. Frontend and mobile notices are supplied separately.\n"
    + "".join(notices)
)
