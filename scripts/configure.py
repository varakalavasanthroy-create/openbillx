"""Create a local Compose configuration without overwriting an existing file."""

import base64
import os
import secrets
from pathlib import Path

path = Path(".env")
with path.open("x") as file:
    os.chmod(path, 0o600)
    file.write(
        f"POSTGRES_PASSWORD={secrets.token_hex(24)}\nGROVE_DB_PASSWORD={secrets.token_hex(24)}\nPUBLIC_WEB_URL=http://localhost:3000\nCOOKIE_SECURE=false\nMFA_ENCRYPTION_KEY={base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}\n"
    )
print("Created .env with random local database passwords. Existing .env files are preserved.")
