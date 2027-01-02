"""Exercise the packaging script taken verbatim from the release workflow."""

import hashlib
import io
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("debug", [False, True])
def test_preview_and_signed_release_asset_names(tmp_path, debug):
    workflow = yaml.safe_load((ROOT / ".github/workflows/release-artifacts.yml").read_text())
    package = workflow["jobs"]["checksums"]["steps"][1]["run"]
    exe = "openbillx-pos-agent-windows-x64.exe"
    for file in [exe, "windows-status.txt", "windows-bootloader-license.txt"]:
        (tmp_path / file).write_bytes(b"test artifact")
    for role in ["merchant", "consumer"]:
        with tarfile.open(tmp_path / f"openbillx-{role}-ios-simulator.tar.gz", "w:gz") as archive:
            info = tarfile.TarInfo("Runner.app/Runner")
            info.size = 4
            archive.addfile(info, io.BytesIO(b"test"))
        suffix = "-debug" if debug else ""
        with zipfile.ZipFile(tmp_path / f"openbillx-{role}-android-arm64{suffix}.apk", "w") as apk:
            apk.writestr("AndroidManifest.xml", role)
    # Only run the local, read-only checksums step. Never execute publishing steps.
    import os

    env = {"PATH": os.environ["PATH"], "GITHUB_STEP_SUMMARY": os.devnull}
    subprocess.run(["bash", "-c", package], cwd=tmp_path, env=env, check=True)
    assets = (tmp_path / "SHA256SUMS.txt").read_text().splitlines()
    for line in assets:
        digest, filename = line.split()
        assert hashlib.sha256((tmp_path / filename).read_bytes()).hexdigest() == digest
    for role in ["merchant", "consumer"]:
        name = f"openbillx-{role}-android-arm64.apk"
        assert any(line.endswith("  " + name) for line in assets)
    assert ("DEBUG PREVIEW" in (tmp_path / "android-status.txt").read_text()) == debug
    assert not list(tmp_path.glob("*-debug.apk"))
    shutil.copy(tmp_path / name, tmp_path / name.replace(".apk", "-debug.apk"))
    assert subprocess.run(["bash", "-c", package], cwd=tmp_path, env=env).returncode != 0
