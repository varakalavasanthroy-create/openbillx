"""Check the two release APKs offline with the operator's installed Android SDK."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from defusedxml import ElementTree

ANDROID = "{http://schemas.android.com/apk/res/android}"
ROLES = ("merchant", "consumer")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(tool: Path, *args: str) -> str:
    result = subprocess.run(
        [str(tool), *args], capture_output=True, text=True, timeout=90, check=True
    )
    return result.stdout


def certificate(output: str) -> str:
    matches = re.findall(
        r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})\s*$", output, re.M
    )
    if len(matches) != 1 or "android debug" in output.lower():
        raise ValueError("Expected one distribution certificate")
    if not re.search(r"^Verified using v(?:2|3|3\.1) scheme .*: true\s*$", output, re.M):
        raise ValueError("Missing verified APK v2 or later signature")
    return matches[0].lower()


def inspect_manifest(xml: str) -> dict:
    root = ElementTree.fromstring(xml)
    if root.tag != "manifest" or len(root.findall("application")) != 1:
        raise ValueError("Expected one application manifest")
    if len(root.findall("uses-sdk")) != 1 or root.get("split") or root.find("instrumentation") is not None:
        raise ValueError("Expected a standalone application APK")
    app = root.findall("application")[0]
    sdk = root.findall("uses-sdk")[0]
    if app.get(ANDROID + "allowBackup") != "false":
        raise ValueError("Application backup must be explicitly disabled")
    for attr in ("debuggable", "testOnly", "usesCleartextTraffic"):
        if app.get(ANDROID + attr, "false") != "false":
            raise ValueError("Unexpected release setting " + attr)
    if app.get(ANDROID + "networkSecurityConfig") is not None:
        raise ValueError("Review custom network security configuration separately")
    permissions = sorted({
        elem.attrib[ANDROID + "name"]
        for elem in root
        if elem.tag.startswith("uses-permission")
    })
    return {
        "application_id": root.attrib["package"],
        "version_code": int(root.attrib[ANDROID + "versionCode"]),
        "min_sdk": int(sdk.attrib[ANDROID + "minSdkVersion"]),
        "target_sdk": int(sdk.attrib[ANDROID + "targetSdkVersion"]),
        "permissions": permissions,
    }


def verify(apk: Path, sdk: Path, tools: str) -> dict:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", tools):
        raise ValueError("Provide an installed stable Android build-tools version")
    apk = apk.resolve(strict=True)
    before = digest(apk)
    signer = sdk / "build-tools" / tools / "apksigner"
    analyzer = sdk / "cmdline-tools/latest/bin/apkanalyzer"
    fingerprint = certificate(run(signer, "verify", "--verbose", "--print-certs", str(apk)))
    metadata = inspect_manifest(run(analyzer, "manifest", "print", str(apk)))
    if digest(apk) != before:
        raise ValueError("APK changed during verification")
    return {**metadata, "sha256": before, "certificate_sha256": fingerprint}


def validate(reports: dict, policy: dict) -> None:
    minimum = policy["minimum_target_sdk"]
    if type(minimum) is not int or minimum < 28:
        # Android 9 introduced default cleartext denial for apps targeting API 28.
        raise ValueError("Supply the reviewed store target floor with cleartext disabled")
    if reports["consumer"]["certificate_sha256"] == reports["merchant"]["certificate_sha256"]:
        raise ValueError("Use separate distribution identities")
    for role in ROLES:
        info, expected = reports[role], policy[role]
        if info["application_id"] != "dev.openbillx." + role:
            raise ValueError("Application ID mismatch for " + role)
        if info["target_sdk"] < minimum or not 1 <= info["min_sdk"] <= info["target_sdk"]:
            raise ValueError("Unexpected SDK range for " + role)
        if type(expected["version_code"]) is not int or expected["version_code"] < 1:
            raise ValueError("Expected an approved version code for " + role)
        if (info["version_code"] != expected["version_code"]
                or info["certificate_sha256"] != expected["certificate_sha256"]):
            raise ValueError("Unexpected signer or version for " + role)
        if "android.permission.INTERNET" not in info["permissions"] or (
            info["permissions"] != sorted(expected["permissions"])
        ):
            raise ValueError("Review changed manifest permissions for " + role)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--build-tools", required=True)
    parser.add_argument("--policy", required=True, type=Path)
    for role in ROLES:
        parser.add_argument("--" + role, required=True, type=Path)
    args = parser.parse_args()
    policy = json.loads(args.policy.read_text())
    reports = {role: verify(getattr(args, role), args.sdk, args.build_tools) for role in ROLES}
    validate(reports, policy)
    print(json.dumps({"build_tools": args.build_tools, "apks": reports}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
