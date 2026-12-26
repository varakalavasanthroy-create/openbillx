import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = join(root, "packages", "api-client");
const folder = mkdtempSync(join(tmpdir(), "openbillx-contract-"));
try {
  const candidate = join(folder, "schema.d.ts");
  execFileSync(
    process.execPath,
    [
      join(root, "node_modules", "openapi-typescript", "bin", "cli.js"),
      join(contract, "openapi.json"),
      "-o",
      candidate,
    ],
    { cwd: root, stdio: "inherit" },
  );
  if (
    !readFileSync(candidate).equals(readFileSync(join(contract, "schema.d.ts")))
  ) {
    throw new Error(
      "Generated TypeScript contract has drifted. Run make schema and review the diff.",
    );
  }
} finally {
  rmSync(folder, { recursive: true, force: true });
}
