"""Compare the running API definition and generated client without changing the checkout."""

import json
import subprocess
import tempfile
from pathlib import Path

from grove.main import app

root = Path(__file__).resolve().parents[1]
client = root / "packages/api-client"
schema = client / "openapi.json"
if json.loads(schema.read_text()) != app.openapi():
    raise SystemExit("OpenAPI contract has drifted. Run make schema and review the change.")
for manifest in ("package.json", "apps/web/package.json"):
    if json.loads((root / manifest).read_text())["version"] != app.version:
        raise SystemExit(f"Version mismatch in {manifest}")
with tempfile.TemporaryDirectory() as work:
    generated = Path(work) / "schema.d.ts"
    subprocess.run(
        [str(root / "node_modules/.bin/openapi-typescript"), str(schema), "-o", str(generated)],
        check=True,
        cwd=root,
    )
    if generated.read_bytes() != (client / "schema.d.ts").read_bytes():
        raise SystemExit(
            "TypeScript definitions have drifted. Run make schema and review the change."
        )
print(f"Verified API and web version {app.version}, OpenAPI paths and generated TypeScript client.")
