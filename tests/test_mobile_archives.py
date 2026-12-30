"""Check the release comparison with tiny fixtures without running any native payload."""

import hashlib
import importlib.util
import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "compare_mobile_builds",
    Path(__file__).resolve().parents[1] / "scripts/compare_mobile_builds.py",
)
archives = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archives)


def build(path, run, version):
    path.mkdir()
    rows = []
    for name in sorted(archives.NAMES):
        raw = io.BytesIO()
        android = name.endswith("android-debug.zip")
        member = "app-debug.apk" if android else "simulator-app.tar.gz"
        if android:
            with zipfile.ZipFile(raw, "w") as apk:
                apk.writestr("manifest", b"same")
                apk.writestr("classes.dex", version)
        else:
            with tarfile.open(fileobj=raw, mode="w:gz") as ios:
                item = tarfile.TarInfo("Runner.app/Runner")
                item.size = len(version)
                ios.addfile(item, io.BytesIO(version))
        data = raw.getvalue()
        target = path / name
        with zipfile.ZipFile(target, "w") as z:
            z.writestr(member, data)
        rows.append(
            dict(
                filename=name,
                archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                github_bytes=target.stat().st_size,
                member=member,
                member_sha256=hashlib.sha256(data).hexdigest(),
                bytes=len(data),
            )
        )
    (path / "build-artifacts.json").write_text(
        json.dumps(dict(files=rows, run=run, commit="example"))
    )
    return path


def test_archive_comparison_tracks_nested_file_differences(tmp_path):
    left = build(tmp_path / "a", "one", b"old")
    right = build(tmp_path / "b", "two", b"new")
    rows = archives.compare(left, right)["files"]
    assert len(rows) == 4
    assert all(not r["payload_matches"] for r in rows)
    for row in rows:
        android = row["filename"].endswith("android-debug.zip")
        assert row["unchanged_files"] == int(android)
        assert row["changed_files"] == (["classes.dex"] if android else ["Runner.app/Runner"])
    with pytest.raises(ValueError, match="independent"):
        archives.compare(left, left)


def test_archive_comparison_rejects_tampering_or_missing_platform(tmp_path):
    left = build(tmp_path / "a", "one", b"sample")
    right = build(tmp_path / "b", "two", b"sample")
    manifest = right / "build-artifacts.json"
    data = json.loads(manifest.read_text())
    package = right / data["files"][0]["filename"]
    with package.open("r+b") as f:
        f.write(b"!")
    with pytest.raises(ValueError, match="digest"):
        archives.compare(left, right)
    data["files"].pop(0)
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="all four"):
        archives.compare(left, right)
