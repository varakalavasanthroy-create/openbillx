"""Rebuild client notices from local SDKs and the previously reviewed file digests."""

import csv
import hashlib
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPLIANCE = ROOT / "docs/compliance"


def rows(name):
    with (COMPLIANCE / name).open(newline="") as source:
        return list(csv.DictReader(source))


def notice(directory: Path, digest: str) -> str:
    if directory.is_dir():
        for path in directory.iterdir():
            if path.is_file() and any(
                word in path.name.lower()
                for word in ("license", "licence", "notice", "copying", "copyright")
            ):
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() == digest:
                    return "\n".join(
                        line.rstrip() for line in raw.decode("utf-8").splitlines()
                    ).strip()
    raise ValueError(f"Missing or changed reviewed notice under {directory}")


def web():
    parts = [
        "# Installed frontend notices",
        "The [archive index](docs/compliance/web-notices/index.json) and its adjacent text files preserve additional notices for locked platform and tooling packages. See [review limits](docs/architecture/dependency-audit.md) before distribution.",
        "The MIT declaration for client-only 0.0.1 still requires publisher attribution. See the [license review](docs/compliance/license-policy.md).",
    ]
    for row in rows("web-dependencies.csv"):
        if row["status"] != "bundled_files_read":
            continue
        for digest in row["license_sha256"].split():
            parts.extend([f"## {row['path']} {row['version']}", notice(ROOT / row["path"], digest)])
    return "\n\n".join(parts) + "\n"


def mobile(flutter: Path, cache: Path):
    parts = [
        "# Installed mobile package notices",
        "Native distribution license review remains a separate release requirement.",
        "Flutter, flutter_localizations, flutter_test and flutter_web_plugins share the Flutter SDK notice below.",
    ]
    sdk_notice = None
    clients = rows("mobile-lock-review.csv")
    core = rows("mobile-core-only.csv")
    locked = yaml.safe_load((ROOT / "packages/mobile-core/pubspec.lock").read_text())["packages"]
    if set(locked) - {row["package"] for row in clients} != {row["package"] for row in core}:
        raise ValueError("Update the mobile core dependency inventory")
    for row in core:
        dependency = locked[row["package"]]
        if (
            dependency["source"] != "hosted"
            or dependency["version"] != row["version"]
            or dependency["description"]["sha256"] != row["archive_sha256_in_lock"]
        ):
            raise ValueError("Stale mobile core archive review")
    for row in sorted(clients + core, key=lambda row: row["package"]):
        package = row["package"]
        digest = row["license_sha256"]
        if row["source"] == "hosted":
            path = cache / "hosted/pub.dev" / f"{package}-{row['version']}"
        elif row["source"] == "path" and package == "mobile_core":
            path = ROOT
        elif row["source"] == "sdk" and package == "sky_engine":
            path = flutter / "bin/cache/pkg/sky_engine"
        elif row["source"] == "sdk":
            path = flutter
            if digest == sdk_notice:
                continue
            sdk_notice = digest
        else:
            raise ValueError(f"Unexpected source for {package}")
        parts.extend([f"## {package}", notice(path, digest)])
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    web_text = web()
    mobile_text = mobile(Path(os.environ["FLUTTER_ROOT"]), Path(os.environ["PUB_CACHE"]))
    for key, content in [("WEB", web_text), ("MOBILE", mobile_text)]:
        (ROOT / f"THIRD_PARTY_{key}_LICENSES.md").write_text(content)
