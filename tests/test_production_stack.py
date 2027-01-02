import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet


@pytest.mark.skipif(not shutil.which("docker"), reason="Compose CLI required for overlay validation")
def test_production_preflight_rejects_drift_without_echoing_secrets(tmp_path):
    root = Path(__file__).resolve().parents[1]
    path = tmp_path / "private.env"
    values = dict(line.split("=", 1) for line in (root / ".env.production.example").read_text().splitlines()
                  if line and not line.startswith("#"))
    origin = "https://shop.example.org"
    values.update(SITE_HOST="shop.example.org", PUBLIC_WEB_URL=origin, ALLOWED_ORIGINS=origin,
                  POSTGRES_PASSWORD=secrets.token_hex(32), GROVE_DB_PASSWORD=secrets.token_hex(32),
                  MFA_ENCRYPTION_KEY=Fernet.generate_key().decode())

    def run(**updates):
        path.write_text("".join(f"{k}={v}\n" for k, v in (values | updates).items()))
        path.chmod(0o600)
        result = subprocess.run(
            [sys.executable, "scripts/check_production.py", str(path)], cwd=root,
            capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k not in values},
        )
        for key in ("POSTGRES_PASSWORD", "GROVE_DB_PASSWORD", "MFA_ENCRYPTION_KEY"):
            assert values[key] not in result.stdout + result.stderr
        return result.returncode

    assert run() == 0
    assert run(TRUSTED_PROXY_CIDRS="0.0.0.0/0") != 0
    assert run(COOKIE_SECURE="false") != 0
    assert run(ALLOWED_ORIGINS="*") != 0
    assert run(GROVE_DB_PASSWORD=values["POSTGRES_PASSWORD"]) != 0
    assert run(MFA_ENCRYPTION_KEY="invalid") != 0
