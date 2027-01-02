"""Validate the actual resolved single-host TLS stack without displaying secrets."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]


def check(stack, settings):
    services = stack["services"]
    api = services["api"]["environment"]
    host = services["caddy"]["environment"]["SITE_HOST"]
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise ValueError("Expected a DNS hostname")
    if len(host) > 253 or host.endswith((".invalid", ".localhost", ".test", ".example")):
        raise ValueError("Replace the example host")
    ip = services["caddy"]["networks"]["gateway"]["ipv4_address"]
    for name, value in {
        "ALLOWED_ORIGINS": "https://" + host,
        "PUBLIC_WEB_URL": "https://" + host,
        "TRUSTED_PROXY_CIDRS": ip + "/32",
        "COOKIE_SECURE": "true",
    }.items():
        if api.get(name) != value or settings.get(name) != value:
            raise ValueError("Mismatched production setting " + name)
    if api["APP_ENV"] != "production" or services["worker"]["environment"]["APP_ENV"] != "production":
        raise ValueError("Production overlay missing")
    if any(v.get("ports") for k, v in services.items() if k != "caddy"):
        raise ValueError("Only Caddy may publish ports")
    if {str(p["published"]) for p in services["caddy"]["ports"]} != {"80", "443"}:
        raise ValueError("Unexpected ingress")
    db = services["db"]["environment"]
    secrets = {db["POSTGRES_PASSWORD"], db["GROVE_DB_PASSWORD"]}
    if len(secrets) != 2 or not all(re.fullmatch("[0-9a-fA-F]{64}", s) for s in secrets):
        raise ValueError("Use distinct 64-digit hex database secrets")
    Fernet(api["MFA_ENCRYPTION_KEY"])
    for name in ("db", "caddy"):
        if not re.search(r"@sha256:[a-f0-9]{64}$", services[name]["image"]):
            raise ValueError("Unpinned runtime image")


def main(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("Use a private regular file with mode 0600")
    # Reject shell overrides. Never log the interpolated configuration.
    settings = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or name in settings or not re.fullmatch("[A-Z][A-Z0-9_]*", name):
            raise ValueError("Use unique NAME=value lines")
        if name in os.environ and os.environ[name] != value:
            raise ValueError("Unset conflicting shell setting " + name)
        settings[name] = value
    stack = subprocess.check_output(
        ["docker", "compose", "--env-file", str(path.resolve()), "-f", "compose.yaml",
         "-f", "compose.production.yaml", "-f", "compose.tls.yaml", "config", "--format", "json"],
        cwd=ROOT, stderr=subprocess.PIPE,
    )
    check(json.loads(stack), settings)
    print("Validated production TLS, proxy, application and database configuration.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass the path to the private production env file")
    try:
        main(Path(sys.argv[1]))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        raise SystemExit("Invalid production configuration. Review docs/ops/deploy.md privately.") from None
