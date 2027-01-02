"""Run explicitly from a repository checkout with Python, Node and Flutter installed."""

import os
import subprocess
from pathlib import Path


def test_web_and_both_flutter_entries_share_a_disposable_api():
    root = Path(__file__).resolve().parents[2]
    cmd = ["bash", "tests/connected/run.sh"]
    if os.getenv("OPENBILLX_OFFLINE_PUB") == "1":
        cmd.append("--offline")
    subprocess.run(cmd, cwd=root, check=True)
