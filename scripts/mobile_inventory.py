"""Match both pinned app dependency trees to locally installed Dart license files."""

import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "docs/compliance"
rows = {}
with (COMP / "mobile-dependencies.csv").open() as previous:
    notices = {row["package"]: row["license_sha256"] for row in csv.DictReader(previous)}
for name in ("merchant", "consumer"):
    app = ROOT / "apps" / f"mobile-{name}"
    config = app / ".dart_tool/package_config.json"
    packages = {
        p["name"]: urlparse(urljoin(config.as_uri(), p["rootUri"]))
        for p in json.loads(config.read_text())["packages"]
    }
    lock = yaml.safe_load((app / "pubspec.lock").read_text())["packages"]
    for key, record in sorted(lock.items()):
        uri = packages[key]
        if uri.scheme != "file" or uri.netloc:
            raise ValueError(f"Only installed local files can be audited for {key}")
        folder = Path(unquote(uri.path))
        version, source = record["version"], record["source"]
        description = record["description"]
        url, artifact = "", ""
        if source == "hosted":
            if folder.name != f"{key}-{version}" or description["url"] != "https://pub.dev":
                raise ValueError(f"Check lock and installed package for {key}")
            url = f"https://pub.dev/packages/{key}/versions/{version}"
            artifact = description["sha256"]
        elif source == "sdk":
            url = "https://github.com/flutter/flutter/tree/3.50.2"
        elif source == "path" and folder.resolve() == ROOT / "packages/mobile-core":
            url = "packages/mobile-core"
        else:
            raise ValueError(f"Review dependency source for {key}")
        license_file = next(
            (path for path in sorted(folder.glob("LICENSE*")) if path.is_file()), None
        )
        digest = hashlib.sha256(license_file.read_bytes()).hexdigest() if license_file else ""
        if source == "path":
            status = "project_license"
        elif digest and digest == notices.get(key):
            status = "matches_notice_inventory"
        elif digest:
            status = "review_license_change"
        else:
            status = "manual_verification_needed"
        row = rows.setdefault(
            (key, version, source, artifact, digest),
            dict(
                package=key,
                version=version,
                source=source,
                origin=url,
                archive_sha256_in_lock=artifact,
                license_sha256=digest,
                status=status,
                merchant="",
                consumer="",
            ),
        )
        row[name] = record["dependency"]
with (COMP / "mobile-lock-review.csv").open("w", newline="") as report:
    writer = csv.DictWriter(report, fieldnames=list(next(iter(rows.values()))), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows[key] for key in sorted(rows))
print(f"Indexed {len(rows)} distinct package versions from two application lockfiles.")
