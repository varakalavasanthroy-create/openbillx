"""Compare locally downloaded GitHub developer archives against two trusted build manifests."""

import argparse
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

NAMES = {
    f"openbillx-{app}-{platform}.zip"
    for app in ("consumer", "merchant")
    for platform in ("android-debug", "ios-simulator")
}
BUDGET = 512 * 1024 * 1024


def sha(reader):
    return hashlib.file_digest(reader, "sha256").hexdigest()


def members(data, android):
    """Hash regular files by relative name without extracting or following links."""
    count = 0
    result = {}

    def record(name, size, entry):
        nonlocal count
        count += size
        if count > BUDGET or len(result) >= 20000 or name in result:
            raise ValueError("Unexpected package size or duplicate file")
        with entry as stream:
            result[name] = sha(stream)

    if android:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for item in z.infolist():
                if not item.is_dir():
                    record(item.filename, item.file_size, z.open(item))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as tar:
            for member in tar:
                if member.isreg():
                    record(member.name, member.size, tar.extractfile(member))
    if not result:
        raise ValueError("Package has no files")
    return result


def payload(directory, row):
    name = row["filename"]
    if name not in NAMES:
        raise ValueError("Unexpected archive name")
    path = directory / name
    if (
        path.is_symlink()
        or path.stat().st_size != row["github_bytes"]
        or row["github_bytes"] > BUDGET
    ):
        raise ValueError("Archive size or path mismatch")
    with path.open("rb") as raw:
        if sha(raw) != row["archive_sha256"]:
            raise ValueError("Archive digest mismatch")
        raw.seek(0)
        with zipfile.ZipFile(raw) as z:
            if z.namelist() != [row["member"]] or z.infolist()[0].file_size > BUDGET:
                raise ValueError("Unexpected archive contents")
            data = z.read(row["member"])
    if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["member_sha256"]:
        raise ValueError("Payload integrity check failed")
    return members(data, name.endswith("-android-debug.zip"))


def compare(first, second):
    reports = [
        json.loads((folder / "build-artifacts.json").read_text()) for folder in (first, second)
    ]
    files = [{r["filename"]: r for r in manifest["files"]} for manifest in reports]
    if any(len(m["files"]) != 4 for m in reports) or any(set(f) != NAMES for f in files):
        raise ValueError("Both builds must include all four packages")
    if reports[0]["run"] == reports[1]["run"]:
        raise ValueError("Use two independent build runs")
    output = []
    for name in sorted(NAMES):
        left, right = (f[name] for f in files)
        a, b = payload(first, left), payload(second, right)
        changed = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
        output.append(
            dict(
                filename=name,
                archive_matches=left["archive_sha256"] == right["archive_sha256"],
                payload_matches=left["member_sha256"] == right["member_sha256"],
                unchanged_files=len(a.keys() & b.keys()) - len(changed),
                changed_files=changed,
                removed_files=sorted(a.keys() - b.keys()),
                added_files=sorted(b.keys() - a.keys()),
            )
        )
    return dict(builds=[{"commit": r["commit"], "run": r["run"]} for r in reports], files=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.first, args.second), indent=2))
