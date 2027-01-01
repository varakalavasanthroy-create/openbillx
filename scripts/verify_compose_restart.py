"""Replay synthetic workflows across an isolated, no-rebuild Compose restart."""

import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    "products",
    "invoices",
    "stock_movements",
    "journals",
    "inventory_events",
    "bank_entries",
    "refunds",
    "wallet_receipts",
    "documents",
)
SERVICES = ("db", "api", "worker", "web")
# The API container can read its private volume. Return digests only to the verifier.
FILES = """
import hashlib, json, os
from pathlib import Path
objects = {}
for path in Path(os.environ['DOCUMENT_DIR']).iterdir():
    if path.is_symlink() or not path.is_file():
        raise RuntimeError('Unexpected private store entry')
    with path.open('rb') as stream:
        objects[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
print(json.dumps(objects))
"""


def check_documents(expected, actual):
    if not expected or expected != actual:
        raise ValueError("Stored documents differ from the retained database records")
    if not all(re.fullmatch("[0-9a-f]{64}", value) for value in actual.values()):
        raise ValueError("Invalid stored document digest")


def policy_snapshot(rows: bytes):
    """Include definitions in the comparison without exposing policy expressions."""
    records = rows.splitlines()
    if len(records) != 93 or not all(row.endswith(b"|t") for row in records):
        raise ValueError("Missing public policies or disabled row security")
    return len(records), hashlib.sha256(rows).hexdigest()


def snapshot(compose):
    def sql(query):
        return compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "grove_owner",
            "-d",
            "grove",
            "-c",
            query,
        )

    tables = {}
    for table in TABLES:
        data = sql(f"SELECT to_jsonb(t) FROM {table} t ORDER BY id")
        if not data.strip():
            raise ValueError(f"Missing synthetic data in {table}")
        tables[table] = (len(data.splitlines()), hashlib.sha256(data).hexdigest())
    expected = dict(
        line.split("|")
        for line in sql("SELECT id, storage_digest FROM documents WHERE storage_digest IS NOT NULL")
        .decode()
        .splitlines()
    )
    actual = json.loads(compose("exec", "-T", "api", "python", "-c", FILES))
    check_documents(expected, actual)
    policies = sql(
        "SELECT to_jsonb(p), c.relrowsecurity FROM pg_policies p "
        "JOIN pg_namespace n ON n.nspname = p.schemaname "
        "JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = p.tablename "
        "WHERE p.schemaname = 'public' ORDER BY p.tablename, p.policyname"
    )
    return {
        "policies": policy_snapshot(policies),
        "tables": tables,
        "files": actual,
        "schema": sql("SELECT version_num FROM alembic_version").decode().strip(),
    }


def report(before, after, images, restarted, first, second):
    """Reject changed data or images without including row contents or document identifiers."""
    if before != after or not before["schema"] or set(before["tables"]) != set(TABLES):
        raise ValueError("Database or documents changed across restart")
    if (
        images != restarted
        or set(images) != set(SERVICES)
        or not all(re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in images.values())
    ):
        raise ValueError("Running images differ or are unverified")
    for check in (first, second):
        if (
            not check["synthetic"]
            or len(set(check["passed"])) < 47
            or check["full_cart"]["items"] != 200
            or not check["full_cart"]["balanced"]
        ):
            raise ValueError("Incomplete synthetic acceptance run")
    if first["passed"] != second["passed"]:
        raise ValueError("Workflow coverage changed across restart")
    return {
        "schema": before["schema"],
        "matched_policies": before["policies"][0],
        "synthetic": True,
        "image_ids": images,
        "matched_rows": {name: row[0] for name, row in before["tables"].items()},
        "matched_documents": len(before["files"]),
        "passed_before_and_after": first["passed"],
        "full_cart_lines": first["full_cart"]["items"],
    }


def exercise(folder: Path):
    project = "obxcheck" + secrets.token_hex(10)
    env = {k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "LANG", "TMPDIR"}}
    env.update(COMPOSE_PROJECT_NAME=project, DOCKER_HOST="unix:///var/run/docker.sock")

    def run(*command, data=None, capture=True):
        result = subprocess.run(
            command,
            cwd=folder,
            env=env,
            input=data,
            stdout=subprocess.PIPE if capture else sys.stderr,
            check=True,
        )
        return result.stdout or b""

    def compose(*commands, **kwargs):
        return run("docker", "compose", *commands, **kwargs)

    def images():
        ids = {}
        for name in SERVICES:
            container = compose("ps", "-q", name).decode().strip()
            if not re.fullmatch("[0-9a-f]{64}", container):
                raise ValueError("Expected one running container for " + name)
            ids[name] = (
                run("docker", "inspect", "--format", "{{.Image}}", container).decode().strip()
            )
        return ids

    def workflows():
        # Use the exact installed dependencies and Cairo libraries in the API image.
        # The staging client rejects non-private hosts. Resolve the web service afresh.
        address = (
            compose(
                "exec",
                "-T",
                "api",
                "python",
                "-c",
                "import socket; print(socket.gethostbyname('web'))",
            )
            .decode()
            .strip()
        )
        data = compose(
            "exec",
            "-T",
            "api",
            "python",
            "-",
            "--development",
            "--origin",
            "http://localhost:3000",
            "--base",
            f"http://{address}:3000",
            "--full-cart",
            data=(folder / "scripts/staging_check.py").read_bytes(),
        )
        return json.loads(data)

    run(sys.executable, "scripts/configure.py")
    (folder / "infra/postgres/01-runtime.sh").chmod(0o755)
    compose("config", "--quiet")
    try:
        compose("up", "--build", "-d", "--wait", "--wait-timeout", "300", capture=False)
        initial = images()
        first = workflows()
        before = snapshot(compose)
        run("make", "restart-dev", capture=False)
        after = snapshot(compose)
        return report(before, after, initial, images(), first, workflows())
    finally:
        compose("down", "--volumes", capture=False)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions for acceptance checks")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    archive = subprocess.check_output(["git", "archive", "--format=tar", revision], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix="obxcheck-") as directory:
        folder = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
            tree.extractall(folder, filter="data")
        result = exercise(folder)
    print(json.dumps({"commit": revision, **result}, indent=2))


if __name__ == "__main__":
    main()
