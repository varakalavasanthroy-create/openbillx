"""Create disposable SQLite fixtures without overwriting an existing database."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture():
    root = Path(__file__).resolve().parents[1]
    if (
        os.getenv("APP_ENV", "development") not in ("development", "test")
        or os.getenv("DATABASE_URL")
        or os.getenv("TEST_DATABASE_URL")
    ):
        raise ValueError("Unset database overrides and use a development shell")
    if len(os.getenv("SEED_PASSWORD", "")) < 12:
        raise ValueError("Set SEED_PASSWORD for the synthetic owner (12+ characters)")
    directory = Path(tempfile.mkdtemp(prefix="openbillx-demo-"))
    (directory / "documents").mkdir(mode=0o700)
    env = {
        **os.environ,
        "DATABASE_URL": "sqlite:///" + (directory / "grove.db").as_posix(),
        "DOCUMENT_DIR": str(directory / "documents"),
        "PYTHONPATH": str(root / "services/api"),
    }
    for command in [["-m", "alembic", "upgrade", "head"]] * 2 + [["scripts/seed.py"]]:
        subprocess.run([sys.executable, *command], cwd=root, env=env, check=True)
    return directory


if __name__ == "__main__":
    print(fixture())
