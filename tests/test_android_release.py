"""Release inspection tests. No OpenBillX signing identities or app binaries."""

import importlib.util
import os
import secrets
import subprocess
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12

spec = importlib.util.spec_from_file_location(
    "verify_android_release",
    Path(__file__).resolve().parents[1] / "scripts/verify_android_release.py",
)
android = importlib.util.module_from_spec(spec)
spec.loader.exec_module(android)

MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="test.invalid.fixture" android:versionCode="42" android:versionName="1.0">
    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="35"/>
    <uses-permission android:name="android.permission.INTERNET"/>
    <application android:hasCode="false" android:allowBackup="false"/>
</manifest>"""


def test_release_gate_requires_separate_expected_identities_and_reviewed_app_policy():
    reports = {}
    policy = {"minimum_target_sdk": 35}
    for index, role in enumerate(android.ROLES):
        reports[role] = {
            **android.inspect_manifest(MANIFEST),
            "application_id": "dev.openbillx." + role,
            "certificate_sha256": str(index) * 64,
        }
        policy[role] = {
            "version_code": 42,
            "certificate_sha256": reports[role]["certificate_sha256"],
            "permissions": ["android.permission.INTERNET"],
        }
    android.validate(reports, policy)
    for key, value in [
        ("target_sdk", 34), ("min_sdk", 36), ("version_code", 41),
        ("application_id", "dev.openbillx.merchant"),
        ("certificate_sha256", "a" * 64),
        ("certificate_sha256", reports["merchant"]["certificate_sha256"]),
        ("permissions", ["android.permission.CAMERA", "android.permission.INTERNET"]),
    ]:
        bad = deepcopy(reports)
        bad["consumer"][key] = value
        with pytest.raises(ValueError):
            android.validate(bad, policy)
    for attr in ("debuggable", "testOnly", "usesCleartextTraffic", "networkSecurityConfig"):
        with pytest.raises(ValueError):
            android.inspect_manifest(MANIFEST.replace("<application ", f'<application android:{attr}="true" '))
    with pytest.raises(ValueError):
        android.inspect_manifest(MANIFEST.replace('android:allowBackup="false"', ""))
    with pytest.raises(ValueError):
        android.inspect_manifest(MANIFEST.replace("<manifest ", '<manifest split="other" '))


def test_android_certificate_rejects_debug_legacy_or_multiple_signers():
    proof = "Verified using v2 scheme (APK Signature Scheme v2): true\n"
    cert = "Signer #1 certificate SHA-256 digest: " + ("a" * 64) + "\n"
    assert android.certificate(proof + cert) == "a" * 64
    for output in (cert, proof, proof + cert * 2, proof + cert + "Signer #1 certificate DN: CN=Android Debug"):
        with pytest.raises(ValueError):
            android.certificate(output)


def test_installed_android_tools_verify_a_disposable_no_code_fixture(tmp_path):
    home = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    if not home:
        pytest.skip("Android SDK unavailable")
    sdk = Path(home)
    tools = sdk / "build-tools/35.0.0"
    framework = sdk / "platforms/android-35/android.jar"
    if not all(path.is_file() for path in (
        tools / "aapt2", tools / "apksigner", framework, sdk / "cmdline-tools/latest/bin/apkanalyzer"
    )):
        pytest.skip("Install Android platform 35, build-tools 35.0.0 and command-line tools")
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(MANIFEST)
    unsigned = tmp_path / "unsigned.apk"
    signed = tmp_path / "fixture.apk"
    android.run(tools / "aapt2", "link", "-I", str(framework), "--manifest", str(manifest),
                "-o", str(unsigned))
    with pytest.raises(subprocess.CalledProcessError):
        android.verify(unsigned, sdk, "35.0.0")
    principal = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Isolated fixture")])
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder().subject_name(principal).issuer_name(principal)
        .serial_number(x509.random_serial_number()).public_key(key.public_key())
        .not_valid_before(now - timedelta(hours=1)).not_valid_after(now + timedelta(hours=1))
        .sign(key, hashes.SHA256())
    )
    password = secrets.token_urlsafe(24).encode()
    keystore = tmp_path / "fixture.p12"
    try:
        keystore.write_bytes(pkcs12.serialize_key_and_certificates(
            b"fixture", key, cert, None, BestAvailableEncryption(password)
        ))
        subprocess.run(
            [str(tools / "apksigner"), "sign", "--ks", str(keystore), "--ks-type", "PKCS12",
             "--ks-pass", "stdin", "--key-pass", "stdin", "--out", str(signed), str(unsigned)],
            input=(password + b"\n") * 2, check=True, timeout=60, capture_output=True,
        )
    finally:
        keystore.unlink(missing_ok=True)
    report = android.verify(signed, sdk, "35.0.0")
    assert report["certificate_sha256"] == cert.fingerprint(hashes.SHA256()).hex()
    assert report["sha256"] == android.digest(signed)
    for key, expected in android.inspect_manifest(MANIFEST).items():
        assert report[key] == expected
